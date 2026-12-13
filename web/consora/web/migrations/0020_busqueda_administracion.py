from django.db import migrations, models


# Edificios de ejemplo que buscan administración, con su dirección para ubicarlos en Google Maps.
# (nombre, direccion, zona, icono, tema, resumen, descripcion, unidades, pisos, antiguedad, amenities, contacto, postulaciones)
EDIFICIOS = [
    ('Edificio Mirador', 'Av. Santa Fe 4850, Palermo, CABA', 'Palermo, CABA', 'bi-building', 'blue',
     'Buscamos administración con experiencia en edificios con amenities',
     'Torre de 2015 con pileta, gimnasio y SUM. Queremos una administración que mantenga al día los abonos de las amenities y rinda cuentas todos los meses por la plataforma.',
     64, 16, 11, 'Pileta, Gimnasio, SUM, Laundry', 'Consejo de propietarios', 12),
    ('Torre Alvear', 'Av. Alvear 1660, Recoleta, CABA', 'Recoleta, CABA', 'bi-buildings', 'indigo',
     'Cambio de administración: priorizamos rendiciones claras y online',
     'La asamblea decidió cambiar de administración. Buscamos liquidaciones claras, pagos online y respuesta rápida a los reclamos.',
     120, 24, 18, 'SUM, Cocheras, Seguridad 24 h', 'Consejo de propietarios', 23),
    ('Complejo Los Álamos', 'Av. de los Lagos 7008, Nordelta, Tigre', 'Nordelta, Tigre', 'bi-houses', 'green',
     'Barrio cerrado de 3 torres busca administrador matriculado',
     'Tres torres con espacios verdes compartidos y muelle. Necesitamos administrador matriculado con experiencia en complejos grandes.',
     210, 12, 8, 'Pileta, Muelle, Quincho, Seguridad 24 h', 'Comisión directiva', 31),
    ('Edificio Rivadavia 7800', 'Av. Rivadavia 7800, Flores, CABA', 'Flores, CABA', 'bi-building', 'slate',
     'Edificio antiguo, necesitamos ordenar deudas y mantenimiento',
     'Edificio de 1972 con deudas atrasadas y mantenimiento pendiente en ascensores y cañerías. Buscamos alguien que ordene las cuentas.',
     28, 8, 54, 'Terraza', 'Propietarios del edificio', 7),
    ('Residencias del Parque', 'Av. Pedro Goyena 950, Caballito, CABA', 'Caballito, CABA', 'bi-tree', 'teal',
     'Consorcio nuevo, primera administración del edificio',
     'Edificio a estrenar frente a Parque Chacabuco. Es la primera administración, hay que armar el reglamento interno y el fondo de reserva.',
     48, 12, 1, 'SUM, Parrillas, Bicicletero', 'Desarrolladora y propietarios', 15),
    ('Torres del Río', 'Av. Estanislao López 2671, Rosario, Santa Fe', 'Rosario, Santa Fe', 'bi-water', 'sky',
     'Dos torres frente al río, buscamos atención presencial semanal',
     'Dos torres sobre la costanera. Pedimos una visita presencial por semana además de la atención por la plataforma.',
     156, 30, 9, 'Pileta, Gimnasio, Sauna, Cocheras', 'Consejo de propietarios', 19),
    ('Edificio Cabildo', 'Av. Cabildo 2230, Belgrano, CABA', 'Belgrano, CABA', 'bi-building', 'amber',
     'Buscamos administrador con buena gestión de proveedores',
     'Edificio con locales en planta baja. Necesitamos buena gestión de proveedores y presupuestos comparados antes de cada obra.',
     72, 14, 30, 'SUM, Locales comerciales', 'Consejo de propietarios', 10),
    ('Altos de Nueva Córdoba', 'Av. Hipólito Yrigoyen 450, Córdoba', 'Córdoba Capital', 'bi-buildings', 'orange',
     'Edificio de estudiantes, alta rotación de inquilinos',
     'Mayoría de unidades alquiladas a estudiantes. Buscamos un buen control de ingresos, reservas de espacios y comunicación con inquilinos.',
     96, 18, 12, 'Terraza, Laundry, Bicicletero', 'Propietarios del edificio', 14),
    ('Edificio Sarmiento', 'Sarmiento 250, Mendoza', 'Centro, Mendoza', 'bi-building', 'rose',
     'Asamblea aprobó buscar nueva administración este mes',
     'Edificio céntrico de oficinas y departamentos. La asamblea aprobó el cambio y queremos definirlo antes de fin de mes.',
     36, 10, 25, 'Cocheras', 'Asamblea de propietarios', 5),
    ('Condominio La Plata', 'Calle 7 1200, La Plata, Buenos Aires', 'La Plata, Bs. As.', 'bi-houses', 'lime',
     'Condominio de casas con espacios comunes y pileta',
     'Condominio de casas con pileta, parque y quincho. Buscamos administración para mantenimiento de espacios verdes y seguridad.',
     40, 2, 15, 'Pileta, Quincho, Parque', 'Comisión de vecinos', 9),
    ('Torre Libertador', 'Av. del Libertador 7300, Núñez, CABA', 'Núñez, CABA', 'bi-buildings', 'cyan',
     'Torre con seguridad 24 h y cocheras, buscamos administración integral',
     'Torre con seguridad 24 h, cocheras y amenities. Buscamos administración integral con liquidación de sueldos del personal.',
     180, 35, 6, 'Pileta, Gimnasio, SUM, Seguridad 24 h, Cocheras', 'Consejo de propietarios', 27),
    ('Edificio San Telmo', 'Defensa 1050, San Telmo, CABA', 'San Telmo, CABA', 'bi-building', 'red',
     'Edificio histórico, buscamos experiencia en obras de fachada',
     'Edificio catalogado de principios del siglo XX. Hay que hacer la restauración de la fachada con los permisos correspondientes.',
     22, 5, 110, 'Patio interno', 'Propietarios del edificio', 4),
]


