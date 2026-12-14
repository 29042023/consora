"""Conciliación del extracto bancario del consorcio (RF-110).

1. La administración sube el extracto de la cuenta del consorcio en CSV (el home banking lo exporta, y Excel lo
   guarda con "Guardar como → CSV"). Se reconocen las columnas fecha, descripción/concepto, importe (o crédito
   y débito) y referencia/número de operación, separadas por punto y coma, coma o tabulación.
2. Para cada ingreso el sistema propone con qué se corresponde:
   - una transferencia que un propietario ya informó (por número de operación o por importe), o
   - la expensa impaga de una unidad (por importe, con el recargo si se pagó después del vencimiento;
     si hay varias del mismo importe, por el apellido del propietario o la unidad en la descripción).
   Los egresos y los pagos ya registrados se muestran, pero no se asocian.
3. La administración revisa las propuestas, corrige las dudosas y confirma: las transferencias informadas se
   aprueban y las expensas se registran como pagadas por transferencia, con aviso al propietario.
"""
import csv
import io
import re
import unicodedata
from datetime import datetime
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.utils import timezone

from . import expensas as exp
from .models import ExpensaUnidad, HistorialConsorcio, LiquidacionExpensa, PagoExpensa

MAX_FILAS = 2000
TOLERANCIA = Decimal('0.01')

COLUMNAS = {
    'fecha': ('fecha', 'fec', 'date'),
    'descripcion': ('descrip', 'concepto', 'detalle', 'movimiento', 'leyenda', 'origen'),
    'credito': ('credito', 'haber', 'ingreso', 'deposito'),
    'debito': ('debito', 'debe', 'egreso', 'extraccion'),
    'importe': ('importe', 'monto', 'valor'),
    'referencia': ('referencia', 'operacion', 'comprobante', 'nro', 'numero', 'id transaccion'),
}


class ConciliacionError(Exception):
    pass


def _norm(texto):
    t = unicodedata.normalize('NFKD', str(texto or '')).encode('ascii', 'ignore').decode().lower()
    return ' '.join(t.split())


def importe(texto):
    """'$ 1.234,56' / '1234.56' / '-1.000' / '(500,00)' -> Decimal (None si está vacío)."""
    t = str(texto or '').strip().replace('$', '').replace(' ', '').replace('\xa0', '')
    if not t:
        return None
    negativo = t.startswith('-') or (t.startswith('(') and t.endswith(')')) or t.endswith('-')
    t = t.strip('()-+')
    if ',' in t and '.' in t:
        t = t.replace('.', '').replace(',', '.') if t.rfind(',') > t.rfind('.') else t.replace(',', '')
    elif ',' in t:
        t = t.replace('.', '').replace(',', '.')
    elif re.fullmatch(r'\d{1,3}(\.\d{3})+', t):
        t = t.replace('.', '')
    try:
        valor = Decimal(t)
    except InvalidOperation:
        raise ConciliacionError(f'No se entiende el importe «{texto}».')
    return -valor if negativo else valor


def fecha(texto):
    t = str(texto or '').strip().split(' ')[0]
    for formato in ('%d/%m/%Y', '%d-%m-%Y', '%Y-%m-%d', '%d/%m/%y', '%d-%m-%y', '%d.%m.%Y'):
        try:
            return datetime.strptime(t, formato).date()
        except ValueError:
            continue
    raise ConciliacionError(f'No se entiende la fecha «{texto}». Usá el formato día/mes/año.')


def _columnas(encabezado):
    cols = {}
    for i, nombre in enumerate(_norm(x) for x in encabezado):
        for clave, palabras in COLUMNAS.items():
            if clave not in cols and any(p in nombre for p in palabras):
                cols[clave] = i
                break
    return cols


