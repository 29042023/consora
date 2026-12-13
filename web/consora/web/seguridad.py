"""
Seguridad de CONSORA:
- Los documentos subidos (facturas, contratos, títulos, actas, archivos del chat...) no se entregan
  por un enlace público: pasan por la vista `archivo`, que exige sesión y revisa que el usuario
  tenga relación con ese documento.
- Límite de intentos de inicio de sesión, para frenar a quien prueba contraseñas.
"""
import mimetypes
import os
import posixpath

from django.core.cache import cache
from django.core.files.storage import default_storage
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import redirect

from .models import (
    ContratoProveedor, DocReunion, DocumentoConsorcio, DocVotacion, Factura, HistorialDoc, MensajeChat,
    MovimientoFondoReserva, PagoExpensa, SolicitudAdministrador, TituloAdministrador, VotacionContrato,
)

# Tipos que el navegador puede mostrar sin riesgo; el resto se descarga
TIPOS_EN_LINEA = {'.pdf', '.jpg', '.jpeg', '.png', '.gif', '.webp'}

# ---------------------------------------------------------------------------
# Documentos protegidos
# ---------------------------------------------------------------------------


def ruta_segura(ruta):
    """Normaliza la ruta pedida y descarta las que intentan salir de la carpeta de documentos."""
    ruta = posixpath.normpath((ruta or '').replace('\\', '/')).lstrip('/')
    if not ruta.startswith('docs/') or '..' in ruta.split('/'):
        return None
    return ruta


def puede_ver_archivo(usuario, ruta):
    """True si el usuario tiene relación con el documento guardado en `ruta`."""
    # Import diferido: views importa este módulo
    from .views import PROPIETARIO, _consorcios_del_usuario, _reuniones_visibles

    rol = usuario.rol.rol
    mis_consorcios = _consorcios_del_usuario(usuario)

    # Certificado de una solicitud de alta de administración: el administrador del sistema que la revisa
    if rol == 'Administrador del sistema' and SolicitudAdministrador.objects.filter(certificado=ruta).exists():
        return True

    # Archivos enviados por chat: los ven los miembros de esa conversación
    if MensajeChat.objects.filter(archivo=ruta, chat__miembros__usuario=usuario).exists():
        return True

    # Facturas: la gente del consorcio, quien la cargó y el proveedor del contrato
    if Factura.objects.filter(archivo=ruta).filter(
            Q(consorcio__in=mis_consorcios) | Q(usuario=usuario) | Q(deuda__contrato__proveedor=usuario)).exists():
        return True

    # Contrato firmado: la gente del consorcio y el proveedor
    if ContratoProveedor.objects.filter(contrato_pdf=ruta).filter(
            Q(consorcio__in=mis_consorcios) | Q(proveedor=usuario)).exists():
        return True

    # Propuesta de un proveedor en una votación: el consorcio y el propio proveedor
    if VotacionContrato.objects.filter(propuesta_pdf=ruta).filter(
            Q(votacion__consorcio__in=mis_consorcios) | Q(proveedor=usuario)).exists():
        return True

    # Documentos de una votación: el consorcio y los proveedores invitados a cotizar
    if DocVotacion.objects.filter(doc=ruta).filter(
            Q(votacion__consorcio__in=mis_consorcios) | Q(votacion__propuestas__proveedor=usuario)).exists():
        return True

    # Documentos de una reunión: quienes pueden ver esa reunión
    if DocReunion.objects.filter(doc=ruta, reunion__in=_reuniones_visibles(usuario)).exists():
        return True

    # Comprobante de pago de una expensa: quien pagó, los ocupantes de esa unidad y la administración del consorcio
    pagos = Q(usuario=usuario) | Q(expensa__unidad__ocupantes__usuario=usuario)
    if rol != PROPIETARIO:
        pagos |= Q(expensa__liquidacion__consorcio__in=mis_consorcios)
    if PagoExpensa.objects.filter(comprobante=ruta).filter(pagos).exists():
        return True

    # Comprobante de un uso del fondo de reserva: todos los del consorcio (es plata de los propietarios)
    if MovimientoFondoReserva.objects.filter(comprobante=ruta, consorcio__in=mis_consorcios).exists():
        return True

    # Documentación del consorcio: los propietarios solo ven lo que está marcado como visible
    docs = DocumentoConsorcio.objects.filter(archivo=ruta, consorcio__in=mis_consorcios)
    if rol == PROPIETARIO:
        docs = docs.filter(visible_propietarios=True)
    if docs.exists():
        return True

    # Título del administrador: él mismo, sus asistentes, los propietarios (lo ven en su perfil)
    # y la administración del sistema
    titulo = TituloAdministrador.objects.filter(titulo=ruta).select_related('usuario').first()
    if titulo:
        asistente = getattr(usuario, 'asistente', None)
        return (titulo.usuario_id == usuario.pk or rol in (PROPIETARIO, 'Administrador del sistema')
                or (asistente is not None and asistente.admin_id == titulo.usuario_id))

    # Documentos del historial: quien lo generó y el usuario involucrado
    if HistorialDoc.objects.filter(doc=ruta).filter(
            Q(historial__usuario=usuario) | Q(historial__usuario_involucrado=usuario)).exists():
        return True

    # Cualquier otro archivo de docs/: solo la administración del sistema
    return rol == 'Administrador del sistema'


def archivo(request, ruta):
    """Entrega un documento solo a quien tiene permiso. Si no lo tiene, responde como si no existiera."""
    from .views import _get_logged_usuario

    usuario = _get_logged_usuario(request)
    if usuario is None:
        return redirect(f"/login/?next=/archivos/{ruta}")

    ruta = ruta_segura(ruta)
    if ruta is None or not puede_ver_archivo(usuario, ruta) or not default_storage.exists(ruta):
        raise Http404('Archivo no disponible')

    extension = os.path.splitext(ruta)[1].lower()
    en_linea = extension in TIPOS_EN_LINEA
    tipo = mimetypes.guess_type(ruta)[0] if en_linea else 'application/octet-stream'
    respuesta = FileResponse(default_storage.open(ruta, 'rb'), content_type=tipo or 'application/octet-stream',
                             as_attachment=not en_linea, filename=os.path.basename(ruta))
    # Que no quede guardado en cachés compartidas ni se interprete como otro tipo de archivo
    respuesta['Cache-Control'] = 'private, no-store'
    respuesta['X-Content-Type-Options'] = 'nosniff'
    return respuesta


# ---------------------------------------------------------------------------
# Límite de intentos de inicio de sesión
# ---------------------------------------------------------------------------

MAX_INTENTOS = 5
BLOQUEO_SEGUNDOS = 15 * 60


def _ip(request):
    reenviada = request.META.get('HTTP_X_FORWARDED_FOR', '')
    return (reenviada.split(',')[0].strip() if reenviada else request.META.get('REMOTE_ADDR', '')) or 'desconocida'


def _clave(request, email):
    return f"login-intentos:{_ip(request)}:{(email or '').strip().lower()}"


def login_bloqueado(request, email):
    """True si desde esta conexión se equivocaron demasiadas veces con ese mail."""
    return cache.get(_clave(request, email), 0) >= MAX_INTENTOS


def registrar_fallo(request, email):
    clave = _clave(request, email)
    cache.set(clave, cache.get(clave, 0) + 1, BLOQUEO_SEGUNDOS)


def limpiar_intentos(request, email):
    cache.delete(_clave(request, email))


MENSAJE_BLOQUEO = 'Demasiados intentos fallidos. Esperá 15 minutos y volvé a probar.'
