"""Alta de administraciones con verificación (tabla solicitud_administrador).

1. La administración completa el registro en /login/ con sus datos, la contraseña y el certificado
   (POST /registro/administracion/). Queda una solicitud pendiente y se avisa al administrador del sistema.
2. El administrador del sistema la revisa en /app/solicitudes (GET y POST /api/solicitudes/...).
   - Si la aprueba, se le manda un mail con un enlace para completar los datos (vale 7 días).
   - Si la rechaza, se le manda un mail con el motivo para que lo intente de nuevo.
3. Con el enlace (/registro/completar/<token>/) completa sus datos y recién ahí se crea la cuenta.
"""
import logging
import re
import secrets
from datetime import timedelta

from django.contrib.auth.hashers import make_password
from django.core.mail import send_mail
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST
from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import expensas as exp
from .models import (
    Administrador, EstadoCuenta, Rol, SolicitudAdministrador, TituloAdministrador, Usuario,
)
from .templatetags.consora_tags import img_url
from .views import _guardar_archivo, _fecha_o_none, iniciar_sesion

logger = logging.getLogger(__name__)

SISTEMA = 'Administrador del sistema'
ADMINISTRADOR = 'Administrador/a'
VALIDEZ_ENLACE = timedelta(days=7)
DIAS_RECHAZADAS = 90
TAMANO_MAXIMO = 10 * 1024 * 1024
EXT_CERTIFICADO = ('.pdf', '.jpg', '.jpeg', '.png')
MAIL_OK = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')


def _mail(destino, asunto, texto):
    """Los mails no frenan el proceso: si el servidor de correo falla, queda en el log."""
    try:
        send_mail(asunto, texto, None, [destino])
    except Exception:   # noqa: BLE001
        logger.exception('No se pudo mandar el mail "%s" a %s', asunto, destino)


def _sistema():
    return Usuario.objects.filter(rol__rol=SISTEMA, estado_cuenta__estado='Activa')


def _es_sistema(u):
    return u.rol.rol == SISTEMA


# ---------- 1. Solicitud ----------

@require_POST
def solicitar(request):
    d, archivo = request.POST, request.FILES.get('certificado')
    nombre = ' '.join((d.get('nombre') or '').split())[:150]
    mail = (d.get('mail') or '').strip().lower()[:150]
    dni = re.sub(r'\D', '', d.get('dni') or '')
    matricula = (d.get('matricula') or '').strip()[:50]
    ente = (d.get('ente_otorgante') or '').strip()[:150]
    clave, clave2 = d.get('password') or '', d.get('password2') or ''

    errores = []
    if len(nombre) < 3:
        errores.append('Escribí tu nombre completo.')
    if not MAIL_OK.match(mail):
        errores.append('El email no es válido.')
    if not 7 <= len(dni) <= 9:
        errores.append('El DNI tiene que tener entre 7 y 9 números.')
    if not matricula:
        errores.append('Escribí tu número de matrícula.')
    if not ente:
        errores.append('Indicá qué organismo otorgó la matrícula (por ejemplo, el Registro Público de Administradores).')
    if len(clave) < 8 or not re.search(r'[A-Za-z]', clave) or not re.search(r'\d', clave):
        errores.append('La contraseña tiene que tener al menos 8 caracteres, con letras y números.')
    elif clave != clave2:
        errores.append('Las contraseñas no coinciden.')
    if d.get('terminos') not in ('1', 'on', 'true'):
        errores.append('Tenés que aceptar los términos y condiciones y la política de privacidad.')
    if archivo is None:
        errores.append('Adjuntá tu certificado o matrícula de administrador.')
    elif archivo.size > TAMANO_MAXIMO:
        errores.append('El certificado no puede pesar más de 10 MB.')
    elif not archivo.name.lower().endswith(EXT_CERTIFICADO):
        errores.append('El certificado tiene que ser un PDF o una imagen (JPG o PNG).')
    if not errores:
        if Usuario.objects.filter(mail__iexact=mail).exists():
            errores.append('Ya hay una cuenta con ese email. Ingresá o recuperá tu contraseña.')
        elif Usuario.objects.filter(dni=dni).exists():
            errores.append('Ya hay una cuenta con ese DNI.')
        else:
            abierta = SolicitudAdministrador.objects.filter(mail__iexact=mail, estado__in=[
                SolicitudAdministrador.PENDIENTE, SolicitudAdministrador.APROBADA]).first()
            if abierta and abierta.estado == SolicitudAdministrador.PENDIENTE:
                errores.append('Ya tenés una solicitud en revisión. Te avisamos por mail apenas la revisemos.')
            elif abierta and abierta.token_vence and abierta.token_vence > timezone.now():
                errores.append('Tu solicitud ya fue aprobada: revisá tu correo para completar los datos.')
    if errores:
        return JsonResponse({'ok': False, 'errores': errores}, status=400)

    s = SolicitudAdministrador.objects.create(
        name_surname=nombre, mail=mail, password=make_password(clave), dni=dni,
        phone=(d.get('telefono') or '').strip()[:30] or None, matricula=matricula, ente_otorgante=ente,
        certificado=_guardar_archivo(archivo, 'docs/certificados'), acepto_terminos_en=timezone.now())
    for admin in _sistema():
        exp.notificar(admin, 'Nueva solicitud de administración', f'{nombre} · matrícula {matricula}. Revisá el certificado.',
                      tipo='sistema', link='/app/solicitudes')
        _mail(admin.mail, 'CONSORA · Nueva solicitud de administración',
              f'{nombre} ({mail}) pidió el alta como administración, matrícula {matricula} ({ente}).\n\n'
              f'Revisala en {request.build_absolute_uri("/app/solicitudes")}')
    _mail(mail, 'CONSORA · Recibimos tu solicitud',
          f'Hola, {nombre.split()[0]}:\n\nRecibimos tu solicitud de alta como administración en CONSORA. '
          'Vamos a revisar tu matrícula y tu certificado y te avisamos por este medio.\n\nEl equipo de CONSORA')
    return JsonResponse({'ok': True, 'id': s.pk, 'mensaje':
                         'El equipo de CONSORA va a verificar tu matrícula y tu certificado para habilitar la cuenta. Te avisamos por mail cuando esté aprobada.'})


