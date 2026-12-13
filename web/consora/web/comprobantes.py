"""
Lectura de comprobantes de pago (transferencias, Mercado Pago, depósitos...).

Saca el texto del archivo (PDF con texto o imagen con OCR) y busca los datos típicos de un
comprobante argentino: fecha, monto, número de operación, CBU/CVU, alias, CUIT, titular,
banco y medio de pago. Lo que no encuentra queda vacío para que el usuario lo complete.

No completa a qué deuda corresponde ni el proveedor: eso lo elige quien carga el pago.
"""
import io
import re
import unicodedata
from datetime import date
from decimal import Decimal, InvalidOperation

MEDIOS_PAGO = [
    ('transferencia', 'Transferencia bancaria'),
    ('mercado_pago', 'Mercado Pago / billetera virtual'),
    ('deposito', 'Depósito'),
    ('efectivo', 'Efectivo'),
    ('cheque', 'Cheque / e-cheq'),
    ('debito', 'Débito automático'),
    ('tarjeta', 'Tarjeta'),
    ('otro', 'Otro'),
]

BANCOS = [
    'Mercado Pago', 'Banco Nación', 'Banco Provincia', 'Banco Ciudad', 'Galicia', 'Santander', 'BBVA', 'Macro',
    'ICBC', 'HSBC', 'Credicoop', 'Supervielle', 'Patagonia', 'Comafi', 'Hipotecario', 'Itaú', 'Brubank', 'Ualá',
    'Naranja X', 'Personal Pay', 'Lemon', 'Prex', 'Cuenta DNI', 'MODO', 'Banco del Sol', 'Bancor', 'Banco Santa Fe',
    'Banco Entre Ríos', 'Banco San Juan', 'Banco de Córdoba', 'Openbank', 'Reba',
]

MESES = {
    'enero': 1, 'febrero': 2, 'marzo': 3, 'abril': 4, 'mayo': 5, 'junio': 6, 'julio': 7, 'agosto': 8,
    'septiembre': 9, 'setiembre': 9, 'octubre': 10, 'noviembre': 11, 'diciembre': 12,
    'ene': 1, 'feb': 2, 'mar': 3, 'abr': 4, 'may': 5, 'jun': 6, 'jul': 7, 'ago': 8, 'sep': 9, 'set': 9,
    'oct': 10, 'nov': 11, 'dic': 12,
}

EXTENSIONES_IMAGEN = ('.png', '.jpg', '.jpeg', '.webp', '.bmp')


class ComprobanteIlegible(Exception):
    """No se pudo sacar texto del archivo."""


# ----------------------------------------------------------------------------- texto del archivo

def extraer_texto(archivo):
    """Texto del comprobante. `archivo` es un UploadedFile de Django."""
    nombre = (archivo.name or '').lower()
    datos = archivo.read()
    archivo.seek(0)
    if nombre.endswith('.pdf') or datos[:5] == b'%PDF-':
        texto = _texto_pdf(datos)
        if texto.strip():
            return texto
        raise ComprobanteIlegible('El PDF no tiene texto (parece escaneado). Probá subir una captura o foto.')
    if nombre.endswith(EXTENSIONES_IMAGEN) or (archivo.content_type or '').startswith('image/'):
        return _texto_imagen(datos)
    raise ComprobanteIlegible('Subí el comprobante en PDF o como imagen (JPG o PNG).')


def _texto_pdf(datos):
    from pypdf import PdfReader
    try:
        lector = PdfReader(io.BytesIO(datos))
        return '\n'.join((pagina.extract_text() or '') for pagina in lector.pages[:3])
    except Exception as e:  # PDF dañado o protegido
        raise ComprobanteIlegible('No se pudo leer el PDF.') from e


_ocr = None


