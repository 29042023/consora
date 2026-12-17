"""Vencimiento y renovación del contrato de administración (tablas contrato_administracion y
postulacion_administracion, y votaciones de tipo "renovacion").

1. A 2 meses del fin del contrato, el edificio se publica en el Marketplace de consorcios: las administraciones
   se postulan con sus honorarios y un PDF con la propuesta, y los propietarios ven las postulaciones y pueden
   recorrer las demás administraciones. La administración actual también se postula: esa es su renovación.
2. A 2 semanas del fin se abre una votación especial. Las opciones son las postulaciones (cada una con su PDF).
   Si solo está la de la administración actual, se vota "Renovar" o "No renovar".
3. Si una administración suma el voto de más de la mitad de todos los propietarios, gana en ese momento
   (los votos que faltan ya no cambian el resultado). Si no, al vencer gana la opción más votada. Si gana una administración, se le hace un contrato nuevo por un año
   (si es otra, pasa a administrar el consorcio). Si hay empate, nadie votó o gana "No renovar" sin otra
   administración, el contrato actual se prorroga 30 días y se vuelve a votar.

No hay tareas programadas (Render gratis no las tiene): las etapas se actualizan cada vez que alguien entra.
"""
import os
import uuid
from datetime import datetime, time, timedelta
from decimal import Decimal, InvalidOperation

from django.core.files.storage import default_storage
from django.db import transaction
from django.utils import timezone
from django.utils.text import get_valid_filename
from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import views
from .expensas import notificar
from .models import (
    AsistenteConsorcio, BusquedaAdministracion, ContratoAdministracion, HistorialConsorcio,
    PostulacionAdministracion, UnidadFuncional, Usuario, Votacion,
)
from .templatetags.consora_tags import img_url

DIAS_MARKETPLACE = 60
DIAS_VOTACION = 14
DIAS_PRORROGA = 30
NO_RENOVAR = 'no'
TAMANO_MAXIMO_PDF = 15 * 1024 * 1024


def _f(d):
    return d.strftime('%d/%m/%Y')


def _un_anio_despues(inicio):
    try:
        return inicio.replace(year=inicio.year + 1) - timedelta(days=1)
    except ValueError:   # 29 de febrero
        return inicio.replace(year=inicio.year + 1, day=28)


def _cierre(fin):
    """La votación cierra al terminar el último día del contrato."""
    return timezone.make_aware(datetime.combine(fin, time(23, 59)))


def _avisar(consorcio, titulo, texto, link, admin=True):
    destinos = {p.usuario for p in consorcio.propietarios.select_related('usuario')}
    if admin and consorcio.representante:
        destinos.add(consorcio.representante)
    for u in destinos:
        notificar(u, titulo, texto, tipo='contrato', link=link, consorcio=consorcio)


def contrato_actual(consorcio):
    return (ContratoAdministracion.objects.filter(consorcio=consorcio)
            .exclude(estado=ContratoAdministracion.FINALIZADO).order_by('-inicio').first())


def busqueda_de(contrato):
    return contrato.busquedas.filter(activa=True).order_by('-creada_en').first()


def busqueda_de_votacion(votacion):
    return (BusquedaAdministracion.objects.filter(consorcio=votacion.consorcio, contrato__isnull=False,
                                                  creada_en__lte=votacion.fecha)
            .select_related('contrato').order_by('-creada_en').first())


def opciones(votacion):
    """Opciones de una votación de renovación: (valor, texto, postulación)."""
    b = busqueda_de_votacion(votacion)
    if b is None:
        return []
    actual = b.contrato.administrador_id
    salida = []
    for p in b.propuestas.select_related('administrador').order_by('creada_en'):
        if p.administrador_id == actual and b.contrato.rescindido:
            continue   # los propietarios votaron su remoción: no puede seguir
        if p.administrador_id == actual:
            salida.insert(0, (str(p.pk), f'Renovar con {p.administrador.name_surname}', p))
        else:
            salida.append((str(p.pk), f'Cambiar a {p.administrador.name_surname}', p))
    if len(salida) == 1 and salida[0][2].administrador_id == actual and not b.contrato.rescindido:
        salida.append((NO_RENOVAR, 'No renovar', None))
    return salida


