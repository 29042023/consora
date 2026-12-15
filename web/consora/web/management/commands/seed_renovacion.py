"""Datos de ejemplo de contratos de administración y su renovación.

- Edificio Norte: le faltan 10 días, ya tiene abierta la votación de renovación con dos propuestas.
- Edificio San Martín: los propietarios votan la remoción de la administración (pedido con descargo).
- El resto: contrato vigente.
Se puede correr varias veces: borra y vuelve a crear estos datos.
"""
from datetime import timedelta

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand
from django.utils import timezone

from web import remocion, renovacion
from web.models import (
    AdhesionRemocion, Asistente, AsistenteConsorcio, BusquedaAdministracion, PedidoRemocion, Consorcio, ContratoAdministracion, PostulacionAdministracion, Usuario, Votacion,
    VotacionUser,
)


def _pdf(lineas):
    """PDF de una página con texto simple (sin dependencias)."""
    texto = ' '.join(f'({l.replace("(", "[").replace(")", "]")}) Tj T*' for l in lineas)
    flujo = f'BT /F1 13 Tf 16 TL 60 780 Td {texto} ET'.encode('latin-1', 'replace')
    objetos = [
        b'<< /Type /Catalog /Pages 2 0 R >>',
        b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
        b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>',
        b'<< /Length ' + str(len(flujo)).encode() + b' >>\nstream\n' + flujo + b'\nendstream',
        b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>',
    ]
    salida = bytearray(b'%PDF-1.4\n')
    posiciones = []
    for i, o in enumerate(objetos, 1):
        posiciones.append(len(salida))
        salida += f'{i} 0 obj\n'.encode() + o + b'\nendobj\n'
    xref = len(salida)
    salida += f'xref\n0 {len(objetos) + 1}\n0000000000 65535 f \n'.encode()
    for p in posiciones:
        salida += f'{p:010d} 00000 n \n'.encode()
    salida += f'trailer\n<< /Size {len(objetos) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n'.encode()
    return bytes(salida)


def _guardar_propuesta(busqueda, admin, consorcio, honorarios, puntos):
    lineas = [f'Propuesta de administracion - {consorcio.name_consorcio}', '',
              f'Administracion: {admin.name_surname}', f'Honorarios mensuales: $ {honorarios:,.0f}'.replace(',', '.'),
              'Plazo: 12 meses', ''] + puntos
    nombre = f'docs/administracion/busqueda_{busqueda.pk}/propuesta_{admin.pk}.pdf'
    if default_storage.exists(nombre):
        default_storage.delete(nombre)
    return default_storage.save(nombre, ContentFile(_pdf(lineas)))


