"""API de expensas, cartelera y notificaciones (sobre las tablas de la migración 0021).

Expensas
  GET  /api/expensas/                      propietario: su unidad, la expensa actual con el detalle y el historial
  POST /api/expensas/<id>/pagar/           propietario: pagar con Mercado Pago o informar una transferencia
  GET  /api/expensas/administracion/       administración: liquidaciones, cobranza y transferencias a revisar
  POST /api/expensas/administracion/       administración: generar el borrador del mes desde las facturas o emitirlo
  POST /api/expensas/pagos/<id>/           administración: aprobar o rechazar una transferencia
  (el GET de las dos vistas incluye el fondo de reserva del edificio; la administración lo configura
   y registra el saldo inicial y los usos con las acciones fondo_config y fondo_movimiento)

Cartelera
  GET  /api/cartelera/                     avisos del edificio (con ?consorcio=)
  POST /api/cartelera/                     publicar un aviso (multipart, con foto opcional)
  POST /api/cartelera/<id>/                megusta | fijar | ocultar | mostrar | aprobar | eliminar (motivo)
  POST /api/cartelera/config/              administración: habilitar o deshabilitar la cartelera del edificio

Notificaciones
  GET  /api/avisos/                        notificaciones del usuario
  POST /api/avisos/leidas/                 marcar como leídas (todas o {ids})
"""
import os
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.db.models import Count, Exists, OuterRef, Q, Sum
from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import api, api_auth, avisos as avisos_auto, cambio_cuenta, cambio_propietario, conciliacion, expensas as exp, mercadopago, views
from .models import (
    CarteleraConsorcio, CategoriaCartelera, CuentaBancariaConsorcio, ExpensaUnidad, GastoLiquidacion,
    GastosFijosConsorcio, LiquidacionExpensa, MovimientoFondoReserva, Notificacion, PagoExpensa, PropietarioConsorcio, PublicacionCartelera, ReaccionCartelera,
    CambioPropietario, InvitacionPropietario, RubroExpensa, Usuario,
)
from .templatetags.consora_tags import img_url, moneda
from .views import ASISTENTE, PROPIETARIO, PROVEEDOR, _consorcios_del_usuario, _guardar_archivo, _rol_permitido

TAMANO_MAXIMO = 10 * 1024 * 1024   # 10 MB
EXT_COMPROBANTE = ('.pdf', '.jpg', '.jpeg', '.png', '.webp')
EXT_FOTO = ('.jpg', '.jpeg', '.png', '.webp', '.gif')


def _error(*mensajes, status=400):
    return Response({'errores': list(mensajes)}, status=status)


def _num(valor):
    return float(valor) if valor is not None else None


def _fecha(valor):
    return valor.isoformat() if valor else None


def _gestiona(u):
    """Administrador o asistente (los que liquidan, cobran y moderan)."""
    return _rol_permitido(u, ASISTENTE) and u.rol.rol != PROPIETARIO


def _archivo_invalido(archivo, extensiones):
    if archivo.size > TAMANO_MAXIMO:
        return 'El archivo supera los 10 MB.'
    if os.path.splitext(archivo.name)[1].lower() not in extensiones:
        return 'El archivo tiene que ser ' + ('un PDF o una imagen.' if '.pdf' in extensiones else 'una imagen.')
    return None


def _desde_token(request):
    return isinstance(request.successful_authenticator, api_auth.TokenConsora)


# ---------------------------------------------------------------------------
# Expensas del propietario
# ---------------------------------------------------------------------------

def _pago(p):
    return {
        'id': p.pk, 'importe': _num(p.importe), 'recargo': _num(p.recargo), 'medio': p.medio,
        'medio_texto': p.get_medio_display(), 'estado': p.estado, 'fecha': _fecha(p.fecha_pago),
        'nro_operacion': p.nro_operacion or (p.mp_payment_id and f'MP {p.mp_payment_id}') or f'{p.pk:08d}',
        'comprobante': img_url(p.comprobante) if p.comprobante else None, 'motivo_rechazo': p.motivo_rechazo,
    }


def _movimiento_fondo(m):
    return {'id': m.pk, 'tipo': m.tipo, 'tipo_texto': m.get_tipo_display(), 'importe': _num(m.importe),
            'concepto': m.concepto, 'fecha': _fecha(m.fecha),
            'comprobante': img_url(m.comprobante) if m.comprobante else None}


def _fondo(c, completo=False):
    """Saldo del fondo de reserva y sus últimos movimientos."""
    movs = MovimientoFondoReserva.objects.filter(consorcio=c)
    hace_un_anio = timezone.localdate().replace(day=1) - timedelta(days=365)
    recientes = movs.filter(fecha__gte=hace_un_anio)
    return {
        'saldo': _num(exp.saldo_fondo(c)),
        'aportado_12m': _num(recientes.filter(tipo=MovimientoFondoReserva.APORTE).aggregate(t=Sum('importe'))['t'] or 0),
        'usado_12m': _num(recientes.filter(tipo=MovimientoFondoReserva.USO).aggregate(t=Sum('importe'))['t'] or 0),
        'movimientos': [_movimiento_fondo(m) for m in movs[:(30 if completo else 6)]],
        'hay_movimientos': movs.exists(),
    }


def _expensa(e, hoy):
    liq = e.liquidacion
    pagos = list(e.pagos.all())
    aprobados = [p for p in pagos if p.estado == PagoExpensa.APROBADO]
    a_pagar, recargo = exp.importe_a_pagar(e, hoy)
    return {
        'id': e.pk, 'periodo': _fecha(liq.periodo), 'periodo_texto': exp.nombre_periodo(liq.periodo),
        'vencimiento': _fecha(liq.primer_vencimiento), 'segundo_vencimiento': _fecha(liq.segundo_vencimiento),
        'recargo_pct': _num(liq.recargo_segundo_vencimiento),
        'total': _num(e.total), 'pagado': _num(sum((p.importe for p in aprobados), Decimal(0))),
        'a_pagar': _num(a_pagar) if e.estado in (ExpensaUnidad.PENDIENTE, ExpensaUnidad.INFORMADA) else 0,
        'recargo_hoy': _num(recargo),
        'importe_segundo': _num(exp._redondear(exp.saldo_pendiente(e) * (1 + Decimal(liq.recargo_segundo_vencimiento) / 100))),
        'estado': e.estado, 'pagada_en': _fecha(e.pagada_en.date() if e.pagada_en else None),
        'pagos': [_pago(p) for p in sorted(pagos, key=lambda p: (p.fecha_pago, p.pk), reverse=True)],
    }


