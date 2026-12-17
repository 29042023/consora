"""
Suma datos de ejemplo a la base sin tocar los que ya están, para que la demo se vea con más movimiento.

1. Expensas: en la última liquidación de cada edificio, 6 de cada 10 unidades sin cuenta en CONSORA quedan
   pagadas (por Mercado Pago o en efectivo). Las unidades con cuenta (Carlos, Martina, Ana, Jorge...) no se tocan.
2. Solicitudes de alta pendientes para el administrador del sistema: proveedores, administraciones y edificios.

Se puede correr varias veces: lo que ya está cargado no se repite.
Uso: python manage.py cargar_datos_demo
En Render se corre al publicar con la variable CARGAR_DATOS=si. Después de publicar, quitar la variable.
"""
from datetime import timedelta

from django.contrib.auth.hashers import make_password
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from web import expensas as exp
from web.management.commands.seed_modulos import PASSWORD_PRUEBA, _pdf_simple
from web.models import (
    ExpensaUnidad, LiquidacionExpensa, PagoExpensa, SolicitudAdministrador, SolicitudEdificio,
    SolicitudProveedor, UnidadSolicitada, Usuario,
)

PROVEEDORES = [
    # nombre, mail, CUIT/DNI, teléfono, servicio, zona, descripción, días desde la solicitud
    ('Ascensores Delta', 'contacto.ascensoresdelta@mail.com', '30715566771', '11 4789-2201', 'Ascensores',
     'CABA', 'Mantenimiento mensual de ascensores, reparaciones y adecuación a la normativa de la Ciudad.', 1),
    ('VigiTec Seguridad', 'ventas.vigitec@mail.com', '30716677882', '11 5233-4410', 'Seguridad y cámaras',
     'CABA y GBA', 'Instalación de cámaras, porteros eléctricos y control de acceso con llaves magnéticas.', 2),
    ('Verde Jardines', 'hola.verdejardines@mail.com', '27334455667', '11 6012-7788', 'Jardinería',
     'Zona norte', 'Mantenimiento de jardines, patios y terrazas verdes de edificios.', 4),
]

ADMINISTRACIONES = [
    # nombre, mail, DNI, teléfono, matrícula, días
    ('Gustavo Herrera', 'gustavo.herrera.adm@mail.com', '27891234', '11 4455-6677', '20117', 1),
    ('Valeria Méndez', 'valeria.mendez.adm@mail.com', '31234567', '11 3899-1020', '21543', 3),
]

EDIFICIOS = [
    # nombre, dirección, localidad, pisos, personas, antigüedad, comentario, solicitante, mail, teléfono, unidad, letras, días
    ('Edificio Palermo Soho', 'Gurruchaga 1650', 'Palermo, CABA', 6, 34, 20,
     'La administración actual no responde los reclamos. Queremos ver las cuentas claras.',
     'Martín Ríos', 'martin.rios@mail.com', '11 5566-1122', '2° A', 'AB', 1),
    ('Torre Caballito', 'Av. Rivadavia 5200', 'Caballito, CABA', 8, 52, 12,
     'Somos un edificio nuevo y no tenemos administración todavía.',
     'Florencia Paz', 'florencia.paz@mail.com', '11 4321-8899', '5° B', 'ABC', 2),
]