def leer_extracto(contenido):
    """Lee el CSV y devuelve los movimientos [{fila, fecha, descripcion, importe, referencia}]."""
    try:
        texto = contenido.decode('utf-8-sig')
    except UnicodeDecodeError:
        texto = contenido.decode('latin-1')
    lineas = [x for x in texto.splitlines() if x.strip()]
    if not lineas:
        raise ConciliacionError('El archivo está vacío.')
    muestra = '\n'.join(lineas[:15])
    separador = max((';', ',', '\t'), key=muestra.count)
    filas = list(csv.reader(io.StringIO('\n'.join(lineas)), delimiter=separador))
    inicio, cols = None, {}
    for i, fila in enumerate(filas[:15]):
        cols = _columnas(fila)
        if 'fecha' in cols and ('importe' in cols or 'credito' in cols):
            inicio = i + 1
            break
    if inicio is None:
        raise ConciliacionError('No encontramos las columnas del extracto: tiene que tener al menos «Fecha» e '
                                '«Importe» (o «Crédito» y «Débito»).')
    movimientos = []
    for n, fila in enumerate(filas[inicio:inicio + MAX_FILAS], start=inicio + 1):
        celda = lambda clave: fila[cols[clave]].strip() if clave in cols and cols[clave] < len(fila) else ''  # noqa: E731
        if not celda('fecha'):
            continue
        if 'importe' in cols:
            valor = importe(celda('importe'))
        else:
            credito, debito = importe(celda('credito')), importe(celda('debito'))
            valor = credito if credito else (-abs(debito) if debito else None)
        if valor is None:
            continue
        movimientos.append({'fila': n, 'fecha': fecha(celda('fecha')), 'descripcion': celda('descripcion')[:200],
                            'importe': valor.quantize(Decimal('0.01')), 'referencia': celda('referencia')[:60]})
    if not movimientos:
        raise ConciliacionError('El extracto no tiene movimientos.')
    return movimientos


# ---------------------------------------------------------------------------
# Propuestas
# ---------------------------------------------------------------------------

def _solo_numeros(t):
    return re.sub(r'\D', '', t or '')


def _ocupantes(e):
    return [o.usuario for o in e.unidad.ocupantes.all() if o.usuario_id]


def _menciona(e, descripcion):
    """La descripción del movimiento nombra al propietario (apellido) o a la unidad."""
    d = _norm(descripcion)
    if not d:
        return False
    for u in _ocupantes(e):
        partes = [p for p in _norm(u.name_surname).split() if len(p) > 2]
        if partes and partes[-1] in d:
            return True
    unidad = _norm(e.unidad.nombre)
    return bool(unidad) and re.search(r'(^|\W)' + re.escape(unidad) + r'(\W|$)', d) is not None


def _texto_expensa(e):
    ocup = _ocupantes(e)
    return (f'Unidad {e.unidad.nombre} · {exp.nombre_periodo(e.liquidacion.periodo)}'
            + (f' · {ocup[0].name_surname}' if ocup else ''))


def proponer(consorcio, movimientos):
    """Arma la propuesta de asociación de cada movimiento del extracto."""
    informados = list(PagoExpensa.objects.filter(expensa__liquidacion__consorcio=consorcio, estado=PagoExpensa.EN_REVISION)
                      .select_related('expensa__unidad', 'expensa__liquidacion', 'usuario'))
    registrados = set(_solo_numeros(x) for x in PagoExpensa.objects.filter(
        expensa__liquidacion__consorcio=consorcio, estado=PagoExpensa.APROBADO).exclude(nro_operacion__isnull=True)
        .values_list('nro_operacion', flat=True) if _solo_numeros(x))
    impagas = list(ExpensaUnidad.objects.filter(liquidacion__consorcio=consorcio, estado=ExpensaUnidad.PENDIENTE)
                   .exclude(liquidacion__estado=LiquidacionExpensa.BORRADOR)
                   .select_related('unidad', 'liquidacion').prefetch_related('unidad__ocupantes__usuario', 'pagos')
                   .order_by('liquidacion__periodo', 'unidad__nombre'))
    usados_pagos, usadas_exp = set(), set()
    resultado = []
    for m in movimientos:
        item = {**m, 'fecha': m['fecha'].isoformat(), 'importe': float(m['importe']),
                'tipo': 'sin_coincidencia', 'propuesta': None, 'opciones': []}
        ref = _solo_numeros(m['referencia'])
        if m['importe'] <= 0:
            item['tipo'] = 'egreso'
        elif ref and ref in registrados:
            item['tipo'] = 'ya_registrado'
        else:
            pago = next((p for p in informados if p.pk not in usados_pagos and ref and _solo_numeros(p.nro_operacion) == ref), None) \
                or next((p for p in informados if p.pk not in usados_pagos and abs(p.importe - m['importe']) <= TOLERANCIA), None)
            if pago:
                usados_pagos.add(pago.pk)
                item['tipo'] = 'pago_informado'
                item['propuesta'] = {'tipo': 'pago', 'id': pago.pk,
                                     'texto': f'Transferencia informada · {_texto_expensa(pago.expensa)}'}
            else:
                candidatas = []
                for e in impagas:
                    if e.pk in usadas_exp:
                        continue
                    a_pagar, _ = exp.importe_a_pagar(e, m['fecha'])
                    if abs(a_pagar - m['importe']) <= TOLERANCIA or abs(exp.saldo_pendiente(e) - m['importe']) <= TOLERANCIA:
                        candidatas.append(e)
                nombradas = [e for e in candidatas if _menciona(e, m['descripcion'])]
                elegida = nombradas[0] if len(nombradas) == 1 else (candidatas[0] if len(candidatas) == 1 else None)
                item['opciones'] = [{'tipo': 'expensa', 'id': e.pk, 'texto': _texto_expensa(e)} for e in candidatas]
                if elegida:
                    usadas_exp.add(elegida.pk)
                    item['tipo'] = 'expensa'
                    item['propuesta'] = {'tipo': 'expensa', 'id': elegida.pk, 'texto': _texto_expensa(elegida)}
                elif candidatas:
                    item['tipo'] = 'varias'
        if not item['opciones'] and item['tipo'] in ('sin_coincidencia', 'varias'):
            # para asociarlo a mano: todas las expensas impagas
            item['opciones'] = [{'tipo': 'expensa', 'id': e.pk, 'texto': _texto_expensa(e)} for e in impagas]
        resultado.append(item)
    return resultado