def _texto_imagen(datos):
    """OCR de la imagen, armando las líneas de arriba hacia abajo y de izquierda a derecha."""
    global _ocr
    try:
        import cv2
        import numpy as np
        from rapidocr_onnxruntime import RapidOCR
    except ImportError as e:
        raise ComprobanteIlegible('La lectura de imágenes no está instalada. Subí el comprobante en PDF.') from e
    imagen = cv2.imdecode(np.frombuffer(datos, np.uint8), cv2.IMREAD_COLOR)
    if imagen is None:
        raise ComprobanteIlegible('No se pudo abrir la imagen.')
    if _ocr is None:
        _ocr = RapidOCR()
    resultado, _ = _ocr(imagen)
    if not resultado:
        raise ComprobanteIlegible('No se encontró texto en la imagen.')
    # Cada resultado: [caja (4 puntos), texto, confianza]. Se agrupan en renglones por altura.
    cajas = sorted(((min(p[1] for p in c), min(p[0] for p in c), max(p[1] for p in c) - min(p[1] for p in c), t)
                    for c, t, _conf in resultado))
    renglones, actual, base = [], [], None
    for y, x, alto, t in cajas:
        if base is not None and y - base > max(alto * 0.6, 8):
            renglones.append(actual)
            actual = []
        if not actual:
            base = y
        actual.append((x, t))
    if actual:
        renglones.append(actual)
    return '\n'.join(' '.join(t for _x, t in sorted(r)) for r in renglones)


# ----------------------------------------------------------------------------- análisis del texto

def _sin_tildes(t):
    return ''.join(c for c in unicodedata.normalize('NFD', t) if unicodedata.category(c) != 'Mn')


def _monto(texto_numero):
    """'$ 38.900,50' / '38900.50' / '38.900' -> Decimal."""
    t = re.sub(r'[^\d.,]', '', texto_numero)
    if not t:
        return None
    if ',' in t and '.' in t:
        t = t.replace('.', '').replace(',', '.') if t.rfind(',') > t.rfind('.') else t.replace(',', '')
    elif ',' in t:
        partes = t.split(',')
        t = t.replace(',', '.') if len(partes[-1]) in (1, 2) else t.replace(',', '')
    elif t.count('.') >= 1:
        partes = t.split('.')
        if len(partes[-1]) == 3:  # 38.900 -> miles
            t = t.replace('.', '')
    try:
        valor = Decimal(t)
    except InvalidOperation:
        return None
    return valor if valor > 0 else None


def _buscar_monto(texto, plano):
    etiquetas = r'(monto|importe|total|transferiste|pagaste|enviaste|valor|depositaste|abonaste)'
    # 1) Un monto en la misma línea o la siguiente a una etiqueta
    lineas = texto.splitlines()
    for i, linea in enumerate(lineas):
        if re.search(etiquetas, _sin_tildes(linea).lower()):
            for candidata in (linea, lineas[i + 1] if i + 1 < len(lineas) else ''):
                m = re.search(r'\$\s?([\d.,]+)|([\d]{1,3}(?:\.\d{3})+(?:,\d{1,2})?|\d+,\d{2})', candidata)
                if m:
                    valor = _monto(m.group(1) or m.group(2))
                    if valor:
                        return valor
    # 2) Si no, el mayor importe con signo $
    montos = [_monto(m) for m in re.findall(r'\$\s?([\d.,]+)', texto)]
    montos = [m for m in montos if m]
    return max(montos) if montos else None


def _buscar_fecha(plano):
    m = re.search(r'\b(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{2,4})\b', plano)
    if m:
        d, mes, a = int(m.group(1)), int(m.group(2)), int(m.group(3))
        a += 2000 if a < 100 else 0
        try:
            return date(a, mes, d)
        except ValueError:
            pass
    m = re.search(r'\b(\d{1,2})\s*(?:de\s+)?([a-z]{3,10})\.?\s*(?:de\s+|del\s+)?(\d{4})\b', plano)
    if m and m.group(2) in MESES:
        try:
            return date(int(m.group(3)), MESES[m.group(2)], int(m.group(1)))
        except ValueError:
            pass
    m = re.search(r'\b(\d{4})-(\d{2})-(\d{2})\b', plano)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            pass
    return None


