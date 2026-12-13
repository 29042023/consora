"""Datos de ejemplo de expensas, cartelera, notificaciones y suscripciones.

Se puede correr solo (python manage.py seed_modulos) o lo llama seed_data al final.
Es idempotente: lo que ya existe no se vuelve a crear. Necesita los datos de seed_data.
"""
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.contrib.auth.hashers import make_password
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from web import expensas as exp
from web.models import (
    Administrador, Asistente, CarteleraConsorcio, CategoriaCartelera, Consorcio, CuentaBancariaConsorcio, EstadoCuenta,
    ExpensaUnidad, LiquidacionExpensa, PagoExpensa, PagoSuscripcion, PlanSuscripcion, PropietarioConsorcio,
    Historial, MotivoHistorial, PublicacionCartelera, ReaccionCartelera, Rol, RubroExpensa, Suscripcion, UnidadFuncional, Usuario,
    CargoParticular, GastosFijosConsorcio, MovimientoFondoReserva, SolicitudAdministrador, SolicitudEdificio,
    UnidadSolicitada,
)

PASSWORD_PRUEBA = 'consora123'

COMPROBANTE_EJEMPLO = 'docs/expensas/comprobante_ejemplo.pdf'
CERTIFICADO_EJEMPLO = 'docs/certificados/certificado_ejemplo.pdf'
FACTURA_FONDO = 'docs/fondo_reserva/factura_bomba_ejemplo.pdf'


def _pdf_simple(lineas):
    """PDF de una página con texto (para los comprobantes de ejemplo del seed)."""
    texto = ['BT', '/F1 13 Tf', '72 760 Td', '18 TL']
    for i, linea in enumerate(lineas):
        linea = linea.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')
        texto.append(('' if i == 0 else 'T* ') + f'({linea}) Tj')
    texto.append('ET')
    flujo = '\n'.join(texto).encode('cp1252')
    objetos = [
        b'<< /Type /Catalog /Pages 2 0 R >>',
        b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
        b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',
        b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>',
        b'<< /Length ' + str(len(flujo)).encode() + b' >>\nstream\n' + flujo + b'\nendstream',
    ]
    pdf, offsets = bytearray(b'%PDF-1.4\n'), []
    for n, obj in enumerate(objetos, 1):
        offsets.append(len(pdf))
        pdf += f'{n} 0 obj\n'.encode() + obj + b'\nendobj\n'
    xref = len(pdf)
    pdf += f'xref\n0 {len(objetos) + 1}\n0000000000 65535 f \n'.encode()
    pdf += b''.join(f'{o:010d} 00000 n \n'.encode() for o in offsets)
    pdf += f'trailer\n<< /Size {len(objetos) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n'.encode()
    return bytes(pdf)


RUBROS = [
    # codigo, nombre, grupo, icono
    ('sueldos', 'Sueldo y cargas sociales del encargado', RubroExpensa.ORDINARIA, 'bi-person-badge'),
    ('servicios', 'Servicios públicos (agua y luz de espacios comunes)', RubroExpensa.ORDINARIA, 'bi-lightning-charge'),
    ('ascensores', 'Abono de ascensores', RubroExpensa.ORDINARIA, 'bi-arrow-down-up'),
    ('limpieza', 'Limpieza y mantenimiento', RubroExpensa.ORDINARIA, 'bi-stars'),
    ('seguro', 'Seguro integral del consorcio', RubroExpensa.ORDINARIA, 'bi-shield-check'),
    ('honorarios', 'Honorarios de la administración', RubroExpensa.ORDINARIA, 'bi-briefcase'),
    ('bancarios', 'Gastos bancarios', RubroExpensa.ORDINARIA, 'bi-bank'),
    ('plataforma', 'Uso de la plataforma CONSORA', RubroExpensa.ORDINARIA, 'bi-laptop'),
    ('reparaciones', 'Reparaciones y arreglos', RubroExpensa.ORDINARIA, 'bi-tools'),
    ('fondo_reserva', 'Fondo de reserva', RubroExpensa.EXTRAORDINARIA, 'bi-piggy-bank'),
    ('obras', 'Obras y trabajos extraordinarios', RubroExpensa.EXTRAORDINARIA, 'bi-cone-striped'),
]

