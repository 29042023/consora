"""Remoción de la administración pedida por los propietarios (tablas pedido_remocion y adhesion_remocion,
y votaciones de tipo "remocion").

1. Un propietario pide la remoción con un motivo y, si quiere, una prueba (PDF o foto). El sistema guarda
   junto al pedido los indicadores de reclamos del edificio (abiertos, demorados y urgentes sin resolver).
2. Adhesiones: pasa a votación si en 7 días lo apoya al menos el 20 % de los propietarios (mínimo 2).
   Si no, queda "sin apoyo".
3. Votación de 10 días: Sí / No. Votan solo los propietarios. La administración puede subir su descargo
   (texto y PDF), que se muestra en la votación.
4. Se aprueba si votan "Sí" más de la mitad de todos los propietarios del edificio (no solo de los que votan).
   - Aprobada: el contrato queda rescindido y la administración sigue como máximo 30 días más (transición).
     El edificio se publica enseguida en el Marketplace y sigue el flujo de renovacion.py, sin la
     administración removida entre las opciones.
   - Rechazada: no se puede volver a pedir por 3 meses.
"""
import math
import os
import uuid
from datetime import timedelta

from django.core.files.storage import default_storage
from django.db import transaction
from django.utils import timezone
from django.utils.text import get_valid_filename
from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import renovacion, views
from .expensas import notificar
from .models import (
    AdhesionRemocion, Consorcio, ContratoAdministracion, HistorialConsorcio, PedidoRemocion, Reclamo, TipoReclamo,
    Votacion, VotacionUser,
)
from .templatetags.consora_tags import img_url

DIAS_ADHESION = 7
PORCENTAJE_ADHESION = 20
DIAS_VOTACION = 10
DIAS_TRANSICION = 30
DIAS_BLOQUEO = 90
EXTENSIONES_PRUEBA = ('.pdf', '.jpg', '.jpeg', '.png', '.webp')
TAMANO_MAXIMO = 15 * 1024 * 1024

SI, NO = 'si', 'no'
OPCIONES = [(SI, 'Sí, remover a la administración'), (NO, 'No, que siga')]


def _f(d):
    return timezone.localtime(d).strftime('%d/%m/%Y') if hasattr(d, 'hour') else d.strftime('%d/%m/%Y')


def _propietarios(c):
    return set(c.propietarios.values_list('usuario_id', flat=True))


def adhesiones_necesarias(total):
    return max(min(2, total), math.ceil(total * PORCENTAJE_ADHESION / 100))


def votos_necesarios(total):
    """Más de la mitad de todos los propietarios."""
    return total // 2 + 1


def indicadores(c):
    hoy = timezone.now()
    abiertos = Reclamo.objects.filter(consorcio=c).exclude(estado=Reclamo.RESUELTO)
    return {
        'abiertos': abiertos.count(),
        'demorados': abiertos.filter(creado_en__lt=hoy - timedelta(days=7)).count(),
        'urgentes_abiertos': abiertos.filter(prioridad=TipoReclamo.ALTA).count(),
        'resueltos_90_dias': Reclamo.objects.filter(consorcio=c, estado=Reclamo.RESUELTO,
                                                    resuelto_en__gte=hoy - timedelta(days=90)).count(),
    }


def pedido_activo(c):
    return (PedidoRemocion.objects.filter(consorcio=c, estado__in=[PedidoRemocion.ADHESIONES, PedidoRemocion.VOTACION])
            .select_related('votacion', 'solicitante', 'contrato').first())


def bloqueo_hasta(c):
    """Si la última remoción se rechazó hace menos de 3 meses, hasta cuándo no se puede volver a pedir."""
    ultimo = PedidoRemocion.objects.filter(consorcio=c, estado=PedidoRemocion.RECHAZADO).order_by('-resuelto_en').first()
    if ultimo and ultimo.resuelto_en:
        hasta = ultimo.resuelto_en + timedelta(days=DIAS_BLOQUEO)
        if hasta > timezone.now():
            return hasta
    return None


# ---------------------------------------------------------------------------
# Etapas
# ---------------------------------------------------------------------------

