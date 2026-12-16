"""Alta de proveedores con revisión (tabla solicitud_proveedor).
1. El proveedor completa el registro en /login/ con sus datos, su servicio y la contraseña
   (POST /registro/proveedor/). Queda una solicitud pendiente y se avisa al administrador del sistema.
2. El administrador del sistema la revisa en /app/solicitudes?tipo=proveedores (GET y POST /api/solicitudes/proveedores/...).
   - Si la aprueba, se crean la cuenta de proveedor y su perfil del Marketplace y le llega un mail para ingresar.
   - Si la rechaza, le llega un mail con el motivo para que lo intente de nuevo.
"""
import re
from datetime import timedelta
from django.contrib.auth.hashers import make_password
from django.db import transaction
from django.http import JsonResponse
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import avisos
from rest_framework.decorators import api_view
from rest_framework.response import Response
from . import expensas as exp
from .models import CuentaMarketplace, EstadoCuenta, Rol, SolicitudProveedor, Usuario
from .registro import DIAS_RECHAZADAS, MAIL_OK, _es_sistema, _mail, _sistema

PROVEEDOR = 'Proveedor'


@require_POST
def solicitar(request):
    d = request.POST
    nombre = ' '.join((d.get('nombre') or '').split())[:150]
    mail = (d.get('mail') or '').strip().lower()[:150]
    dni = re.sub(r'\D', '', d.get('dni') or '')
    telefono = (d.get('telefono') or '').strip()[:30]
    servicio = ' '.join((d.get('servicio') or '').split())[:100]
    zona = ' '.join((d.get('zona') or '').split())[:150]
    descripcion = (d.get('descripcion') or '').strip()[:2000]
    link = (d.get('link') or '').strip()[:255]
    clave, clave2 = d.get('password') or '', d.get('password2') or ''

    errores = []
    if len(nombre) < 3:
        errores.append('Escribí tu nombre o el de tu empresa.')
    if not MAIL_OK.match(mail):
        errores.append('El email no es válido.')
    if not 7 <= len(dni) <= 11:
        errores.append('El DNI o CUIT tiene que tener entre 7 y 11 números.')
    if len(re.sub(r'\D', '', telefono)) < 8:
        errores.append('Escribí un teléfono de contacto con código de área.')
    if len(servicio) < 3:
        errores.append('Indicá qué servicio ofrecés (por ejemplo, plomería o electricidad).')
    if len(zona) < 3:
        errores.append('Indicá en qué zona trabajás.')
    if len(descripcion) < 20:
        errores.append('Contá en al menos 20 caracteres qué trabajos hacés.')
    if link and not re.match(r'^https?://\S+\.\S+$', link):
        errores.append('La web tiene que empezar con http:// o https://.')
    if len(clave) < 8 or not re.search(r'[A-Za-z]', clave) or not re.search(r'\d', clave):
        errores.append('La contraseña tiene que tener al menos 8 caracteres, con letras y números.')
    elif clave != clave2:
        errores.append('Las contraseñas no coinciden.')
    if d.get('terminos') not in ('1', 'on', 'true'):
        errores.append('Tenés que aceptar los términos y condiciones y la política de privacidad.')
    if not errores:
        if Usuario.objects.filter(mail__iexact=mail).exists():
            errores.append('Ya hay una cuenta con ese email. Ingresá o recuperá tu contraseña.')
        elif Usuario.objects.filter(dni=dni).exists():
            errores.append('Ya hay una cuenta con ese DNI o CUIT.')
        elif SolicitudProveedor.objects.filter(mail__iexact=mail, estado=SolicitudProveedor.PENDIENTE).exists():
            errores.append('Ya tenés una solicitud en revisión. Te avisamos por mail apenas la revisemos.')
    if errores:
        return JsonResponse({'ok': False, 'errores': errores}, status=400)

    s = SolicitudProveedor.objects.create(
        name_surname=nombre, mail=mail, password=make_password(clave), dni=dni, phone=telefono, servicio=servicio,
        zona=zona, descripcion=descripcion, link=link or None, acepto_terminos_en=timezone.now())
    for admin in _sistema():
        exp.notificar(admin, 'Nueva solicitud de proveedor', f'{nombre} · {servicio}. Revisá sus datos.',
                      tipo='sistema', link='/app/solicitudes?tipo=proveedores')
        _mail(admin.mail, 'CONSORA · Nueva solicitud de proveedor',
              f'{nombre} ({mail}) pidió el alta como proveedor de {servicio} en {zona}.\n\n'
              f'Revisala en {avisos.enlace(request, "/app/solicitudes?tipo=proveedores")}')
    _mail(mail, 'CONSORA · Recibimos tu solicitud',
          f'Hola, {nombre.split()[0]}:\n\nRecibimos tu solicitud de alta como proveedor en CONSORA. '
          'Vamos a revisar tus datos y te avisamos por este medio.\n\nEl equipo de CONSORA')
    return JsonResponse({'ok': True, 'id': s.pk, 'mensaje':
                         'El equipo de CONSORA va a revisar tus datos para habilitar la cuenta. Te avisamos por mail cuando esté aprobada.'})