def cargar_edificios(apps, schema_editor):
    Busqueda = apps.get_model('web', 'BusquedaAdministracion')
    for (nombre, direccion, zona, icono, tema, resumen, descripcion, unidades, pisos, antiguedad,
         amenities, contacto, postulaciones) in EDIFICIOS:
        Busqueda.objects.create(
            nombre=nombre, direccion=direccion, zona=zona, icono=icono, tema=tema, resumen=resumen,
            descripcion=descripcion, unidades=unidades, pisos=pisos, antiguedad=antiguedad,
            amenities=amenities, contacto=contacto, postulaciones=postulaciones)


def borrar_edificios(apps, schema_editor):
    apps.get_model('web', 'BusquedaAdministracion').objects.all().delete()


class Migration(migrations.Migration):

    dependencies = [
        ('web', '0019_resumen_documentacion'),
    ]

    operations = [
        migrations.CreateModel(
            name='BusquedaAdministracion',
            fields=[
                ('id_busqueda', models.AutoField(primary_key=True, serialize=False)),
                ('nombre', models.CharField(max_length=150)),
                ('direccion', models.CharField(help_text='Calle, número y localidad, tal como se busca en Google Maps', max_length=255)),
                ('zona', models.CharField(help_text='Barrio y ciudad, para mostrar en la tarjeta', max_length=120)),
                ('resumen', models.CharField(max_length=255)),
                ('descripcion', models.TextField(blank=True, null=True)),
                ('unidades', models.PositiveIntegerField(default=0)),
                ('pisos', models.PositiveIntegerField(blank=True, null=True)),
                ('antiguedad', models.PositiveIntegerField(blank=True, help_text='Años del edificio', null=True)),
                ('amenities', models.CharField(blank=True, help_text='Separados por coma', max_length=255, null=True)),
                ('contacto', models.CharField(blank=True, help_text='Quién publica (por ejemplo, el consejo de propietarios)', max_length=150, null=True)),
                ('postulaciones', models.PositiveIntegerField(default=0)),
                ('icono', models.CharField(default='bi-building', max_length=40)),
                ('tema', models.CharField(default='blue', max_length=20)),
                ('activa', models.BooleanField(default=True)),
                ('creada_en', models.DateTimeField(auto_now_add=True)),
            ],
            options={
                'db_table': 'busqueda_administracion',
                'ordering': ['id_busqueda'],
            },
        ),
        migrations.RunPython(cargar_edificios, borrar_edificios),
    ]