def _detalle(e):
    """Rubros de la liquidación con el total del edificio y la parte de la unidad."""
    liq = e.liquidacion
    n = liq.expensas.count() or 1
    rubros = []
    for g in liq.gastos.select_related('rubro'):
        parte = Decimal(g.importe) / n if g.prorrateo == GastoLiquidacion.PARTES_IGUALES \
            else Decimal(g.importe) * Decimal(e.coeficiente) / 100
        rubros.append({'grupo': g.rubro.grupo, 'icono': g.rubro.icono, 'nombre': g.descripcion,
                       'total': _num(g.importe), 'parte': _num(exp._redondear(parte)),
                       'prorrateo': g.prorrateo})
    return {
        'rubros': rubros,
        'particulares': [{'nombre': c.concepto, 'icono': c.icono, 'importe': _num(c.importe)}
                         for c in liq.cargos_particulares.filter(unidad=e.unidad)],
        'saldo_anterior': _num(e.saldo_anterior), 'intereses': _num(e.intereses),
        'ordinarias': _num(e.ordinarias), 'extraordinarias': _num(e.extraordinarias),
        'particulares_total': _num(e.particulares), 'total': _num(e.total),
    }


def _cuenta_bancaria(consorcio):
    c = CuentaBancariaConsorcio.objects.filter(consorcio=consorcio, activa=True).order_by('-principal').first()
    return {'banco': c.banco, 'titular': c.titular, 'cuit': c.cuit, 'cbu': c.cbu, 'alias': c.alias} if c else None


def _ocupaciones(u):
    return list(PropietarioConsorcio.objects.filter(usuario=u, unidad_funcional__isnull=False)
                .select_related('consorcio', 'unidad_funcional'))


@api_view(['GET'])
def expensas(request):
    u = request.user
    if u.rol.rol != PROPIETARIO:
        return _error('Las expensas por unidad son para propietarios y residentes.', status=403)
    ocupaciones = _ocupaciones(u)
    if not ocupaciones:
        return Response({'unidad': None, 'unidades': [], 'historial': [], 'actual': None})
    pedida = request.query_params.get('unidad')
    oc = next((o for o in ocupaciones if str(o.unidad_funcional_id) == str(pedida)), ocupaciones[0])
    uf = oc.unidad_funcional
    hoy = timezone.localdate()
    lista = list(ExpensaUnidad.objects.filter(unidad=uf).exclude(liquidacion__estado=LiquidacionExpensa.BORRADOR)
                 .select_related('liquidacion', 'unidad').prefetch_related('pagos').order_by('-liquidacion__periodo'))
    return Response({
        'consorcio': {'id': oc.consorcio_id, 'nombre': oc.consorcio.name_consorcio},
        'unidad': {'id': uf.pk, 'nombre': uf.nombre, 'coeficiente': _num(uf.coeficiente)},
        'unidades': [{'id': o.unidad_funcional_id, 'nombre': o.unidad_funcional.nombre, 'consorcio': o.consorcio.name_consorcio}
                     for o in ocupaciones],
        'historial': [_expensa(e, hoy) for e in lista],
        'actual': {**_expensa(lista[0], hoy), 'detalle': _detalle(lista[0])} if lista else None,
        'cuenta': _cuenta_bancaria(oc.consorcio),
        'fondo': _fondo(oc.consorcio),
        'mercadopago': mercadopago.configurado(),
        'hoy': _fecha(hoy),
    })


@api_view(['POST'])
def pagar_expensa(request, id_expensa):
    u = request.user
    e = ExpensaUnidad.objects.filter(pk=id_expensa, unidad__ocupantes__usuario=u) \
        .select_related('liquidacion__consorcio', 'unidad').first()
    if e is None:
        return _error('No encontramos esa expensa.', status=404)
    medio = request.data.get('medio')
    try:
        if medio == PagoExpensa.TRANSFERENCIA:
            archivo = request.FILES.get('comprobante')
            nro = (request.data.get('nro_operacion') or '').strip()[:60] or None
            ruta = None
            if archivo:
                error = _archivo_invalido(archivo, EXT_COMPROBANTE)
                if error:
                    return _error(error)
                ruta = _guardar_archivo(archivo, 'docs/expensas')
            pago = exp.registrar_pago(e, u, PagoExpensa.TRANSFERENCIA, comprobante=ruta, nro_operacion=nro)
            return Response({'ok': True, 'pago': _pago(pago),
                             'mensaje': 'Informaste el pago. La administración lo va a revisar.'}, status=201)
        if medio == PagoExpensa.MERCADO_PAGO:
            a_pagar, _ = exp.importe_a_pagar(e)
            if e.estado == ExpensaUnidad.PAGADA or a_pagar <= 0:
                return _error('Esa expensa ya está pagada.')
            if mercadopago.configurado():
                # El importe sale de la base, no del pedido; el pago se registra al volver del checkout
                url = views._iniciar_pago_mp(
                    request._request, u, f'Expensa {exp.nombre_periodo(e.liquidacion.periodo)} · {e.unidad.nombre}',
                    a_pagar, f'expensa-{e.pk}', '/app/expensas', origen='app' if _desde_token(request) else 'web')
                if not url:
                    return _error('No se pudo conectar con Mercado Pago. Probá de nuevo en unos minutos.', status=502)
                return Response({'configurado': True, 'url': url})
            # Sin credenciales de Mercado Pago (demostración): el pago se aprueba directamente
            pago = exp.registrar_pago(e, u, PagoExpensa.MERCADO_PAGO)
            return Response({'ok': True, 'configurado': False, 'pago': _pago(pago),
                             'mensaje': f'Pagaste la expensa de {exp.nombre_periodo(e.liquidacion.periodo).lower()} con Mercado Pago.'},
                            status=201)
    except exp.ExpensaError as err:
        return _error(str(err))
    return _error('Elegí cómo querés pagar.')


