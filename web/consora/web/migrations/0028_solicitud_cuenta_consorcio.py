from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('web', '0027_remocion_administracion'),
    ]

    operations = [
        migrations.AddField(
            model_name='solicitudedificio',
            name='cuenta_banco',
            field=models.CharField(blank=True, max_length=100, null=True),
        ),
        migrations.AddField(
            model_name='solicitudedificio',
            name='cuenta_titular',
            field=models.CharField(blank=True, max_length=150, null=True),
        ),
        migrations.AddField(
            model_name='solicitudedificio',
            name='cuenta_cbu',
            field=models.CharField(blank=True, max_length=22, null=True, verbose_name='CBU/CVU'),
        ),
        migrations.AddField(
            model_name='solicitudedificio',
            name='cuenta_alias',
            field=models.CharField(blank=True, max_length=60, null=True),
        ),
    ]
