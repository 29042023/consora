"""
Estado de los servicios de los que depende CONSORA.

- Base de datos caída: en lugar de un error 500 se muestra una pantalla con un edificio en refacción
  (o, para /api/, una respuesta 503 que el frontend en React muestra igual).
- Google caído: se puede seguir entrando con email y contraseña, y adentro aparece un aviso de que
  Meet y Google Calendar pueden no funcionar.
- Mercado Pago caído: al pagar aparece un cartel que ofrece pagar por transferencia o esperar a que
  vuelva, y la opción de Mercado Pago queda deshabilitada.

Para mostrarlo en una demostración sin romper nada se puede simular con variables de entorno:
SIMULAR_BASE_CAIDA=1, SIMULAR_GOOGLE_CAIDO=1 o SIMULAR_MP_CAIDO=1 (en el .env, y reiniciar el servidor).
"""
import logging
import os
import sys
import urllib.error
import urllib.request

from django.core.cache import cache
from django.db import DatabaseError, InterfaceError, OperationalError
from django.http import HttpResponse, JsonResponse
from django.template.loader import render_to_string
from django.utils.functional import SimpleLazyObject

logger = logging.getLogger(__name__)

MENSAJE_BASE_CAIDA = 'No pudimos conectarnos con la base de datos. Estamos trabajando para solucionarlo; probá de nuevo en unos minutos.'


def _simular(nombre):
    return os.environ.get(nombre, '').strip().lower() in ('1', 'true', 'si', 'sí')


# ---------------------------------------------------------------------------
# Base de datos
# ---------------------------------------------------------------------------

def _es_error_de_conexion(exc):
    """Errores de la base que indican que no responde (no los de datos mal cargados)."""
    return isinstance(exc, (OperationalError, InterfaceError)) or (
        isinstance(exc, DatabaseError) and 'connect' in str(exc).lower())


def respuesta_base_caida(request):
    """Pantalla de mantenimiento. No usa la base ni procesadores de contexto (que podrían tocarla)."""
    if request.path.startswith('/api/'):
        return JsonResponse({'errores': [MENSAJE_BASE_CAIDA], 'codigo': 'base_caida'}, status=503)
    html = render_to_string('base_caida.html', {'mensaje': MENSAJE_BASE_CAIDA})
    respuesta = HttpResponse(html, status=503)
    respuesta['Retry-After'] = '120'
    respuesta['Cache-Control'] = 'no-store'
    return respuesta


class BaseCaidaMiddleware:
    """Si la base no responde mientras se arma una página, muestra la pantalla de mantenimiento."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if _simular('SIMULAR_BASE_CAIDA') and not request.path.startswith(('/static/', '/media/')):
            return respuesta_base_caida(request)
        return self.get_response(request)

    def process_exception(self, request, exception):
        if _es_error_de_conexion(exception):
            logger.error('La base de datos no responde: %s', exception)
            return respuesta_base_caida(request)
        return None


def error_500(request):
    """Página de error del sitio: si el problema fue la base, la de mantenimiento."""
    exc = sys.exc_info()[1]
    if exc is not None and _es_error_de_conexion(exc):
        return respuesta_base_caida(request)
    if request.path.startswith('/api/'):
        return JsonResponse({'errores': ['Ocurrió un error inesperado. Probá de nuevo.']}, status=500)
    return HttpResponse(render_to_string('error_500.html'), status=500)


# ---------------------------------------------------------------------------
# Google
# ---------------------------------------------------------------------------

CLAVE_GOOGLE = 'estado:google_caido'


def google_caido():
    """True si Google no responde. Se revisa como mucho cada 2 minutos (queda en caché)."""
    if _simular('SIMULAR_GOOGLE_CAIDO'):
        return True
    caido = cache.get(CLAVE_GOOGLE)
    if caido is None:
        try:
            with urllib.request.urlopen('https://www.googleapis.com/generate_204', timeout=2) as r:
                caido = r.status >= 500
        except Exception:  # noqa: BLE001 - sin conexión, DNS, tiempo agotado...
            caido = True
        cache.set(CLAVE_GOOGLE, caido, 120)
    return caido


def marcar_google_caido():
    """Lo llaman las funciones de Google cuando una llamada falla por conexión."""
    cache.set(CLAVE_GOOGLE, True, 120)


def es_falla_de_conexion(exc):
    """¿El error de Google es porque el servicio no responde (y no por un permiso o un dato)?"""
    nombre = type(exc).__name__.lower()
    if any(p in nombre for p in ('connection', 'timeout', 'transport', 'servernotfound')):
        return True
    estado = getattr(getattr(exc, 'resp', None), 'status', None)
    return isinstance(estado, int) and estado >= 500


# ---------------------------------------------------------------------------
# Mercado Pago
# ---------------------------------------------------------------------------

CLAVE_MP = 'estado:mercadopago_caido'


def mercadopago_caido():
    """True si la API de Mercado Pago no responde. Se revisa como mucho cada 2 minutos (queda en caché)."""
    if _simular('SIMULAR_MP_CAIDO'):
        return True
    caido = cache.get(CLAVE_MP)
    if caido is None:
        try:
            with urllib.request.urlopen('https://api.mercadopago.com/', timeout=2) as r:
                caido = r.status >= 500
        except urllib.error.HTTPError as e:  # responde, aunque sea con 404: está en línea
            caido = e.code >= 500
        except Exception:  # noqa: BLE001 - sin conexión, DNS, tiempo agotado...
            caido = True
        cache.set(CLAVE_MP, caido, 120)
    return caido


def marcar_mercadopago_caido():
    """Lo llama mercadopago.py cuando no se pudo conectar o la API respondió con un error 5xx."""
    cache.set(CLAVE_MP, True, 120)


def _usuario_sesion(request):
    """Usuario con la sesión iniciada en la web (o None), para el encabezado de las páginas públicas."""
    pk = request.session.get('usuario_id') if hasattr(request, 'session') else None
    if not pk:
        return None
    from web.models import Usuario
    u = Usuario.objects.select_related('estado_cuenta').filter(pk=pk).first()
    if u is None or (u.estado_cuenta and u.estado_cuenta.estado != 'Activa'):
        return None
    return u


def contexto(request):
    """Procesador de contexto: `google_caido`, `mp_caido` y `usuario_sesion` para las plantillas (se calculan solo si se usan)."""
    return {'google_caido': SimpleLazyObject(google_caido), 'mp_caido': SimpleLazyObject(mercadopago_caido),
            'usuario_sesion': SimpleLazyObject(lambda: _usuario_sesion(request))}
