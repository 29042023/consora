"""Cambio de propietario de una unidad (por ejemplo, por una venta).

1. La administración del edificio escribe el email del propietario nuevo.
2. Al propietario actual le llega un mail (y una notificación) con un enlace para confirmar o rechazar.
3. Si confirma, deja la unidad (su cuenta sigue, por si tiene otras) y se invita al nuevo: si ya tiene
   cuenta de propietario se le suma la unidad, si no le llega el enlace para crearla.
Las expensas son de la unidad, así que lo que esté pendiente lo ve el propietario nuevo.
"""
import secrets
from datetime import timedelta

from django.db import transaction
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from . import avisos
from . import expensas as exp
from .models import (CambioPropietario, HistorialConsorcio, InvitacionPropietario, PropietarioConsorcio,
                     Usuario)
from .registro import MAIL_OK, _mail

VALIDEZ = timedelta(days=7)


class CambioError(Exception):
    pass


def pendiente(uf):
    return CambioPropietario.objects.filter(unidad_funcional=uf, estado=CambioPropietario.PENDIENTE).first()


def pedir(request, c, id_unidad, mail, admin):
    """Crea el pedido y le escribe al propietario actual. Devuelve el mensaje para la administración."""
    from .views import PROPIETARIO
    uf = c.unidades_funcionales.filter(pk=id_unidad, activa=True).first()
    if uf is None:
        raise CambioError('No encontramos esa unidad.')
    ocupante = uf.ocupantes.select_related('usuario').first()
    if ocupante is None:
        raise CambioError(f'La unidad {uf.nombre} no tiene propietario registrado: usá «Invitar».')
    anterior = ocupante.usuario
    mail = (mail or '').strip().lower()
    if not MAIL_OK.match(mail):
        raise CambioError('Escribí un email válido.')
    if mail == (anterior.mail or '').lower():
        raise CambioError(f'Ese es el email de {anterior.name_surname}, el propietario actual.')
    existente = Usuario.objects.filter(mail__iexact=mail).select_related('rol').first()
    if existente is not None:
        if existente.rol.rol != PROPIETARIO:
            raise CambioError('Ese email es de una cuenta que no es de propietario.')
        if PropietarioConsorcio.objects.filter(usuario=existente, consorcio=c).exists():
            raise CambioError(f'{existente.name_surname} ya tiene una unidad en este edificio.')

    with transaction.atomic():
        # Si había un pedido sin responder para la unidad, queda reemplazado por este
        CambioPropietario.objects.filter(unidad_funcional=uf, estado=CambioPropietario.PENDIENTE).update(
            estado=CambioPropietario.CANCELADO, token=None, resuelto_en=timezone.now())
        cambio = CambioPropietario.objects.create(
            consorcio=c, unidad_funcional=uf, anterior=anterior, pedido_por=admin, mail_nuevo=mail,
            token=secrets.token_urlsafe(32), vence=timezone.now() + VALIDEZ)

    ruta = reverse('cambio_propietario', args=[cambio.token])
    enlace = request.build_absolute_uri(ruta)
    _mail(anterior.mail, f'CONSORA · Confirmá el cambio de propietario de la unidad {uf.nombre}',
          f'Hola, {anterior.name_surname}:\n\n'
          f'La administración de {c.name_consorcio} ({c.direccion}) pidió pasar la unidad {uf.nombre} a un nuevo propietario '
          f'({mail}), por ejemplo por una venta.\n\n'
          f'Antes de hacer el cambio necesitamos tu confirmación. Entrá a este enlace para confirmarlo o rechazarlo '
          f'(vale {VALIDEZ.days} días):\n\n{enlace}\n\n'
          f'Si confirmás, dejás de ver el edificio en CONSORA. Tu cuenta sigue activa.\n'
          f'Si no reconocés este pedido, rechazalo y hablá con la administración.\n\nEl equipo de CONSORA')
    exp.notificar(anterior, f'Confirmá el cambio de propietario de la unidad {uf.nombre}',
                  f'La administración de {c.name_consorcio} pidió pasar tu unidad a {mail}.', tipo='sistema',
                  link=ruta, consorcio=c)
    return f'Le escribimos a {anterior.name_surname} para que confirme el cambio. Cuando lo confirme, invitamos a {mail}.'


def cancelar(c, id_unidad):
    cambio = CambioPropietario.objects.filter(consorcio=c, unidad_funcional_id=id_unidad,
                                              estado=CambioPropietario.PENDIENTE).select_related('anterior', 'unidad_funcional').first()
    if cambio is None:
        raise CambioError('No hay un cambio de propietario pendiente en esa unidad.')
    cambio.estado, cambio.token, cambio.resuelto_en = CambioPropietario.CANCELADO, None, timezone.now()
    cambio.save(update_fields=['estado', 'token', 'resuelto_en'])
    exp.notificar(cambio.anterior, f'Se canceló el cambio de propietario de la unidad {cambio.unidad_funcional.nombre}',
                  'La administración retiró el pedido. Seguís como propietario.', tipo='sistema', consorcio=c)
    return 'Cancelamos el pedido de cambio de propietario.'


