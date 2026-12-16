"""Registro de auditoría (RF-34): lo que pasó en toda la plataforma, para el administrador del sistema.

Junta en una sola lista, de lo más nuevo a lo más viejo:
- historial: lo que se registró en el historial de cada edificio (contratos, pagos, votaciones, reuniones, obras),
  con quién lo hizo;
- alta: las cuentas nuevas (usuario y rol);
- baja: los registros dados de baja. Las bajas no borran nada: el registro queda guardado con la fecha (auditoria.py).

GET /api/auditoria/?tipo=&consorcio=&desde=AAAA-MM-DD&hasta=AAAA-MM-DD&q=&pagina=

Seguridad: solo el administrador del sistema (403 para el resto, con sesión o con el token de la app); es de solo
lectura; los filtros se validan (fechas reales, rango de hasta un año, texto de hasta 100 caracteres) y la respuesta
no incluye contraseñas, tokens ni datos de pago.
"""
from datetime import date, datetime, time, timedelta

from django.apps import apps
from django.conf import settings
from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .auditoria import Auditable
from .models import Consorcio, HistorialConsorcio, Usuario

SISTEMA = 'Administrador del sistema'
POR_PAGINA = 50
DIAS_POR_DEFECTO = 30
DIAS_MAXIMOS = 366
TOPE_POR_FUENTE = 2000
TIPOS = {'historial': 'Historial de edificio', 'alta': 'Cuenta nueva', 'baja': 'Baja'}

# Nombre de cada tabla para mostrar en las bajas; las que no están usan el nombre del modelo
NOMBRES = {
    'Usuario': 'Cuenta de usuario', 'Consorcio': 'Edificio', 'Administrador': 'Administración',
    'Asistente': 'Asistente', 'Reclamo': 'Reclamo', 'TipoReclamo': 'Tipo de reclamo', 'Votacion': 'Votación',
    'Reunion': 'Reunión', 'Deuda': 'Gasto / deuda', 'Factura': 'Factura', 'MensajeChat': 'Mensaje de chat',
    'Chat': 'Chat', 'DocumentoConsorcio': 'Documento del edificio', 'HistorialConsorcio': 'Entrada del historial',
    'PublicacionCartelera': 'Publicación de la cartelera', 'Reserva': 'Reserva', 'EspacioComun': 'Espacio común',
    'UnidadFuncional': 'Unidad funcional', 'ContratoAdministracion': 'Contrato de administración',
    'PostulacionAdministracion': 'Postulación de administración', 'AgendaEvento': 'Evento de la agenda',
    'InvitacionPropietario': 'Invitación de propietario', 'CambioPropietario': 'Cambio de propietario',
    'Resena': 'Reseña', 'PagoExpensa': 'Pago de expensa', 'SolicitudAdministrador': 'Solicitud de alta de administración',
    'SolicitudEdificio': 'Solicitud de alta de edificio', 'SolicitudProveedor': 'Solicitud de alta de proveedor',
    'ConsultaSoporte': 'Consulta a soporte', 'Notificacion': 'Notificación', 'TareaAsistente': 'Tarea de asistente',
    'GastosFijosConsorcio': 'Gasto fijo del edificio', 'CuentaBancariaConsorcio': 'Cuenta bancaria del edificio',
}
# Tablas que no se muestran en las bajas: datos internos o con información sensible
OCULTAS = {'CambioSistema', 'GoogleCuenta', 'CuentaBancariaConsorcio', 'Rol', 'EstadoCuenta'}


def _error(*mensajes, status=400):
    return Response({'errores': list(mensajes)}, status=status)


def _fecha(texto):
    if not texto:
        return None
    try:
        return date.fromisoformat(str(texto)[:10])
    except ValueError:
        raise ValueError('La fecha no es válida.')


def _entero(texto):
    if texto in (None, ''):
        return None
    try:
        n = int(texto)
    except (TypeError, ValueError):
        raise ValueError('El filtro no es válido.')
    if n < 1:
        raise ValueError('El filtro no es válido.')
    return n


def _momento(d, t=None):
    dt = datetime.combine(d, t or time.min)
    return timezone.make_aware(dt) if settings.USE_TZ else dt


def _iso(dt):
    if settings.USE_TZ and timezone.is_aware(dt):
        dt = timezone.localtime(dt)
    return dt.isoformat(timespec='minutes')


def _texto(obj):
    try:
        return str(obj)[:120]
    except Exception:   # un __str__ que necesita un registro relacionado ya borrado
        return ''


def _historial(desde, hasta, consorcio, q):
    qs = HistorialConsorcio.todos.select_related('consorcio', 'usuario').filter(fecha__gte=desde, fecha__lte=hasta)
    if consorcio:
        qs = qs.filter(consorcio_id=consorcio)
    if q:
        qs = qs.filter(descripcion__icontains=q)
    for h in qs.order_by('-fecha', '-time')[:TOPE_POR_FUENTE]:
        yield {
            'tipo': 'historial', 'momento': _momento(h.fecha, h.time),
            'titulo': h.descripcion, 'detalle': h.get_categoria_display(),
            'edificio': h.consorcio.name_consorcio if h.consorcio_id else '',
            'usuario': h.usuario.name_surname if h.usuario_id else '',
            'borrado': h.deleted_at is not None,
        }


