"""Autenticación y permisos de la API (aparte de api.py para que DRF los pueda importar desde settings)."""
from django.core import signing
from rest_framework.authentication import BaseAuthentication, SessionAuthentication
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import BasePermission

from .models import Usuario

# Token de la app mobile: firmado con SECRET_KEY, vence a los 30 días y deja de valer si se cambia la contraseña
SAL_TOKEN = 'consora-app-mobile'
VIGENCIA_TOKEN = 30 * 24 * 60 * 60


def _huella(usuario):
    return usuario.password[-12:]


def crear_token(usuario):
    return signing.dumps({'id': usuario.pk, 'h': _huella(usuario)}, salt=SAL_TOKEN, compress=True)


class TokenConsora(BaseAuthentication):
    """La app mobile manda la cabecera «Authorization: Token <token>» (sin cookies ni CSRF)."""

    def authenticate(self, request):
        cabecera = request.META.get('HTTP_AUTHORIZATION', '')
        if not cabecera.startswith('Token '):
            return None
        try:
            datos = signing.loads(cabecera[6:].strip(), salt=SAL_TOKEN, max_age=VIGENCIA_TOKEN)
        except signing.BadSignature:
            raise AuthenticationFailed('La sesión venció. Volvé a iniciar sesión.')
        usuario = Usuario.objects.select_related('rol', 'estado_cuenta').filter(pk=datos.get('id')).first()
        if usuario is None or _huella(usuario) != datos.get('h'):
            raise AuthenticationFailed('La sesión venció. Volvé a iniciar sesión.')
        if usuario.estado_cuenta and usuario.estado_cuenta.estado != 'Activa':
            raise AuthenticationFailed('Tu cuenta no está activa. Contactá al soporte.')
        return usuario, None

    def authenticate_header(self, request):
        return 'Token'


class SesionConsora(SessionAuthentication):
    """El usuario sale de la sesión de CONSORA; los POST exigen el token CSRF (cabecera X-CSRFToken)."""

    def authenticate(self, request):
        from .views import _get_logged_usuario
        usuario = _get_logged_usuario(request._request)
        if usuario is None:
            return None
        self.enforce_csrf(request)
        return usuario, None


class Logueado(BasePermission):
    def has_permission(self, request, view):
        return isinstance(request.user, Usuario)
