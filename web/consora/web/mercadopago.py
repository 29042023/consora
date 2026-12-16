"""Integración con Mercado Pago (Checkout Pro) en modo de prueba.

Queda lista para usar cargando las credenciales de prueba en el .env:
    MP_ACCESS_TOKEN=TEST-...      (Access Token de prueba de la aplicación)
    MP_PUBLIC_KEY=TEST-...        (Public Key de prueba; hoy no se usa en el servidor)
    MP_SANDBOX=1                  (1 = abre el checkout de prueba)

Mientras MP_ACCESS_TOKEN esté vacío, configurado() da False y los pagos siguen
siendo simulados como hasta ahora.
"""
import json
import logging
import urllib.error
import urllib.request

from django.conf import settings

logger = logging.getLogger(__name__)

API = 'https://api.mercadopago.com'
TIMEOUT = 15


class MercadoPagoError(Exception):
    pass


def configurado():
    return bool(getattr(settings, 'MP_ACCESS_TOKEN', ''))


def usa_sandbox():
    return getattr(settings, 'MP_SANDBOX', True)


def _pedir(metodo, ruta, datos=None):
    cuerpo = json.dumps(datos).encode('utf-8') if datos is not None else None
    req = urllib.request.Request(API + ruta, data=cuerpo, method=metodo, headers={
        'Authorization': f'Bearer {settings.MP_ACCESS_TOKEN}',
        'Content-Type': 'application/json',
    })
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return json.loads(r.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        detalle = e.read().decode('utf-8', 'replace')[:300]
        logger.warning('Mercado Pago respondió %s en %s: %s', e.code, ruta, detalle)
        if e.code >= 500:
            from . import estado
            estado.marcar_mercadopago_caido()
        raise MercadoPagoError(f'Mercado Pago respondió {e.code}') from e
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        logger.warning('No se pudo conectar con Mercado Pago (%s): %s', ruta, e)
        from . import estado
        estado.marcar_mercadopago_caido()
        raise MercadoPagoError('No se pudo conectar con Mercado Pago') from e


def crear_preferencia(titulo, monto, referencia, url_base, email=None, origen='web'):
    """Crea la preferencia de pago y devuelve {'id', 'url'} para redirigir al checkout.

    referencia: texto propio para reconocer el pago después (ej. 'suscripcion-12-2026-12').
    url_base: dominio de la web (https://...), para las URLs de vuelta y el webhook.
    origen: 'web' o 'app'; si es 'app', la vuelta redirige a la app Android.
    """
    if not configurado():
        raise MercadoPagoError('Mercado Pago no está configurado')
    url_base = url_base.rstrip('/')
    retorno = f'{url_base}/pagos/mercadopago/retorno/?origen={origen}'
    datos = {
        'items': [{
            'title': titulo[:250],
            'quantity': 1,
            'currency_id': 'ARS',
            'unit_price': round(float(monto), 2),
        }],
        'external_reference': referencia,
        'back_urls': {'success': retorno, 'pending': retorno, 'failure': retorno},
        'statement_descriptor': 'CONSORA',
    }
    # Mercado Pago solo acepta auto_return y webhook con URLs públicas (no localhost)
    if url_base.startswith('https://'):
        datos['auto_return'] = 'approved'
        datos['notification_url'] = f'{url_base}/api/pagos/mercadopago/webhook/'
    # El correo del usuario no se envía como pagador: con credenciales de prueba Mercado Pago solo acepta
    # cuentas compradoras de prueba y rechaza el pago («No podés pagar con este e-mail»). El comprador
    # inicia sesión o escribe su correo en el checkout.
    pref = _pedir('POST', '/checkout/preferences', datos)
    url = pref.get('sandbox_init_point') if usa_sandbox() else None
    return {'id': pref.get('id'), 'url': url or pref.get('init_point')}


def consultar_pago(id_pago):
    """Datos de un pago: status ('approved', 'pending', 'rejected'...), external_reference, monto."""
    pago = _pedir('GET', f'/v1/payments/{int(id_pago)}')
    return {
        'id': pago.get('id'),
        'estado': pago.get('status'),
        'detalle': pago.get('status_detail'),
        'referencia': pago.get('external_reference') or '',
        'monto': pago.get('transaction_amount'),
        'medio': pago.get('payment_method_id'),
    }