# ---------------------------------------------------------------------------
# Expensas: administración
# ---------------------------------------------------------------------------

def _padron(c):
    """Unidades del edificio con su coeficiente, quién vive y el estado de la invitación pendiente."""
    ahora = timezone.now()
    # Último pedido de cambio de propietario de cada unidad (pendiente, o rechazado hace poco)
    cambios = {}
    for cp in CambioPropietario.objects.filter(consorcio=c).exclude(estado=CambioPropietario.CANCELADO).order_by('id_cambio'):
        cambios[cp.unidad_funcional_id] = cp
    invitaciones = {}
    for i in InvitacionPropietario.objects.filter(consorcio=c).order_by('id_invitacion'):
        invitaciones[i.unidad_funcional_id] = i
    filas = []
    for uf in c.unidades_funcionales.filter(activa=True).prefetch_related('ocupantes__usuario').order_by('id_unidad'):
        ocupantes = [o.usuario.name_surname for o in uf.ocupantes.all()]
        inv = invitaciones.get(uf.pk)
        filas.append({
            'id': uf.pk, 'nombre': uf.nombre, 'tipo': uf.get_tipo_display(), 'coeficiente': _num(uf.coeficiente),
            'ocupantes': ocupantes,
            'invitacion': {'mail': inv.mail, 'vence': _fecha(timezone.localtime(inv.vence).date()), 'vencida': inv.vence < ahora}
            if inv and inv.estado == InvitacionPropietario.PENDIENTE and not ocupantes else None,
            'cambio': _cambio_propietario(cambios.get(uf.pk), ahora) if ocupantes else None,
        })
    filas.sort(key=lambda x: (int(''.join(ch for ch in x['nombre'] if ch.isdigit()) or 0), x['nombre']))
    return filas


def _cambio_propietario(cp, ahora):
    if cp is None:
        return None
    if cp.estado == CambioPropietario.PENDIENTE:
        return {'estado': 'pendiente', 'mail': cp.mail_nuevo, 'vence': _fecha(timezone.localtime(cp.vence).date()),
                'vencido': cp.vence < ahora}
    if cp.estado == CambioPropietario.RECHAZADO and cp.resuelto_en and cp.resuelto_en > ahora - timedelta(days=30):
        return {'estado': 'rechazado', 'mail': cp.mail_nuevo, 'fecha': _fecha(timezone.localtime(cp.resuelto_en).date())}
    return None


def _guardar_coeficientes(c, datos):
    if not isinstance(datos, list) or not datos:
        return _error('No llegaron los coeficientes.')
    unidades = {uf.pk: uf for uf in c.unidades_funcionales.filter(activa=True)}
    nuevos = {}
    for fila in datos:
        try:
            uid, valor = int(fila.get('id')), Decimal(str(fila.get('coeficiente')).replace(',', '.'))
        except (TypeError, ValueError, InvalidOperation, AttributeError):
            return _error('Hay un coeficiente que no es un número.')
        if uid not in unidades:
            return _error('Hay una unidad que no es de este edificio.')
        if valor <= 0 or valor >= 100:
            return _error(f'El coeficiente de la unidad {unidades[uid].nombre} tiene que estar entre 0 y 100.')
        nuevos[uid] = valor.quantize(Decimal('0.0001'))
    if set(nuevos) != set(unidades):
        return _error('Cargá el coeficiente de todas las unidades.')
    suma = sum(nuevos.values())
    if abs(suma - 100) > Decimal('0.01'):
        return _error(f'Los coeficientes tienen que sumar 100 % y suman {str(suma.normalize()).replace(".", ",")} %.')
    for uid, valor in nuevos.items():
        if unidades[uid].coeficiente != valor:
            unidades[uid].coeficiente = valor
            unidades[uid].save(update_fields=['coeficiente'])
    return Response({'ok': True, 'mensaje': 'Guardamos los coeficientes. Se usan desde la próxima liquidación que emitas.'})


def _invitar_propietario(request, c, id_unidad, mail):
    """Invita (o vuelve a invitar) al propietario de una unidad sin ocupantes."""
    from . import registro_edificios
    from .registro import MAIL_OK
    uf = c.unidades_funcionales.filter(pk=id_unidad, activa=True).first()
    if uf is None:
        return _error('No encontramos esa unidad.')
    if uf.ocupantes.exists():
        return _error(f'La unidad {uf.nombre} ya tiene a alguien registrado.')
    mail = (mail or '').strip().lower()
    if not MAIL_OK.match(mail):
        return _error('Escribí un email válido.')
    existente = Usuario.objects.filter(mail__iexact=mail).select_related('rol').first()
    if existente is not None:
        if existente.rol.rol != PROPIETARIO:
            return _error('Ese email es de una cuenta que no es de propietario.')
        if PropietarioConsorcio.objects.filter(usuario=existente, consorcio=c).exists():
            return _error(f'{existente.name_surname} ya tiene una unidad en este edificio.')
        PropietarioConsorcio.objects.create(usuario=existente, consorcio=c, unidad=uf.nombre, unidad_funcional=uf)
        InvitacionPropietario.objects.filter(unidad_funcional=uf, estado=InvitacionPropietario.PENDIENTE).delete()
        exp.notificar(existente, f'Sumamos tu unidad de {c.name_consorcio}', f'Unidad {uf.nombre}.', tipo='sistema',
                      link='/app/consorcios', consorcio=c)
        return Response({'ok': True, 'mensaje': f'{existente.name_surname} ya tenía cuenta: le sumamos la unidad {uf.nombre}.'})
    inv = InvitacionPropietario.objects.filter(unidad_funcional=uf, estado=InvitacionPropietario.PENDIENTE).first() \
        or InvitacionPropietario(consorcio=c, unidad_funcional=uf)
    inv.mail, inv.vence = mail, timezone.now()
    inv.save()
    registro_edificios._invitar(request._request, inv, c)
    return Response({'ok': True, 'mensaje': f'Mandamos el enlace a {mail} para que cree su cuenta en la unidad {uf.nombre}.'})