# ---------- 2. Revisión del administrador del sistema ----------

def _solicitud(s):
    return {
        'id': s.pk, 'nombre': s.name_surname, 'mail': s.mail, 'dni': s.dni, 'telefono': s.phone,
        'matricula': s.matricula, 'ente_otorgante': s.ente_otorgante, 'certificado': img_url(s.certificado),
        'estado': s.estado, 'estado_texto': s.get_estado_display(), 'motivo_rechazo': s.motivo_rechazo,
        'creada_en': timezone.localtime(s.creada_en).isoformat(),
        'revisada_en': timezone.localtime(s.revisada_en).isoformat() if s.revisada_en else None,
        'revisada_por': s.revisada_por.name_surname if s.revisada_por else None,
        'enlace_vencido': s.estado == SolicitudAdministrador.APROBADA and bool(s.token_vence) and s.token_vence < timezone.now(),
    }


@api_view(['GET'])
def solicitudes(request):
    if not _es_sistema(request.user):
        return Response({'errores': ['Solo el administrador del sistema revisa las solicitudes.']}, status=403)
    # Las rechazadas se borran a los 90 días (lo dice la política de privacidad)
    SolicitudAdministrador.objects.filter(estado=SolicitudAdministrador.RECHAZADA,
                                          revisada_en__lt=timezone.now() - timedelta(days=DIAS_RECHAZADAS)).delete()
    todas = list(SolicitudAdministrador.objects.select_related('revisada_por')[:200])
    return Response({'solicitudes': [_solicitud(s) for s in todas],
                     'pendientes': sum(1 for s in todas if s.estado == SolicitudAdministrador.PENDIENTE)})


def _mandar_enlace(request, s):
    s.token = secrets.token_urlsafe(32)
    s.token_vence = timezone.now() + VALIDEZ_ENLACE
    s.save(update_fields=['token', 'token_vence'])
    enlace = request.build_absolute_uri(reverse('registro_completar', args=[s.token]))
    _mail(s.mail, 'CONSORA · Tu solicitud fue aprobada',
          f'Hola, {s.name_surname.split()[0]}:\n\nVerificamos tu matrícula {s.matricula} y aprobamos tu alta como administración. '
          f'Para terminar de crear tu cuenta completá tus datos en este enlace (vale {VALIDEZ_ENLACE.days} días):\n\n{enlace}\n\n'
          'El equipo de CONSORA')