# ---------------------------------------------------------------------------
# Confirmación
# ---------------------------------------------------------------------------

@transaction.atomic
def confirmar(consorcio, admin, items):
    """items: [{tipo: 'pago', id} | {tipo: 'expensa', id, importe, fecha, referencia}]. Devuelve (cantidad, errores)."""
    from . import views
    hechos, errores, total = 0, [], Decimal(0)
    for it in items or []:
        try:
            if it.get('tipo') == 'pago':
                pago = PagoExpensa.objects.filter(pk=it.get('id'), expensa__liquidacion__consorcio=consorcio,
                                                  estado=PagoExpensa.EN_REVISION).first()
                if pago is None:
                    raise ConciliacionError('Una de las transferencias ya fue revisada.')
                exp.revisar_pago(pago, admin, True)
                total += pago.importe
            elif it.get('tipo') == 'expensa':
                e = ExpensaUnidad.objects.select_for_update().filter(
                    pk=it.get('id'), liquidacion__consorcio=consorcio).select_related('liquidacion', 'unidad').first()
                if e is None or e.estado == ExpensaUnidad.PAGADA:
                    raise ConciliacionError('Una de las expensas ya está pagada.')
                monto = importe(it.get('importe'))
                if monto is None or monto <= 0:
                    raise ConciliacionError('El importe tiene que ser mayor a cero.')
                cuando = fecha(it.get('fecha')) if it.get('fecha') else timezone.localdate()
                if cuando > timezone.localdate():
                    cuando = timezone.localdate()
                _, recargo = exp.importe_a_pagar(e, cuando)
                ocup = _ocupantes(e)
                PagoExpensa.objects.create(
                    expensa=e, usuario=ocup[0] if ocup else None, importe=monto, recargo=min(recargo, monto),
                    medio=PagoExpensa.TRANSFERENCIA, estado=PagoExpensa.APROBADO, fecha_pago=cuando,
                    nro_operacion=(str(it.get('referencia') or '').strip() or 'Extracto bancario')[:60],
                    revisado_por=admin, revisado_en=timezone.now())
                exp._actualizar_estado(e)
                total += monto
                periodo = exp.nombre_periodo(e.liquidacion.periodo).lower()
                for u in ocup:
                    exp.notificar(u, f'Registramos tu pago de {periodo}',
                                  f'Unidad {e.unidad.nombre}: $ {exp.pesos_ar(monto)}, según el extracto del banco.',
                                  tipo='pago', link='/app/expensas', consorcio=consorcio)
            else:
                continue
            hechos += 1
        except (ConciliacionError, exp.ExpensaError) as err:
            errores.append(str(err))
    if hechos:
        views._registrar_historial(consorcio, HistorialConsorcio.PAGO,
                                   f'Se concilió el extracto bancario: {hechos} pago{"s" if hechos != 1 else ""} '
                                   f'por $ {exp.pesos_ar(total)}.', admin)
    return hechos, errores
