"""Avisos automáticos por mail, además de la notificación en la web y en la aplicación mobile.

- Reclamo urgente (prioridad alta): mail inmediato a la administración y a los asistentes habilitados del
  edificio. Si a las 2 horas sigue sin atender, se manda un segundo aviso.
- Expensas: recordatorio al propietario 3 días antes del vencimiento; si vence impaga, aviso de mora al día
  siguiente y otro cada 7 días (hasta 3). La administración recibe el listado de las unidades morosas.
- La administración puede mandar a mano un recordatorio a una unidad morosa (una vez por día).
- El pedido de cambio de la cuenta del consorcio también llega por mail a cada propietario.

Cada aviso automático se guarda en AvisoEnviado con una clave única, así no se repite. El proceso corre solo
cada 15 minutos, cuando alguien usa la plataforma (como las votaciones de renovación), o con el comando
"python manage.py enviar_avisos" desde una tarea programada.
"""
import logging
import os
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.utils import timezone

from .correo import mandar
from .models import (
    AsistenteConsorcio, AvisoEnviado, ExpensaUnidad, LiquidacionExpensa, Reclamo, TipoReclamo,
)

logger = logging.getLogger(__name__)

HORAS_RECLAMO_SIN_ATENDER = 2
DIAS_ANTES_DEL_VENCIMIENTO = 3
DIAS_ENTRE_AVISOS_DE_MORA = 7
MAX_AVISOS_DE_MORA = 3
DIAS_HACIA_ATRAS = 60          # no se reclaman expensas vencidas hace más tiempo
MINUTOS_ENTRE_PROCESOS = 15


# ---------------------------------------------------------------------------
# Envío
# ---------------------------------------------------------------------------

def sitio():
    return getattr(settings, 'SITIO_URL', '').rstrip('/')


def enlace(request, ruta):
    """Enlace para un mail: con la dirección pública de la web (SITIO_URL), no con la del servidor que atendió el pedido."""
    base = sitio()
    return base + ruta if base else request.build_absolute_uri(ruta)


def mail_permitido(direccion):
    """En la demo (SEED_DEMO) solo se manda a las direcciones de AVISOS_MAIL_SOLO_A, para no escribirles a las
    cuentas inventadas de los datos de ejemplo. Sin SEED_DEMO se manda a todos."""
    if not direccion or not getattr(settings, 'AVISOS_POR_MAIL', True):
        return False
    permitidos = getattr(settings, 'AVISOS_MAIL_SOLO_A', [])
    if permitidos:
        return direccion.lower() in permitidos
    return os.environ.get('SEED_DEMO', '').lower() not in ('1', 'true', 'si', 'sí')


def mail_pedido(direccion):
    """Mails que alguien pide a propósito (recuperar la contraseña, invitar a un asistente): salen a cualquier
    dirección, también en la demo. El filtro de AVISOS_MAIL_SOLO_A queda para los avisos automáticos."""
    return bool(direccion) and getattr(settings, 'AVISOS_POR_MAIL', True)


def enviar_mail(usuario, asunto, texto, link=None, pedido=False):
    """Manda el mail sin frenar el proceso: si el servidor de correo falla, queda en el log."""
    direccion = getattr(usuario, 'mail', None)
    if not (mail_pedido(direccion) if pedido else mail_permitido(direccion)):
        return False
    cuerpo = f'Hola, {usuario.name_surname.split()[0]}:\n\n{texto}\n'
    if link:
        cuerpo += f'\nEntrá a CONSORA para verlo: {sitio()}{link}\n'
    cuerpo += '\nEste es un aviso automático de CONSORA. No respondas este mail.'
    try:
        mandar(direccion, f'CONSORA · {asunto}', cuerpo)
        return True
    except Exception:   # noqa: BLE001
        logger.exception('No se pudo mandar el mail "%s" a %s', asunto, direccion)
        return False


