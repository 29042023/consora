"""Lógica de expensas, notificaciones y suscripciones sobre las tablas de models.py.

- Liquidación: los gastos del mes se reparten entre las unidades activas según su coeficiente
  (o en partes iguales), se suman los cargos particulares pendientes y lo que quedó sin pagar
  de liquidaciones anteriores, con su interés.
- Pagos: Mercado Pago y efectivo quedan aprobados; una transferencia informada queda en
  revisión hasta que la administración la aprueba o la rechaza.
- Fondo de reserva: cada liquidación emitida suma como aporte lo liquidado en el rubro Fondo de
  reserva; la administración registra los usos, que se les avisan a los vecinos.
- Suscripción: genera el pago mensual de un administrador o proveedor con los precios del plan.
"""
import re
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from .models import (
    CargoParticular, Consorcio, CuentaBancariaConsorcio, ExpensaUnidad, GastoLiquidacion, GastosFijosConsorcio, LiquidacionExpensa,
    MovimientoFondoReserva, Notificacion, PagoExpensa, PagoSuscripcion, RubroExpensa, Suscripcion, UnidadFuncional,
)

CENTAVO = Decimal('0.01')
IVA = Decimal('0.21')
MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre',
         'octubre', 'noviembre', 'diciembre']


class ExpensaError(Exception):
    """La operación no se puede hacer (el mensaje se muestra tal cual)."""


def _redondear(valor):
    return Decimal(valor).quantize(CENTAVO, rounding=ROUND_HALF_UP)


def nombre_periodo(periodo):
    return f'{MESES[periodo.month - 1].capitalize()} {periodo.year}'


# ---------------------------------------------------------------------------
# Notificaciones
# ---------------------------------------------------------------------------

def notificar(usuario, titulo, texto=None, tipo='sistema', link=None, consorcio=None):
    return Notificacion.objects.create(usuario=usuario, titulo=titulo[:150], texto=(texto or '')[:255] or None,
                                       tipo=tipo, link=link, consorcio=consorcio)


def marcar_leidas(usuario, ids=None):
    qs = Notificacion.objects.filter(usuario=usuario, leida_en__isnull=True)
    if ids is not None:
        qs = qs.filter(pk__in=ids)
    return qs.update(leida_en=timezone.now())


# ---------------------------------------------------------------------------
# Liquidación
# ---------------------------------------------------------------------------

def coeficientes_ok(consorcio):
    """(suma de coeficientes de las unidades activas, si suma 100)."""
    total = UnidadFuncional.objects.filter(consorcio=consorcio, activa=True).aggregate(t=Sum('coeficiente'))['t'] or 0
    return total, abs(Decimal(total) - 100) <= Decimal('0.01')


def nueva_liquidacion(consorcio, periodo, usuario=None, dia_vencimiento=10, dias_segundo=10):
    """Crea el borrador del mes (vence el día [dia_vencimiento] del mes siguiente)."""
    periodo = periodo.replace(day=1)
    if LiquidacionExpensa.objects.filter(consorcio=consorcio, periodo=periodo).exists():
        raise ExpensaError(f'{consorcio} ya tiene la liquidación de {nombre_periodo(periodo).lower()}.')
    siguiente = (periodo + timedelta(days=32)).replace(day=1)
    primero = siguiente.replace(day=dia_vencimiento)
    return LiquidacionExpensa.objects.create(
        consorcio=consorcio, periodo=periodo, primer_vencimiento=primero,
        segundo_vencimiento=primero + timedelta(days=dias_segundo), creada_por=usuario,
    )


def agregar_gasto(liquidacion, rubro, descripcion, importe, prorrateo=GastoLiquidacion.COEFICIENTE, factura=None, origen=''):
    if liquidacion.estado != LiquidacionExpensa.BORRADOR:
        raise ExpensaError('Solo se pueden cambiar los gastos de una liquidación en borrador.')
    if isinstance(rubro, str):
        rubro = RubroExpensa.objects.get(codigo=rubro)
    importe = _redondear(importe)
    if importe <= 0:
        raise ExpensaError('El importe del gasto tiene que ser mayor a cero.')
    return GastoLiquidacion.objects.create(liquidacion=liquidacion, rubro=rubro, descripcion=descripcion,
                                           importe=importe, prorrateo=prorrateo, factura=factura, origen=origen)


def saldo_pendiente(expensa):
    """Lo que falta pagar de una expensa (sin recargos)."""
    return max(_redondear(expensa.total) - _redondear(expensa.pagado), Decimal('0.00'))