def _liquidacion(liq):
    tot = liq.expensas.aggregate(total=Sum('total'), n=Count('pk'),
                                 pagadas=Count('pk', filter=Q(estado=ExpensaUnidad.PAGADA)))
    cobrado = PagoExpensa.objects.filter(expensa__liquidacion=liq, estado=PagoExpensa.APROBADO).aggregate(t=Sum('importe'))['t']
    return {
        'id': liq.pk, 'periodo': _fecha(liq.periodo), 'periodo_texto': exp.nombre_periodo(liq.periodo),
        'estado': liq.estado, 'vencimiento': _fecha(liq.primer_vencimiento), 'gastos': _num(liq.total_gastos),
        'cant_gastos': liq.gastos.count(), 'total': _num(tot['total'] or 0), 'cobrado': _num(cobrado or 0),
        'unidades': tot['n'], 'pagadas': tot['pagadas'],
    }


@api_view(['GET', 'POST'])
def expensas_administracion(request):
    u = request.user
    if not _gestiona(u):
        return _error('Solo la administración gestiona las liquidaciones.', status=403)
    mis = list(_consorcios_del_usuario(u).order_by('name_consorcio'))
    if not mis:
        return Response({'consorcios': [], 'consorcio': None, 'liquidaciones': [], 'unidades': [], 'a_revisar': []})
    pedido = request.data.get('consorcio') if request.method == 'POST' else request.query_params.get('consorcio')
    c = next((x for x in mis if str(x.pk) == str(pedido)), mis[0])
    cambio_cuenta.actualizar()
    avisos_auto.actualizar()

    if request.method == 'POST':
        accion = request.data.get('accion')
        try:
            if accion == 'generar':
                # periodo = "AAAA-MM"; si no llega, el mes actual
                periodo = views._fecha_o_none(f"{request.data.get('periodo', '')}-01") or timezone.localdate().replace(day=1)
                liq = exp.liquidacion_desde_facturas(c, periodo, u)
                n = liq.gastos.filter(factura__isnull=False).count()
                fijos = ' y los gastos fijos del edificio' if liq.gastos.exclude(origen='').exists() else ''
                return Response({'ok': True, 'id': liq.pk, 'mensaje':
                                 f'Se creó el borrador de {exp.nombre_periodo(liq.periodo).lower()} con {n} '
                                 f'gasto{"s" if n != 1 else ""} de las facturas del mes{fijos}. Revisalo y emitilo.'}, status=201)
            if accion == 'gastos_fijos':
                # Solo la administración del edificio fija el sueldo y si se reparte el uso de la plataforma
                if c.representante_id != u.pk:
                    return _error('Solo la administración del edificio cambia los gastos fijos.', status=403)
                try:
                    sueldo = Decimal(str(request.data.get('sueldo_importe') or '0').replace(',', '.'))
                except InvalidOperation:
                    return _error('El importe del sueldo no es válido.')
                if sueldo < 0:
                    return _error('El importe del sueldo no puede ser negativo.')
                cfg, _ = GastosFijosConsorcio.objects.get_or_create(consorcio=c)
                cfg.sueldo_concepto = (request.data.get('sueldo_concepto') or '').strip()[:120] or 'Sueldo de la administración'
                cfg.sueldo_importe = sueldo.quantize(Decimal('0.01'))
                cfg.incluir_plataforma = str(request.data.get('incluir_plataforma')).lower() in ('1', 'true', 'on', 'si', 'sí')
                cfg.actualizado_por = u
                cfg.save()
                for borrador in LiquidacionExpensa.objects.filter(consorcio=c, estado=LiquidacionExpensa.BORRADOR):
                    exp.actualizar_gastos_fijos(borrador)
                return Response({'ok': True, 'mensaje': 'Guardamos los gastos fijos: se suman solos en cada liquidación.'})
            if accion == 'cuenta':
                # La cuenta donde los propietarios pagan las expensas: solo la administración del edificio la cambia
                if c.representante_id != u.pk:
                    return _error('Solo la administración del edificio cambia la cuenta del consorcio.', status=403)
                datos, errores = exp.validar_cuenta(request.data.get('banco'), request.data.get('titular'),
                                                    request.data.get('cuit'), request.data.get('cbu'), request.data.get('alias'))
                if errores:
                    return _error(errores[0])
                # Si el edificio ya tiene cuenta, el cambio pasa por una votación unánime (ver cambio_cuenta.py)
                try:
                    _, mensaje = cambio_cuenta.pedir(c, u, datos, request.data.get('motivo'))
                except cambio_cuenta.CambioCuentaError as err:
                    return _error(str(err))
                return Response({'ok': True, 'mensaje': mensaje})
            if accion == 'cancelar_cambio_cuenta':
                if c.representante_id != u.pk:
                    return _error('Solo la administración del edificio cancela el cambio de cuenta.', status=403)
                try:
                    return Response({'ok': True, 'mensaje': cambio_cuenta.cancelar(c)})
                except cambio_cuenta.CambioCuentaError as err:
                    return _error(str(err))
            if accion in ('coeficientes', 'invitar', 'cambiar_propietario', 'cancelar_cambio_propietario'):
                if c.representante_id != u.pk:
                    return _error('Solo la administración del edificio cambia las unidades y las invitaciones.', status=403)
                if accion == 'coeficientes':
                    return _guardar_coeficientes(c, request.data.get('coeficientes'))
                if accion == 'invitar':
                    return _invitar_propietario(request, c, request.data.get('unidad'), request.data.get('mail'))
                try:
                    if accion == 'cambiar_propietario':
                        mensaje = cambio_propietario.pedir(request._request, c, request.data.get('unidad'), request.data.get('mail'), u)
                    else:
                        mensaje = cambio_propietario.cancelar(c, request.data.get('unidad'))
                except cambio_propietario.CambioError as err:
                    return _error(str(err))
                return Response({'ok': True, 'mensaje': mensaje})
            if accion in ('fondo_config', 'fondo_movimiento'):
                # Es plata de los propietarios: solo la administración del edificio la maneja
                if c.representante_id != u.pk:
                    return _error('Solo la administración del edificio maneja el fondo de reserva.', status=403)
                try:
                    valor = Decimal(str(request.data.get('fondo_valor' if accion == 'fondo_config' else 'importe') or '0').replace(',', '.'))
                except InvalidOperation:
                    return _error('El importe no es válido.')
                if accion == 'fondo_config':
                    modo = request.data.get('fondo_modo')
                    if modo not in dict(GastosFijosConsorcio.MODOS_FONDO):
                        return _error('Elegí cómo se aporta al fondo.')
                    if valor < 0 or (modo == GastosFijosConsorcio.FONDO_PORCENTAJE and valor > 50):
                        return _error('El porcentaje tiene que estar entre 0 y 50.' if modo == GastosFijosConsorcio.FONDO_PORCENTAJE
                                      else 'El importe no puede ser negativo.')
                    cfg, _ = GastosFijosConsorcio.objects.get_or_create(consorcio=c)
                    cfg.fondo_modo, cfg.fondo_valor, cfg.actualizado_por = modo, valor.quantize(Decimal('0.01')), u
                    cfg.save()
                    for borrador in LiquidacionExpensa.objects.filter(consorcio=c, estado=LiquidacionExpensa.BORRADOR):
                        exp.actualizar_aporte_fondo(borrador, cfg)
                    return Response({'ok': True, 'mensaje': 'Guardamos el aporte al fondo de reserva.'})
                archivo, ruta = request.FILES.get('comprobante'), None
                if archivo:
                    error = _archivo_invalido(archivo, EXT_COMPROBANTE)
                    if error:
                        return _error(error)
                tipo = request.data.get('tipo') or MovimientoFondoReserva.USO
                fecha = views._fecha_o_none(request.data.get('fecha') or '') or timezone.localdate()
                if archivo:
                    ruta = _guardar_archivo(archivo, 'docs/fondo_reserva')
                exp.registrar_movimiento_fondo(c, tipo, valor, request.data.get('concepto'), u, fecha, ruta)
                return Response({'ok': True, 'mensaje': 'Registramos el uso del fondo y les avisamos a los vecinos.'
                                 if tipo == MovimientoFondoReserva.USO else 'Cargamos el saldo inicial del fondo.'})
            if accion == 'recordatorio':
                # Recordatorio de pago a una unidad con la expensa vencida (por la plataforma y por mail)
                e = ExpensaUnidad.objects.filter(pk=request.data.get('expensa'), liquidacion__consorcio=c) \
                    .select_related('liquidacion', 'unidad').first()
                if e is None:
                    return _error('No encontramos esa expensa.', status=404)
                n, mensaje = avisos_auto.recordatorio_manual(e, u)
                return Response({'ok': True, 'mensaje': mensaje}) if n else _error(mensaje)
            if accion == 'conciliar_leer':
                archivo = request.FILES.get('extracto')
                if archivo is None:
                    return _error('Elegí el archivo del extracto (CSV).')
                if not archivo.name.lower().endswith(('.csv', '.txt')):
                    return _error('El extracto tiene que estar en CSV. En Excel: Archivo → Guardar como → CSV.')
                if archivo.size > 2 * 1024 * 1024:
                    return _error('El extracto no puede pesar más de 2 MB.')
                try:
                    movimientos = conciliacion.proponer(c, conciliacion.leer_extracto(archivo.read()))
                except conciliacion.ConciliacionError as err:
                    return _error(str(err))
                asociados = sum(1 for m in movimientos if m['propuesta'])
                ingresos = sum(1 for m in movimientos if m['importe'] > 0)
                return Response({'ok': True, 'movimientos': movimientos,
                                 'mensaje': f'Leímos {len(movimientos)} movimientos: {asociados} de {ingresos} ingresos '
                                            f'tienen una propuesta. Revisalos y confirmá.'})
            if accion == 'conciliar_confirmar':
                items = request.data.get('items')
                if not isinstance(items, list) or not items:
                    return _error('Elegí al menos un movimiento para conciliar.')
                n, errores = conciliacion.confirmar(c, u, items)
                if not n:
                    return _error(*(errores or ['No se concilió ningún movimiento.']))
                texto = f'Conciliamos {n} pago{"s" if n != 1 else ""} y les avisamos a los propietarios.'
                if errores:
                    texto += ' ' + ' '.join(errores)
                return Response({'ok': True, 'mensaje': texto})
            liq = LiquidacionExpensa.objects.filter(pk=request.data.get('liquidacion'), consorcio=c).first()
            if liq is None:
                return _error('No encontramos esa liquidación.', status=404)
            if accion == 'emitir':
                lista = exp.emitir(liq, u)
                return Response({'ok': True, 'mensaje': f'Se emitió la liquidación de {exp.nombre_periodo(liq.periodo).lower()}: '
                                                        f'{len(lista)} expensas. Les avisamos a los vecinos.'})
            if accion == 'agregar_gasto':
                rubro = RubroExpensa.objects.filter(codigo=request.data.get('rubro')).first()
                if rubro is None:
                    return _error('Elegí el rubro del gasto.')
                try:
                    importe = Decimal(str(request.data.get('importe') or '').replace(',', '.'))
                except InvalidOperation:
                    return _error('El importe no es válido.')
                descripcion = (request.data.get('descripcion') or '').strip()[:255] or rubro.nombre
                exp.agregar_gasto(liq, rubro, descripcion, importe,
                                  prorrateo=request.data.get('prorrateo') or GastoLiquidacion.COEFICIENTE)
                exp.actualizar_aporte_fondo(liq)   # si el aporte es un %, cambia con los gastos
                return Response({'ok': True, 'mensaje': 'Gasto agregado.'})
            if accion == 'quitar_gasto':
                if liq.estado != LiquidacionExpensa.BORRADOR:
                    return _error('Solo se pueden cambiar los gastos de una liquidación en borrador.')
                liq.gastos.filter(pk=request.data.get('gasto')).delete()
                exp.actualizar_aporte_fondo(liq)
                return Response({'ok': True, 'mensaje': 'Gasto quitado.'})
            if accion == 'eliminar':
                if liq.estado != LiquidacionExpensa.BORRADOR:
                    return _error('Solo se puede eliminar una liquidación en borrador.')
                liq.delete()
                return Response({'ok': True, 'mensaje': 'Se eliminó el borrador.'})
        except exp.ExpensaError as err:
            return _error(str(err))
        return _error('Acción no válida.')

    liquidaciones = list(LiquidacionExpensa.objects.filter(consorcio=c).order_by('-periodo')[:12])
    pedida = request.query_params.get('liquidacion')
    actual = next((x for x in liquidaciones if str(x.pk) == str(pedida)), liquidaciones[0] if liquidaciones else None)
    unidades, gastos = [], []
    if actual:
        gastos = [{'id': g.pk, 'rubro': g.rubro.nombre, 'grupo': g.rubro.grupo, 'icono': g.rubro.icono,
                   'descripcion': g.descripcion, 'importe': _num(g.importe), 'prorrateo': g.prorrateo,
                   'factura': g.factura_id, 'origen': g.origen} for g in actual.gastos.select_related('rubro')]
        for e in actual.expensas.select_related('unidad').prefetch_related('pagos', 'unidad__ocupantes__usuario'):
            ocupante = next(iter(e.unidad.ocupantes.all()), None)
            unidades.append({'id': e.pk, 'unidad': e.unidad.nombre, 'coeficiente': _num(e.coeficiente),
                             'vecino': ocupante.usuario.name_surname if ocupante else None,
                             'total': _num(e.total), 'saldo_anterior': _num(e.saldo_anterior),
                             'pagado': _num(sum((p.importe for p in e.pagos.all() if p.estado == PagoExpensa.APROBADO), Decimal(0))),
                             'estado': e.estado,
                             'vencida': e.estado == ExpensaUnidad.PENDIENTE and actual.estado != LiquidacionExpensa.BORRADOR
                                        and actual.primer_vencimiento < timezone.localdate()})
        unidades.sort(key=lambda x: (int(''.join(ch for ch in x['unidad'] if ch.isdigit()) or 0), x['unidad']))
    a_revisar = PagoExpensa.objects.filter(expensa__liquidacion__consorcio=c, estado=PagoExpensa.EN_REVISION) \
        .select_related('expensa__unidad', 'expensa__liquidacion', 'usuario').order_by('fecha_pago')
    suma, ok = exp.coeficientes_ok(c)
    cfg = GastosFijosConsorcio.objects.filter(consorcio=c).first() or GastosFijosConsorcio(consorcio=c)
    plataforma, detalle = exp.costo_plataforma(c)
    return Response({
        'consorcios': [api._consorcio(x) for x in mis],
        'consorcio': {'id': c.pk, 'nombre': c.name_consorcio},
        'coeficientes': {'suma': _num(suma), 'ok': ok, 'unidades': c.unidades_funcionales.filter(activa=True).count()},
        'liquidaciones': [_liquidacion(x) for x in liquidaciones],
        'actual': _liquidacion(actual) if actual else None,
        'gastos': gastos,
        'unidades': unidades,
        'rubros': [{'codigo': r.codigo, 'nombre': r.nombre, 'grupo': r.grupo} for r in RubroExpensa.objects.filter(activo=True)],
        'a_revisar': [{**_pago(p), 'unidad': p.expensa.unidad.nombre, 'vecino': p.usuario.name_surname if p.usuario else None,
                       'periodo_texto': exp.nombre_periodo(p.expensa.liquidacion.periodo),
                       'total_expensa': _num(p.expensa.total)} for p in a_revisar],
        'cuenta': _cuenta_bancaria(c),
        'cuenta_editable': c.representante_id == u.pk,
        'cambio_cuenta': cambio_cuenta.estado_consorcio(c),
        'padron': {'puede_editar': c.representante_id == u.pk, 'unidades': _padron(c)},
        'fondo': {**_fondo(c, completo=True), 'puede_editar': c.representante_id == u.pk,
                  'modo': cfg.fondo_modo, 'valor': _num(cfg.fondo_valor),
                  'aporte_mes': _num(actual.gastos.filter(rubro__codigo='fondo_reserva').aggregate(t=Sum('importe'))['t'] or 0) if actual else None},
        'gastos_fijos': {
            'puede_editar': c.representante_id == u.pk,
            'sueldo_concepto': cfg.sueldo_concepto, 'sueldo_importe': _num(cfg.sueldo_importe),
            'incluir_plataforma': cfg.incluir_plataforma,
            'plataforma': {'importe': _num(plataforma), 'plan': detalle['plan_nombre'], 'precio_plan': _num(detalle['precio_plan']),
                           'edificios': detalle['edificios'], 'precio_edificio': _num(detalle['precio_edificio'])} if detalle else None,
        },
        'morosas': ExpensaUnidad.objects.filter(liquidacion__consorcio=c, estado=ExpensaUnidad.PENDIENTE,
                                                liquidacion__estado=LiquidacionExpensa.EMITIDA,
                                                liquidacion__primer_vencimiento__lt=timezone.localdate()).count(),
        'hoy': _fecha(timezone.localdate()),
    })