# Gastos de un mes (los de la pantalla de Expensas); los meses anteriores salen un poco más bajos
GASTOS_MES = [
    ('sueldos', 'Sueldo y cargas sociales del encargado', Decimal('1850000')),
    ('servicios', 'Servicios públicos (AySA y luz de espacios comunes)', Decimal('412000')),
    ('ascensores', 'Abono de ascensores (AscenSur)', Decimal('380000')),
    ('limpieza', 'Limpieza y mantenimiento', Decimal('265000')),
    ('seguro', 'Seguro integral del consorcio (La Segunda)', Decimal('132000')),
    ('honorarios', 'Honorarios de la administración', Decimal('290000')),
    ('bancarios', 'Gastos bancarios', Decimal('18000')),
    ('fondo_reserva', 'Fondo de reserva', Decimal('150000')),
]

CATEGORIAS = [
    # codigo, nombre, corto, icono, color, fondo, solo administración, permite precio
    ('comunicado', 'Comunicado de la administración', 'Comunicados', 'bi-megaphone', '#2563eb', '#eff6ff', True, False),
    ('aviso', 'Aviso de vecinos', 'Avisos', 'bi-chat-square-text', '#0d9488', '#f0fdfa', False, False),
    ('venta', 'Compra y venta', 'Compra y venta', 'bi-tag', '#7c3aed', '#f5f3ff', False, True),
    ('perdido', 'Perdidos y encontrados', 'Perdidos', 'bi-search', '#ea580c', '#fff7ed', False, False),
    ('evento', 'Eventos', 'Eventos', 'bi-calendar-heart', '#db2777', '#fdf2f8', False, False),
]

PLANES = [
    # nombre, destinatario, precio mensual, por asistente, por edificio administrado (sin IVA), descripción
    ('Base', PlanSuscripcion.ADMINISTRADOR, Decimal('35000'), Decimal('8000'), Decimal('85000'), 'Todas las funcionalidades de la plataforma.'),
    ('Oro', PlanSuscripcion.ADMINISTRADOR, Decimal('55000'), Decimal('8000'), Decimal('85000'), 'Prioridad en las búsquedas y contacto directo con soporte.'),
    ('Bronce', PlanSuscripcion.PROVEEDOR, Decimal('20000'), Decimal('0'), Decimal('0'), 'Perfil en el Marketplace.'),
    ('Oro', PlanSuscripcion.PROVEEDOR, Decimal('45000'), Decimal('0'), Decimal('0'), 'Perfil destacado en el Marketplace.'),
]

# Vecinos de la cartelera que no estaban en seed_data (nombre, mail, consorcio, unidad)
VECINOS = [
    ('Martina Sosa', 'martina.sosa@mail.com', 'Edificio San Martín', '6° C'),
    ('Jorge Medina', 'jorge.medina@mail.com', 'Edificio San Martín', '1° B'),
    ('Lucía Benítez', 'lucia.benitez@mail.com', 'Edificio San Martín', '5° A'),
]