@transaction.atomic
def emitir(liquidacion, usuario=None, notificar_propietarios=True):
    """Reparte los gastos y crea una ExpensaUnidad por unidad activa. Devuelve la lista de expensas."""
    liquidacion = LiquidacionExpensa.objects.select_for_update().get(pk=liquidacion.pk)
    if liquidacion.estado != LiquidacionExpensa.BORRADOR:
        raise ExpensaError('La liquidación ya fue emitida.')
    unidades = list(UnidadFuncional.objects.filter(consorcio=liquidacion.consorcio, activa=True))
    if not unidades:
        raise ExpensaError('El consorcio no tiene unidades funcionales cargadas.')
    suma, ok = coeficientes_ok(liquidacion.consorcio)
    if not ok:
        raise ExpensaError(f'Los coeficientes de las unidades suman {suma} %, y tienen que sumar 100 %.')
    actualizar_aporte_fondo(liquidacion)   # el % se calcula sobre los gastos finales
    gastos = list(liquidacion.gastos.select_related('rubro'))
    if not gastos:
        raise ExpensaError('La liquidación no tiene gastos.')

    expensas = []
    for u in unidades:
        partes = {RubroExpensa.ORDINARIA: Decimal(0), RubroExpensa.EXTRAORDINARIA: Decimal(0)}
        for g in gastos:
            if g.prorrateo == GastoLiquidacion.PARTES_IGUALES:
                partes[g.rubro.grupo] += Decimal(g.importe) / len(unidades)
            else:
                partes[g.rubro.grupo] += Decimal(g.importe) * Decimal(u.coeficiente) / 100

        # Cargos particulares todavía sin liquidar
        cargos = CargoParticular.objects.filter(unidad=u, liquidacion__isnull=True)
        particulares = cargos.aggregate(t=Sum('importe'))['t'] or Decimal(0)
        cargos.update(liquidacion=liquidacion)

        # Lo que quedó sin pagar de la expensa anterior (que ya traía lo de antes), con interés.
        # Las que tienen una transferencia en revisión no se pasan: esperan a que se revise.
        anteriores = ExpensaUnidad.objects.filter(unidad=u, liquidacion__periodo__lt=liquidacion.periodo,
                                                  estado=ExpensaUnidad.PENDIENTE)
        saldo = sum((saldo_pendiente(e) for e in anteriores), Decimal(0))
        intereses = saldo * Decimal(liquidacion.interes_mora) / 100

        e = ExpensaUnidad(
            liquidacion=liquidacion, unidad=u, coeficiente=u.coeficiente,
            ordinarias=_redondear(partes[RubroExpensa.ORDINARIA]),
            extraordinarias=_redondear(partes[RubroExpensa.EXTRAORDINARIA]),
            particulares=_redondear(particulares), saldo_anterior=_redondear(saldo), intereses=_redondear(intereses),
        )
        e.total = e.ordinarias + e.extraordinarias + e.particulares + e.saldo_anterior + e.intereses
        expensas.append(e)
    # Los centavos que se pierden al redondear cada unidad van a la de mayor coeficiente,
    # así lo repartido suma exactamente lo gastado
    mayor = max(expensas, key=lambda x: (x.coeficiente, x.unidad.nombre))
    for grupo, campo in ((RubroExpensa.ORDINARIA, 'ordinarias'), (RubroExpensa.EXTRAORDINARIA, 'extraordinarias')):
        gastado = sum((Decimal(g.importe) for g in gastos if g.rubro.grupo == grupo), Decimal(0))
        diferencia = _redondear(gastado) - sum((getattr(x, campo) for x in expensas), Decimal(0))
        setattr(mayor, campo, getattr(mayor, campo) + diferencia)
    mayor.total = mayor.ordinarias + mayor.extraordinarias + mayor.particulares + mayor.saldo_anterior + mayor.intereses
    ExpensaUnidad.objects.bulk_create(expensas)
    # Su saldo ya está en la expensa nueva: se cobra ahí
    ExpensaUnidad.objects.filter(unidad__in=unidades, liquidacion__periodo__lt=liquidacion.periodo,
                                 estado=ExpensaUnidad.PENDIENTE).update(estado=ExpensaUnidad.ARRASTRADA)

    liquidacion.estado = LiquidacionExpensa.EMITIDA
    liquidacion.emitida_por = usuario
    liquidacion.emitida_en = timezone.now()
    liquidacion.save(update_fields=['estado', 'emitida_por', 'emitida_en'])
    registrar_aporte_fondo(liquidacion, usuario)

    if notificar_propietarios:
        periodo = nombre_periodo(liquidacion.periodo).lower()
        for e in ExpensaUnidad.objects.filter(liquidacion=liquidacion).select_related('unidad'):
            for ocupante in e.unidad.ocupantes.select_related('usuario'):
                notificar(ocupante.usuario, f'Ya está la expensa de {periodo}',
                          f'Unidad {e.unidad.nombre}: $ {pesos_ar(e.total)}. Vence el {liquidacion.primer_vencimiento:%d/%m}.',
                          tipo='expensa', link='/app/expensas', consorcio=liquidacion.consorcio)
    return list(ExpensaUnidad.objects.filter(liquidacion=liquidacion).select_related('unidad'))