def _abrir_votacion(pedido):
    c = pedido.consorcio
    total = len(_propietarios(c))
    v = Votacion.objects.create(
        consorcio=c, tipo=Votacion.REMOCION, fecha_limite=timezone.now() + timedelta(days=DIAS_VOTACION),
        detalle=(f'Remoción de la administración de {c.name_consorcio} ({pedido.contrato.administrador.name_surname}). '
                 f'Motivo: {pedido.motivo[:300]} Se aprueba si votan "Sí" al menos {votos_necesarios(total)} '
                 f'de los {total} propietarios.'),
    )
    pedido.votacion = v
    pedido.estado = PedidoRemocion.VOTACION
    pedido.save(update_fields=['votacion', 'estado'])
    views._registrar_historial(c, HistorialConsorcio.VOTACION, 'El pedido de remoción de la administración pasó a votación.')
    renovacion._avisar(c, 'Votación de remoción de la administración',
                       f'{c.name_consorcio}: el pedido juntó las adhesiones. Pueden votar hasta el {_f(v.fecha_limite)}.',
                       f'/app/votaciones/{v.pk}', admin=False)
    if c.representante:
        notificar(c.representante, 'Votación de remoción de tu administración',
                  f'{c.name_consorcio}: los propietarios votan tu remoción. Podés subir tu descargo.',
                  tipo='contrato', link='/app/administracion', consorcio=c)
    return v


def _resolver(pedido):
    c = pedido.consorcio
    total = len(_propietarios(c))
    si = VotacionUser.objects.filter(votacion=pedido.votacion, voto=SI).count()
    pedido.resuelto_en = timezone.now()
    if si >= votos_necesarios(total):
        pedido.estado = PedidoRemocion.APROBADO
        pedido.save(update_fields=['estado', 'resuelto_en'])
        k = pedido.contrato
        hoy = timezone.localdate()
        k.rescindido = True
        k.fin = min(k.fin, hoy + timedelta(days=DIAS_TRANSICION))
        if k.votacion and k.votacion.abierta:
            k.votacion.delete()   # una renovación en curso ya no corresponde
            k.votacion = None
        k.save(update_fields=['rescindido', 'fin', 'votacion'])
        b = renovacion.busqueda_de(k)
        if b:
            b.resumen = f'Busca nueva administración: los propietarios votaron la remoción. La actual sigue hasta el {_f(k.fin)}.'
            b.save(update_fields=['resumen'])
        texto = (f'Se aprobó la remoción de {k.administrador.name_surname} ({si} de {total} propietarios). '
                 f'Sigue hasta el {_f(k.fin)} mientras se elige la nueva administración.')
        views._registrar_historial(c, HistorialConsorcio.CONTRATO, texto)
        renovacion._avisar(c, 'Se aprobó la remoción de la administración', f'{c.name_consorcio}: {texto}', '/app/administracion')
    else:
        pedido.estado = PedidoRemocion.RECHAZADO
        pedido.save(update_fields=['estado', 'resuelto_en'])
        texto = (f'No se aprobó la remoción de la administración: votaron "Sí" {si} de {total} propietarios '
                 f'(hacían falta {votos_necesarios(total)}).')
        views._registrar_historial(c, HistorialConsorcio.VOTACION, texto)
        renovacion._avisar(c, 'No se aprobó la remoción de la administración', f'{c.name_consorcio}: {texto}', '/app/administracion')


def _revisar_adhesiones(pedido):
    total = len(_propietarios(pedido.consorcio))
    if pedido.adhesiones.count() >= adhesiones_necesarias(total):
        _abrir_votacion(pedido)
    elif timezone.now() >= pedido.vence_adhesiones:
        pedido.estado = PedidoRemocion.SIN_APOYO
        pedido.resuelto_en = timezone.now()
        pedido.save(update_fields=['estado', 'resuelto_en'])
        views._registrar_historial(pedido.consorcio, HistorialConsorcio.OTRO,
                                   'El pedido de remoción de la administración no juntó las adhesiones necesarias.')


def actualizar():
    for pedido in PedidoRemocion.objects.filter(estado__in=[PedidoRemocion.ADHESIONES, PedidoRemocion.VOTACION]).select_related(
            'consorcio', 'contrato__administrador', 'votacion'):
        with transaction.atomic():
            if pedido.estado == PedidoRemocion.ADHESIONES:
                _revisar_adhesiones(pedido)
            elif pedido.votacion is None or not pedido.votacion.abierta:
                _resolver(pedido)


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------

