"""Mails de CONSORA con diseño: el mismo texto de siempre se manda también en HTML, con el encabezado de la marca,
los enlaces como botones y un pie. Los programas de correo que no muestran HTML ven el texto plano."""
import re
from html import escape

from django.conf import settings
from django.core.mail import EmailMultiAlternatives

URL = re.compile(r'https?://[^\s<>"]+[^\s<>".,;:)]')
AZUL, AZUL_OSCURO, CELESTE = '#2563eb', '#1d4ed8', '#0ea5e9'
FUENTE = "'Segoe UI', Roboto, Helvetica, Arial, sans-serif"


def _sitio():
    return getattr(settings, 'SITIO_URL', '').rstrip('/')


def _etiqueta(url):
    if 'completar' in url:
        return 'Completar mis datos'
    if 'cambio-propietario' in url:
        return 'Confirmar o rechazar'
    if 'propietario' in url:
        return 'Crear mi cuenta'
    if '/login' in url:
        return 'Ingresar a CONSORA'
    if 'reclamo=' in url:
        return 'Ver el reclamo'
    return 'Ver en CONSORA'


def _boton(url):
    return (f'<table role="presentation" cellpadding="0" cellspacing="0" border="0" style="margin:8px 0 20px">'
            f'<tr><td bgcolor="{AZUL}" style="border-radius:10px;background:linear-gradient(135deg,{AZUL_OSCURO},{AZUL} 55%,{CELESTE})">'
            f'<a href="{escape(url)}" target="_blank" style="display:inline-block;padding:13px 26px;font-family:{FUENTE};'
            f'font-size:15px;font-weight:600;color:#ffffff;text-decoration:none;border-radius:10px">{_etiqueta(url)}</a>'
            f'</td></tr></table>'
            f'<p style="margin:0 0 20px;font-size:12px;line-height:18px;color:#94a3b8">Si el botón no funciona, copiá este enlace en el navegador:<br>'
            f'<a href="{escape(url)}" style="color:{AZUL};word-break:break-all">{escape(url)}</a></p>')


def _enlaces(texto):
    """Escapa el texto y convierte las direcciones en enlaces."""
    partes, ultimo = [], 0
    for m in URL.finditer(texto):
        partes.append(escape(texto[ultimo:m.start()]))
        partes.append(f'<a href="{escape(m.group())}" style="color:{AZUL}">{escape(m.group())}</a>')
        ultimo = m.end()
    partes.append(escape(texto[ultimo:]))
    return ''.join(partes).replace('\n', '<br>')


def _parrafo(html, estilo=''):
    return f'<p style="margin:0 0 16px;font-size:15px;line-height:24px;color:#334155;{estilo}">{html}</p>'


FILA_FICHA = re.compile(r'^([^:\n]{2,22}): (.+)$')


def _ficha(p):
    """Tres o más renglones «Dato: valor» seguidos (por ejemplo, los datos de un reclamo) se muestran como ficha."""
    lineas = p.split('\n')
    filas = [FILA_FICHA.match(x) for x in lineas]
    if len(lineas) < 3 or not all(filas) or any('://' in m.group(1) for m in filas):
        return None
    html = []
    for m in filas:
        dato, valor = m.group(1), m.group(2)
        if dato == 'Prioridad' and valor == 'Alta':
            valor_html = ('<span style="display:inline-block;padding:2px 10px;border-radius:999px;background:#fee2e2;'
                          'color:#b91c1c;font-weight:700;font-size:13px">Alta</span>')
        elif dato in ('Teléfono', 'Email'):
            destino = ('tel:' + re.sub(r'[^\d+]', '', valor)) if dato == 'Teléfono' else 'mailto:' + valor
            valor_html = f'<a href="{escape(destino)}" style="color:{AZUL};font-weight:600;text-decoration:none">{escape(valor)}</a>'
        else:
            valor_html = f'<b style="color:#0f172a;font-weight:600">{_enlaces(valor)}</b>'
        html.append(f'<tr><td style="padding:7px 12px 7px 0;font-size:13px;color:#64748b;white-space:nowrap;vertical-align:top;'
                    f'border-bottom:1px solid #e2e8f0">{escape(dato)}</td>'
                    f'<td style="padding:7px 0;font-size:14px;line-height:21px;color:#0f172a;border-bottom:1px solid #e2e8f0">{valor_html}</td></tr>')
    return (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" '
            f'style="margin:0 0 18px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:12px;padding:6px 16px">'
            f'{"".join(html)}</table>')