@api_view(['POST'])
def revisar_pago_expensa(request, id_pago):
    u = request.user
    if not _gestiona(u):
        return _error('Solo la administración revisa los pagos.', status=403)
    pago = PagoExpensa.objects.filter(pk=id_pago, expensa__liquidacion__consorcio__in=_consorcios_del_usuario(u)).first()
    if pago is None:
        return _error('No encontramos ese pago.', status=404)
    accion = request.data.get('accion')
    if accion not in ('aprobar', 'rechazar'):
        return _error('Acción no válida.')
    try:
        p = exp.revisar_pago(pago, u, accion == 'aprobar', request.data.get('motivo'))
    except exp.ExpensaError as err:
        return _error(str(err))
    return Response({'ok': True, 'mensaje': 'Aprobaste el pago: ya figura como cobrado.' if accion == 'aprobar'
                     else 'Rechazaste el pago. Le avisamos al vecino con el motivo.', 'pago': _pago(p)})


# ---------------------------------------------------------------------------
# Cartelera
# ---------------------------------------------------------------------------

def _categoria(c):
    return {'codigo': c.codigo, 'nombre': c.nombre, 'corto': c.corto, 'icono': c.icono, 'color': c.color,
            'fondo': c.fondo, 'solo_administracion': c.solo_administracion, 'permite_precio': c.permite_precio}


