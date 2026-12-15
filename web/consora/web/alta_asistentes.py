"""
Alta de asistentes por parte de la administración.

1. El administrador carga nombre, mail, teléfono (opcional) y los edificios que le habilita.
2. Se crea la cuenta con rol Asistente, sin contraseña, y le llega un mail con un enlace.
3. Con el enlace (/registro/asistente/<token>/) elige su contraseña y entra a CONSORA.

El enlace vence a los 7 días y sirve una sola vez: lleva una parte del hash de la contraseña
actual, que cambia en cuanto el asistente elige la suya.
"""
import logging
import re

from django.contrib import messages
from django.contrib.auth.hashers import make_password
from django.core import signing
from django.db import transaction
from django.shortcuts import redirect, render
from django.urls import reverse

from . import avisos
from . import expensas as exp
from .models import Asistente, AsistenteConsorcio, Consorcio, EstadoCuenta, Rol, Usuario
from .registro import MAIL_OK
from .views import ASISTENTE, iniciar_sesion

logger = logging.getLogger(__name__)

SAL = 'consora.alta_asistente'
VALIDEZ = 7 * 24 * 3600  # segundos


def _token(usuario):
    return signing.dumps({'u': usuario.pk, 'h': usuario.password[-16:]}, salt=SAL)


def enlace(request, usuario):
    return request.build_absolute_uri(reverse('registro_asistente', args=[_token(usuario)]))


def crear(request, admin):
    """Crea la cuenta del asistente y le manda el enlace. Los mensajes quedan en messages."""
    d = request.POST
    nombre = ' '.join((d.get('nombre') or '').split())[:150]
    mail = (d.get('mail') or '').strip().lower()[:150]
    telefono = (d.get('telefono') or '').strip()[:30]
    edificios = list(Consorcio.objects.filter(representante=admin, pk__in=d.getlist('consorcios')))

    errores = []
    if len(nombre) < 3:
        errores.append('Escribí el nombre completo del asistente.')
    if not MAIL_OK.match(mail):
        errores.append('Escribí un email válido.')
    elif Usuario.todos.filter(mail__iexact=mail).exists():
        errores.append('Ya hay una cuenta de CONSORA con ese email.')
    if telefono and len(re.sub(r'\D', '', telefono)) < 8:
        errores.append('El teléfono tiene que tener el código de área.')
    if errores:
        for e in errores:
            messages.error(request, e)
        return None

    with transaction.atomic():
        usuario = Usuario.objects.create(
            name_surname=nombre, mail=mail, phone=telefono or None,
            password=make_password(None),  # sin contraseña hasta que use el enlace
            rol=Rol.objects.get(rol=ASISTENTE), estado_cuenta=EstadoCuenta.objects.get(estado='Activa'))
        asistente = Asistente.objects.create(usuario=usuario, admin=admin)
        for c in edificios:
            AsistenteConsorcio.objects.create(asistente=asistente, consorcio=c)

    url = enlace(request, usuario)
    texto = (f'{admin.name_surname} te sumó como asistente de su administración en CONSORA'
             + (f', para trabajar en {", ".join(c.name_consorcio for c in edificios)}' if edificios else '') + '.\n\n'
             f'Para activar tu cuenta, elegí tu contraseña en este enlace (vence en 7 días):\n{url}\n\n'
             f'Después vas a ingresar con tu email ({mail}) y esa contraseña.')
    enviado = False
    if avisos.mail_permitido(mail):
        try:
            avisos.mandar(mail, f'CONSORA · {admin.name_surname} te sumó a su equipo', f'Hola, {nombre.split()[0]}:\n\n{texto}\n')
            enviado = True
        except Exception:  # noqa: BLE001
            logger.exception('No se pudo mandar el alta del asistente %s', usuario.pk)
    if enviado:
        messages.success(request, f'Sumaste a {nombre}. Le mandamos un mail a {mail} para que elija su contraseña.')
    else:
        messages.warning(request, f'Sumaste a {nombre}, pero no se pudo mandar el mail. '
                                  f'Pasale este enlace para que elija su contraseña: {url}')
    return asistente


def pendiente(usuario):
    """Todavía no eligió su contraseña (make_password(None) deja un hash que empieza con «!»)."""
    return usuario.password.startswith('!')


def reenviar(request, admin, asistente):
    """Vuelve a mandar el enlace a un asistente que todavía no eligió su contraseña."""
    u = asistente.usuario
    if not pendiente(u):
        messages.info(request, f'{u.name_surname} ya activó su cuenta.')
        return
    url = enlace(request, u)
    try:
        if not avisos.mail_permitido(u.mail):
            raise RuntimeError('mail no permitido')
        avisos.mandar(u.mail, f'CONSORA · {admin.name_surname} te sumó a su equipo',
                      f'Hola, {u.name_surname.split()[0]}:\n\nPara activar tu cuenta de asistente en CONSORA, '
                      f'elegí tu contraseña en este enlace (vence en 7 días):\n{url}\n')
        messages.success(request, f'Le volvimos a mandar el enlace a {u.mail}.')
    except Exception:  # noqa: BLE001
        messages.warning(request, f'No se pudo mandar el mail. Pasale este enlace: {url}')


def activar(request, token):
    """Página donde el asistente elige su contraseña."""
    try:
        datos = signing.loads(token, salt=SAL, max_age=VALIDEZ)
    except signing.SignatureExpired:
        return render(request, 'registro/asistente.html', {'invalido': 'Este enlace venció. Pedile a tu administración que te lo vuelva a mandar.'})
    except signing.BadSignature:
        datos = None
    usuario = Usuario.objects.select_related('asistente__admin').filter(pk=(datos or {}).get('u')).first()
    if usuario is None or usuario.password[-16:] != datos.get('h') or not hasattr(usuario, 'asistente'):
        return render(request, 'registro/asistente.html', {'invalido': 'Este enlace ya se usó o no es válido. Si ya elegiste tu contraseña, ingresá con tu email.'})

    errores = []
    if request.method == 'POST':
        clave, clave2 = request.POST.get('password') or '', request.POST.get('password2') or ''
        if len(clave) < 8 or not re.search(r'[A-Za-z]', clave) or not re.search(r'\d', clave):
            errores.append('La contraseña tiene que tener al menos 8 caracteres, con letras y números.')
        elif clave != clave2:
            errores.append('Las contraseñas no coinciden.')
        if request.POST.get('terminos') not in ('1', 'on'):
            errores.append('Tenés que aceptar los términos y condiciones y la política de privacidad.')
        if not errores:
            usuario.set_password(clave)
            usuario.save(update_fields=['password'])
            admin = usuario.asistente.admin
            exp.notificar(usuario, '¡Bienvenido a CONSORA!', f'Ya sos parte del equipo de {admin.name_surname}.',
                          tipo='sistema', link='/app/')
            exp.notificar(admin, f'{usuario.name_surname} activó su cuenta', 'Ya puede ingresar como asistente.',
                          tipo='sistema', link='/app/asistentes')
            iniciar_sesion(request, usuario, False)
            return redirect('/app/')
    return render(request, 'registro/asistente.html', {'u': usuario, 'admin': usuario.asistente.admin, 'errores': errores,
                                                       'terminos': request.POST.get('terminos')})