def importe_a_pagar(expensa, fecha=None):
    """(importe, recargo) a pagar en [fecha]: después del 1.er vencimiento se suma el recargo."""
    fecha = fecha or timezone.localdate()
    pendiente = saldo_pendiente(expensa)
    liq = expensa.liquidacion
    if fecha > liq.primer_vencimiento:
        recargo = _redondear(pendiente * Decimal(liq.recargo_segundo_vencimiento) / 100)
    else:
        recargo = Decimal('0.00')
    return pendiente + recargo, recargo


# ---------------------------------------------------------------------------
# Pagos de expensas
# ---------------------------------------------------------------------------

def _momento_de_pago(expensa):
    """Cuándo quedó saldada: la fecha del último pago aprobado (hoy, con la hora actual)."""
    ultimo = (expensa.pagos.filter(estado=PagoExpensa.APROBADO).order_by('-fecha_pago')
              .values_list('fecha_pago', flat=True).first())
    if not ultimo or ultimo >= timezone.localdate():
        return timezone.now()
    return timezone.make_aware(datetime.combine(ultimo, time(12)))


def _actualizar_estado(expensa):
    expensa.refresh_from_db()
    if expensa.estado == ExpensaUnidad.ARRASTRADA:
        return expensa
    if saldo_pendiente(expensa) <= 0:
        expensa.estado, expensa.pagada_en = ExpensaUnidad.PAGADA, _momento_de_pago(expensa)
    elif expensa.pagos.filter(estado=PagoExpensa.EN_REVISION).exists():
        expensa.estado, expensa.pagada_en = ExpensaUnidad.INFORMADA, None
    else:
        expensa.estado, expensa.pagada_en = ExpensaUnidad.PENDIENTE, None
    expensa.save(update_fields=['estado', 'pagada_en'])
    return expensa


def pesos_ar(valor):
    """1234567.5 -> '1.234.567,50' (formato argentino, para los textos de las notificaciones)."""
    return f'{valor:,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')


# ---------- Cuenta del consorcio ----------
# Los propietarios pagan la expensa a esta cuenta, por transferencia desde su banco o desde Mercado Pago.
# La plata no pasa por CONSORA: la cuenta la maneja la administración por fuera del sistema.

ALIAS_OK = re.compile(r'^[A-Za-z0-9.\-]{6,20}$')


def validar_cuenta(banco, titular, cuit, cbu, alias):
    """Revisa los datos de la cuenta del consorcio. Devuelve (datos limpios, errores)."""
    datos = {
        'banco': ' '.join((banco or '').split())[:100],
        'titular': ' '.join((titular or '').split())[:150],
        'cuit': re.sub(r'\D', '', cuit or ''),
        'cbu': re.sub(r'\D', '', cbu or ''),
        'alias': (alias or '').strip().lower()[:60],
    }
    errores = []
    if len(datos['banco']) < 2:
        errores.append('Escribí el banco o la billetera de la cuenta del consorcio (por ejemplo, «Banco Nación» o «Mercado Pago»).')
    if len(datos['titular']) < 3:
        errores.append('Escribí el titular de la cuenta del consorcio.')
    if len(datos['cuit']) != 11:
        errores.append('El CUIT del consorcio tiene que tener 11 números.')
    if len(datos['cbu']) != 22:
        errores.append('El CBU o CVU de la cuenta tiene que tener 22 números.')
    if datos['alias'] and not ALIAS_OK.match(datos['alias']):
        errores.append('El alias tiene que tener entre 6 y 20 caracteres: letras, números, puntos o guiones.')
    datos['alias'] = datos['alias'] or None
    return datos, errores


def formato_cuit(cuit):
    """30714444444 -> 30-71444444-4 (si no tiene 11 números lo deja como está)."""
    d = re.sub(r'\D', '', cuit or '')
    return f'{d[:2]}-{d[2:10]}-{d[10]}' if len(d) == 11 else cuit


