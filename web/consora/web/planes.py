"""Planes y precios de CONSORA, que maneja el administrador del sistema (tabla plan_suscripcion).

- GET /api/planes/: los planes con sus precios vigentes, el cambio programado y cuántas cuentas los usan.
- POST /api/planes/<id>/ {accion: 'programar', precio_mensual, precio_edificio, precio_asistente}: programa los
  precios nuevos desde el 1.º del mes siguiente y les avisa (en la plataforma y por mail) a las cuentas con ese plan.
- POST /api/planes/<id>/ {accion: 'cancelar'}: cancela el cambio programado, también con aviso.
Hasta la fecha del cambio se factura con los precios vigentes; desde esa fecha, con los nuevos.
"""
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import avisos
from .expensas import pesos_ar
from .models import PlanSuscripcion, Suscripcion

SISTEMA = 'Administrador del sistema'
MAXIMO = Decimal('10000000')


def _es_sistema(u):
    return u.rol.rol == SISTEMA


def _error(*mensajes, status=400):
    return Response({'errores': list(mensajes)}, status=status)


def _num(v):
    return float(v) if v is not None else None


def proximo_mes(hoy=None):
    hoy = hoy or timezone.localdate()
    return (hoy.replace(day=1) + timedelta(days=32)).replace(day=1)


def aplicar_programados(hoy=None):
    """Cuando llega la fecha, los precios nuevos pasan a ser los vigentes."""
    hoy = hoy or timezone.localdate()
    for p in PlanSuscripcion.objects.filter(precios_nuevos_desde__lte=hoy):
        p.precio_mensual, p.precio_edificio, p.precio_asistente = (
            p.precio_mensual_nuevo, p.precio_edificio_nuevo, p.precio_asistente_nuevo)
        p.precio_mensual_nuevo = p.precio_edificio_nuevo = p.precio_asistente_nuevo = p.precios_nuevos_desde = None
        p.save()


def _plan(p):
    es_admin = p.destinatario == PlanSuscripcion.ADMINISTRADOR
    cuentas = Suscripcion.objects.filter(plan=p, estado=Suscripcion.ACTIVA).count()
    return {
        'id': p.pk, 'nombre': p.nombre, 'destinatario': p.destinatario, 'destinatario_texto': p.get_destinatario_display(),
        'es_administracion': es_admin, 'descripcion': p.descripcion, 'activo': p.activo, 'cuentas': cuentas,
        'precio_mensual': _num(p.precio_mensual), 'precio_edificio': _num(p.precio_edificio),
        'precio_asistente': _num(p.precio_asistente),
        'programado': {
            'desde': p.precios_nuevos_desde.isoformat(), 'precio_mensual': _num(p.precio_mensual_nuevo),
            'precio_edificio': _num(p.precio_edificio_nuevo), 'precio_asistente': _num(p.precio_asistente_nuevo),
            'por': p.precios_actualizados_por.name_surname if p.precios_actualizados_por_id else None,
        } if p.precios_nuevos_desde else None,
    }


@api_view(['GET'])
def planes(request):
    if not _es_sistema(request.user):
        return _error('Solo el administrador del sistema maneja los planes y precios.', status=403)
    aplicar_programados()
    lista = PlanSuscripcion.objects.select_related('precios_actualizados_por').order_by('destinatario', 'orden', 'pk')
    return Response({'planes': [_plan(p) for p in lista], 'proximo_mes': proximo_mes().isoformat()})


def _precio(valor, nombre):
    try:
        v = Decimal(str(valor if valor not in (None, '') else '0').replace(',', '.'))
    except InvalidOperation:
        raise ValueError(f'El precio {nombre} no es válido.')
    if v < 0 or v > MAXIMO:
        raise ValueError(f'El precio {nombre} tiene que estar entre $ 0 y $ {pesos_ar(MAXIMO)}.')
    return v.quantize(Decimal('0.01'))


def _texto_precios(es_admin, mensual, edificio, asistente):
    texto = f'$ {pesos_ar(mensual)} por mes'
    if es_admin:
        texto += f', $ {pesos_ar(edificio)} por edificio y $ {pesos_ar(asistente)} por asistente'
    return texto + ' (sin IVA)'