class Command(BaseCommand):
    help = 'Carga contratos de administración de ejemplo (uno en votación y otro en el Marketplace).'

    def handle(self, *args, **options):
        hoy = timezone.localdate()
        maria = Usuario.objects.filter(mail='maria.gonzalez@consora.com').first()
        franco = Usuario.objects.filter(mail='tomasfrancorusso@gmail.com').first()
        if not (maria and franco):
            self.stdout.write('Faltan los administradores de ejemplo: corré primero seed_data.')
            return

        # Si una prueba cambió la administración, vuelve a la de los datos de ejemplo
        Consorcio.objects.filter(name_consorcio__in=['Edificio Norte', 'Edificio San Martín']).update(representante=franco)
        for mail, nombre in [('valentina.lopez@consora.com.ar', 'Edificio Norte'), ('tomas.acosta@consora.com.ar', 'Edificio Norte'),
                             ('valentina.lopez@consora.com.ar', 'Edificio San Martín')]:
            asistente = Asistente.objects.filter(usuario__mail=mail).first()
            consorcio = Consorcio.objects.filter(name_consorcio=nombre).first()
            if asistente and consorcio:
                AsistenteConsorcio.objects.get_or_create(asistente=asistente, consorcio=consorcio)

        Votacion.todos.filter(tipo__in=[Votacion.RENOVACION, Votacion.REMOCION]).borrar_definitivo()
        PedidoRemocion.todos.all().borrar_definitivo()
        BusquedaAdministracion.todos.filter(contrato__isnull=False).borrar_definitivo()
        ContratoAdministracion.todos.all().borrar_definitivo()

        fines = {'Edificio Norte': 10, 'Edificio San Martín': 150}
        for i, c in enumerate(Consorcio.objects.filter(representante__isnull=False).order_by('pk')):
            dias = fines.get(c.name_consorcio, 150 + 60 * i)
            fin = hoy + timedelta(days=dias)
            inicio = fin.replace(year=fin.year - 1) + timedelta(days=1)
            ContratoAdministracion.objects.create(consorcio=c, administrador=c.representante, inicio=inicio, fin=fin,
                                                  honorarios=180000 + 15000 * i)

        renovacion.actualizar()   # publica en el Marketplace y abre la votación según la fecha

        norte = Consorcio.objects.filter(name_consorcio='Edificio Norte').first()
        san_martin = Consorcio.objects.filter(name_consorcio='Edificio San Martín').first()
        propuestas = []
        if norte:
            b = BusquedaAdministracion.objects.get(consorcio=norte, contrato__isnull=False, activa=True)
            propuestas = [
                (b, norte.representante, 205000, 'Renuevo el contrato por 12 meses. Mantengo el equipo y los asistentes.',
                 ['Continuidad del equipo actual.', 'Liquidacion de expensas antes del dia 5.', 'Atencion de reclamos urgentes 24 hs.']),
                (b, maria, 190000, 'Administramos 3 edificios en la zona. Incluimos visita semanal y app para vecinos.',
                 ['Visita semanal al edificio.', 'Asamblea trimestral por Google Meet.', 'Carga automatica de facturas.']),
            ]
        for b, admin, honorarios, mensaje, puntos in propuestas:
            PostulacionAdministracion.objects.create(
                busqueda=b, administrador=admin, honorarios=honorarios, mensaje=mensaje,
                propuesta_pdf=_guardar_propuesta(b, admin, b.consorcio, honorarios, puntos))
            b.postulaciones += 1
            b.save(update_fields=['postulaciones'])

        # Un propietario de Edificio Norte ya votó renovar
        if norte:
            k = renovacion.contrato_actual(norte)
            renovar = PostulacionAdministracion.objects.filter(busqueda__consorcio=norte, administrador=norte.representante).first()
            votante = norte.propietarios.select_related('usuario').first()
            if k and k.votacion and renovar and votante:
                VotacionUser.objects.create(votacion=k.votacion, usuario=votante.usuario, voto=str(renovar.pk))

        # Edificio San Martín: pedido de remoción ya en votación, con descargo de la administración
        if san_martin:
            vecinos = [p.usuario for p in san_martin.propietarios.select_related('usuario').order_by('pk')]
            k = renovacion.contrato_actual(san_martin)
            if k and len(vecinos) >= 2:
                pedido = PedidoRemocion.objects.create(
                    consorcio=san_martin, contrato=k, solicitante=vecinos[0], indicadores=remocion.indicadores(san_martin),
                    vence_adhesiones=timezone.now() + timedelta(days=remocion.DIAS_ADHESION),
                    motivo=('Los reclamos urgentes tardan semanas en resolverse: la pérdida de agua del 3° piso lleva '
                            'más de un mes y no hubo respuesta a los mensajes del consejo.'))
                for v in vecinos[:2]:
                    AdhesionRemocion.objects.create(pedido=pedido, usuario=v)
                remocion.actualizar()
                pedido.refresh_from_db()
                pedido.descargo = ('La pérdida depende de un trabajo en la unidad del 4° piso, que no dio acceso. '
                                   'Adjunto las notas enviadas y el presupuesto aprobado.')
                pedido.descargo_en = timezone.now()
                pedido.save(update_fields=['descargo', 'descargo_en'])
                if pedido.votacion:
                    VotacionUser.objects.create(votacion=pedido.votacion, usuario=vecinos[0], voto=remocion.SI)

        self.stdout.write(self.style.SUCCESS(
            f'Contratos de administración: {ContratoAdministracion.objects.count()}, '
            f'postulaciones: {PostulacionAdministracion.objects.filter(busqueda__contrato__isnull=False).count()}.'))