def guardar_cuenta(consorcio, datos):
    """Deja esta cuenta como la principal del consorcio (la que ven los propietarios para pagar)."""
    datos = {**datos, 'cuit': formato_cuit(datos.get('cuit'))}
    cuenta = CuentaBancariaConsorcio.objects.filter(consorcio=consorcio, activa=True).order_by('-principal').first()
    if cuenta is None:
        cuenta = CuentaBancariaConsorcio(consorcio=consorcio)
    for campo, valor in datos.items():
        setattr(cuenta, campo, valor)
    cuenta.principal, cuenta.activa = True, True
    cuenta.save()
    CuentaBancariaConsorcio.objects.filter(consorcio=consorcio).exclude(pk=cuenta.pk).update(principal=False)
    return cuenta


@transaction.atomic
def registrar_pago(expensa, usuario, medio, importe=None, fecha=None, comprobante=None, nro_operacion=None,
                   mp_payment_id=None):
    """Registra un pago. Si no se indica el importe, es el total a pagar a la fecha (con recargo)."""
    expensa = ExpensaUnidad.objects.select_for_update().get(pk=expensa.pk)
    if expensa.estado == ExpensaUnidad.PAGADA:
        raise ExpensaError('Esa expensa ya está pagada.')
    if expensa.estado == ExpensaUnidad.ARRASTRADA:
        raise ExpensaError('Lo que quedó sin pagar de ese mes está en la expensa actual: pagala ahí.')
    if mp_payment_id and PagoExpensa.objects.filter(mp_payment_id=mp_payment_id).exists():
        raise ExpensaError('Ese pago de Mercado Pago ya está registrado.')
    fecha = fecha or timezone.localdate()
    a_pagar, recargo = importe_a_pagar(expensa, fecha)
    importe = _redondear(importe) if importe is not None else a_pagar
    if importe <= 0:
        raise ExpensaError('El importe tiene que ser mayor a cero.')
    if medio == PagoExpensa.TRANSFERENCIA and not (comprobante or nro_operacion):
        raise ExpensaError('Adjuntá el comprobante o el número de operación de la transferencia.')
    estado = PagoExpensa.EN_REVISION if medio == PagoExpensa.TRANSFERENCIA else PagoExpensa.APROBADO
    pago = PagoExpensa.objects.create(
        expensa=expensa, usuario=usuario, importe=importe, recargo=min(recargo, importe), medio=medio,
        estado=estado, fecha_pago=fecha, comprobante=comprobante, nro_operacion=nro_operacion,
        mp_payment_id=mp_payment_id,
    )
    _actualizar_estado(expensa)
    if estado == PagoExpensa.EN_REVISION and expensa.liquidacion.consorcio.representante_id:
        admin = expensa.liquidacion.consorcio.representante
        notificar(admin, f'Transferencia informada · {expensa.unidad.nombre}',
                  f'{usuario.name_surname if usuario else "Un vecino"} informó $ {pesos_ar(importe)} de '
                  f'{nombre_periodo(expensa.liquidacion.periodo).lower()}.',
                  tipo='pago', link='/app/expensas', consorcio=expensa.liquidacion.consorcio)
    return pago


@transaction.atomic
def revisar_pago(pago, admin, aprobar, motivo=None):
    """La administración aprueba o rechaza una transferencia informada."""
    pago = PagoExpensa.objects.select_for_update().select_related('expensa__liquidacion', 'expensa__unidad').get(pk=pago.pk)
    if pago.estado != PagoExpensa.EN_REVISION:
        raise ExpensaError('Ese pago ya fue revisado.')
    if not aprobar and not (motivo or '').strip():
        raise ExpensaError('Indicá por qué se rechaza el pago.')
    pago.estado = PagoExpensa.APROBADO if aprobar else PagoExpensa.RECHAZADO
    pago.revisado_por, pago.revisado_en = admin, timezone.now()
    pago.motivo_rechazo = None if aprobar else motivo.strip()[:255]
    pago.save(update_fields=['estado', 'revisado_por', 'revisado_en', 'motivo_rechazo'])
    _actualizar_estado(pago.expensa)
    if pago.usuario:
        periodo = nombre_periodo(pago.expensa.liquidacion.periodo).lower()
        notificar(pago.usuario,
                  f'Se aprobó tu pago de {periodo}' if aprobar else f'Se rechazó tu pago de {periodo}',
                  None if aprobar else pago.motivo_rechazo, tipo='pago', link='/app/expensas',
                  consorcio=pago.expensa.liquidacion.consorcio)
    return pago