class Command(BaseCommand):
    help = 'Suma expensas pagadas y solicitudes de alta pendientes, sin tocar los datos que ya están.'

    @transaction.atomic
    def handle(self, *args, **options):
        self.sistema = Usuario.objects.filter(mail='soporte@consora.com.ar').first()
        self._expensas()
        self._proveedores()
        self._administraciones()
        self._edificios()

    def _expensas(self):
        hoy = timezone.localdate()
        for liq in self._ultimas_liquidaciones():
            sin_cuenta = [e for e in ExpensaUnidad.objects.filter(liquidacion=liq).select_related('unidad')
                          .order_by('unidad__nombre') if not e.unidad.ocupantes.exists()]
            pagadas = 0
            for i, e in enumerate(sin_cuenta):
                if i % 10 >= 6 or e.estado != ExpensaUnidad.PENDIENTE:
                    continue
                fecha = max(min(hoy, liq.primer_vencimiento) - timedelta(days=i % 6), liq.periodo)
                medio = PagoExpensa.MERCADO_PAGO if i % 3 else PagoExpensa.EFECTIVO
                exp.registrar_pago(e, None, medio, fecha=fecha)
                pagadas += 1
            self.stdout.write(f'{liq.consorcio.name_consorcio} {liq.periodo:%m/%Y}: {pagadas} expensas pagadas.')

    def _ultimas_liquidaciones(self):
        vistas = {}
        for liq in LiquidacionExpensa.objects.select_related('consorcio').order_by('-periodo'):
            vistas.setdefault(liq.consorcio_id, liq)
        return vistas.values()

    def _fecha(self, modelo, pk, dias):
        modelo.objects.filter(pk=pk).update(creada_en=timezone.now() - timedelta(days=dias, hours=dias * 3))

    def _aviso(self, titulo, texto, link):
        if self.sistema:
            exp.notificar(self.sistema, titulo, texto, tipo='sistema', link=link)

    def _proveedores(self):
        n = 0
        for nombre, mail, dni, tel, servicio, zona, desc, dias in PROVEEDORES:
            if SolicitudProveedor.todos.filter(mail__iexact=mail).exists() or Usuario.todos.filter(mail__iexact=mail).exists():
                continue
            s = SolicitudProveedor.objects.create(
                name_surname=nombre, mail=mail, password=make_password(PASSWORD_PRUEBA), dni=dni, phone=tel,
                servicio=servicio, zona=zona, descripcion=desc, acepto_terminos_en=timezone.now())
            self._fecha(SolicitudProveedor, s.pk, dias)
            self._aviso('Nueva solicitud de proveedor', f'{nombre} · {servicio}. Revisá los datos.', '/app/solicitudes?tipo=proveedores')
            n += 1
        self.stdout.write(f'Solicitudes de proveedores nuevas: {n}.')

    def _administraciones(self):
        n = 0
        for nombre, mail, dni, tel, matricula, dias in ADMINISTRACIONES:
            if SolicitudAdministrador.todos.filter(mail__iexact=mail).exists() or Usuario.todos.filter(mail__iexact=mail).exists():
                continue
            ruta = f'docs/certificados/certificado_{matricula}.pdf'
            if not default_storage.exists(ruta):
                ruta = default_storage.save(ruta, ContentFile(_pdf_simple([
                    'Registro Público de Administradores de Consorcios', '', 'Certificado de inscripción',
                    f'Administrador/a: {nombre}', f'DNI: {int(dni):,}'.replace(',', '.'), f'Matrícula: {matricula}',
                    'Estado: vigente'])))
            s = SolicitudAdministrador.objects.create(
                name_surname=nombre, mail=mail, password=make_password(PASSWORD_PRUEBA), dni=dni, phone=tel,
                matricula=matricula, ente_otorgante='Registro Público de Administradores de Consorcios',
                certificado=ruta, acepto_terminos_en=timezone.now())
            self._fecha(SolicitudAdministrador, s.pk, dias)
            self._aviso('Nueva solicitud de administración', f'{nombre} · matrícula {matricula}. Revisá el certificado.', '/app/solicitudes')
            n += 1
        self.stdout.write(f'Solicitudes de administraciones nuevas: {n}.')

    def _edificios(self):
        n = 0
        for (nombre, direccion, localidad, pisos, personas, antig, coment, sol, mail, tel, uf,
             letras, dias) in EDIFICIOS:
            if SolicitudEdificio.todos.filter(nombre=nombre, direccion=direccion).exists():
                continue
            s = SolicitudEdificio.objects.create(
                nombre=nombre, direccion=direccion, localidad=localidad, pisos=pisos, personas=personas,
                antiguedad=antig, comentarios=coment, solicitante_nombre=sol, solicitante_mail=mail,
                solicitante_telefono=tel, solicitante_unidad=uf, acepto_terminos_en=timezone.now())
            base = mail.split('@')[0].split('.')[-1]   # apellido del solicitante, para mails distintos por edificio
            unidades = [f'{p}° {l}' for p in range(1, pisos + 1) for l in letras]
            UnidadSolicitada.objects.bulk_create([
                UnidadSolicitada(solicitud=s, nombre=u, mail=mail if u == uf else f'vecino{i + 1}.{base}@mail.com')
                for i, u in enumerate(unidades)])
            self._fecha(SolicitudEdificio, s.pk, dias)
            self._aviso('Nueva solicitud de edificio', f'{nombre} · {len(unidades)} unidades. Revisá los datos.',
                        '/app/solicitudes?tipo=edificios')
            n += 1
        self.stdout.write(f'Solicitudes de edificios nuevas: {n}.')