def _avisar_admin(cambio, titulo, texto):
    admin = cambio.pedido_por or cambio.consorcio.representante
    if admin is None:
        return
    exp.notificar(admin, titulo, texto, tipo='sistema', link='/app/expensas', consorcio=cambio.consorcio)
    avisos.enviar_mail(admin, f'CONSORA · {titulo}', texto, link='/app/expensas')


def confirmar(request, cambio):
    """El propietario actual confirmó: deja la unidad y se invita al nuevo."""
    from .registro_edificios import _invitar
    from .views import PROPIETARIO, _registrar_historial
    c, uf, anterior, mail = cambio.consorcio, cambio.unidad_funcional, cambio.anterior, cambio.mail_nuevo
    existente = Usuario.objects.filter(mail__iexact=mail, rol__rol=PROPIETARIO).first()
    if existente is not None and PropietarioConsorcio.objects.filter(usuario=existente, consorcio=c).exists():
        existente = None   # ya entró al edificio por otra unidad: se lo invita igual y la administración decide
    with transaction.atomic():
        PropietarioConsorcio.objects.filter(usuario=anterior, unidad_funcional=uf).delete()
        cambio.estado, cambio.token, cambio.resuelto_en = CambioPropietario.CONFIRMADO, None, timezone.now()
        cambio.save(update_fields=['estado', 'token', 'resuelto_en'])
        InvitacionPropietario.objects.filter(unidad_funcional=uf, estado=InvitacionPropietario.PENDIENTE).delete()
        if existente is not None:
            PropietarioConsorcio.objects.create(usuario=existente, consorcio=c, unidad=uf.nombre, unidad_funcional=uf)
            inv = None
        else:
            inv = InvitacionPropietario.objects.create(consorcio=c, unidad_funcional=uf, mail=mail, vence=timezone.now())
        _registrar_historial(c, HistorialConsorcio.OTRO,
                             f'Cambio de propietario de la unidad {uf.nombre}: {anterior.name_surname} confirmó el pase a {mail}.',
                             anterior)
    if inv is not None:
        _invitar(request, inv, c)
    else:
        exp.notificar(existente, f'Sumamos tu unidad de {c.name_consorcio}', f'Unidad {uf.nombre}.', tipo='sistema',
                      link='/app/consorcios', consorcio=c)
    _avisar_admin(cambio, f'Cambio de propietario confirmado · unidad {uf.nombre}',
                  f'{anterior.name_surname} confirmó el cambio. '
                  + (f'Le sumamos la unidad a {existente.name_surname}.' if existente
                     else f'Le mandamos a {mail} el enlace para crear su cuenta.'))


def rechazar(cambio):
    uf = cambio.unidad_funcional
    cambio.estado, cambio.token, cambio.resuelto_en = CambioPropietario.RECHAZADO, None, timezone.now()
    cambio.save(update_fields=['estado', 'token', 'resuelto_en'])
    _avisar_admin(cambio, f'Cambio de propietario rechazado · unidad {uf.nombre}',
                  f'{cambio.anterior.name_surname} rechazó pasar la unidad a {cambio.mail_nuevo}. Sigue como propietario.')


@require_http_methods(['GET', 'POST'])
def pagina(request, token):
    """Enlace del mail: el propietario actual confirma o rechaza el cambio."""
    cambio = CambioPropietario.objects.filter(token=token).select_related(
        'consorcio', 'unidad_funcional', 'anterior', 'pedido_por').first()
    if cambio is None or cambio.estado != CambioPropietario.PENDIENTE:
        return render(request, 'registro/cambio_propietario.html', {
            'invalido': 'Este pedido ya se respondió o la administración lo canceló.'})
    if cambio.vence < timezone.now():
        return render(request, 'registro/cambio_propietario.html', {
            'invalido': 'Este enlace venció. Si el cambio sigue en pie, la administración te va a mandar uno nuevo.'})
    if request.method == 'POST':
        if request.POST.get('accion') == 'confirmar':
            confirmar(request, cambio)
            return render(request, 'registro/cambio_propietario.html', {'hecho': 'confirmado', 'cambio': cambio})
        if request.POST.get('accion') == 'rechazar':
            rechazar(cambio)
            return render(request, 'registro/cambio_propietario.html', {'hecho': 'rechazado', 'cambio': cambio})
    return render(request, 'registro/cambio_propietario.html', {'cambio': cambio})
