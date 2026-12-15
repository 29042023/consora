"""
Borra cuentas y solicitudes de alta por mail, para limpiar pruebas hechas con direcciones reales.

Uso: python manage.py borrar_cuentas mail1@ejemplo.com mail2@ejemplo.com
En Render se corre sola al publicar si está la variable BORRAR_CUENTAS (mails separados por coma);
después de la publicación hay que quitar la variable.

Nunca borra al administrador del sistema. Si una cuenta tiene datos que no se pueden borrar
(por ejemplo, una administración con edificios a cargo), la deja como está y lo informa.
"""
from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models.deletion import ProtectedError

from web.models import SolicitudAdministrador, SolicitudProveedor, Usuario


class Command(BaseCommand):
    help = 'Borra las cuentas y las solicitudes de alta de los mails indicados.'

    def add_arguments(self, parser):
        parser.add_argument('mails', nargs='+')

    def handle(self, *args, **options):
        for mail in (m.strip() for m in options['mails']):
            if not mail:
                continue
            cuentas = 0
            for u in Usuario.todos.filter(mail__iexact=mail).select_related('rol'):
                if u.rol and u.rol.rol == 'Administrador del sistema':
                    self.stdout.write(f'{mail}: es el administrador del sistema, no se borra.')
                    continue
                try:
                    with transaction.atomic():
                        u.borrar_definitivo()
                    cuentas += 1
                except ProtectedError:
                    self.stdout.write(f'{mail}: la cuenta tiene datos asociados (edificios, contratos o facturas) y no se borró.')
            sol_adm = SolicitudAdministrador.todos.filter(mail__iexact=mail).borrar_definitivo()[0]
            sol_prov = SolicitudProveedor.todos.filter(mail__iexact=mail).borrar_definitivo()[0]
            self.stdout.write(f'{mail}: {cuentas} cuenta(s) y {sol_adm + sol_prov} solicitud(es) borradas.')
