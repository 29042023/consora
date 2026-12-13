import django.db.models.deletion
import django.utils.timezone
from django.db import migrations, models


def completar_resuelto_en(apps, schema_editor):
    """Los reclamos que ya estaban resueltos toman como fecha de resolución su última actualización."""
    Reclamo = apps.get_model('web', 'Reclamo')
    for r in Reclamo.objects.filter(estado='resuelto', resuelto_en__isnull=True):
        Reclamo.objects.filter(pk=r.pk).update(resuelto_en=r.actualizado_en)


class Migration(migrations.Migration):

    dependencies = [
        ('web', '0018_reclamos'),
    ]

    operations = [
        migrations.AddField(
            model_name='reclamo',
            name='resuelto_en',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.RunPython(completar_resuelto_en, migrations.RunPython.noop),
        migrations.CreateModel(
            name='DocumentoConsorcio',
            fields=[
                ('id_documento', models.AutoField(primary_key=True, serialize=False)),
                ('categoria', models.CharField(choices=[('reglamento', 'Reglamento'), ('acta', 'Acta de asamblea'), ('seguro', 'Seguro'), ('plano', 'Plano'), ('certificado', 'Certificado'), ('otro', 'Otro')], default='otro', max_length=20)),
                ('titulo', models.CharField(max_length=150)),
                ('archivo', models.CharField(max_length=255)),
                ('nombre_archivo', models.CharField(max_length=255)),
                ('vencimiento', models.DateField(blank=True, null=True)),
                ('visible_propietarios', models.BooleanField(default=True)),
                ('subido_en', models.DateTimeField(default=django.utils.timezone.now)),
                ('consorcio', models.ForeignKey(db_column='id_consorcio', on_delete=django.db.models.deletion.CASCADE, related_name='documentos', to='web.consorcio')),
                ('subido_por', models.ForeignKey(blank=True, db_column='id_user', null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='documentos_subidos', to='web.usuario')),
            ],
            options={
                'db_table': 'documento_consorcio',
                'ordering': ['-subido_en'],
            },
        ),
    ]
