"""Consultas al equipo de CONSORA y panel de inicio del administrador del sistema.

- GET  /api/consultas/: el administrador del sistema ve todas; cualquier otro usuario, las suyas.
- POST /api/consultas/ {asunto, mensaje}: un usuario de la plataforma le escribe al equipo de CONSORA.
- POST /api/consultas/<id>/ {respuesta}: el administrador del sistema responde; al usuario le llega el aviso
  por la plataforma y por mail (a un visitante del sitio, solo por mail).
- POST /contacto/ (formulario del sitio, sin cuenta) {nombre, mail, asunto, mensaje}.
- GET  /api/sistema/resumen/: números del inicio del administrador del sistema.
"""
from types import SimpleNamespace

from django.core.cache import cache
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_POST
from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import avisos
from .models import ConsultaSoporte, Consorcio, SolicitudAdministrador, SolicitudEdificio, SolicitudProveedor, Suscripcion, Usuario
from .registro import MAIL_OK

SISTEMA = 'Administrador del sistema'
MAX_ASUNTO, MAX_MENSAJE = 150, 3000


def _es_sistema(u):
    return u.rol.rol == SISTEMA


def _error(*mensajes, status=400):
    return Response({'errores': list(mensajes)}, status=status)


def _consulta(c):
    return {
        'id': c.pk, 'nombre': c.nombre, 'mail': c.mail, 'asunto': c.asunto, 'mensaje': c.mensaje,
        'rol': c.usuario.rol.rol if c.usuario else 'Visitante del sitio', 'con_cuenta': c.usuario_id is not None,
        'creada_en': c.creada_en.isoformat(), 'respuesta': c.respuesta,
        'respondida_en': c.respondida_en.isoformat() if c.respondida_en else None,
        'respondida_por': c.respondida_por.name_surname if c.respondida_por else None,
    }


def _avisar_sistema(c):
    for admin in Usuario.objects.filter(rol__rol=SISTEMA, estado_cuenta__estado='Activa'):
        avisos.avisar(admin, 'Nueva consulta', f'{c.nombre}: {c.asunto}', link='/consultas',
                      asunto='Nueva consulta de ' + c.nombre,
                      texto_mail=f'{c.nombre} ({c.mail}) escribió:\n\n{c.asunto}\n\n{c.mensaje}')


def _textos(d):
    asunto = ' '.join((d.get('asunto') or '').split())
    mensaje = (d.get('mensaje') or '').strip()
    errores = []
    if not asunto:
        errores.append('Escribí el asunto de la consulta.')
    elif len(asunto) > MAX_ASUNTO:
        errores.append(f'El asunto puede tener hasta {MAX_ASUNTO} caracteres.')
    if not mensaje:
        errores.append('Escribí tu consulta.')
    elif len(mensaje) > MAX_MENSAJE:
        errores.append(f'La consulta puede tener hasta {MAX_MENSAJE} caracteres.')
    return asunto, mensaje, errores


@api_view(['GET', 'POST'])
def consultas(request):
    u = request.user
    if request.method == 'GET':
        qs = ConsultaSoporte.objects.select_related('usuario__rol', 'respondida_por')
        if not _es_sistema(u):
            qs = qs.filter(usuario=u)
        lista = list(qs[:300])
        return Response({'consultas': [_consulta(c) for c in lista],
                         'sin_responder': sum(1 for c in lista if not c.respuesta)})
    if _es_sistema(u):
        return _error('El equipo de CONSORA responde las consultas; no las envía.', status=403)
    asunto, mensaje, errores = _textos(request.data)
    if errores:
        return _error(*errores)
    c = ConsultaSoporte.objects.create(usuario=u, nombre=u.name_surname, mail=u.mail, asunto=asunto, mensaje=mensaje)
    _avisar_sistema(c)
    return Response({'mensaje': 'Enviamos tu consulta. Te avisamos cuando el equipo de CONSORA la responda.',
                     'consulta': _consulta(c)})