def _avisar_cuentas(plan, titulo, texto, texto_mail):
    for s in Suscripcion.objects.filter(plan=plan, estado=Suscripcion.ACTIVA).select_related('usuario'):
        avisos.avisar(s.usuario, titulo, texto, tipo='sistema', link='/app/cuenta', asunto=titulo, texto_mail=texto_mail)


@api_view(['POST'])
def plan(request, id_plan):
    u = request.user
    if not _es_sistema(u):
        return _error('Solo el administrador del sistema maneja los planes y precios.', status=403)
    p = PlanSuscripcion.objects.filter(pk=id_plan).first()
    if p is None:
        return _error('No encontramos ese plan.', status=404)
    es_admin = p.destinatario == PlanSuscripcion.ADMINISTRADOR
    accion = request.data.get('accion') or 'programar'

    if accion == 'cancelar':
        if not p.precios_nuevos_desde:
            return _error('Ese plan no tiene un cambio de precios programado.')
        p.precio_mensual_nuevo = p.precio_edificio_nuevo = p.precio_asistente_nuevo = p.precios_nuevos_desde = None
        p.precios_actualizados_por = u
        p.save()
        _avisar_cuentas(p, f'Se mantienen los precios del plan {p.nombre}',
                        'Se canceló el cambio de precios que te habíamos avisado.',
                        f'Se canceló el cambio de precios del plan {p.nombre} que te habíamos avisado. Seguís pagando '
                        f'{_texto_precios(es_admin, p.precio_mensual, p.precio_edificio, p.precio_asistente)}.')
        return Response({'ok': True, 'mensaje': f'Cancelaste el cambio de precios del plan {p.nombre}. Les avisamos a las cuentas.'})

    if accion != 'programar':
        return _error('Acción no válida.')
    try:
        mensual = _precio(request.data.get('precio_mensual'), 'mensual')
        edificio = _precio(request.data.get('precio_edificio'), 'por edificio') if es_admin else Decimal('0.00')
        asistente = _precio(request.data.get('precio_asistente'), 'por asistente') if es_admin else Decimal('0.00')
    except ValueError as err:
        return _error(str(err))
    if mensual <= 0:
        return _error('El precio mensual del plan tiene que ser mayor a cero.')
    if (mensual, edificio, asistente) == (p.precio_mensual, p.precio_edificio, p.precio_asistente):
        return _error('Son los mismos precios que ya tiene el plan.')
    desde = proximo_mes()
    with transaction.atomic():
        p.precio_mensual_nuevo, p.precio_edificio_nuevo, p.precio_asistente_nuevo = mensual, edificio, asistente
        p.precios_nuevos_desde, p.precios_actualizados_por = desde, u
        p.save()
    antes = _texto_precios(es_admin, p.precio_mensual, p.precio_edificio, p.precio_asistente)
    despues = _texto_precios(es_admin, mensual, edificio, asistente)
    _avisar_cuentas(p, f'Nuevos precios del plan {p.nombre} desde el {desde:%d/%m/%Y}',
                    f'Pasa a {despues}.',
                    f'Te avisamos que desde el {desde:%d/%m/%Y} cambian los precios de tu plan {p.nombre}.\n\n'
                    f'Hasta ahora: {antes}.\nDesde el {desde:%d/%m/%Y}: {despues}.\n\n'
                    f'La factura de este mes no cambia. Podés ver el detalle o cambiar de plan desde Mi cuenta.')
    n = Suscripcion.objects.filter(plan=p, estado=Suscripcion.ACTIVA).count()
    aviso = (f'Les avisamos a {n} cuenta{"s" if n != 1 else ""} por la plataforma y por mail.' if n
             else 'Todavía no hay cuentas con este plan, así que no hizo falta avisar a nadie.')
    return Response({'ok': True, 'mensaje': f'Programaste los precios nuevos del plan {p.nombre} desde el {desde:%d/%m/%Y}. {aviso}'})
