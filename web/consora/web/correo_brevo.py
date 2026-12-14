"""Envío de mails por la API HTTPS de Brevo (antes Sendinblue).
El plan gratis de Render bloquea la salida por los puertos SMTP (25, 465 y 587) desde septiembre de 2025:
por eso, en producción los mails salen por HTTPS (puerto 443), que no está bloqueado.
Se activa con la variable BREVO_API_KEY; el remitente (DEFAULT_FROM_EMAIL) tiene que estar verificado en Brevo."""
import json
import logging
import urllib.request
from email.utils import parseaddr
from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend

logger = logging.getLogger(__name__)
URL = 'https://api.brevo.com/v3/smtp/email'


def _contacto(direccion):
    nombre, mail = parseaddr(direccion)
    return {'email': mail, 'name': nombre} if nombre else {'email': mail}


class BrevoBackend(BaseEmailBackend):
    def send_messages(self, mensajes):
        enviados = 0
        for m in mensajes:
            datos = {
                'sender': _contacto(m.from_email or settings.DEFAULT_FROM_EMAIL),
                'to': [_contacto(d) for d in m.to],
                'subject': m.subject,
                'textContent': m.body or ' ',
            }
            if m.cc:
                datos['cc'] = [_contacto(d) for d in m.cc]
            if m.bcc:
                datos['bcc'] = [_contacto(d) for d in m.bcc]
            if m.reply_to:
                datos['replyTo'] = _contacto(m.reply_to[0])
            for contenido, tipo in getattr(m, 'alternatives', []) or []:
                if tipo == 'text/html':
                    datos['htmlContent'] = contenido
            pedido = urllib.request.Request(URL, data=json.dumps(datos).encode('utf-8'), method='POST', headers={
                'api-key': settings.BREVO_API_KEY, 'Content-Type': 'application/json', 'Accept': 'application/json'})
            try:
                with urllib.request.urlopen(pedido, timeout=15) as r:
                    if 200 <= r.status < 300:
                        enviados += 1
            except Exception as e:   # noqa: BLE001
                detalle = e.read().decode('utf-8', 'replace')[:300] if hasattr(e, 'read') else str(e)
                logger.error('Brevo no mandó el mail "%s" a %s: %s', m.subject, ', '.join(m.to), detalle)
                if not self.fail_silently:
                    raise
        return enviados
