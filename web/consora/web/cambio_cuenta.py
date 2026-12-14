"""Cambio de la cuenta del consorcio donde los propietarios pagan las expensas (tabla cambio_cuenta_consorcio
y votaciones de tipo "cambio_cuenta").

Para evitar que alguien cambie la cuenta por una propia y se quede con las expensas:
1. La primera cuenta se carga en el alta del edificio (o la carga la administración si el edificio no tiene).
2. Para cambiarla, la administración pide el cambio con los datos nuevos y se abre una votación de 7 días.
   Votan solo los propietarios y ven la cuenta actual y la nueva.
3. El cambio se aplica solo si votan "Sí" todos los propietarios del edificio (unanimidad).
   - Con un "No" se rechaza en el momento.
   - Si al cerrar no votaron todos "Sí", se rechaza y la cuenta sigue igual.
   - La administración puede cancelar el pedido mientras está en votación.
"""
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from . import expensas as exp
from .models import CambioCuentaConsorcio, CuentaBancariaConsorcio, HistorialConsorcio, Votacion, VotacionUser

DIAS_VOTACION = 7
SI, NO = 'si', 'no'
OPCIONES = [(SI, 'Sí, cambiar la cuenta'), (NO, 'No, dejar la cuenta actual')]


class CambioCuentaError(Exception):
    """El pedido no se puede hacer (el mensaje se muestra tal cual)."""


def _f(d):
    return timezone.localtime(d).strftime('%d/%m/%Y')


def _propietarios(c):
    return set(c.propietarios.values_list('usuario_id', flat=True))


def _avisar(c, titulo, texto, link, admin=True):
    from . import renovacion
    renovacion._avisar(c, titulo, texto, link, admin=admin)


def _historial(c, categoria, texto):
    from . import views
    views._registrar_historial(c, categoria, texto)


def cuenta_actual(c):
    return CuentaBancariaConsorcio.objects.filter(consorcio=c, activa=True).order_by('-principal').first()


def pedido_activo(c):
    return (CambioCuentaConsorcio.objects.filter(consorcio=c, estado=CambioCuentaConsorcio.VOTACION)
            .select_related('votacion', 'solicitante').first())


def _texto_cuenta(d):
    alias = d.get('alias') if isinstance(d, dict) else d.alias
    g = (lambda k: d[k]) if isinstance(d, dict) else (lambda k: getattr(d, k))
    return f"{g('banco')} · {g('titular')} · CUIT {g('cuit')} · CBU/CVU {g('cbu')}" + (f' · alias {alias}' if alias else '')


@transaction.atomic
def pedir(c, usuario, datos, motivo=''):
    """Pide el cambio de cuenta. Si el edificio todavía no tiene cuenta (o no tiene propietarios que voten),
    se guarda directamente. Devuelve (pedido o None, mensaje)."""
    datos = {**datos, 'cuit': exp.formato_cuit(datos.get('cuit'))}
    actual = cuenta_actual(c)
    total = len(_propietarios(c))
    if actual is None or total == 0:
        exp.guardar_cuenta(c, datos)
        _historial(c, HistorialConsorcio.OTRO, f'Se cargó la cuenta del consorcio: {_texto_cuenta(datos)}.')
        return None, 'Guardamos la cuenta del consorcio: los propietarios ya la ven para pagar.'
    if pedido_activo(c):
        raise CambioCuentaError('Ya hay un cambio de cuenta en votación. Esperá el resultado o cancelalo.')
    if actual.cbu == datos['cbu'] and (actual.alias or None) == datos['alias'] and actual.cuit == datos['cuit'] \
            and actual.banco == datos['banco'] and actual.titular == datos['titular']:
        raise CambioCuentaError('Esa es la cuenta que ya tiene el consorcio.')
    motivo = ' '.join((motivo or '').split())[:255]
    v = Votacion.objects.create(
        consorcio=c, tipo=Votacion.CAMBIO_CUENTA, fecha_limite=timezone.now() + timedelta(days=DIAS_VOTACION),
        detalle=(f'La administración pide cambiar la cuenta donde se pagan las expensas de {c.name_consorcio}. '
                 f'Cuenta nueva: {_texto_cuenta(datos)}.' + (f' Motivo: {motivo}.' if motivo else '')
                 + f' Revisá que sea una cuenta a nombre del consorcio. Se cambia solo si votan "Sí" '
                 f'los {total} propietarios.'),
    )
    pedido = CambioCuentaConsorcio.objects.create(consorcio=c, solicitante=usuario, motivo=motivo or None,
                                                  votacion=v, **datos)
    _historial(c, HistorialConsorcio.VOTACION, 'La administración pidió cambiar la cuenta del consorcio: pasó a votación.')
    _avisar(c, 'Votación: cambio de la cuenta del consorcio',
            f'{c.name_consorcio}: la administración pide cambiar la cuenta de las expensas. '
            f'Revisá la cuenta nueva y votá hasta el {_f(v.fecha_limite)}. Hace falta que voten "Sí" todos los propietarios.',
            f'/app/votaciones/{v.pk}', admin=False)
    from . import avisos
    for p in c.propietarios.select_related('usuario'):
        avisos.enviar_mail(p.usuario, f'Pedido de cambio de la cuenta del consorcio · {c.name_consorcio}',
                           f'La administración de {c.name_consorcio} pidió cambiar la cuenta donde se pagan las expensas.\n'
                           f'Cuenta nueva: {_texto_cuenta(datos)}.' + (f'\nMotivo: {motivo}.' if motivo else '') +
                           f'\n\nLa cuenta solo cambia si votan "Sí" todos los propietarios, hasta el {_f(v.fecha_limite)}. '
                           f'Revisá que sea una cuenta a nombre del consorcio; si no la reconocés, votá "No".',
                           f'/app/votaciones/{v.pk}')
    return pedido, (f'Pedido enviado: se abrió una votación hasta el {_f(v.fecha_limite)}. '
                    f'La cuenta se cambia solo si votan "Sí" los {total} propietarios.')