def _solicitud(s):
    return {
        'id': s.pk, 'nombre': s.name_surname, 'mail': s.mail, 'dni': s.dni, 'telefono': s.phone,
        'servicio': s.servicio, 'zona': s.zona, 'descripcion': s.descripcion, 'link': s.link,
        'estado': s.estado, 'estado_texto': s.get_estado_display(), 'motivo_rechazo': s.motivo_rechazo,
        'creada_en': timezone.localtime(s.creada_en).isoformat(),
        'revisada_en': timezone.localtime(s.revisada_en).isoformat() if s.revisada_en else None,
        'revisada_por': s.revisada_por.name_surname if s.revisada_por else None,
        'usuario': s.usuario_id,
    }


@api_view(['GET'])
def solicitudes(request):
    if not _es_sistema(request.user):
        return Response({'errores': ['Solo el administrador del sistema revisa las solicitudes.']}, status=403)
    # Las rechazadas se borran a los 90 días (lo dice la política de privacidad)
    SolicitudProveedor.objects.filter(estado=SolicitudProveedor.RECHAZADA,
                                      revisada_en__lt=timezone.now() - timedelta(days=DIAS_RECHAZADAS)).borrar_definitivo()
    todas = list(SolicitudProveedor.objects.select_related('revisada_por')[:200])
    return Response({'solicitudes': [_solicitud(s) for s in todas],
                     'pendientes': sum(1 for s in todas if s.estado == SolicitudProveedor.PENDIENTE)})


@api_view(['POST'])
def revisar(request, id_solicitud):
    u = request.user
    if not _es_sistema(u):
        return Response({'errores': ['Solo el administrador del sistema revisa las solicitudes.']}, status=403)
    s = SolicitudProveedor.objects.filter(pk=id_solicitud).first()
    if s is None:
        return Response({'errores': ['No encontramos esa solicitud.']}, status=404)
    if s.estado != SolicitudProveedor.PENDIENTE:
        return Response({'errores': ['Esa solicitud ya fue revisada.']}, status=400)
    accion = request.data.get('accion')
    if accion == 'aprobar':
        if Usuario.objects.filter(mail__iexact=s.mail).exists():
            return Response({'errores': ['Ya hay una cuenta con ese email.']}, status=400)
        if Usuario.objects.filter(dni=s.dni).exists():
            return Response({'errores': ['Ya hay una cuenta con ese DNI o CUIT.']}, status=400)
        with transaction.atomic():
            proveedor = Usuario.objects.create(
                name_surname=s.name_surname, mail=s.mail, password=s.password, dni=s.dni, phone=s.phone,
                rol=Rol.objects.get(rol=PROVEEDOR), estado_cuenta=EstadoCuenta.objects.get(estado='Activa'))
            CuentaMarketplace.objects.create(dueno=proveedor, descripcion=f'{s.servicio} · {s.zona}. {s.descripcion}', link=s.link)
            s.estado, s.usuario, s.revisada_por, s.revisada_en = SolicitudProveedor.APROBADA, proveedor, u, timezone.now()
            s.save(update_fields=['estado', 'usuario', 'revisada_por', 'revisada_en'])
        exp.notificar(proveedor, '¡Bienvenido a CONSORA!', 'Tu cuenta de proveedor está lista. Sumá fotos de tus trabajos a tu perfil del Marketplace.',
                      tipo='sistema', link=f'/app/marketplace/proveedor/{proveedor.pk}')
        _mail(s.mail, 'CONSORA · Tu cuenta de proveedor está lista',
              f'Hola, {s.name_surname.split()[0]}:\n\nRevisamos tus datos y aprobamos tu alta como proveedor de {s.servicio}. '
              f'Ya podés ingresar con tu email y la contraseña que elegiste:\n\n{avisos.enlace(request, "/app/login")}\n\n'
              'Tu perfil ya aparece en el Marketplace de CONSORA para las administraciones.\n\nEl equipo de CONSORA')
        return Response({'ok': True, 'mensaje': f'Aprobaste la solicitud. Creamos la cuenta y le avisamos a {s.mail} por mail.'})
    if accion == 'rechazar':
        motivo = (request.data.get('motivo') or '').strip()[:255]
        if not motivo:
            return Response({'errores': ['Escribí el motivo: se lo mandamos por mail para que pueda corregirlo.']}, status=400)
        s.estado, s.motivo_rechazo, s.revisada_por, s.revisada_en = SolicitudProveedor.RECHAZADA, motivo, u, timezone.now()
        s.save(update_fields=['estado', 'motivo_rechazo', 'revisada_por', 'revisada_en'])
        _mail(s.mail, 'CONSORA · Tu solicitud no fue aceptada',
              f'Hola, {s.name_surname.split()[0]}:\n\nRevisamos tu solicitud de alta como proveedor y no pudimos aceptarla.\n\n'
              f'Motivo: {motivo}\n\nPodés corregir los datos y enviar una nueva solicitud desde '
              f'{avisos.enlace(request, reverse("login"))}?registro=1\n\nEl equipo de CONSORA')
        return Response({'ok': True, 'mensaje': f'Rechazaste la solicitud. Le avisamos a {s.mail} por mail con el motivo.'})
    return Response({'errores': ['Acción no válida.']}, status=400)