@api_view(['POST'])
def responder(request, id_consulta):
    if not _es_sistema(request.user):
        return _error('Solo el equipo de CONSORA responde las consultas.', status=403)
    c = ConsultaSoporte.objects.select_related('usuario__rol').filter(pk=id_consulta).first()
    if c is None:
        return _error('No encontramos esa consulta.', status=404)
    if c.respuesta:
        return _error('Esa consulta ya fue respondida.')
    respuesta = (request.data.get('respuesta') or '').strip()
    if not respuesta:
        return _error('Escribí la respuesta.')
    if len(respuesta) > MAX_MENSAJE:
        return _error(f'La respuesta puede tener hasta {MAX_MENSAJE} caracteres.')
    c.respuesta, c.respondida_en, c.respondida_por = respuesta, timezone.now(), request.user
    c.save(update_fields=['respuesta', 'respondida_en', 'respondida_por'])
    texto_mail = f'Respondimos tu consulta «{c.asunto}»:\n\n{respuesta}'
    if c.usuario:
        avisos.avisar(c.usuario, 'Respondimos tu consulta', c.asunto, link='/consultas',
                      asunto='Respuesta a tu consulta', texto_mail=texto_mail)
    else:
        # La respuesta la pidió la persona al escribir: sale aunque la demo filtre los avisos automáticos
        avisos.enviar_mail(SimpleNamespace(mail=c.mail, name_surname=c.nombre), 'Respuesta a tu consulta', texto_mail, pedido=True)
    return Response({'mensaje': 'Respuesta enviada' + (' por la plataforma y por mail.' if c.usuario else ' por mail.'),
                     'consulta': _consulta(c)})


@require_POST
def contacto(request):
    """Formulario de contacto del sitio, para quien todavía no tiene cuenta. Hasta 5 consultas por hora y por IP."""
    ip = (request.META.get('HTTP_X_FORWARDED_FOR') or request.META.get('REMOTE_ADDR') or '').split(',')[0].strip()
    clave = f'contacto-{ip}'
    if cache.get(clave, 0) >= 5:
        return JsonResponse({'ok': False, 'errores': ['Recibimos varias consultas seguidas. Probá de nuevo en un rato.']}, status=429)
    d = request.POST
    nombre = ' '.join((d.get('nombre') or '').split())[:150]
    mail = (d.get('mail') or '').strip().lower()[:150]
    asunto, mensaje, errores = _textos(d)
    if len(nombre) < 3:
        errores.insert(0, 'Escribí tu nombre.')
    if not MAIL_OK.match(mail):
        errores.insert(1 if len(nombre) < 3 else 0, 'El email no es válido.')
    if errores:
        return JsonResponse({'ok': False, 'errores': errores}, status=400)
    cache.set(clave, cache.get(clave, 0) + 1, 3600)
    c = ConsultaSoporte.objects.create(nombre=nombre, mail=mail, asunto=asunto, mensaje=mensaje)
    _avisar_sistema(c)
    return JsonResponse({'ok': True, 'mensaje': 'Recibimos tu consulta. Te respondemos por mail.'})


@api_view(['GET'])
def resumen_sistema(request):
    if not _es_sistema(request.user):
        return _error('Solo para el administrador del sistema.', status=403)
    activos = Usuario.objects.filter(estado_cuenta__estado='Activa')
    return Response({
        'solicitudes_administracion': SolicitudAdministrador.objects.filter(estado=SolicitudAdministrador.PENDIENTE).count(),
        'solicitudes_edificio': SolicitudEdificio.objects.filter(estado=SolicitudEdificio.PENDIENTE).count(),
        'solicitudes_proveedor': SolicitudProveedor.objects.filter(estado=SolicitudProveedor.PENDIENTE).count(),
        'consultas_sin_responder': ConsultaSoporte.objects.filter(respuesta__isnull=True).count(),
        'administraciones': activos.filter(rol__rol='Administrador/a').count(),
        'propietarios': activos.filter(rol__rol='Propietario/Residente').count(),
        'proveedores': activos.filter(rol__rol='Proveedor').count(),
        'edificios': Consorcio.objects.count(),
        'suscripciones_activas': Suscripcion.objects.filter(estado=Suscripcion.ACTIVA).count(),
        'ultimas_consultas': [_consulta(c) for c in
                              ConsultaSoporte.objects.select_related('usuario__rol', 'respondida_por')
                              .filter(respuesta__isnull=True)[:5]],
    })
