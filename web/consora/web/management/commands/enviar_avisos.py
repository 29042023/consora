"""Manda los avisos automáticos pendientes (reclamos urgentes sin atender, recordatorios y mora de expensas).

Se puede programar como tarea periódica (por ejemplo, un Cron Job de Render cada hora):
    python manage.py enviar_avisos
"""
from django.core.management.base import BaseCommand

from web import avisos


class Command(BaseCommand):
    help = 'Manda los avisos automáticos por la plataforma y por mail.'

    def handle(self, *args, **opciones):
        r = avisos.actualizar(forzar=True) or {}
        self.stdout.write(f"Reclamos urgentes sin atender: {r.get('reclamos', 0)} · avisos de expensas: {r.get('expensas', 0)}")
