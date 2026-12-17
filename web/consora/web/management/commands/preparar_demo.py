"""
Deja los datos listos para mostrar CONSORA en vivo, después de haber ensayado la demo.

0. Cuentas de la demo (Carlos Pérez, Martina Sosa y Ana Fernández): si alguna no está, se vuelve a crear;
   si estaba dada de baja o suspendida, se reactiva; queda con la contraseña de prueba y con su unidad.
1. Expensa para pagar: la última expensa de cada propietario indicado vuelve a quedar pendiente.
   Sus pagos se dan de baja con borrado lógico: siguen en el registro de auditoría.
2. Votación: en cada edificio de Ana Fernández queda una votación común abierta en la que ella todavía
   no votó (si no hay ninguna, se crea).
3. Reclamos de los ensayos: los reclamos de Ana de los últimos días que siguen abiertos se marcan como
   resueltos, para que en la demo el reclamo nuevo sea el único y aparezca arriba de todo.
4. Edificio Mirador: la votación para cambiar a Franco Russo vuelve a quedar con un voto pendiente
   (el de Franco Tomás Russo), aunque en un ensayo ya haya ganado.

Uso:  python manage.py preparar_demo [mail del propietario ...]
En Render (sin consola) se corre al publicar con la variable PREPARAR_DEMO: con «si» usa los propietarios
de siempre, o se le pasan los mails separados por coma. Después de publicar, quitar la variable.
"""
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from web.expensas import _actualizar_estado
from web.management.commands.seed_modulos import PASSWORD_PRUEBA
from web.models import (
    Consorcio, EstadoCuenta, ExpensaUnidad, PagoExpensa, PropietarioConsorcio, Reclamo, Rol, UnidadFuncional, Usuario,
    Votacion,
)

PROPIETARIOS = ['carlos.perez@mail.com', 'martina.sosa@mail.com']   # para pagar en vivo (Jorge y Lucía quedan como prueba)
ANA = 'ana.fernandez@mail.com'
CUENTAS_DEMO = [
    # mail, nombre, edificio, unidad
    ('carlos.perez@mail.com', 'Carlos Pérez', 'Edificio San Martín', '4° B'),
    ('martina.sosa@mail.com', 'Martina Sosa', 'Edificio San Martín', '6° C'),
    (ANA, 'Ana Fernández', 'Edificio Norte', '2° A'),
]
DIAS_DE_ENSAYO = 7