def avisar(usuario, titulo, texto, tipo='sistema', link=None, consorcio=None, asunto=None, texto_mail=None):
    """Notificación en la plataforma y el mismo aviso por mail."""
    from .expensas import notificar
    notificar(usuario, titulo, texto, tipo=tipo, link=link, consorcio=consorcio)
    enviar_mail(usuario, asunto or titulo, texto_mail or texto or titulo, link)


def tarea_asignada(tarea, administrador):
    """Le avisa al asistente (notificación y mail) la tarea que le asignó el administrador."""
    try:
        avisar(tarea.usuario, 'Tenés una tarea nueva', tarea.descripcion[:255], link='/app/',
               asunto=f'Nueva tarea de {administrador.name_surname}',
               texto_mail=f'{administrador.name_surname} te asignó una tarea:\n\n«{tarea.descripcion}»\n\n'
                          'La vas a ver en tu inicio de CONSORA. Cuando la termines, marcala como completada.')
    except Exception:   # noqa: BLE001  (si el aviso falla, la tarea igual queda asignada)
        logger.exception('No se pudo avisar la tarea %s', tarea.pk)


def una_vez(clave, usuario=None):
    """True la primera vez que se pide esta clave (y la registra); False si el aviso ya se mandó."""
    try:
        with transaction.atomic():
            AvisoEnviado.objects.create(clave=clave[:150], usuario=usuario)
        return True
    except IntegrityError:
        return False


def equipo(consorcio):
    """La administración del edificio y sus asistentes habilitados."""
    usuarios = [consorcio.representante] if consorcio.representante_id else []
    asistentes = (AsistenteConsorcio.objects.filter(consorcio=consorcio, habilitado=True, asistente__habilitado=True)
                  .select_related('asistente__usuario'))
    usuarios += [a.asistente.usuario for a in asistentes]
    vistos, lista = set(), []
    for u in usuarios:
        if u.pk not in vistos:
            vistos.add(u.pk)
            lista.append(u)
    return lista


# ---------------------------------------------------------------------------
# Reclamos
# ---------------------------------------------------------------------------

def _texto_reclamo(r):
    """El reclamo completo, para atenderlo desde el mail sin entrar a la plataforma.
    Las líneas «Dato: valor» se muestran como ficha en el mail con diseño (correo.py)."""
    v = r.usuario
    datos = [('Tipo', r.tipo.nombre), ('Prioridad', r.get_prioridad_display()),
             ('Edificio', f'{r.consorcio.name_consorcio} · {r.consorcio.direccion}' if r.consorcio.direccion
              else r.consorcio.name_consorcio),
             ('Unidad', r.unidad), ('Lugar', r.ubicacion), ('Cargado por', v.name_surname),
             ('Teléfono', v.phone), ('Email', v.mail),
             ('Fecha', timezone.localtime(r.creado_en).strftime('%d/%m/%Y %H:%M') + ' h')]
    ficha = '\n'.join(f'{k}: {val}' for k, val in datos if val)
    return f'{ficha}\n\nLo que contó el vecino:\n«{r.descripcion.strip()}»'


def _link_reclamo(r):
    return f'/app/notificaciones?reclamo={r.pk}'


def reclamo_nuevo(r):
    """Un reclamo de prioridad alta se avisa enseguida, también por mail."""
    if r.prioridad != TipoReclamo.ALTA:
        return
    una_vez(f'reclamo-urgente-{r.pk}')
    for u in equipo(r.consorcio):
        avisar(u, f'Reclamo urgente · {r.tipo.nombre}',
               f'{r.consorcio.name_consorcio}{" · " + r.ubicacion if r.ubicacion else ""}. Revisá la gravedad.',
               tipo='reclamo', link=_link_reclamo(r), consorcio=r.consorcio,
               asunto=f'Reclamo urgente en {r.consorcio.name_consorcio}: {r.tipo.nombre}',
               texto_mail=f'Un vecino cargó un reclamo de prioridad alta en {r.consorcio.name_consorcio}.\n\n'
                          + _texto_reclamo(r) + '\n\nRevisá la gravedad y atendelo cuanto antes. '
                                                 'Si hay riesgo para las personas, llamá a emergencias.')