# (consorcio, mail del autor o None = administración, unidad, categoría, horas, fijada, precio, título, texto)
AVISOS = [
    ('Edificio San Martín', None, None, 'comunicado', 5, True, None, 'Corte de agua el jueves de 9 a 13 h',
     'Se va a hacer la limpieza semestral de los tanques. Les pedimos juntar agua el día anterior. Los ascensores funcionan con normalidad.'),
    ('Edificio San Martín', None, None, 'comunicado', 30, False, None, 'Asamblea ordinaria: viernes 18 a las 19 h',
     'Será en el SUM y también por Google Meet. Temas: rendición de cuentas del semestre, presupuesto 2027 y elección del consejo de propietarios.'),
    ('Edificio San Martín', 'carlos.perez@mail.com', '4° B', 'venta', 20, False, Decimal('120000'), 'Vendo bicicleta rodado 26, poco uso',
     'Bicicleta mountain bike con cambios Shimano y luces delanteras y traseras. Se puede ver en la cochera, cualquier día después de las 18 h.'),
    ('Edificio San Martín', 'martina.sosa@mail.com', '6° C', 'aviso', 48, False, None, 'Clases de apoyo escolar para primaria',
     'Soy maestra y doy clases de apoyo de lunes a viernes por la tarde. Para chicos del edificio, primera clase sin cargo.'),
    ('Edificio San Martín', 'jorge.medina@mail.com', '1° B', 'evento', 72, False, None, 'Feria de plantas en la terraza, sábado a las 11 h',
     'Intercambio de esquejes y macetas entre vecinos. Traigan lo que les sobre, y si quieren, algo para compartir.'),
    ('Edificio San Martín', 'lucia.benitez@mail.com', '5° A', 'aviso', 96, False, None, 'Pedido: no dejar bolsas de residuos en el palier',
     'Desde hace unos días aparecen bolsas en el palier del 5.º piso hasta la noche. Recordemos que se sacan en el horario de recolección.'),
    ('Edificio Norte', 'ana.fernandez@mail.com', '2° A', 'perdido', 2, False, None, 'Encontré un juego de llaves en el palier del 3.er piso',
     'Tiene un llavero rojo con forma de corazón. Lo dejé en portería; pasen a buscarlo con la descripción.'),
    ('Edificio Norte', None, None, 'comunicado', 12, True, None, 'Fumigación de cocheras el lunes',
     'De 8 a 12 h no se va a poder usar la cochera. Dejen los autos afuera o en el estacionamiento de la esquina.'),
]

# Cuentas bancarias de ejemplo (datos ficticios)
CUENTAS = {
    'Edificio Las Palmas': ('Banco Nación', '30-71111111-1', '0110999820000011111111', 'CONSORCIO.LASPALMAS'),
    'Torres del Sol': ('Banco de Córdoba', '30-71222222-2', '0200999820000022222222', 'TORRES.DEL.SOL'),
    'Edificio Belgrano': ('Banco Santander', '30-71333333-3', '0720999820000033333333', 'CONSORCIO.BELGRANO'),
    'Edificio San Martín': ('Banco Galicia', '30-71234567-8', '0070999820000012345678', 'CONSORCIO.SANMARTIN'),
    'Edificio Norte': ('Banco BBVA', '30-71444444-4', '0170999820000044444444', 'CONSORCIO.NORTE'),
}