def _cerrar_votacion(pedido):
    v = pedido.votacion
    if v and v.abierta:
        v.fecha_limite = timezone.now()
        v.save(update_fields=['fecha_limite'])


def _resolver(pedido, aprobado, texto):
    c = pedido.consorcio
    pedido.estado = CambioCuentaConsorcio.APROBADO if aprobado else CambioCuentaConsorcio.RECHAZADO
    pedido.resuelto_en = timezone.now()
    pedido.save(update_fields=['estado', 'resuelto_en'])
    _cerrar_votacion(pedido)
    if aprobado:
        exp.guardar_cuenta(c, {k: getattr(pedido, k) for k in ('banco', 'titular', 'cuit', 'cbu', 'alias')})
        _historial(c, HistorialConsorcio.OTRO, texto)
        _avisar(c, 'Se cambió la cuenta del consorcio', f'{c.name_consorcio}: {texto}', '/app/expensas')
    else:
        _historial(c, HistorialConsorcio.VOTACION, texto)
        _avisar(c, 'No se cambió la cuenta del consorcio', f'{c.name_consorcio}: {texto}', '/app/expensas')


def revisar(pedido):
    """Aplica el resultado si ya se puede saber: todos "Sí", algún "No" o votación cerrada."""
    if pedido.estado != CambioCuentaConsorcio.VOTACION:
        return
    total = len(_propietarios(pedido.consorcio))
    votos = list(VotacionUser.objects.filter(votacion=pedido.votacion, usuario_id__in=_propietarios(pedido.consorcio))
                 .values_list('voto', flat=True)) if pedido.votacion_id else []
    si, no = votos.count(SI), votos.count(NO)
    if total and si >= total:
        _resolver(pedido, True, f'Por votación unánime ({si} de {total} propietarios) se cambió la cuenta del consorcio '
                                f'a {_texto_cuenta(pedido)}.')
    elif no:
        _resolver(pedido, False, f'No se cambió la cuenta del consorcio: {no} propietario{"s" if no != 1 else ""} '
                                 f'votó "No" y el cambio necesita que voten "Sí" todos.')
    elif pedido.votacion is None or not pedido.votacion.abierta:
        _resolver(pedido, False, f'No se cambió la cuenta del consorcio: votaron "Sí" {si} de {total} propietarios '
                                 f'y hacía falta que votaran todos.')


def actualizar():
    for pedido in CambioCuentaConsorcio.objects.filter(estado=CambioCuentaConsorcio.VOTACION).select_related(
            'consorcio', 'votacion'):
        with transaction.atomic():
            revisar(pedido)


@transaction.atomic
def cancelar(c):
    pedido = pedido_activo(c)
    if pedido is None:
        raise CambioCuentaError('No hay ningún cambio de cuenta en votación.')
    pedido.estado = CambioCuentaConsorcio.CANCELADO
    pedido.resuelto_en = timezone.now()
    pedido.save(update_fields=['estado', 'resuelto_en'])
    _cerrar_votacion(pedido)
    _historial(c, HistorialConsorcio.OTRO, 'La administración canceló el pedido de cambio de la cuenta del consorcio.')
    _avisar(c, 'Se canceló el cambio de cuenta', f'{c.name_consorcio}: la administración canceló el pedido. '
            'La cuenta del consorcio sigue igual.', '/app/expensas', admin=False)
    return 'Cancelaste el pedido: la cuenta del consorcio sigue igual.'


# ---------- Datos para las pantallas ----------

def _cuenta(x):
    return {'banco': x.banco, 'titular': x.titular, 'cuit': x.cuit, 'cbu': x.cbu, 'alias': x.alias} if x else None


def _pedido(p):
    propietarios = _propietarios(p.consorcio)
    votos = list(VotacionUser.objects.filter(votacion=p.votacion, usuario_id__in=propietarios)
                 .values_list('voto', flat=True)) if p.votacion_id else []
    return {
        'id': p.pk, 'estado': p.estado, 'estado_texto': p.get_estado_display(), 'motivo': p.motivo,
        'solicitante': p.solicitante.name_surname, 'cuenta_nueva': _cuenta(p),
        'propietarios': len(propietarios), 'votos_si': votos.count(SI), 'votos_no': votos.count(NO),
        'votacion': {'id': p.votacion_id, 'abierta': p.votacion.abierta,
                     'cierra': timezone.localtime(p.votacion.fecha_limite).isoformat()} if p.votacion_id else None,
        'creado_en': timezone.localtime(p.creado_en).isoformat(),
        'resuelto_en': timezone.localtime(p.resuelto_en).isoformat() if p.resuelto_en else None,
    }


def estado_consorcio(c):
    """Lo que la pantalla de Expensas de la administración muestra del cambio de cuenta: el pedido en votación
    o el último que se resolvió en los últimos 30 días."""
    p = pedido_activo(c) or CambioCuentaConsorcio.objects.filter(
        consorcio=c, resuelto_en__gte=timezone.now() - timedelta(days=30)).exclude(
        estado=CambioCuentaConsorcio.CANCELADO).select_related('votacion', 'solicitante').first()
    return _pedido(p) if p else None


def datos_votacion(v):
    p = CambioCuentaConsorcio.objects.filter(votacion=v).select_related('consorcio', 'solicitante', 'votacion').first()
    if p is None:
        return None
    actual = cuenta_actual(p.consorcio) if p.estado != CambioCuentaConsorcio.APROBADO else None
    return {**_pedido(p), 'cuenta_actual': _cuenta(actual)}