def _buscar_cbu(texto):
    """CBU/CVU (22 dígitos). Si hay dos (origen y destino), prefiere el que está cerca de 'destino'/'para'."""
    candidatos = []
    for linea in texto.splitlines():
        for m in re.finditer(r'(?<!\d)(\d[\d\s-]{20,30}\d)(?!\d)', linea):
            digitos = re.sub(r'\D', '', m.group(1))
            if len(digitos) == 22:
                candidatos.append((linea, digitos))
    if not candidatos:
        return None
    for linea, digitos in candidatos:
        if re.search(r'destin|para|benefic|receptor|acredit', _sin_tildes(linea).lower()):
            return digitos
    return candidatos[-1][1] if len(candidatos) > 1 else candidatos[0][1]


def _valor_de_etiqueta(texto, etiquetas, valido=None):
    """
    Lo que sigue a una etiqueta ('Titular: Juan Pérez') o, si está sola, alguna de las líneas de abajo.
    Las etiquetas van de la más específica a la más general; `valido` descarta valores que no sirven.
    """
    valido = valido or (lambda v: True)
    lineas = [l.strip() for l in texto.splitlines()]
    for etiqueta in etiquetas:
        for i, linea in enumerate(lineas):
            m = re.match(rf'^\s*{etiqueta}\b\s*[:\-]?\s*(.*)$', _sin_tildes(linea).lower())
            if not m:
                continue
            resto = linea[len(linea) - len(m.group(1)):].strip() if m.group(1) else ''
            for candidato in [resto] + lineas[i + 1:i + 3]:
                if candidato and valido(candidato):
                    return candidato
    return None


def _buscar_operacion(texto):
    etiquetas = [
        r'n(?:ro|°|º|o)?\.?\s*de\s+operacion', r'numero\s+de\s+operacion', r'operacion\s+n(?:ro|°|º)?\.?',
        r'n(?:ro|°|º)?\.?\s*de\s+comprobante', r'numero\s+de\s+comprobante', r'comprobante\s+n(?:ro|°|º)?\.?',
        r'id\s+de\s+(?:la\s+)?(?:transaccion|operacion)', r'n(?:ro|°|º)?\.?\s*de\s+transaccion',
        r'n(?:ro|°|º)\.?\s*de\s+transferencia', r'codigo\s+de\s+(?:operacion|identificacion|referencia)',
        r'nro\.?\s*de\s+control', r'referencia', r'id\s+coelsa',
    ]

    def codigo(v):
        m = re.search(r'[A-Za-z0-9][A-Za-z0-9\-/]{3,}', v.replace(' ', ''))
        return m.group(0) if m and len(re.sub(r'\D', '', m.group(0))) >= 4 else None

    valor = _valor_de_etiqueta(texto, etiquetas, codigo)
    if valor:
        return codigo(valor)[:50]
    m = re.search(r'(?:operacion|comprobante|transaccion)\D{0,40}(\d{6,})', _sin_tildes(texto).lower())
    return m.group(1)[:50] if m else None


def _buscar_titular(texto):
    valor = _valor_de_etiqueta(texto, [
        r'destinatario', r'beneficiario', r'titular(?:\s+de\s+la\s+cuenta)?\s+destino', r'nombre\s+del\s+destinatario',
        r'le\s+transferiste\s+a', r'a\s+nombre\s+de', r'para', r'titular(?:\s+de\s+la\s+cuenta)?',
    ], lambda v: re.search(r'[A-Za-zÁÉÍÓÚÑáéíóúñ]{3,}', v) and not re.match(r'(?i)\s*(cuit|cuil|cbu|cvu|dni)', v))
    if not valor:
        return None
    valor = re.split(r'\s{2,}|\b(?:CUIT|CUIL|CBU|CVU|DNI)\b', valor)[0].strip(' :-')
    return valor[:150] if re.search(r'[A-Za-zÁÉÍÓÚÑáéíóúñ]{3,}', valor) else None