def _unidades(n):
    """Nombres "1° A"… para n unidades (3 o 4 por piso)."""
    letras = 'ABCD' if n % 4 == 0 and n >= 60 else 'ABC'
    pisos = -(-n // len(letras))
    return [f'{p}° {l}' for p in range(1, pisos + 1) for l in letras][:n]


def _coeficientes(nombres, especiales=None):
    """Coeficientes que suman 100: los de [especiales] fijos y el resto repartido (la última unidad ajusta)."""
    especiales = especiales or {}
    resto = [n for n in nombres if n not in especiales]
    libre = Decimal(100) - sum(especiales.values(), Decimal(0))
    base = (libre / len(resto)).quantize(Decimal('0.0001'))
    coef = {n: especiales.get(n, base) for n in nombres}
    coef[resto[-1]] += Decimal(100) - sum(coef.values())
    return coef


def _sumar_meses(dia, n):
    m = dia.month - 1 + n
    return dia.replace(year=dia.year + m // 12, month=m % 12 + 1, day=1)


class Command(BaseCommand):
    help = "Carga los datos de ejemplo de expensas, cartelera, notificaciones y suscripciones."

    @transaction.atomic
    def handle(self, *args, **options):
        consorcios = {c.name_consorcio: c for c in Consorcio.objects.all()}
        if 'Edificio San Martín' not in consorcios:
            self.stdout.write(self.style.WARNING('Faltan los datos de seed_data: corré primero python manage.py seed_data'))
            return

        self._catalogos()
        self._vecinos(consorcios)
        self._unidades(consorcios)
        self._expensas(consorcios)
        self._fondo_reserva(consorcios)
        self._altas_administraciones()
        self._cartelera(consorcios)
        self._suscripciones()
        self._actividad_asistentes()
        self.stdout.write(self.style.SUCCESS('Expensas, cartelera, notificaciones y suscripciones cargadas.'))

    # --- Tablas de referencia ---
    def _catalogos(self):
        for i, (codigo, nombre, grupo, icono) in enumerate(RUBROS):
            RubroExpensa.objects.get_or_create(codigo=codigo, defaults={'nombre': nombre, 'grupo': grupo, 'icono': icono, 'orden': i})
        for i, (codigo, nombre, corto, icono, color, fondo, solo_admin, precio) in enumerate(CATEGORIAS):
            CategoriaCartelera.objects.get_or_create(codigo=codigo, defaults=dict(
                nombre=nombre, corto=corto, icono=icono, color=color, fondo=fondo,
                solo_administracion=solo_admin, permite_precio=precio, orden=i))
        for i, (nombre, destinatario, precio, asistente, edificio, descripcion) in enumerate(PLANES):
            PlanSuscripcion.objects.get_or_create(nombre=nombre, destinatario=destinatario, defaults=dict(
                precio_mensual=precio, precio_asistente=asistente, precio_edificio=edificio, descripcion=descripcion, orden=i))

    # --- Vecinos que firman avisos de la cartelera ---
    def _vecinos(self, consorcios):
        rol = Rol.objects.get(rol='Propietario/Residente')
        activa = EstadoCuenta.objects.get(estado='Activa')
        for nombre, mail, consorcio, unidad in VECINOS:
            u, creado = Usuario.objects.get_or_create(mail=mail, defaults={'name_surname': nombre, 'rol': rol, 'estado_cuenta': activa})
            if creado:
                u.set_password(PASSWORD_PRUEBA)
                u.save()
            PropietarioConsorcio.objects.get_or_create(usuario=u, consorcio=consorcios[consorcio], defaults={'unidad': unidad})

    # --- Unidades funcionales con coeficientes, y cuenta bancaria de cada edificio ---
    def _unidades(self, consorcios):
        cantidades = {'Edificio Las Palmas': 42, 'Torres del Sol': 96, 'Edificio Belgrano': 76,
                      'Edificio San Martín': 30, 'Edificio Norte': 54}
        for nombre, c in consorcios.items():
            if not UnidadFuncional.objects.filter(consorcio=c).exists():
                nombres = _unidades(cantidades.get(nombre, 20))
                # En San Martín, la "B" de cada piso es más grande (la 4° B tiene 3,85 %, como en la pantalla)
                especiales = {n: Decimal('3.85') for n in nombres if n.endswith('B')} if nombre == 'Edificio San Martín' else {}
                for un, coef in _coeficientes(nombres, especiales).items():
                    UnidadFuncional.objects.create(consorcio=c, nombre=un, piso=un.split('°')[0], coeficiente=coef,
                                                   superficie=(coef * 18).quantize(Decimal('0.01')))
            if nombre in CUENTAS and not c.cuentas_bancarias.exists():
                banco, cuit, cbu, alias = CUENTAS[nombre]
                CuentaBancariaConsorcio.objects.create(consorcio=c, banco=banco, titular=f'Consorcio de Propietarios {nombre}',
                                                       cuit=cuit, cbu=cbu, alias=alias)
            # Cada vecino queda vinculado a su unidad funcional
            for p in PropietarioConsorcio.objects.filter(consorcio=c, unidad_funcional__isnull=True, unidad__isnull=False):
                uf = UnidadFuncional.objects.filter(consorcio=c, nombre=p.unidad).first()
                if uf:
                    p.unidad_funcional = uf
                    p.save(update_fields=['unidad_funcional'])

    # --- Liquidaciones de los últimos meses y pagos ---
    def _expensas(self, consorcios):
        hoy = timezone.localdate()
        ultimo = _sumar_meses(hoy.replace(day=1), -1)   # el mes pasado: su expensa vence este mes
        for nombre, meses in (('Edificio San Martín', 6), ('Edificio Norte', 2)):
            c = consorcios[nombre]
            if LiquidacionExpensa.objects.filter(consorcio=c).exists():
                continue
            admin = c.representante
            for i in range(meses - 1, -1, -1):
                periodo = _sumar_meses(ultimo, -i)
                liq = exp.nueva_liquidacion(c, periodo, admin)
                factor = Decimal(1) - Decimal('0.03') * i   # los meses anteriores, un poco más baratos
                for rubro, descripcion, importe in GASTOS_MES:
                    exp.agregar_gasto(liq, rubro, descripcion, (importe * factor).quantize(Decimal('1')))
                if nombre == 'Edificio San Martín' and i < 4:
                    exp.agregar_gasto(liq, 'obras', f'Impermeabilización de la terraza (CIMECO), cuota {4 - i} de 6', Decimal('600000'))
                if i == 0:
                    # Reserva del SUM con costo: cargo particular de la 4° B en el último mes
                    uf = UnidadFuncional.objects.filter(consorcio=c, nombre='4° B').first()
                    if uf:
                        CargoParticular.objects.create(unidad=uf, concepto=f'Reserva del SUM del 21/{periodo:%m}',
                                                       importe=Decimal('15000'), icono='bi-calendar2-check', creado_por=admin)
                exp.actualizar_gastos_fijos(liq)   # uso de la plataforma (y sueldo fijo, si hay)
                exp.emitir(liq, admin, notificar_propietarios=(i == 0))
                if i == 0:
                    continue   # la del mes pasado queda pendiente: vence este mes
                # Meses anteriores: casi todos pagaron; la 7° A no pagó el anteúltimo (pasa como saldo anterior)
                for e in ExpensaUnidad.objects.filter(liquidacion=liq).select_related('unidad'):
                    if nombre == 'Edificio San Martín' and e.unidad.nombre == '7° A' and i == 1:
                        continue
                    ocupante = e.unidad.ocupantes.select_related('usuario').first()
                    usuario = ocupante.usuario if ocupante else None
                    vto = liq.primer_vencimiento
                    if e.unidad.nombre == '4° B' and i == 3:
                        # Pagó por transferencia después del 1.er vencimiento: con recargo, y la administración la aprobó
                        p = exp.registrar_pago(e, usuario, PagoExpensa.TRANSFERENCIA, fecha=vto + timedelta(days=4),
                                               nro_operacion='0004587123')
                        exp.revisar_pago(p, admin, aprobar=True)
                    else:
                        # Las A y B pagan por Mercado Pago; las C, en efectivo en la administración
                        medio = PagoExpensa.MERCADO_PAGO if e.unidad.nombre.endswith(('A', 'B')) else PagoExpensa.EFECTIVO
                        exp.registrar_pago(e, usuario, medio, fecha=vto - timedelta(days=2))
            # En Norte, el 5° C informó la transferencia del mes y la administración tiene que revisarla
            if nombre == 'Edificio Norte':
                e = ExpensaUnidad.objects.filter(liquidacion__consorcio=c, liquidacion__periodo=ultimo, unidad__nombre='5° C').first()
                ocupante = e.unidad.ocupantes.select_related('usuario').first() if e else None
                if e and ocupante:
                    exp.registrar_pago(e, ocupante.usuario, PagoExpensa.TRANSFERENCIA, fecha=hoy,
                                       nro_operacion='0009921457', comprobante=self._comprobante_ejemplo(e))

    def _comprobante_ejemplo(self, e):
        if not default_storage.exists(COMPROBANTE_EJEMPLO):
            default_storage.save(COMPROBANTE_EJEMPLO, ContentFile(_pdf_simple([
                'Comprobante de transferencia', '',
                f'Fecha: {timezone.localdate():%d/%m/%Y}',
                'N.º de operación: 0009921457',
                f'Importe: $ {e.total:,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.'),
                f'Concepto: Expensas {e.unidad.nombre} - {e.liquidacion.consorcio.name_consorcio}',
                'Destino: CBU del consorcio',
            ])))
        return COMPROBANTE_EJEMPLO

    # --- Fondo de reserva: saldo con el que arrancó, aporte fijo y un uso con su factura ---
    def _fondo_reserva(self, consorcios):
        for nombre, inicial, aporte in (('Edificio San Martín', '2400000', '150000'), ('Edificio Norte', '1200000', '150000')):
            c = consorcios[nombre]
            cfg, _ = GastosFijosConsorcio.objects.get_or_create(consorcio=c)
            if cfg.fondo_modo == GastosFijosConsorcio.FONDO_NO:
                cfg.fondo_modo, cfg.fondo_valor = GastosFijosConsorcio.FONDO_FIJO, Decimal(aporte)
                cfg.save()
            for liq in LiquidacionExpensa.objects.filter(consorcio=c).exclude(estado=LiquidacionExpensa.BORRADOR):
                exp.registrar_aporte_fondo(liq, c.representante)
                # En los datos de ejemplo cada aporte lleva la fecha en que se emitió esa expensa
                MovimientoFondoReserva.objects.filter(liquidacion=liq).update(
                    fecha=min(_sumar_meses(liq.periodo, 1), timezone.localdate()))
            if MovimientoFondoReserva.objects.filter(consorcio=c, tipo=MovimientoFondoReserva.SALDO_INICIAL).exists():
                continue
            primera = LiquidacionExpensa.objects.filter(consorcio=c).order_by('periodo').first()
            desde = primera.periodo if primera else timezone.localdate().replace(day=1)
            MovimientoFondoReserva.objects.create(consorcio=c, tipo=MovimientoFondoReserva.SALDO_INICIAL, importe=Decimal(inicial),
                                                  concepto='Saldo del fondo al empezar a usar CONSORA', fecha=desde,
                                                  creado_por=c.representante)
            if nombre == 'Edificio San Martín':
                if not default_storage.exists(FACTURA_FONDO):
                    default_storage.save(FACTURA_FONDO, ContentFile(_pdf_simple([
                        'Factura B 0003-00001842', '', 'Bombas del Plata SRL',
                        'Reparación de la bomba de agua del tanque', 'Importe: $ 380.000,00'])))
                fecha = _sumar_meses(desde, 2) + timedelta(days=14)
                MovimientoFondoReserva.objects.create(consorcio=c, tipo=MovimientoFondoReserva.USO, importe=Decimal('380000'),
                                                      concepto='Reparación de la bomba de agua del tanque', fecha=fecha,
                                                      comprobante=FACTURA_FONDO, creado_por=c.representante)

    # --- Administrador del sistema y una solicitud de alta para revisar ---
    def _altas_administraciones(self):
        sistema = Usuario.objects.filter(mail='soporte@consora.com.ar').first()
        if sistema is None:
            sistema = Usuario(name_surname='Equipo CONSORA', mail='soporte@consora.com.ar',
                              rol=Rol.objects.get(rol='Administrador del sistema'),
                              estado_cuenta=EstadoCuenta.objects.get(estado='Activa'))
            sistema.set_password(PASSWORD_PRUEBA)
            sistema.save()
        if not SolicitudEdificio.objects.exists():
            s = SolicitudEdificio.objects.create(
                nombre='Edificio Los Álamos', direccion='Av. Díaz Vélez 4810', localidad='Almagro, CABA', pisos=4, personas=19,
                antiguedad=35, comentarios='Queremos ordenar las expensas y buscamos administración.',
                solicitante_nombre='Lucía Fernández', solicitante_mail='lucia.fernandez@mail.com', solicitante_telefono='11 5023-7788',
                solicitante_unidad='1° A', acepto_terminos_en=timezone.now())
            vecinos = ['lucia.fernandez', 'martin.sosa', 'carla.diaz', 'jorge.ibarra', 'paula.rey', 'diego.moreno', 'ana.quiroga', 'sergio.luna']
            UnidadSolicitada.objects.bulk_create([UnidadSolicitada(solicitud=s, nombre=f'{p}° {l}', mail=f'{vecinos[i]}@mail.com')
                                                  for i, (p, l) in enumerate((p, l) for p in range(1, 5) for l in 'AB')])
            exp.notificar(sistema, 'Nueva solicitud de edificio', 'Edificio Los Álamos · 8 unidades. Revisá los datos.',
                          tipo='sistema', link='/app/solicitudes?tipo=edificios')
        if SolicitudAdministrador.objects.exists():
            return
        if not default_storage.exists(CERTIFICADO_EJEMPLO):
            default_storage.save(CERTIFICADO_EJEMPLO, ContentFile(_pdf_simple([
                'Registro Público de Administradores de Consorcios', '', 'Certificado de inscripción',
                'Administradora: Laura Giménez', 'DNI: 30.456.789', 'Matrícula: 18.452', 'Estado: vigente'])))
        solicitud = SolicitudAdministrador(name_surname='Laura Giménez', mail='laura.gimenez@mail.com', dni='30456789',
                                           phone='11 4567-8910', matricula='18452',
                                           ente_otorgante='Registro Público de Administradores de Consorcios',
                                           certificado=CERTIFICADO_EJEMPLO, acepto_terminos_en=timezone.now())
        solicitud.password = make_password(PASSWORD_PRUEBA)
        solicitud.save()
        exp.notificar(sistema, 'Nueva solicitud de administración', 'Laura Giménez · matrícula 18452. Revisá el certificado.',
                      tipo='sistema', link='/app/solicitudes')

    # --- Actividad de los asistentes que no tienen historial cargado ---
    def _actividad_asistentes(self):
        motivos = {m.motivo: m for m in MotivoHistorial.objects.all()}
        ahora = timezone.now()
        vecinos = list(Usuario.objects.filter(mail__endswith='@mail.com').order_by('mail')[:6])
        for n, a in enumerate(Asistente.objects.select_related('usuario').prefetch_related('consorcios_asignados__consorcio')
                              .order_by('pk')):
            if a.usuario.historial_generado.exists():
                continue
            edificios = [x.consorcio.name_consorcio for x in a.consorcios_asignados.all()] or ['Edificio Norte']
            vecino = vecinos[n % len(vecinos)] if vecinos else None
            eventos = [
                ('Consorcio asignado', f'Se le asignó el consorcio {edificios[0]}', None, 120),
                ('Solicitud creada', f'Creó la solicitud #{1100 + n * 7} (filtración en cochera) en {edificios[0]}', None, 40),
                ('Mensaje con cliente', 'Respondió una consulta sobre las expensas del mes', vecino, 21),
                ('Presupuesto cargado', f'Cargó un presupuesto de pintura para {edificios[-1]}', None, 14),
                ('Solicitud actualizada', f'Cambió la solicitud #{1100 + n * 7} a "En revisión"', None, 9),
                ('Factura cargada', f'Cargó la factura de limpieza de {edificios[-1]}', None, 5),
                ('Archivo enviado a cliente', 'Envió el reglamento de copropiedad a un propietario', vecino, 2),
                ('Solicitud cerrada', f'Cerró la solicitud #{1100 + n * 7} (filtración en cochera)', None, 1),
            ]
            if len(edificios) > 1:
                eventos.insert(1, ('Consorcio asignado', f'Se le asignó el consorcio {edificios[1]}', None, 90))
            for i, (motivo, descripcion, involucrado, dias) in enumerate(eventos):
                if motivo in motivos:
                    Historial.objects.create(motivo=motivos[motivo], descripcion=descripcion, usuario=a.usuario,
                                             usuario_involucrado=involucrado,
                                             creado_en=ahora - timedelta(days=dias, hours=(n * 3 + i) % 9))

    # --- Cartelera ---
    def _cartelera(self, consorcios):
        for c in consorcios.values():
            CarteleraConsorcio.objects.get_or_create(consorcio=c)
        categorias = {x.codigo: x for x in CategoriaCartelera.objects.all()}
        ahora = timezone.now()
        for consorcio, mail, unidad, categoria, horas, fijada, precio, titulo, texto in AVISOS:
            c = consorcios[consorcio]
            autor = Usuario.objects.get(mail=mail) if mail else c.representante
            pub, creada = PublicacionCartelera.objects.get_or_create(
                consorcio=c, titulo=titulo,
                defaults=dict(autor=autor, unidad=unidad, es_administracion=mail is None, categoria=categorias[categoria],
                              texto=texto, precio=precio, fijada=fijada, creada_en=ahora - timedelta(hours=horas)),
            )
            if creada:
                # "Me sirve" de los vecinos del edificio (menos el autor)
                for p in PropietarioConsorcio.objects.filter(consorcio=c).exclude(usuario=autor)[: 1 + horas % 4]:
                    ReaccionCartelera.objects.get_or_create(publicacion=pub, usuario=p.usuario)
        # Un aviso que la administración ocultó, con su motivo
        c = consorcios['Edificio San Martín']
        vecino = Usuario.objects.filter(mail='jorge.medina@mail.com').first()
        if vecino:
            PublicacionCartelera.objects.get_or_create(
                consorcio=c, titulo='Vendo entradas para el recital del sábado',
                defaults=dict(autor=vecino, unidad='1° B', categoria=categorias['venta'], precio=Decimal('45000'),
                              texto='Dos entradas para campo, las vendo a precio de costo.',
                              estado=PublicacionCartelera.OCULTA, moderada_por=c.representante,
                              motivo_moderacion='Ya no está vigente', moderada_en=ahora - timedelta(hours=3),
                              creada_en=ahora - timedelta(days=6)),
            )

    # --- Suscripciones de administradores y proveedores ---
    def _suscripciones(self):
        planes = {(p.destinatario, p.nombre): p for p in PlanSuscripcion.objects.all()}
        hoy = timezone.localdate()
        este_mes = hoy.replace(day=1)
        usuarios = [(a.usuario, planes[(PlanSuscripcion.ADMINISTRADOR, 'Oro')]) for a in Administrador.objects.select_related('usuario')]
        usuarios += [(u, planes[(PlanSuscripcion.PROVEEDOR, 'Bronce')]) for u in Usuario.objects.filter(rol__rol='Proveedor')]
        for usuario, plan in usuarios:
            s, creada = Suscripcion.objects.get_or_create(usuario=usuario, defaults={'plan': plan, 'desde': _sumar_meses(este_mes, -3)})
            if not creada:
                continue
            for i in (3, 2, 1):
                pago = exp.generar_pago_suscripcion(s, _sumar_meses(este_mes, -i))
                # Pagado unos días antes del vencimiento de ese mes
                cuando = timezone.make_aware(datetime.combine(pago.vencimiento - timedelta(days=3), time(11, 0)))
                exp.pagar_suscripcion(pago, PagoExpensa.MERCADO_PAGO, cuando=cuando)
            exp.generar_pago_suscripcion(s, este_mes)   # el de este mes, pendiente