def _pedido(p, u):
    total = len(_propietarios(p.consorcio))
    si = VotacionUser.objects.filter(votacion=p.votacion, voto=SI).count() if p.votacion_id else 0
    return {
        'id': p.pk, 'estado': p.estado, 'estado_texto': p.get_estado_display(), 'motivo': p.motivo,
        'solicitante': p.solicitante.name_surname, 'creado_en': timezone.localtime(p.creado_en).isoformat(),
        'prueba': img_url(p.prueba), 'indicadores': p.indicadores,
        'adhesiones': p.adhesiones.count(), 'adhesiones_necesarias': adhesiones_necesarias(total),
        'vence_adhesiones': timezone.localtime(p.vence_adhesiones).isoformat(),
        'ya_adheri': p.adhesiones.filter(usuario=u).exists(), 'propietarios': total,
        'votos_si': si, 'votos_necesarios': votos_necesarios(total),
        'descargo': p.descargo or '', 'descargo_pdf': img_url(p.descargo_pdf),
        'descargo_en': timezone.localtime(p.descargo_en).isoformat() if p.descargo_en else None,
        'votacion': {'id': p.votacion_id, 'abierta': p.votacion.abierta,
                     'cierra': timezone.localtime(p.votacion.fecha_limite).isoformat()} if p.votacion_id else None,
        'resuelto_en': timezone.localtime(p.resuelto_en).isoformat() if p.resuelto_en else None,
    }


def estado_consorcio(c, k, u):
    """Lo que la pantalla "Administración" muestra de la remoción en un consorcio."""
    activo = pedido_activo(c)
    ultimo = activo or PedidoRemocion.objects.filter(consorcio=c).select_related('solicitante', 'votacion').first()
    bloqueo = bloqueo_hasta(c)
    es_propietario = u.pk in _propietarios(c)
    return {
        'pedido': _pedido(ultimo, u) if ultimo else None,
        'puedo_pedir': bool(es_propietario and k and not k.rescindido and not activo and not bloqueo),
        'bloqueo_hasta': timezone.localtime(bloqueo).isoformat() if bloqueo else None,
        'soy_propietario': es_propietario,
        'soy_administracion': bool(k and k.administrador_id == u.pk),
        'reglas': {'porcentaje': PORCENTAJE_ADHESION, 'dias_adhesion': DIAS_ADHESION, 'dias_votacion': DIAS_VOTACION,
                   'dias_transicion': DIAS_TRANSICION, 'dias_bloqueo': DIAS_BLOQUEO},
    }


def _guardar(archivo, carpeta):
    nombre = get_valid_filename(os.path.basename(archivo.name))[:120]
    return default_storage.save(f'docs/remociones/{carpeta}/{uuid.uuid4().hex[:8]}_{nombre}', archivo)


def _archivo_invalido(archivo, extensiones):
    return os.path.splitext(archivo.name)[1].lower() not in extensiones or archivo.size > TAMANO_MAXIMO