def _cuerpo(texto):
    bloques, pie = [], ''
    for p in (b.strip() for b in texto.replace('\r\n', '\n').split('\n\n')):
        if not p:
            continue
        if p.startswith('Este es un aviso automático'):
            pie = escape(p)
            continue
        if p == 'El equipo de CONSORA':
            bloques.append(_parrafo('El equipo de <b style="color:#0f172a">CONSORA</b>', 'margin-top:8px'))
            continue
        if re.fullmatch(r'Hola(, [^\n]+)?:', p):
            bloques.append(_parrafo(escape(p), 'font-size:17px;font-weight:600;color:#0f172a'))
            continue
        ficha = _ficha(p)
        if ficha:
            bloques.append(ficha)
            continue
        m = URL.search(p)
        if m and m.end() == len(p) and '\n' not in p:
            antes = re.sub(r'(\s+en|:)?\s*$', '', p[:m.start()]).strip()
            if antes:
                bloques.append(_parrafo(escape(antes) + ('' if antes[-1] in '.!?' else '.')))
            bloques.append(_boton(m.group()))
            continue
        bloques.append(_parrafo(_enlaces(p)))
    return ''.join(bloques), pie


def html_de(asunto, texto):
    titulo = re.sub(r'^CONSORA\s*·\s*', '', asunto)
    cuerpo, pie = _cuerpo(texto)
    sitio = _sitio()
    logo = f'{sitio}/static/img/logos/logo_icono.png'
    pie = pie or 'Este es un mail automático de CONSORA. No respondas este mensaje.'
    return f'''<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(titulo)}</title></head>
<body style="margin:0;padding:0;background:#f1f5f9">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="#f1f5f9" style="background:#f1f5f9">
<tr><td align="center" style="padding:32px 12px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:580px;font-family:{FUENTE}">
<tr><td bgcolor="{AZUL}" style="border-radius:16px 16px 0 0;padding:26px 32px;background:linear-gradient(135deg,{AZUL_OSCURO} 0%,{AZUL} 55%,{CELESTE} 100%)">
<table role="presentation" cellpadding="0" cellspacing="0" border="0"><tr>
<td style="background:#ffffff;border-radius:12px;padding:6px;line-height:0"><img src="{escape(logo)}" width="34" height="37" alt="" style="display:block;border:0"></td>
<td style="padding-left:12px;font-size:22px;font-weight:700;letter-spacing:1px;color:#ffffff">CONSORA</td>
</tr></table>
<div style="margin-top:18px;font-size:20px;line-height:28px;font-weight:600;color:#ffffff">{escape(titulo)}</div>
</td></tr>
<tr><td bgcolor="#ffffff" style="background:#ffffff;padding:30px 32px 14px;border-radius:0 0 16px 16px;border:1px solid #e2e8f0;border-top:0">
{cuerpo}
</td></tr>
<tr><td style="padding:20px 32px;text-align:center;font-size:12px;line-height:18px;color:#94a3b8">
{pie}<br><a href="{escape(sitio)}" style="color:#64748b;text-decoration:none">CONSORA · Gestión de consorcios</a>
</td></tr>
</table></td></tr></table></body></html>'''


def mandar(destino, asunto, texto):
    """Manda el mail en texto y en HTML. Las excepciones las maneja quien llama."""
    m = EmailMultiAlternatives(asunto, texto, None, [destino])
    m.attach_alternative(html_de(asunto, texto), 'text/html')
    return m.send()
