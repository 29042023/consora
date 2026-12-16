"""
Recuperación de la contraseña.

1. En la pantalla de ingreso (web) o en la aplicación, el usuario toca «¿Olvidaste tu contraseña?» y escribe su email.
2. Si hay una cuenta activa con ese email, le llega un mail con un enlace personal (/recuperar/<token>/).
   La respuesta es siempre la misma, exista o no la cuenta, para no revelar qué emails están registrados.
3. Con el enlace elige su contraseña nueva; después le llega un mail avisando que se cambió.

El enlace vence en 1 hora y sirve una sola vez: lleva una parte del hash de la contraseña actual,
que cambia en cuanto el usuario elige la nueva. Se puede pedir un enlace por minuto para cada email.
"""
import logging
import re

from django.core import signing
from django.core.cache import cache
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_POST
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from django.http import JsonResponse

from . import avisos, seguridad
from .models import Usuario
from .registro import MAIL_OK

logger = logging.getLogger(__name__)

SAL = 'consora.recuperar'
VALIDEZ = 3600  # segundos
ESPERA = 60     # segundos entre dos pedidos para el mismo email
RESPUESTA = 'Si el email corresponde a una cuenta de CONSORA, te llegan las instrucciones para elegir una contraseña nueva. Revisá también la carpeta de correo no deseado.'


def _token(usuario):
    return signing.dumps({'u': usuario.pk, 'h': usuario.password[-16:]}, salt=SAL)


def enlace(request, usuario):
    ruta = reverse('recuperar_nueva', args=[_token(usuario)])
    base = avisos.sitio() or request.build_absolute_uri('/').rstrip('/')
    return base + ruta


def enviar(request, mail):
    """Manda el enlace si hay una cuenta activa con ese email. Devuelve True si se mandó (solo para las pruebas)."""
    mail = (mail or '').strip().lower()
    if not MAIL_OK.match(mail):
        return False
    if not cache.add(f'recuperar:{mail}', 1, ESPERA):
        return False  # ya se pidió hace menos de un minuto
    usuario = Usuario.objects.select_related('estado_cuenta').filter(mail__iexact=mail).first()
    if usuario is None or (usuario.estado_cuenta and usuario.estado_cuenta.estado != 'Activa'):
        return False
    url = enlace(request, usuario)
    texto = (f'Hola, {usuario.name_surname.split()[0]}:\n\n'
             'Recibimos un pedido para cambiar la contraseña de tu cuenta de CONSORA.\n\n'
             f'Para elegir una contraseña nueva, entrá en este enlace (vence en 1 hora y sirve una sola vez):\n{url}\n\n'
             'Si no lo pediste vos, ignorá este mail: tu contraseña no cambia.\n')
    if not avisos.mail_pedido(usuario.mail):
        logger.info('Recuperación pedida para %s, pero los mails a esa dirección están desactivados', usuario.pk)
        return False
    try:
        avisos.mandar(usuario.mail, 'CONSORA · Recuperá tu contraseña', texto)
        return True
    except Exception:  # noqa: BLE001
        logger.exception('No se pudo mandar la recuperación de contraseña de %s', usuario.pk)
        return False


@require_POST
def pedir(request):
    """Pedido desde la pantalla de ingreso de la web (formulario con CSRF, responde JSON)."""
    enviar(request, request.POST.get('email'))
    return JsonResponse({'ok': True, 'mensaje': RESPUESTA})


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def pedir_api(request):
    """Pedido desde la aplicación mobile: POST /api/recuperar/ con {"email": "..."}."""
    enviar(request, request.data.get('email'))
    return Response({'ok': True, 'mensaje': RESPUESTA})


def nueva(request, token):
    """Página donde el usuario elige su contraseña nueva."""
    try:
        datos = signing.loads(token, salt=SAL, max_age=VALIDEZ)
    except signing.SignatureExpired:
        return render(request, 'registro/recuperar.html', {'invalido': 'Este enlace venció. Pedí uno nuevo desde «¿Olvidaste tu contraseña?», en la pantalla de ingreso.'})
    except signing.BadSignature:
        datos = None
    usuario = Usuario.objects.filter(pk=(datos or {}).get('u')).first()
    if usuario is None or usuario.password[-16:] != datos.get('h'):
        return render(request, 'registro/recuperar.html', {'invalido': 'Este enlace ya se usó o no es válido. Si ya cambiaste tu contraseña, ingresá con la nueva.'})

    errores = []
    if request.method == 'POST':
        clave, clave2 = request.POST.get('password') or '', request.POST.get('password2') or ''
        if len(clave) < 8 or not re.search(r'[A-Za-z]', clave) or not re.search(r'\d', clave):
            errores.append('La contraseña tiene que tener al menos 8 caracteres, con letras y números.')
        elif clave != clave2:
            errores.append('Las contraseñas no coinciden.')
        elif usuario.check_password(clave):
            errores.append('La contraseña nueva tiene que ser distinta de la que tenías.')
        if not errores:
            usuario.set_password(clave)
            usuario.save(update_fields=['password'])
            seguridad.limpiar_intentos(request, usuario.mail)
            avisos.enviar_mail(usuario, 'Cambiaste tu contraseña',
                               'La contraseña de tu cuenta de CONSORA se cambió recién. '
                               'Si no fuiste vos, pedí una nueva desde «¿Olvidaste tu contraseña?» y escribinos desde Consultas a CONSORA.',
                               pedido=True)
            return render(request, 'registro/recuperar.html', {'listo': True, 'u': usuario})
    return render(request, 'registro/recuperar.html', {'u': usuario, 'errores': errores})