def cargo_por_reserva(reserva, usuario=None):
    """Cargo particular por una reserva con costo (si la unidad del vecino está cargada)."""
    if not reserva.costo:
        return None
    ocupante = reserva.usuario.unidades.filter(consorcio=reserva.espacio.consorcio, unidad_funcional__isnull=False).first()
    if ocupante is None:
        return None
    cargo, _ = CargoParticular.objects.get_or_create(
        reserva=reserva,
        defaults={'unidad': ocupante.unidad_funcional, 'importe': reserva.costo, 'icono': 'bi-calendar2-check',
                  'concepto': f'Reserva de {reserva.espacio.nombre} del {reserva.fecha:%d/%m}', 'creado_por': usuario},
    )
    return cargo


# ---------------------------------------------------------------------------
# Suscripción a CONSORA
# ---------------------------------------------------------------------------

def precios_plan(plan, periodo=None):
    """(mensual, por edificio, por asistente) del plan en ese mes: los nuevos si ya rigen."""
    periodo = (periodo or timezone.localdate()).replace(day=1)
    if plan.precios_nuevos_desde and periodo >= plan.precios_nuevos_desde:
        return (plan.precio_mensual_nuevo, plan.precio_edificio_nuevo, plan.precio_asistente_nuevo)
    return (plan.precio_mensual, plan.precio_edificio, plan.precio_asistente)


def plan_del_mes(suscripcion, periodo=None):
    """Plan con el que se factura el mes: el que pidió la cuenta si el cambio ya rige."""
    periodo = (periodo or timezone.localdate()).replace(day=1)
    if suscripcion.plan_proximo_id and suscripcion.plan_proximo_desde and periodo >= suscripcion.plan_proximo_desde:
        return suscripcion.plan_proximo
    return suscripcion.plan


def planes_disponibles(suscripcion):
    """Planes entre los que puede elegir la cuenta (los de su tipo: administración o proveedor)."""
    from .models import PlanSuscripcion
    return PlanSuscripcion.objects.filter(destinatario=suscripcion.plan.destinatario, activo=True).order_by('orden', 'precio_mensual')


def cambiar_plan(suscripcion, plan, hoy=None):
    """Programa el cambio de plan para el 1.º del mes siguiente (la factura de este mes no cambia).
    Si elige el plan que ya tiene, se cancela el cambio programado. Devuelve la fecha desde la que rige o None."""
    hoy = hoy or timezone.localdate()
    if plan.pk == suscripcion.plan_id:
        suscripcion.plan_proximo, suscripcion.plan_proximo_desde = None, None
    else:
        suscripcion.plan_proximo = plan
        suscripcion.plan_proximo_desde = (hoy.replace(day=1) + timedelta(days=32)).replace(day=1)
    suscripcion.save(update_fields=['plan_proximo', 'plan_proximo_desde', 'actualizada_en'])
    return suscripcion.plan_proximo_desde


def importes_suscripcion(suscripcion, periodo=None):
    """Lo que se factura en el mes: el plan, un cargo por cada edificio administrado y otro por cada
    asistente, con los precios vigentes en ese mes. Todo sin IVA, más el IVA."""
    plan = plan_del_mes(suscripcion, periodo)
    mensual, por_edificio, por_asistente = precios_plan(plan, periodo)
    es_admin = plan.destinatario == plan.ADMINISTRADOR
    edificios = Consorcio.objects.filter(representante=suscripcion.usuario).count() if es_admin else 0
    asistentes = suscripcion.usuario.asistentes_a_cargo.count() if es_admin else 0
    subtotal = _redondear(Decimal(mensual) + Decimal(por_edificio) * edificios + Decimal(por_asistente) * asistentes)
    iva = _redondear(subtotal * IVA)
    return {'plan_nombre': plan.nombre, 'precio_plan': _redondear(mensual), 'edificios': edificios,
            'precio_edificio': _redondear(por_edificio), 'asistentes': asistentes,
            'subtotal': subtotal, 'iva': iva, 'total': subtotal + iva}


def generar_pago_suscripcion(suscripcion, periodo=None):
    """Crea (o devuelve) el pago del mes. Mientras está pendiente se recalcula con los precios
    y la cantidad de edificios actuales; uno ya pagado queda como se facturó."""
    periodo = (periodo or timezone.localdate()).replace(day=1)
    importes = importes_suscripcion(suscripcion, periodo)
    existente = PagoSuscripcion.objects.filter(suscripcion=suscripcion, periodo=periodo).first()
    if existente:
        if existente.estado == PagoSuscripcion.PENDIENTE and any(
                getattr(existente, k) != v for k, v in importes.items()):
            for k, v in importes.items():
                setattr(existente, k, v)
            existente.save(update_fields=list(importes))
        return existente
    vencimiento = (periodo + timedelta(days=32)).replace(day=min(suscripcion.dia_vencimiento, 28))
    return PagoSuscripcion.objects.create(suscripcion=suscripcion, periodo=periodo, vencimiento=vencimiento, **importes)