def _nota(p, u):
    return {
        'id': p.pk, 'categoria': p.categoria.codigo, 'admin': p.es_administracion, 'autor': p.autor.name_surname,
        'mia': p.autor_id == u.pk, 'unidad': p.unidad, 'fijada': p.fijada, 'fecha': p.creada_en.isoformat(),
        'megusta': p.cant_megusta, 'megustaYo': p.megusta_yo, 'oculta': p.estado == PublicacionCartelera.OCULTA,
        'pendiente': p.estado == PublicacionCartelera.PENDIENTE, 'motivo': p.motivo_moderacion,
        'precio': moneda(p.precio) if p.precio else None, 'titulo': p.titulo, 'texto': p.texto,
        'img': img_url(p.img) if p.img else None,
    }


def _config(c):
    cfg = CarteleraConsorcio.objects.filter(consorcio=c).first()
    return cfg or CarteleraConsorcio(consorcio=c)


def notas_visibles(consorcio, u, modera):
    """Avisos del edificio que ve el usuario (los vecinos no ven los ocultos ni los pendientes ajenos)."""
    hoy = timezone.localdate()
    qs = PublicacionCartelera.objects.filter(consorcio=consorcio).exclude(estado=PublicacionCartelera.ELIMINADA) \
        .filter(Q(vence_en__isnull=True) | Q(vence_en__gte=hoy)).select_related('categoria', 'autor') \
        .annotate(cant_megusta=Count('reacciones'),
                  megusta_yo=Exists(ReaccionCartelera.objects.filter(publicacion=OuterRef('pk'), usuario=u)))
    if not modera:
        qs = qs.filter(Q(estado=PublicacionCartelera.PUBLICADA) | Q(estado=PublicacionCartelera.PENDIENTE, autor=u))
    return qs.order_by('-fijada', '-creada_en')