def _buscar_banco(texto, plano):
    valor = _valor_de_etiqueta(texto, [r'banco\s+destino', r'entidad\s+destino', r'banco\s+receptor', r'entidad'],
                               lambda v: not re.fullmatch(r'[\d\s:-]+', v))
    if valor:
        return valor[:100]
    for banco in BANCOS:
        if _sin_tildes(banco).lower() in plano:
            return banco
    return None


def _buscar_medio(plano):
    if 'mercado pago' in plano or 'mercadopago' in plano or 'billetera' in plano:
        return 'mercado_pago'
    if 'transferencia' in plano or 'transferiste' in plano or 'cvu' in plano or 'cbu' in plano:
        return 'transferencia'
    if 'deposito' in plano:
        return 'deposito'
    if 'cheque' in plano or 'echeq' in plano:
        return 'cheque'
    if 'debito automatico' in plano:
        return 'debito'
    if 'tarjeta' in plano:
        return 'tarjeta'
    if 'efectivo' in plano:
        return 'efectivo'
    return None


def analizar(texto):
    """Diccionario con los datos encontrados (los que no aparecen quedan en None)."""
    plano = _sin_tildes(texto).lower()
    alias = re.search(r'\balias\b\s*[:\-]?\s*([a-z0-9]+(?:\.[a-z0-9]+){1,3})', plano)
    if not alias:
        alias = re.search(r'\b([a-z0-9]{2,}\.[a-z0-9]{2,}\.[a-z0-9]{2,})\b', plano)
        if alias and re.search(r'\.(com|ar|net|org)\b', alias.group(1)):
            alias = None
    cuits = re.findall(r'\b(\d{2})-?(\d{8})-?(\d)\b', texto)
    monto = _buscar_monto(texto, plano)
    fecha = _buscar_fecha(plano)
    return {
        'fecha': fecha.isoformat() if fecha else None,
        'importe': str(monto) if monto is not None else None,
        'nro_comprobante': _buscar_operacion(texto),
        'cbu_cvu': _buscar_cbu(texto),
        'alias': alias.group(1).upper() if alias else None,
        # Si hay dos CUIT (origen y destino), el destino suele ir último
        'cuit': '-'.join(cuits[-1]) if cuits else None,
        'titular': _buscar_titular(texto),
        'banco': _buscar_banco(texto, plano),
        'medio_pago': _buscar_medio(plano),
    }


def leer_comprobante(archivo):
    """Texto + datos encontrados. Lanza ComprobanteIlegible si no se puede leer."""
    texto = extraer_texto(archivo)
    return analizar(texto)


# ----------------------------------------------------------------------------- datos del formulario

def datos_pago(datos):
    """
    Limpia los datos del pago que vienen del formulario (todos opcionales).
    Devuelve (campos, errores): campos listos para guardar en Factura.
    """
    errores = []

    def texto(clave, largo):
        valor = (datos.get(clave) or '').strip()
        return valor[:largo] or None

    medio = texto('medio_pago', 20)
    if medio and medio not in dict(MEDIOS_PAGO):
        errores.append('El medio de pago no es válido.')
        medio = None
    cbu = re.sub(r'\D', '', datos.get('cbu_cvu') or '') or None
    if cbu and len(cbu) != 22:
        errores.append('El CBU/CVU tiene que tener 22 números.')
    cuit = re.sub(r'\D', '', datos.get('cuit') or '') or None
    if cuit:
        if len(cuit) != 11:
            errores.append('El CUIT/CUIL tiene que tener 11 números.')
        else:
            cuit = f'{cuit[:2]}-{cuit[2:10]}-{cuit[10]}'
    alias = texto('alias', 60)
    return {
        'medio_pago': medio,
        'cbu_cvu': cbu,
        'alias': alias.upper() if alias else None,
        'cuit': cuit,
        'titular': texto('titular', 150),
        'banco': texto('banco', 100),
        'observaciones': texto('observaciones', 1000),
    }, errores