def costo_plataforma(consorcio, periodo=None):
    """Lo que le toca al edificio del costo de CONSORA de su administración en el mes, con IVA:
    el cargo del edificio más una parte igual del plan (sin los asistentes). (importe, detalle) o (0, None)."""
    if consorcio.representante_id is None:
        return Decimal('0.00'), None
    s = suscripcion_de(consorcio.representante)
    if s is None:
        return Decimal('0.00'), None
    periodo = (periodo or timezone.localdate()).replace(day=1)
    pago = PagoSuscripcion.objects.filter(suscripcion=s, periodo=periodo).first()
    datos = ({k: getattr(pago, k) for k in ('plan_nombre', 'precio_plan', 'edificios', 'precio_edificio')}
             if pago and pago.estado == PagoSuscripcion.PAGADO and pago.edificios and pago.precio_plan is not None
             else importes_suscripcion(s, periodo))
    if not datos['edificios']:
        return Decimal('0.00'), None
    # Los asistentes no se reparten: son un costo propio de la administración
    importe = _redondear((Decimal(datos['precio_edificio']) + Decimal(datos['precio_plan']) / datos['edificios']) * (1 + IVA))
    return importe, {**datos, 'importe': importe}


def actualizar_gastos_fijos(liquidacion):
    """Pone en el borrador el uso de la plataforma y el sueldo fijo del edificio (reemplaza los que había)."""
    if liquidacion.estado != LiquidacionExpensa.BORRADOR:
        return
    cfg, _ = GastosFijosConsorcio.objects.get_or_create(consorcio=liquidacion.consorcio)
    liquidacion.gastos.filter(origen__in=[GastoLiquidacion.PLATAFORMA, GastoLiquidacion.SUELDO]).delete()
    rubros = {r.codigo: r for r in RubroExpensa.objects.filter(codigo__in=['plataforma', 'honorarios'])}
    if cfg.incluir_plataforma and 'plataforma' in rubros:
        importe, _ = costo_plataforma(liquidacion.consorcio, liquidacion.periodo)
        if importe > 0:
            agregar_gasto(liquidacion, rubros['plataforma'], 'Uso de la plataforma CONSORA', importe,
                          origen=GastoLiquidacion.PLATAFORMA)
    if cfg.sueldo_importe and cfg.sueldo_importe > 0 and 'honorarios' in rubros:
        agregar_gasto(liquidacion, rubros['honorarios'], cfg.sueldo_concepto or 'Sueldo de la administración',
                      cfg.sueldo_importe, origen=GastoLiquidacion.SUELDO)
    actualizar_aporte_fondo(liquidacion, cfg)


# ---------- Fondo de reserva ----------

def saldo_fondo(consorcio):
    """Saldo inicial + aportes − usos."""
    totales = {t['tipo']: t['s'] for t in MovimientoFondoReserva.objects.filter(consorcio=consorcio)
               .values('tipo').annotate(s=Sum('importe'))}
    return (totales.get(MovimientoFondoReserva.SALDO_INICIAL, Decimal(0)) + totales.get(MovimientoFondoReserva.APORTE, Decimal(0))
            - totales.get(MovimientoFondoReserva.USO, Decimal(0)))


def aporte_fondo_calculado(liquidacion, cfg=None):
    """Lo que aporta al fondo este mes según la configuración del edificio (sin contar aportes cargados a mano)."""
    cfg = cfg or GastosFijosConsorcio.objects.filter(consorcio=liquidacion.consorcio).first()
    if cfg is None or not cfg.fondo_valor or cfg.fondo_valor <= 0:
        return Decimal('0.00')
    if cfg.fondo_modo == GastosFijosConsorcio.FONDO_FIJO:
        return _redondear(cfg.fondo_valor)
    if cfg.fondo_modo == GastosFijosConsorcio.FONDO_PORCENTAJE:
        base = liquidacion.gastos.filter(rubro__grupo=RubroExpensa.ORDINARIA).aggregate(t=Sum('importe'))['t'] or Decimal(0)
        return _redondear(Decimal(base) * Decimal(cfg.fondo_valor) / 100)
    return Decimal('0.00')


