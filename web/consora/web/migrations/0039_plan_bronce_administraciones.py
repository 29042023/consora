"""El plan Base de las administraciones pasa a llamarse Bronce (igual que el de los proveedores)
y el plan Oro de las administraciones deja de mencionar el contacto directo."""
from django.db import migrations

ORO_ANTES = 'Prioridad en las búsquedas y contacto directo con soporte.'
ORO_AHORA = 'Prioridad en las búsquedas.'


def renombrar(apps, schema_editor):
    Plan = apps.get_model('web', 'PlanSuscripcion')
    Plan.objects.filter(destinatario='administrador', nombre='Base').update(nombre='Bronce')
    Plan.objects.filter(destinatario='administrador', nombre='Oro', descripcion=ORO_ANTES).update(descripcion=ORO_AHORA)


def volver(apps, schema_editor):
    Plan = apps.get_model('web', 'PlanSuscripcion')
    Plan.objects.filter(destinatario='administrador', nombre='Bronce').update(nombre='Base')
    Plan.objects.filter(destinatario='administrador', nombre='Oro', descripcion=ORO_AHORA).update(descripcion=ORO_ANTES)


class Migration(migrations.Migration):

    dependencies = [
        ('web', '0038_suscripcion_plan_proximo'),
    ]

    operations = [
        migrations.RunPython(renombrar, volver),
    ]