def etapa(contrato, hoy=None):
    hoy = hoy or timezone.localdate()
    if contrato.estado == ContratoAdministracion.FINALIZADO:
        return 'finalizado'
    if hoy >= contrato.fin - timedelta(days=DIAS_VOTACION):
        return 'votacion'
    if hoy >= contrato.fin - timedelta(days=DIAS_MARKETPLACE):
        return 'marketplace'
    return 'vigente'


# ---------------------------------------------------------------------------
# Etapas
# ---------------------------------------------------------------------------

def _publicar(contrato):
    c = contrato.consorcio
    b = BusquedaAdministracion.objects.create(
        nombre=c.name_consorcio, direccion=c.direccion, zona=c.direccion,
        resumen=(f'Busca nueva administración: los propietarios votaron la remoción. La actual sigue hasta el {_f(contrato.fin)}.'
                 if contrato.rescindido else f'Su contrato de administración vence el {_f(contrato.fin)}.'),
        descripcion=c.descripcion or '', unidades=UnidadFuncional.objects.filter(consorcio=c).count(),
        contacto='Consejo de propietarios', consorcio=c, contrato=contrato, icono='bi-arrow-repeat', tema='indigo',
    )
    contrato.estado = ContratoAdministracion.EN_RENOVACION
    contrato.save(update_fields=['estado'])
    views._registrar_historial(c, HistorialConsorcio.CONTRATO,
                               f'El edificio se publicó en el Marketplace: el contrato de administración vence el {_f(contrato.fin)}.')
    _avisar(c, 'Faltan 2 meses para el vencimiento de la administración',
            f'{c.name_consorcio}: el contrato vence el {_f(contrato.fin)}. Ya pueden ver las administraciones que se postulan.',
            '/app/administracion')
    return b


def _abrir_votacion(contrato):
    c = contrato.consorcio
    v = Votacion.objects.create(
        consorcio=c, tipo=Votacion.RENOVACION, fecha_limite=_cierre(contrato.fin),
        detalle=(f'Renovación de la administración de {c.name_consorcio}. El contrato con '
                 f'{contrato.administrador.name_surname} vence el {_f(contrato.fin)}. '
                 f'Cada opción tiene su propuesta en PDF. Si una administración suma el voto de más de la mitad de los '
                 f'propietarios, gana en ese momento; si no, al cierre gana la opción más votada.'),
    )
    contrato.votacion = v
    contrato.save(update_fields=['votacion'])
    _avisar(c, 'Votación de renovación de la administración',
            f'{c.name_consorcio}: ya pueden votar hasta el {_f(contrato.fin)}.', f'/app/votaciones/{v.pk}')
    return v