def _altas(desde_dt, hasta_dt, consorcio, q):
    if consorcio:
        return
    qs = Usuario.todos.select_related('rol').filter(created_at__gte=desde_dt, created_at__lt=hasta_dt)
    if q:
        qs = qs.filter(name_surname__icontains=q)
    for u in qs.order_by('-created_at')[:TOPE_POR_FUENTE]:
        yield {
            'tipo': 'alta', 'momento': u.created_at,
            'titulo': f'Cuenta nueva: {u.name_surname}', 'detalle': u.rol.rol if u.rol_id else '',
            'edificio': '', 'usuario': u.name_surname, 'borrado': u.deleted_at is not None,
        }


def _bajas(desde_dt, hasta_dt, consorcio, q):
    for modelo in apps.get_app_config('web').get_models():
        if not issubclass(modelo, Auditable) or modelo.BORRADO_REAL or modelo.__name__ in OCULTAS:
            continue
        nombre = NOMBRES.get(modelo.__name__) or str(modelo._meta.verbose_name).capitalize()
        tiene_consorcio = any(f.name == 'consorcio' for f in modelo._meta.fields)
        if consorcio and not tiene_consorcio:
            continue
        qs = modelo.todos.filter(deleted_at__gte=desde_dt, deleted_at__lt=hasta_dt)
        if consorcio:
            qs = qs.filter(consorcio_id=consorcio)
        if tiene_consorcio:
            qs = qs.select_related('consorcio')
        for r in qs.order_by('-deleted_at')[:TOPE_POR_FUENTE]:
            texto = _texto(r)
            titulo = f'Baja: {nombre}' + (f' · {texto}' if texto else '')
            if q and q.lower() not in titulo.lower():
                continue
            yield {
                'tipo': 'baja', 'momento': r.deleted_at, 'titulo': titulo, 'detalle': f'{nombre} n.º {r.pk}',
                'edificio': r.consorcio.name_consorcio if tiene_consorcio and r.consorcio_id else '',
                'usuario': '', 'borrado': True,
            }


@api_view(['GET'])
def auditoria(request):
    if request.user.rol.rol != SISTEMA:
        return _error('Solo el administrador del sistema puede ver el registro de auditoría.', status=403)
    p = request.query_params
    try:
        hoy = timezone.localdate()
        hasta = _fecha(p.get('hasta')) or hoy
        desde = _fecha(p.get('desde')) or (hasta - timedelta(days=DIAS_POR_DEFECTO))
        consorcio = _entero(p.get('consorcio'))
        pagina = _entero(p.get('pagina')) or 1
    except ValueError as e:
        return _error(str(e))
    if desde > hasta:
        return _error('La fecha «desde» tiene que ser anterior a «hasta».')
    if (hasta - desde).days > DIAS_MAXIMOS:
        return _error('Elegí un período de hasta un año.')
    tipo = p.get('tipo') or ''
    if tipo and tipo not in TIPOS:
        return _error('El tipo de registro no es válido.')
    q = (p.get('q') or '').strip()[:100]

    desde_dt = _momento(desde)
    hasta_dt = _momento(hasta + timedelta(days=1))
    fuentes = {'historial': lambda: _historial(desde, hasta, consorcio, q),
               'alta': lambda: _altas(desde_dt, hasta_dt, consorcio, q),
               'baja': lambda: _bajas(desde_dt, hasta_dt, consorcio, q)}
    eventos, resumen = [], {}
    for clave, fuente in fuentes.items():
        lista = list(fuente() or [])
        resumen[clave] = len(lista)
        if not tipo or tipo == clave:
            eventos += lista
    eventos.sort(key=lambda e: e['momento'], reverse=True)

    total = len(eventos)
    paginas = max(1, -(-total // POR_PAGINA))
    pagina = min(pagina, paginas)
    tramo = eventos[(pagina - 1) * POR_PAGINA: pagina * POR_PAGINA]
    return Response({
        'eventos': [{**e, 'momento': _iso(e['momento']), 'tipo_texto': TIPOS[e['tipo']]} for e in tramo],
        'total': total, 'pagina': pagina, 'paginas': paginas, 'resumen': resumen,
        'desde': desde.isoformat(), 'hasta': hasta.isoformat(),
        'tipos': [{'valor': k, 'texto': v} for k, v in TIPOS.items()],
        'consorcios': [{'id': c.pk, 'nombre': c.name_consorcio}
                       for c in Consorcio.objects.order_by('name_consorcio').only('pk', 'name_consorcio')],
    })