def reclamos_sin_atender(ahora=None):
    """Segundo aviso de los reclamos urgentes que siguen pendientes después de 2 horas."""
    ahora = ahora or timezone.now()
    limite = ahora - timedelta(hours=HORAS_RECLAMO_SIN_ATENDER)
    qs = (Reclamo.objects.filter(prioridad=TipoReclamo.ALTA, estado=Reclamo.PENDIENTE, creado_en__lte=limite,
                                 creado_en__gte=ahora - timedelta(days=7))
          .select_related('consorcio__representante', 'tipo', 'usuario'))
    n = 0
    for r in qs:
        if not una_vez(f'reclamo-sin-atender-{r.pk}'):
            continue
        horas = int((ahora - r.creado_en).total_seconds() // 3600)
        for u in equipo(r.consorcio):
            avisar(u, f'Reclamo urgente sin atender · {r.tipo.nombre}',
                   f'{r.consorcio.name_consorcio}: lleva {horas} h pendiente.', tipo='reclamo',
                   link=_link_reclamo(r), consorcio=r.consorcio,
                   asunto=f'Sigue sin atender: reclamo urgente en {r.consorcio.name_consorcio}',
                   texto_mail=f'Este reclamo urgente lleva {horas} horas pendiente.\n\n' + _texto_reclamo(r) + '\n\n'
                                                   'Marcalo «En curso» cuando lo estés atendiendo.')
        n += 1
    return n


# ---------------------------------------------------------------------------
# Expensas y morosidad
# ---------------------------------------------------------------------------

def _ocupantes(expensa):
    return [o.usuario for o in expensa.unidad.ocupantes.select_related('usuario') if o.usuario_id]


def _datos_expensa(e, hoy):
    from .expensas import importe_a_pagar, nombre_periodo, pesos_ar
    a_pagar, _ = importe_a_pagar(e, hoy)
    return nombre_periodo(e.liquidacion.periodo).lower(), pesos_ar(a_pagar)


def recordatorio_mora(e, manual=False, hoy=None):
    """Aviso de mora a los ocupantes de la unidad. Devuelve a cuántas personas se avisó."""
    hoy = hoy or timezone.localdate()
    periodo, importe = _datos_expensa(e, hoy)
    c = e.liquidacion.consorcio
    n = 0
    for u in _ocupantes(e):
        avisar(u, f'Tenés la expensa de {periodo} vencida',
               f'Unidad {e.unidad.nombre}: $ {importe} a pagar (con recargo).', tipo='expensa', link='/app/expensas',
               consorcio=c, asunto=f'Expensa vencida de {periodo} · {c.name_consorcio}',
               texto_mail=(f'La expensa de {periodo} de la unidad {e.unidad.nombre} en {c.name_consorcio} venció el '
                           f'{e.liquidacion.primer_vencimiento:%d/%m/%Y} y figura impaga. Hoy el importe es de $ {importe}, '
                           f'con el recargo.\n\nPodés pagarla con transferencia a la cuenta del consorcio o con Mercado Pago, '
                           f'y avisar el pago desde CONSORA. Si ya pagaste, informá la transferencia con el comprobante.'
                           + ('\n\nEste recordatorio te lo manda la administración del edificio.' if manual else '')))
        n += 1
    return n


def expensas(hoy=None):
    """Recordatorios antes del vencimiento, avisos de mora y listado de morosos para la administración."""
    hoy = hoy or timezone.localdate()
    abiertas = (ExpensaUnidad.objects
                .filter(liquidacion__estado=LiquidacionExpensa.EMITIDA,
                        estado__in=[ExpensaUnidad.PENDIENTE],
                        liquidacion__primer_vencimiento__gte=hoy - timedelta(days=DIAS_HACIA_ATRAS))
                .select_related('liquidacion__consorcio__representante', 'unidad'))
    enviados = 0
    morosas_por_liq = {}
    for e in abiertas:
        venc = e.liquidacion.primer_vencimiento
        dias = (venc - hoy).days
        if 0 <= dias <= DIAS_ANTES_DEL_VENCIMIENTO:
            if una_vez(f'expensa-vence-{e.pk}'):
                periodo, importe = _datos_expensa(e, hoy)
                c = e.liquidacion.consorcio
                for u in _ocupantes(e):
                    avisar(u, f'Tu expensa de {periodo} vence el {venc:%d/%m}',
                           f'Unidad {e.unidad.nombre}: $ {importe}.', tipo='expensa', link='/app/expensas', consorcio=c,
                           asunto=f'Tu expensa de {periodo} vence el {venc:%d/%m} · {c.name_consorcio}',
                           texto_mail=(f'La expensa de {periodo} de la unidad {e.unidad.nombre} en {c.name_consorcio} '
                                       f'vence el {venc:%d/%m/%Y}: $ {importe}. Después del vencimiento se suma el recargo.'))
                    enviados += 1
        elif dias < 0:
            morosas_por_liq.setdefault(e.liquidacion, []).append(e)
            atraso = -dias
            numero = (atraso - 1) // DIAS_ENTRE_AVISOS_DE_MORA + 1      # 1.º al día siguiente, 2.º a los 8 días...
            if numero <= MAX_AVISOS_DE_MORA and una_vez(f'expensa-mora-{e.pk}-{numero}'):
                enviados += recordatorio_mora(e, hoy=hoy)
    for liq, lista in morosas_por_liq.items():
        c = liq.consorcio
        if not c.representante_id or not una_vez(f'morosos-{liq.pk}'):
            continue
        from .expensas import nombre_periodo
        periodo = nombre_periodo(liq.periodo).lower()
        unidades = ', '.join(sorted(e.unidad.nombre for e in lista))
        avisar(c.representante, f'{len(lista)} unidad{"es" if len(lista) != 1 else ""} con la expensa de {periodo} vencida',
               f'{c.name_consorcio}: {unidades}.', tipo='expensa', link='/app/expensas', consorcio=c,
               asunto=f'Morosidad en {c.name_consorcio}: expensa de {periodo}',
               texto_mail=(f'En {c.name_consorcio} venció la expensa de {periodo} y quedan impagas estas unidades: '
                           f'{unidades}.\n\nA los propietarios ya les llegó el aviso de mora. Desde Expensas podés '
                           f'mandarles otro recordatorio o conciliar el extracto del banco.'))
    return enviados


def recordatorio_manual(e, admin):
    """La administración manda un recordatorio a una unidad morosa (una vez por día)."""
    hoy = timezone.localdate()
    if e.estado != ExpensaUnidad.PENDIENTE or e.liquidacion.primer_vencimiento >= hoy:
        return 0, 'Solo se mandan recordatorios de expensas vencidas e impagas.'
    if not _ocupantes(e):
        return 0, 'La unidad no tiene un propietario registrado.'
    if not una_vez(f'expensa-manual-{e.pk}-{hoy:%Y%m%d}', admin):
        return 0, 'Ya le mandaste un recordatorio hoy a esa unidad.'
    n = recordatorio_mora(e, manual=True, hoy=hoy)
    return n, f'Le mandamos el recordatorio a la unidad {e.unidad.nombre} por la plataforma y por mail.'


# ---------------------------------------------------------------------------
# Proceso automático
# ---------------------------------------------------------------------------

def actualizar(forzar=False):
    """Corre los avisos automáticos como máximo cada 15 minutos."""
    if not forzar and not cache.add('avisos-automaticos', 1, MINUTOS_ENTRE_PROCESOS * 60):
        return None
    try:
        return {'reclamos': reclamos_sin_atender(), 'expensas': expensas()}
    except Exception:   # noqa: BLE001  (un aviso que falla no puede romper la pantalla que lo disparó)
        logger.exception('Falló el proceso de avisos automáticos')
        return None