def _resolver(contrato):
    v = contrato.votacion
    c = contrato.consorcio
    resultados, _ = views._resultados(v)
    maximo = max((r['cantidad'] for r in resultados), default=0)
    ganadores = [r for r in resultados if maximo > 0 and r['cantidad'] == maximo]
    ganador = ganadores[0] if len(ganadores) == 1 else None
    postulacion = ganador['propuesta'] if ganador else None
    b = busqueda_de(contrato)

    if postulacion is None:
        # Empate, nadie votó o ganó "No renovar" sin otra administración: prórroga y se vuelve a votar
        contrato.fin += timedelta(days=DIAS_PRORROGA)
        contrato.prorrogas += 1
        contrato.votacion = None
        contrato.save(update_fields=['fin', 'prorrogas', 'votacion'])
        if b:
            b.resumen = f'Contrato prorrogado: vence el {_f(contrato.fin)}.'
            b.save(update_fields=['resumen'])
        motivo = 'hubo empate' if len(ganadores) > 1 else ('ganó "No renovar"' if ganador else 'nadie votó')
        views._registrar_historial(c, HistorialConsorcio.CONTRATO,
                                   f'Votación de renovación sin resultado ({motivo}): el contrato se prorrogó hasta el {_f(contrato.fin)}.')
        _avisar(c, 'Se prorrogó el contrato de administración',
                f'{c.name_consorcio}: {motivo}. El contrato sigue hasta el {_f(contrato.fin)} y se vuelve a votar.',
                '/app/administracion')
        return

    inicio = contrato.fin + timedelta(days=1)
    nuevo = ContratoAdministracion.objects.create(
        consorcio=c, administrador=postulacion.administrador, inicio=inicio, fin=_un_anio_despues(inicio),
        honorarios=postulacion.honorarios, contrato_pdf=postulacion.propuesta_pdf,
    )
    contrato.estado = ContratoAdministracion.FINALIZADO
    contrato.save(update_fields=['estado'])
    BusquedaAdministracion.objects.filter(contrato=contrato).update(activa=False)

    anterior = contrato.administrador
    if postulacion.administrador_id != anterior.pk:
        c.representante = postulacion.administrador
        c.save(update_fields=['representante'])
        # Los asistentes eran de la administración anterior
        AsistenteConsorcio.objects.filter(consorcio=c).delete()
        texto = f'Por votación, {postulacion.administrador.name_surname} reemplaza a {anterior.name_surname} desde el {_f(inicio)}.'
        notificar(anterior, 'Terminó tu contrato de administración', f'{c.name_consorcio}: {texto}',
                  tipo='contrato', consorcio=c)
    else:
        texto = f'Por votación se renovó el contrato con {anterior.name_surname} hasta el {_f(nuevo.fin)}.'
    views._registrar_historial(c, HistorialConsorcio.CONTRATO, texto)
    _avisar(c, 'Resultado de la votación de administración', f'{c.name_consorcio}: {texto}', '/app/administracion')
    for p in BusquedaAdministracion.objects.get(pk=b.pk).propuestas.exclude(pk=postulacion.pk) if b else []:
        if p.administrador_id != anterior.pk:
            notificar(p.administrador, 'El edificio eligió otra administración',
                      f'{c.name_consorcio} eligió otra propuesta.', tipo='contrato')


def cerrar_si_hay_mayoria(votacion):
    """Después de cada voto: si una administración ya tiene el voto de más de la mitad de todos los propietarios,
    la votación se cierra y se resuelve en el momento. Devuelve la postulación ganadora o None."""
    from .remocion import votos_necesarios
    contrato = ContratoAdministracion.objects.filter(votacion=votacion).exclude(
        estado=ContratoAdministracion.FINALIZADO).select_related('consorcio', 'administrador').first()
    if contrato is None or not votacion.abierta:
        return None
    necesarios = votos_necesarios(votacion.consorcio.propietarios.count())
    validas = {valor: p for valor, _, p in opciones(votacion) if p is not None}
    conteo = {}
    for voto in votacion.votos.values_list('voto', flat=True):
        conteo[voto] = conteo.get(voto, 0) + 1
    ganador = next((validas[v] for v, n in conteo.items() if v in validas and n >= necesarios), None)
    if ganador is None:
        return None
    with transaction.atomic():
        votacion.fecha_limite = timezone.now()
        votacion.save(update_fields=['fecha_limite'])
        _resolver(contrato)
    return ganador