@api_view(['POST'])
def pedir(request, id_consorcio):
    u = request.user
    c = Consorcio.objects.filter(pk=id_consorcio).first()
    if c is None or u.pk not in _propietarios(c):
        return Response({'errores': ['Solo los propietarios del edificio pueden pedir la remoción.']}, status=403)
    k = renovacion.contrato_actual(c)
    motivo = (request.data.get('motivo') or '').strip()
    prueba = request.FILES.get('prueba')
    errores = []
    if k is None or k.rescindido:
        errores.append('No hay una administración con contrato vigente para remover.')
    elif pedido_activo(c):
        errores.append('Ya hay un pedido de remoción en curso.')
    elif bloqueo_hasta(c):
        errores.append(f'La última remoción se rechazó: se puede volver a pedir desde el {_f(bloqueo_hasta(c))}.')
    if len(motivo) < 20:
        errores.append('Contá el motivo con un poco más de detalle (al menos 20 caracteres).')
    if prueba and _archivo_invalido(prueba, EXTENSIONES_PRUEBA):
        errores.append('La prueba tiene que ser un PDF o una foto de hasta 15 MB.')
    if errores:
        return Response({'errores': errores}, status=400)

    with transaction.atomic():
        p = PedidoRemocion.objects.create(
            consorcio=c, contrato=k, solicitante=u, motivo=motivo[:3000], indicadores=indicadores(c),
            vence_adhesiones=timezone.now() + timedelta(days=DIAS_ADHESION),
            prueba=_guardar(prueba, f'consorcio_{c.pk}') if prueba else None,
        )
        AdhesionRemocion.objects.create(pedido=p, usuario=u)
        views._registrar_historial(c, HistorialConsorcio.OTRO, f'{u.name_surname} pidió la remoción de la administración.', u)
        total = len(_propietarios(c))
        for uid in _propietarios(c) - {u.pk}:
            notificar(c.propietarios.get(usuario_id=uid).usuario, 'Pedido de remoción de la administración',
                      f'{c.name_consorcio}: hacen falta {adhesiones_necesarias(total)} adhesiones en {DIAS_ADHESION} días para votarlo.',
                      tipo='contrato', link='/app/administracion', consorcio=c)
        _revisar_adhesiones(p)
    return Response({'ok': True, 'mensaje': 'Pedido creado. Los demás propietarios ya pueden adherir.'})


@api_view(['POST'])
def adherir(request, id_pedido):
    u = request.user
    p = PedidoRemocion.objects.filter(pk=id_pedido).select_related('consorcio').first()
    if p is None or u.pk not in _propietarios(p.consorcio):
        return Response({'errores': ['Solo los propietarios del edificio pueden adherir.']}, status=403)
    if p.estado != PedidoRemocion.ADHESIONES or timezone.now() >= p.vence_adhesiones:
        return Response({'errores': ['El pedido ya no junta adhesiones.']}, status=400)
    with transaction.atomic():
        AdhesionRemocion.objects.get_or_create(pedido=p, usuario=u)
        _revisar_adhesiones(p)
    return Response({'ok': True, 'mensaje': 'Adhesión registrada.' if p.estado == PedidoRemocion.ADHESIONES
                     else 'Adhesión registrada. El pedido pasó a votación.'})


@api_view(['POST'])
def descargo(request, id_pedido):
    u = request.user
    p = PedidoRemocion.objects.filter(pk=id_pedido).select_related('contrato', 'consorcio').first()
    if p is None or p.contrato.administrador_id != u.pk:
        return Response({'errores': ['Solo la administración del edificio puede subir el descargo.']}, status=403)
    if p.estado not in (PedidoRemocion.ADHESIONES, PedidoRemocion.VOTACION):
        return Response({'errores': ['El pedido ya se resolvió.']}, status=400)
    texto = (request.data.get('descargo') or '').strip()
    pdf = request.FILES.get('pdf')
    if not texto and not pdf and not p.descargo_pdf:
        return Response({'errores': ['Escribí tu descargo o adjuntá un PDF.']}, status=400)
    if pdf and _archivo_invalido(pdf, ('.pdf',)):
        return Response({'errores': ['El descargo tiene que ser un PDF de hasta 15 MB.']}, status=400)
    p.descargo = texto[:3000] or p.descargo
    if pdf:
        p.descargo_pdf = _guardar(pdf, f'pedido_{p.pk}')
    p.descargo_en = timezone.now()
    p.save(update_fields=['descargo', 'descargo_pdf', 'descargo_en'])
    renovacion._avisar(p.consorcio, 'La administración subió su descargo',
                       f'{p.consorcio.name_consorcio}: ya pueden leerlo antes de votar.',
                       f'/app/votaciones/{p.votacion_id}' if p.votacion_id else '/app/administracion', admin=False)
    return Response({'ok': True, 'mensaje': 'Descargo publicado. Los propietarios lo ven en la votación.'})


def datos_votacion(v, u):
    p = PedidoRemocion.objects.filter(votacion=v).select_related('consorcio', 'solicitante', 'contrato__administrador').first()
    if p is None:
        return None
    return {**_pedido(p, u), 'administracion': p.contrato.administrador.name_surname,
            'soy_administracion': p.contrato.administrador_id == u.pk}