def _consorcio_cartelera(u, pedido):
    mis = list(_consorcios_del_usuario(u).order_by('name_consorcio'))
    return mis, next((c for c in mis if str(c.pk) == str(pedido)), mis[0] if mis else None)


@api_view(['GET', 'POST'])
def cartelera(request):
    u = request.user
    if u.rol.rol == PROVEEDOR:
        return _error('La cartelera es de los vecinos y la administración de cada edificio.', status=403)
    modera = _gestiona(u)
    pedido = request.data.get('consorcio') if request.method == 'POST' else request.query_params.get('consorcio')
    mis, c = _consorcio_cartelera(u, pedido)
    if c is None:
        return Response({'consorcios': [], 'consorcio': None, 'notas': [], 'categorias': [], 'modera': modera})
    cfg = _config(c)
    unidad = PropietarioConsorcio.objects.filter(usuario=u, consorcio=c).values_list('unidad', flat=True).first()

    if request.method == 'POST':
        if not cfg.habilitada and not modera:
            return _error('La administración deshabilitó la cartelera de tu edificio.', status=403)
        datos = request.data
        categoria = CategoriaCartelera.objects.filter(codigo=datos.get('categoria')).first()
        titulo = (datos.get('titulo') or '').strip()
        texto = (datos.get('texto') or '').strip()
        errores = []
        if categoria is None:
            errores.append('Elegí el tipo de aviso.')
        elif categoria.solo_administracion and not modera:
            errores.append('Los comunicados los publica la administración.')
        elif categoria.codigo == 'venta' and not cfg.permite_ventas and not modera:
            errores.append('En este edificio no se publican ventas en la cartelera.')
        if not titulo or not texto:
            errores.append('Completá el título y el texto del aviso.')
        precio = None
        if categoria and categoria.permite_precio and str(datos.get('precio') or '').strip():
            limpio = ''.join(ch for ch in str(datos.get('precio')) if ch.isdigit() or ch == ',')
            try:
                precio = Decimal(limpio.replace(',', '.'))
            except InvalidOperation:
                errores.append('El precio no es válido.')
        foto = request.FILES.get('img')
        if foto:
            error = _archivo_invalido(foto, EXT_FOTO)
            if error:
                errores.append(error)
        if errores:
            return _error(*errores)
        pendiente = cfg.requiere_aprobacion and not modera
        p = PublicacionCartelera.objects.create(
            consorcio=c, autor=u, unidad=None if modera else unidad, es_administracion=modera, categoria=categoria,
            titulo=titulo[:120], texto=texto[:2000], precio=precio,
            img=_guardar_archivo(foto, 'img/cartelera') if foto else None,
            estado=PublicacionCartelera.PENDIENTE if pendiente else PublicacionCartelera.PUBLICADA,
            fijada=modera and str(datos.get('fijada')).lower() in ('1', 'true', 'on'),
        )
        if pendiente and c.representante_id:
            exp.notificar(c.representante, f'Aviso para aprobar en {c.name_consorcio}', f'{u.name_surname}: {p.titulo}',
                          tipo='cartelera', link='/app/cartelera', consorcio=c)
        mensaje = ('Tu aviso quedó pendiente: la administración lo tiene que aprobar.' if pendiente
                   else 'Publicaste el comunicado en la cartelera.' if modera else 'Tu aviso ya está en la cartelera.')
        return Response({'ok': True, 'mensaje': mensaje, 'nota': _nota(notas_visibles(c, u, modera).get(pk=p.pk), u)}, status=201)

    return Response({
        'consorcios': [api._consorcio(x) for x in mis],
        'consorcio': {'id': c.pk, 'nombre': c.name_consorcio},
        'config': {'habilitada': cfg.habilitada, 'requiere_aprobacion': cfg.requiere_aprobacion, 'permite_ventas': cfg.permite_ventas},
        'modera': modera,
        'puede_configurar': u.rol.rol != ASISTENTE and modera,
        'unidad': unidad,
        'categorias': [_categoria(x) for x in CategoriaCartelera.objects.all()],
        # Si está deshabilitada, los vecinos no ven los avisos
        'notas': [_nota(p, u) for p in notas_visibles(c, u, modera)] if (cfg.habilitada or modera) else [],
    })