def actualizar_aporte_fondo(liquidacion, cfg=None):
    """Pone en el borrador el aporte automático al fondo de reserva (reemplaza el que había)."""
    if liquidacion.estado != LiquidacionExpensa.BORRADOR:
        return
    liquidacion.gastos.filter(origen=GastoLiquidacion.FONDO).delete()
    rubro = RubroExpensa.objects.filter(codigo='fondo_reserva').first()
    importe = aporte_fondo_calculado(liquidacion, cfg)
    if rubro and importe > 0:
        agregar_gasto(liquidacion, rubro, 'Aporte al fondo de reserva', importe, origen=GastoLiquidacion.FONDO)


def registrar_aporte_fondo(liquidacion, usuario=None):
    """Al emitir: lo liquidado en el rubro Fondo de reserva pasa al fondo del edificio."""
    total = liquidacion.gastos.filter(rubro__codigo='fondo_reserva').aggregate(t=Sum('importe'))['t'] or Decimal(0)
    if total <= 0 or MovimientoFondoReserva.objects.filter(liquidacion=liquidacion).exists():
        return None
    return MovimientoFondoReserva.objects.create(
        consorcio=liquidacion.consorcio, tipo=MovimientoFondoReserva.APORTE, importe=_redondear(total),
        concepto=f'Aporte de la expensa de {nombre_periodo(liquidacion.periodo).lower()}',
        fecha=timezone.localdate(), liquidacion=liquidacion, creado_por=usuario)


def registrar_movimiento_fondo(consorcio, tipo, importe, concepto, usuario=None, fecha=None, comprobante=None):
    """Saldo inicial (una sola vez, sin otros movimientos) o uso del fondo. Un uso se les avisa a los vecinos."""
    importe = _redondear(importe)
    if importe <= 0:
        raise ExpensaError('El importe tiene que ser mayor que cero.')
    concepto = (concepto or '').strip()[:255]
    if not concepto:
        raise ExpensaError('Contá en qué se usa el fondo.' if tipo == MovimientoFondoReserva.USO else 'Escribí un concepto.')
    fecha = fecha or timezone.localdate()
    if fecha > timezone.localdate():
        raise ExpensaError('La fecha no puede ser futura.')
    if tipo == MovimientoFondoReserva.SALDO_INICIAL:
        if MovimientoFondoReserva.objects.filter(consorcio=consorcio).exclude(tipo=MovimientoFondoReserva.APORTE).exists():
            raise ExpensaError('El saldo inicial se carga una sola vez, antes de registrar usos.')
    elif tipo == MovimientoFondoReserva.USO:
        saldo = saldo_fondo(consorcio)
        if importe > saldo:
            pesos = f'{saldo:,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')
            raise ExpensaError(f'El fondo tiene $ {pesos}: no alcanza para ese uso.')
    else:
        raise ExpensaError('Tipo de movimiento no válido.')
    m = MovimientoFondoReserva.objects.create(consorcio=consorcio, tipo=tipo, importe=importe, concepto=concepto,
                                              fecha=fecha, comprobante=comprobante, creado_por=usuario)
    if tipo == MovimientoFondoReserva.USO:
        avisados = set()
        for u in UnidadFuncional.objects.filter(consorcio=consorcio, activa=True).prefetch_related('ocupantes__usuario'):
            for oc in u.ocupantes.all():
                if oc.usuario_id not in avisados:
                    avisados.add(oc.usuario_id)
                    notificar(oc.usuario, 'Se usó el fondo de reserva',
                              f"{concepto}: $ {f'{importe:,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')}.",
                              tipo='expensa', link='/app/expensas', consorcio=consorcio)
    return m


def pagar_suscripcion(pago, medio, mp_payment_id=None, cuando=None):
    if pago.estado != PagoSuscripcion.PENDIENTE:
        raise ExpensaError('Ese mes ya está pagado.')
    pago.estado, pago.medio, pago.mp_payment_id, pago.pagado_en = PagoSuscripcion.PAGADO, medio, mp_payment_id, cuando or timezone.now()
    pago.save(update_fields=['estado', 'medio', 'mp_payment_id', 'pagado_en'])
    s = pago.suscripcion
    if s.estado == Suscripcion.SUSPENDIDA:
        s.estado = Suscripcion.ACTIVA
        s.save(update_fields=['estado'])
    return pago


# ---------------------------------------------------------------------------
# Liquidación a partir de las facturas del mes
# ---------------------------------------------------------------------------