def actualizar():
    """Avanza las etapas de los contratos que están a 2 meses o menos de vencer."""
    from . import avisos, cambio_cuenta, remocion
    avisos.actualizar()
    remocion.actualizar()
    cambio_cuenta.actualizar()
    hoy = timezone.localdate()
    pendientes = (ContratoAdministracion.objects.exclude(estado=ContratoAdministracion.FINALIZADO)
                  .filter(fin__lte=hoy + timedelta(days=DIAS_MARKETPLACE))
                  .select_related('consorcio', 'administrador', 'votacion'))
    for contrato in pendientes:
        with transaction.atomic():
            if busqueda_de(contrato) is None:
                _publicar(contrato)
            if contrato.votacion and not contrato.votacion.abierta:
                _resolver(contrato)
            if (contrato.estado != ContratoAdministracion.FINALIZADO and contrato.votacion is None
                    and hoy >= contrato.fin - timedelta(days=DIAS_VOTACION)):
                _abrir_votacion(contrato)


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------

def _persona(u):
    return {'id': u.pk, 'nombre': u.name_surname, 'img': img_url(u.img), 'iniciales': u.iniciales, 'mail': u.mail}


def _cant_consorcios(u):
    return u.consorcios_administrados.count()


def _postulacion(p, actual_id):
    return {'id': p.pk, 'administracion': {**_persona(p.administrador), 'consorcios': _cant_consorcios(p.administrador)},
            'honorarios': str(p.honorarios), 'mensaje': p.mensaje or '', 'pdf': img_url(p.propuesta_pdf),
            'es_actual': p.administrador_id == actual_id, 'fecha': timezone.localtime(p.creada_en).isoformat()}


def _contrato(k):
    hoy = timezone.localdate()
    return {'id': k.pk, 'administracion': _persona(k.administrador), 'inicio': k.inicio.isoformat(),
            'fin': k.fin.isoformat(), 'honorarios': str(k.honorarios) if k.honorarios is not None else None,
            'pdf': img_url(k.contrato_pdf), 'estado': k.estado, 'rescindido': k.rescindido, 'estado_texto': k.get_estado_display(),
            'etapa': etapa(k, hoy), 'dias_restantes': (k.fin - hoy).days, 'prorrogas': k.prorrogas,
            'fecha_marketplace': (k.fin - timedelta(days=DIAS_MARKETPLACE)).isoformat(),
            'fecha_votacion': (k.fin - timedelta(days=DIAS_VOTACION)).isoformat()}


@api_view(['GET'])
def administracion(request):
    """Contrato de administración de cada consorcio del usuario, sus postulaciones y las administraciones de CONSORA."""
    u = request.user
    if not views._rol_permitido(u, views.ASISTENTE, views.PROPIETARIO):
        return Response({'errores': ['No tenés acceso a esta sección.']}, status=403)
    from . import remocion
    actualizar()
    salida = []
    for c in views._consorcios_del_usuario(u).order_by('name_consorcio'):
        k = contrato_actual(c)
        b = busqueda_de(k) if k else None
        v = k.votacion if k else None
        salida.append({
            'id': c.pk, 'nombre': c.name_consorcio, 'direccion': c.direccion,
            'contrato': _contrato(k) if k else None,
            'busqueda_id': b.pk if b else None,
            'postulaciones': [_postulacion(p, k.administrador_id) for p in b.propuestas.select_related('administrador')] if b else [],
            'votacion': {'id': v.pk, 'abierta': v.abierta, 'cierra': timezone.localtime(v.fecha_limite).isoformat()} if v else None,
            'remocion': remocion.estado_consorcio(c, k, u),
            'anteriores': [_contrato(x) for x in c.contratos_administracion.filter(estado=ContratoAdministracion.FINALIZADO)
                           .select_related('administrador')],
        })
    # El listado de administraciones es para que los propietarios conozcan otras opciones; la administración
    # y sus asistentes no ven a la competencia
    admins = (Usuario.objects.filter(rol__rol='Administrador/a').select_related('administrador')
              .order_by('name_surname')) if u.rol.rol == views.PROPIETARIO else Usuario.objects.none()
    return Response({
        'consorcios': salida,
        'administraciones': [{**_persona(a), 'consorcios': _cant_consorcios(a),
                              'matricula': getattr(getattr(a, 'administrador', None), 'matricula', None)} for a in admins],
        'soy_admin': views._es_admin(u),
        'reglas': {'marketplace': DIAS_MARKETPLACE, 'votacion': DIAS_VOTACION, 'prorroga': DIAS_PRORROGA},
    })


