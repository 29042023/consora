"""Baja el precio por edificio de los planes de administraciones de $ 85.000 a $ 50.000 por mes (sin IVA).
Los pagos de suscripción pendientes se recalculan solos con el precio vigente; los ya pagados no cambian."""
from decimal import Decimal

from django.db import migrations


def bajar(apps, schema_editor):
    Plan = apps.get_model('web', 'PlanSuscripcion')
    Plan.objects.filter(precio_edificio=Decimal('85000')).update(precio_edificio=Decimal('50000'))


def subir(apps, schema_editor):
    Plan = apps.get_model('web', 'PlanSuscripcion')
    Plan.objects.filter(precio_edificio=Decimal('50000')).update(precio_edificio=Decimal('85000'))


class Migration(migrations.Migration):

    dependencies = [
        ('web', '0036_cambio_propietario'),
    ]

    operations = [
        migrations.RunPython(bajar, subir),
    ]