@api_view(['POST'])
def revisar_solicitud(request, id_solicitud):
    u = request.user
    if not _es_sistema(u):
        return Response({'errores': ['Solo el administrador del sistema revisa las solicitudes.']}, status=403)
    s = SolicitudAdministrador.objects.filter(pk=id_solicitud).first()
    if s is None:
        return Response({'errores': ['No encontramos esa solicitud.']}, status=404)
    accion = request.data.get('accion')
    if accion == 'reenviar':
        if s.estado != SolicitudAdministrador.APROBADA:
            return Response({'errores': ['Solo se reenvía el enlace de una solicitud aprobada.']}, status=400)
        _mandar_enlace(request, s)
        return Response({'ok': True, 'mensaje': f'Le mandamos un enlace nuevo a {s.mail}.'})
    if s.estado != SolicitudAdministrador.PENDIENTE:
        return Response({'errores': ['Esa solicitud ya fue revisada.']}, status=400)
    if accion == 'aprobar':
        if Usuario.objects.filter(mail__iexact=s.mail).exists():
            return Response({'errores': ['Ya hay una cuenta con ese email.']}, status=400)
        if Administrador.objects.filter(matricula=s.matricula).exists():
            return Response({'errores': ['Esa matrícula ya está registrada en otra cuenta.']}, status=400)
        s.estado, s.revisada_por, s.revisada_en = SolicitudAdministrador.APROBADA, u, timezone.now()
        s.save(update_fields=['estado', 'revisada_por', 'revisada_en'])
        _mandar_enlace(request, s)
        return Response({'ok': True, 'mensaje': f'Aprobaste la solicitud. Le mandamos a {s.mail} el enlace para completar sus datos.'})
    if accion == 'rechazar':
        motivo = (request.data.get('motivo') or '').strip()[:255]
        if not motivo:
            return Response({'errores': ['Escribí el motivo: se lo mandamos por mail para que pueda corregirlo.']}, status=400)
        s.estado, s.motivo_rechazo, s.revisada_por, s.revisada_en = SolicitudAdministrador.RECHAZADA, motivo, u, timezone.now()
        s.save(update_fields=['estado', 'motivo_rechazo', 'revisada_por', 'revisada_en'])
        _mail(s.mail, 'CONSORA · Tu solicitud no fue aceptada',
              f'Hola, {s.name_surname.split()[0]}:\n\nRevisamos tu solicitud de alta como administración y no pudimos aceptarla.\n\n'
              f'Motivo: {motivo}\n\nPodés corregir los datos y enviar una nueva solicitud desde '
              f'{request.build_absolute_uri(reverse("login"))}?registro=1\n\nEl equipo de CONSORA')
        return Response({'ok': True, 'mensaje': f'Rechazaste la solicitud. Le avisamos a {s.mail} por mail con el motivo.'})
    return Response({'errores': ['Acción no válida.']}, status=400)


# ---------- 3. Completar los datos y crear la cuenta ----------

def completar(request, token):
    s = SolicitudAdministrador.objects.filter(token=token).first()
    if s is None or s.estado == SolicitudAdministrador.COMPLETADA:
        return render(request, 'registro/completar.html', {'invalido': 'Este enlace ya se usó o no es válido. Si ya creaste tu cuenta, ingresá con tu email y contraseña.'})
    if s.estado != SolicitudAdministrador.APROBADA or s.token_vence < timezone.now():
        return render(request, 'registro/completar.html', {'invalido': 'Este enlace venció. Escribinos y te mandamos uno nuevo.'})

    errores, datos = [], request.POST if request.method == 'POST' else {}
    if request.method == 'POST':
        telefono = (datos.get('telefono') or '').strip()[:30]
        nacimiento = _fecha_o_none(datos.get('nacimiento') or '')
        alta = _fecha_o_none(datos.get('fecha_alta_matricula') or '')
        foto = request.FILES.get('foto')
        hoy = timezone.localdate()
        if len(re.sub(r'\D', '', telefono)) < 8:
            errores.append('Escribí un teléfono de contacto con código de área.')
        if nacimiento is None:
            errores.append('Indicá tu fecha de nacimiento.')
        elif nacimiento > hoy.replace(year=hoy.year - 18):
            errores.append('Tenés que ser mayor de 18 años.')
        if alta and alta > hoy:
            errores.append('La fecha de alta de la matrícula no puede ser futura.')
        if foto and not (foto.content_type or '').startswith('image/'):
            errores.append('La foto tiene que ser una imagen.')
        if not errores and (Usuario.objects.filter(mail__iexact=s.mail).exists() or Usuario.objects.filter(dni=s.dni).exists()):
            errores.append('Ya hay una cuenta con ese email o DNI.')
        if not errores:
            with transaction.atomic():
                usuario = Usuario.objects.create(
                    name_surname=s.name_surname, mail=s.mail, password=s.password, dni=s.dni, phone=telefono,
                    date_nacimiento=nacimiento, rol=Rol.objects.get(rol=ADMINISTRADOR),
                    estado_cuenta=EstadoCuenta.objects.get(estado='Activa'),
                    img=_guardar_archivo(foto, 'img/usuarios') if foto else None)
                Administrador.objects.create(usuario=usuario, matricula=s.matricula, ente_otorgante=s.ente_otorgante,
                                             fecha_alta_matricula=alta)
                TituloAdministrador.objects.create(usuario=usuario, titulo=s.certificado)
                s.estado, s.usuario, s.token = SolicitudAdministrador.COMPLETADA, usuario, None
                s.save(update_fields=['estado', 'usuario', 'token'])
            exp.notificar(usuario, '¡Bienvenido a CONSORA!', 'Tu cuenta de administración está lista. Elegí tu plan y cargá tu primer edificio.',
                          tipo='sistema', link='/app/cuenta')
            iniciar_sesion(request, usuario, False)
            return redirect('/app/')
    return render(request, 'registro/completar.html', {'s': s, 'errores': errores, 'datos': datos})