class Command(BaseCommand):
    help = 'Deja los datos listos para la demo: expensas pendientes, una votación abierta y sin reclamos de ensayo.'

    def add_arguments(self, parser):
        parser.add_argument('mails', nargs='*', help='Propietarios que tienen que quedar con la expensa pendiente.')

    @transaction.atomic
    def handle(self, *args, **opciones):
        self._cuentas_demo()
        for mail in opciones['mails'] or PROPIETARIOS:
            self._expensa_pendiente(mail.strip().lower())
        ana = Usuario.objects.filter(mail=ANA).first()
        if ana is None:
            self.stdout.write(f'No está la cuenta {ANA}: no se prepara la votación ni los reclamos.')
            return
        self._votacion_abierta(ana)
        self._cerrar_reclamos(ana)
        from web.management.commands.cargar_datos_demo import votacion_mirador
        votacion_mirador(self.stdout, reiniciar=True)   # a Franco Russo le vuelve a faltar un voto

    def _cuentas_demo(self):
        rol = Rol.objects.filter(rol='Propietario/Residente').first()
        activa = EstadoCuenta.objects.filter(estado='Activa').first()
        for mail, nombre, edificio, unidad in CUENTAS_DEMO:
            cambios = []
            u = Usuario.todos.filter(mail__iexact=mail).first()
            if u is None:
                u = Usuario(mail=mail, name_surname=nombre, rol=rol, estado_cuenta=activa)
                u.set_password(PASSWORD_PRUEBA)
                u.save()
                cambios.append('se volvió a crear')
            else:
                if u.deleted_at:
                    Usuario.todos.filter(pk=u.pk).restaurar()
                    cambios.append('estaba dada de baja y se restauró')
                if activa and u.estado_cuenta_id != activa.pk:
                    u.estado_cuenta = activa
                    u.save(update_fields=['estado_cuenta'])
                    cambios.append('se reactivó')
                if not u.check_password(PASSWORD_PRUEBA):
                    u.set_password(PASSWORD_PRUEBA)
                    u.save(update_fields=['password'])
                    cambios.append('se le puso la contraseña de prueba')
            c = Consorcio.objects.filter(name_consorcio=edificio).first()
            pc = PropietarioConsorcio.todos.filter(usuario=u, consorcio=c).first() if c else None
            if c and pc is None:
                PropietarioConsorcio.objects.create(
                    usuario=u, consorcio=c, unidad=unidad,
                    unidad_funcional=UnidadFuncional.objects.filter(consorcio=c, nombre=unidad).first())
                cambios.append(f'se le asignó {unidad} en {edificio}')
            elif pc and pc.deleted_at:
                PropietarioConsorcio.todos.filter(pk=pc.pk).restaurar()
                cambios.append(f'se le devolvió {pc.unidad or unidad} en {edificio}')
            self.stdout.write(f'{mail}: ' + (', '.join(cambios) if cambios else 'cuenta en orden') + '.')

    def _expensa_pendiente(self, mail):
        u = Usuario.objects.filter(mail=mail).first()
        pc = PropietarioConsorcio.objects.filter(usuario=u, unidad_funcional__isnull=False).first() if u else None
        if pc is None:
            self.stdout.write(f'{mail}: no tiene una unidad cargada.')
            return
        e = (ExpensaUnidad.objects.filter(unidad=pc.unidad_funcional)
             .exclude(estado=ExpensaUnidad.ARRASTRADA).order_by('-liquidacion__periodo').first())
        if e is None:
            self.stdout.write(f'{mail}: no tiene expensas liquidadas.')
            return
        if e.estado == ExpensaUnidad.PENDIENTE:
            self.stdout.write(f'{mail}: la expensa de {e.liquidacion.periodo:%m/%Y} ya estaba pendiente.')
            return
        n = len(e.pagos.all())
        e.pagos.all().delete()   # borrado lógico: el pago de prueba queda en la auditoría
        _actualizar_estado(e)
        self.stdout.write(f'{mail}: la expensa de {e.liquidacion.periodo:%m/%Y} quedó {e.estado} '
                          f'(se dieron de baja {n} pago(s) de prueba).')

    def _votacion_abierta(self, ana):
        ahora = timezone.now()
        for pc in PropietarioConsorcio.objects.filter(usuario=ana).select_related('consorcio'):
            abiertas = Votacion.objects.filter(consorcio=pc.consorcio, tipo=Votacion.COMUN, fecha_limite__gt=ahora)
            libre = abiertas.exclude(votos__usuario=ana).first()
            if libre:
                self.stdout.write(f'Votación abierta para Ana: «{libre.detalle[:60]}».')
                continue
            v = abiertas.first()
            if v:   # ya votó en todas: se le borra el voto de una para que vote en vivo
                v.votos.filter(usuario=ana).delete()
                self.stdout.write(f'Se borró el voto de Ana en «{v.detalle[:60]}».')
            else:
                v = Votacion.objects.create(consorcio=pc.consorcio, tipo=Votacion.COMUN,
                                            detalle='¿Aprobamos pintar el hall de entrada en enero?',
                                            fecha_limite=ahora + timedelta(days=10))
                self.stdout.write(f'Se creó la votación «{v.detalle}».')

    def _cerrar_reclamos(self, ana):
        desde = timezone.now() - timedelta(days=DIAS_DE_ENSAYO)
        n = (Reclamo.objects.filter(usuario=ana, creado_en__gte=desde)
             .exclude(estado=Reclamo.RESUELTO)
             .update(estado=Reclamo.RESUELTO, resuelto_en=timezone.now(),
                     respuesta='Reclamo de prueba cerrado antes de la demo.', visto=True))
        self.stdout.write(f'Reclamos de ensayo de Ana cerrados: {n}.')