@api_view(['POST'])
def postular(request, id_busqueda):
    """Una administración se postula a un edificio del Marketplace con honorarios y propuesta en PDF."""
    u = request.user
    if u.rol.rol != 'Administrador/a':
        return Response({'errores': ['Solo las administraciones se pueden postular.']}, status=403)
    b = BusquedaAdministracion.objects.filter(pk=id_busqueda, activa=True).select_related('contrato').first()
    if b is None:
        return Response({'errores': ['Ese edificio ya no busca administración.']}, status=404)
    try:
        honorarios = Decimal(str(request.data.get('honorarios', '')).replace('.', '').replace(',', '.'))
    except InvalidOperation:
        honorarios = None
    pdf = request.FILES.get('pdf')
    errores = []
    if honorarios is None or honorarios <= 0:
        errores.append('Indicá los honorarios mensuales.')
    if pdf is None:
        errores.append('Adjuntá la propuesta en PDF.')
    elif os.path.splitext(pdf.name)[1].lower() != '.pdf' or pdf.size > TAMANO_MAXIMO_PDF:
        errores.append('La propuesta tiene que ser un PDF de hasta 15 MB.')
    if b.contrato and b.contrato.votacion and not b.contrato.votacion.abierta:
        errores.append('La votación ya cerró.')
    if b.contrato and b.contrato.rescindido and b.contrato.administrador_id == u.pk:
        errores = ['Los propietarios votaron tu remoción: no podés postularte a este edificio.']
    if errores:
        return Response({'errores': errores}, status=400)

    nombre = get_valid_filename(os.path.basename(pdf.name))[:120]
    ruta = default_storage.save(f'docs/administracion/busqueda_{b.pk}/{uuid.uuid4().hex[:8]}_{nombre}', pdf)
    p, creada = PostulacionAdministracion.objects.update_or_create(
        busqueda=b, administrador=u,
        defaults={'honorarios': honorarios, 'mensaje': (request.data.get('mensaje') or '').strip()[:2000],
                  'propuesta_pdf': ruta})
    if creada:
        b.postulaciones += 1
        b.save(update_fields=['postulaciones'])
        if b.consorcio:
            es_actual = b.contrato and b.contrato.administrador_id == u.pk
            _avisar(b.consorcio, 'Propuesta de renovación' if es_actual else 'Nueva administración postulada',
                    f'{u.name_surname} subió su propuesta para {b.nombre}.', '/app/administracion', admin=False)
    return Response({'ok': True, 'mensaje': 'Propuesta enviada.' if creada else 'Propuesta actualizada.',
                     'postulacion': _postulacion(p, b.contrato.administrador_id if b.contrato else None)})


def datos_busqueda(b, u):
    """Datos de renovación que se suman a la ficha del Marketplace."""
    k = b.contrato
    mia = b.propuestas.filter(administrador=u).first()
    return {
        'es_renovacion': k is not None,
        'vence': k.fin.isoformat() if k else None,
        'soy_actual': bool(k and k.administrador_id == u.pk),
        'votacion_abierta': bool(k and k.votacion and k.votacion.abierta),
        'mi_postulacion': _postulacion(mia, k.administrador_id if k else None) if mia else None,
        'puedo_postularme': u.rol.rol == 'Administrador/a' and not (k and k.rescindido and k.administrador_id == u.pk),
        'rescindido': bool(k and k.rescindido),
    }


def datos_votacion(v):
    """Propuestas de una votación de renovación, para mostrarlas con su PDF."""
    b = busqueda_de_votacion(v)
    if b is None:
        return None
    k = b.contrato
    return {'contrato': _contrato(k),
            'propuestas': [_postulacion(p, k.administrador_id) for p in b.propuestas.select_related('administrador')]}