# Rubro de la liquidación según el tipo de la deuda de la factura
RUBRO_POR_TIPO_DEUDA = {
    'Agua': 'servicios', 'Luz': 'servicios', 'Gas': 'servicios', 'ABL / Impuestos': 'servicios',
    'Ascensor': 'ascensores', 'Limpieza': 'limpieza', 'Seguro': 'seguro', 'Sueldos y cargas sociales': 'sueldos',
    'Honorarios de administración': 'honorarios', 'Mantenimiento y reparaciones': 'reparaciones',
    'Contrato con proveedor': 'obras',
}


@transaction.atomic
def liquidacion_desde_facturas(consorcio, periodo, usuario=None):
    """Borrador del mes con un gasto por cada factura del período que todavía no se liquidó."""
    from .models import Factura
    liq = nueva_liquidacion(consorcio, periodo, usuario)
    siguiente = (liq.periodo + timedelta(days=32)).replace(day=1)
    facturas = Factura.objects.filter(consorcio=consorcio, fecha__gte=liq.periodo, fecha__lt=siguiente,
                                      gastos_liquidados__isnull=True).select_related('deuda__tipo_deuda')
    rubros = {r.codigo: r for r in RubroExpensa.objects.all()}
    for f in facturas:
        codigo = RUBRO_POR_TIPO_DEUDA.get(f.deuda.tipo_deuda.nombre, 'reparaciones')
        rubro = rubros.get(codigo) or rubros.get('reparaciones')
        if rubro is None:
            raise ExpensaError('Faltan los rubros de expensas (corré python manage.py seed_modulos).')
        agregar_gasto(liq, rubro, f'{f.deuda.descripcion} ({f.proveedor})'[:255], f.importe, factura=f)
    actualizar_gastos_fijos(liq)
    return liq


# ---------------------------------------------------------------------------
# Pagos aprobados en Mercado Pago (vuelta del checkout o aviso del webhook)
# ---------------------------------------------------------------------------

def registrar_pago_mercadopago(pago_mp):
    """Registra un pago aprobado según su referencia: "expensa-<id>" o "suscripcion-<id del pago>".
    No hace nada si ya estaba registrado. Devuelve el pago registrado, o None."""
    ref = pago_mp.get('referencia') or ''
    id_mp = str(pago_mp.get('id') or '') or None
    tipo, _, numero = ref.partition('-')
    if not numero.isdigit():
        return None
    if tipo == 'expensa':
        if id_mp and PagoExpensa.objects.filter(mp_payment_id=id_mp).exists():
            return None
        e = ExpensaUnidad.objects.filter(pk=int(numero)).select_related('unidad').first()
        if e is None or e.estado in (ExpensaUnidad.PAGADA, ExpensaUnidad.ARRASTRADA):
            return None
        ocupante = e.unidad.ocupantes.select_related('usuario').first()
        monto = pago_mp.get('monto')
        return registrar_pago(e, ocupante.usuario if ocupante else None, PagoExpensa.MERCADO_PAGO,
                              importe=Decimal(str(monto)) if monto else None, mp_payment_id=id_mp)
    if tipo == 'suscripcion':
        p = PagoSuscripcion.objects.filter(pk=int(numero), estado=PagoSuscripcion.PENDIENTE).first()
        if p is None or (id_mp and PagoSuscripcion.objects.filter(mp_payment_id=id_mp).exists()):
            return None
        return pagar_suscripcion(p, PagoExpensa.MERCADO_PAGO, id_mp)
    return None


def suscripcion_de(usuario):
    """Suscripción del usuario (se crea con el plan de su rol si no tenía), o None si su rol no paga."""
    from .models import PlanSuscripcion
    s = Suscripcion.objects.filter(usuario=usuario).select_related('plan', 'plan_proximo').first()
    if s:
        # Llegó el mes del cambio de plan que había pedido: pasa a ser su plan
        if s.plan_proximo_id and s.plan_proximo_desde and timezone.localdate() >= s.plan_proximo_desde:
            s.plan, s.plan_proximo, s.plan_proximo_desde = s.plan_proximo, None, None
            s.save(update_fields=['plan', 'plan_proximo', 'plan_proximo_desde', 'actualizada_en'])
        return s
    if hasattr(usuario, 'administrador'):
        destinatario, nombre = PlanSuscripcion.ADMINISTRADOR, 'Oro'
    elif usuario.rol.rol == 'Proveedor':
        destinatario, nombre = PlanSuscripcion.PROVEEDOR, 'Bronce'
    else:
        return None
    plan = PlanSuscripcion.objects.filter(destinatario=destinatario, nombre=nombre, activo=True).first()
    if plan is None:
        return None
    return Suscripcion.objects.create(usuario=usuario, plan=plan)