@api_view(['POST'])
def cartelera_nota(request, id_publicacion):
    u = request.user
    modera = _gestiona(u)
    p = PublicacionCartelera.objects.filter(pk=id_publicacion, consorcio__in=_consorcios_del_usuario(u)) \
        .exclude(estado=PublicacionCartelera.ELIMINADA).select_related('consorcio', 'autor').first()
    if p is None or (not modera and p.estado != PublicacionCartelera.PUBLICADA and p.autor_id != u.pk):
        return _error('No encontramos ese aviso.', status=404)
    accion = request.data.get('accion')
    ahora = timezone.now()

    if accion == 'megusta':
        r = ReaccionCartelera.objects.filter(publicacion=p, usuario=u).first()
        if r:
            r.delete()
        else:
            ReaccionCartelera.objects.create(publicacion=p, usuario=u)
        return Response({'ok': True, 'megusta': p.reacciones.count(), 'megustaYo': r is None})

    if accion == 'eliminar':
        propia = p.autor_id == u.pk
        if not (propia or modera):
            return _error('Solo podés eliminar tus avisos.', status=403)
        motivo = (request.data.get('motivo') or '').strip()[:255]
        if not propia and not motivo:
            return _error('Elegí el motivo: se le avisa al vecino.')
        p.estado, p.fijada = PublicacionCartelera.ELIMINADA, False
        p.moderada_por, p.moderada_en, p.motivo_moderacion = u, ahora, motivo or 'Lo eliminó su autor'
        p.save(update_fields=['estado', 'fijada', 'moderada_por', 'moderada_en', 'motivo_moderacion'])
        if not propia:
            exp.notificar(p.autor, 'La administración eliminó tu aviso', f'"{p.titulo}": {motivo}.',
                          tipo='cartelera', link='/app/cartelera', consorcio=p.consorcio)
        return Response({'ok': True, 'mensaje': 'Eliminaste tu aviso.' if propia else
                         f'Eliminaste el aviso de {p.autor.name_surname}. Le avisamos por notificación.'})

    if not modera:
        return _error('Solo la administración modera la cartelera.', status=403)
    if accion == 'fijar':
        if p.estado != PublicacionCartelera.PUBLICADA:
            return _error('Solo se fijan los avisos publicados.')
        p.fijada = not p.fijada
        p.save(update_fields=['fijada'])
        return Response({'ok': True, 'fijada': p.fijada,
                         'mensaje': 'Fijaste el aviso arriba de todo.' if p.fijada else 'El aviso ya no está fijado.'})
    if accion in ('ocultar', 'mostrar', 'aprobar'):
        ocultar = accion == 'ocultar'
        p.estado = PublicacionCartelera.OCULTA if ocultar else PublicacionCartelera.PUBLICADA
        p.fijada = False if ocultar else p.fijada
        p.moderada_por, p.moderada_en = u, ahora
        p.motivo_moderacion = ((request.data.get('motivo') or '').strip()[:255] or None) if ocultar else None
        p.save(update_fields=['estado', 'fijada', 'moderada_por', 'moderada_en', 'motivo_moderacion'])
        if accion == 'aprobar':
            exp.notificar(p.autor, 'Se publicó tu aviso', p.titulo, tipo='cartelera', link='/app/cartelera', consorcio=p.consorcio)
        return Response({'ok': True, 'mensaje': {
            'ocultar': f'Ocultaste "{p.titulo}". Los vecinos ya no la ven.',
            'mostrar': 'La nota vuelve a verse en la cartelera.',
            'aprobar': 'Aprobaste el aviso: ya lo ven los vecinos.'}[accion]})
    return _error('Acción no válida.')


@api_view(['POST'])
def cartelera_config(request):
    u = request.user
    if not _gestiona(u) or u.rol.rol == ASISTENTE:
        return _error('Solo la administración configura la cartelera.', status=403)
    _, c = _consorcio_cartelera(u, request.data.get('consorcio'))
    if c is None:
        return _error('Elegí un consorcio.')
    cfg, _ = CarteleraConsorcio.objects.get_or_create(consorcio=c)
    for campo in ('habilitada', 'requiere_aprobacion', 'permite_ventas'):
        if campo in request.data:
            setattr(cfg, campo, str(request.data.get(campo)).lower() in ('1', 'true', 'on'))
    cfg.actualizada_por = u
    cfg.save()
    return Response({'ok': True, 'config': {'habilitada': cfg.habilitada, 'requiere_aprobacion': cfg.requiere_aprobacion,
                                            'permite_ventas': cfg.permite_ventas},
                     'mensaje': (f'La cartelera de {c.name_consorcio} está habilitada.' if cfg.habilitada else
                                 f'Deshabilitaste la cartelera de {c.name_consorcio}. Los vecinos no pueden ver ni publicar avisos.')})


# ---------------------------------------------------------------------------
# Notificaciones
# ---------------------------------------------------------------------------

def _notificacion(n):
    return {'id': n.pk, 'tipo': n.tipo, 'titulo': n.titulo, 'texto': n.texto, 'link': n.link,
            'leida': n.leida, 'fecha': n.creada_en.isoformat(),
            'consorcio': n.consorcio.name_consorcio if n.consorcio_id else None}


@api_view(['GET'])
def avisos(request):
    qs = Notificacion.objects.filter(usuario=request.user).select_related('consorcio')
    return Response({'sin_leer': qs.filter(leida_en__isnull=True).count(),
                     'avisos': [_notificacion(n) for n in qs[:30]]})


@api_view(['POST'])
def avisos_leidos(request):
    ids = request.data.get('ids')
    n = exp.marcar_leidas(request.user, [int(i) for i in ids] if isinstance(ids, list) else None)
    return Response({'ok': True, 'marcadas': n})
