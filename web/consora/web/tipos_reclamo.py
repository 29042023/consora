"""Tipos de reclamo (tabla tipo_reclamo), que maneja el administrador del sistema.

El vecino elige qué le pasa y la prioridad del reclamo sale del tipo. Desde acá se agregan tipos nuevos, se cambian
el nombre, la categoría, la descripción, el ícono o la prioridad, se ordenan y se eliminan.

- GET /api/tipos-reclamo/: todos los tipos (activos y dados de baja) con cuántos reclamos tiene cada uno.
- POST /api/tipos-reclamo/ {nombre, categoria, descripcion, prioridad, icono}: crea un tipo.
- POST /api/tipos-reclamo/<id>/ {accion: 'editar', ...los mismos campos}: lo modifica. Cambiar la prioridad vale
  para los reclamos nuevos; los que ya se cargaron conservan la suya.
- POST /api/tipos-reclamo/<id>/ {accion: 'baja' | 'activar' | 'subir' | 'bajar' | 'eliminar'}.
  Un tipo con reclamos no se puede eliminar (los reclamos lo siguen mostrando): se da de baja y deja de ofrecerse.
"""
import re
import unicodedata

from django.db import transaction
from django.db.models import Count, Max
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .models import Reclamo, TipoReclamo

SISTEMA = 'Administrador del sistema'

# Íconos de Bootstrap Icons que se pueden elegir (los mismos que usan la web y el inicio de la app)
ICONOS = [
    ('bi-fire', 'Fuego / gas'), ('bi-lightning-charge-fill', 'Electricidad'), ('bi-water', 'Agua'),
    ('bi-droplet-half', 'Humedad'), ('bi-exclamation-octagon-fill', 'Emergencia'),
    ('bi-exclamation-triangle-fill', 'Peligro'), ('bi-person-fill-lock', 'Persona atrapada'),
    ('bi-arrow-down-up', 'Ascensor'), ('bi-lightbulb-off', 'Sin luz'), ('bi-door-open', 'Puerta'),
    ('bi-key', 'Llaves / cerradura'), ('bi-shield-exclamation', 'Seguridad'), ('bi-camera-video', 'Cámaras'),
    ('bi-signpost-split', 'Espacios comunes'), ('bi-volume-up', 'Ruidos'), ('bi-stars', 'Limpieza'),
    ('bi-trash3', 'Residuos'), ('bi-bug', 'Plagas'), ('bi-tools', 'Mantenimiento'), ('bi-paint-bucket', 'Pintura'),
    ('bi-tree', 'Jardín'), ('bi-car-front', 'Cochera'), ('bi-bicycle', 'Bicicletas'), ('bi-thermometer-half', 'Calefacción'),
    ('bi-snow', 'Aire acondicionado'), ('bi-plug', 'Servicios'), ('bi-wifi', 'Internet'), ('bi-telephone', 'Portero'),
    ('bi-heart-pulse', 'Salud'), ('bi-house-exclamation', 'Unidad'), ('bi-three-dots', 'Otro'),
    ('bi-exclamation-circle', 'General'),
]
CODIGOS_ICONOS = {c for c, _ in ICONOS}
PRIORIDADES = dict(TipoReclamo.PRIORIDADES)


def _es_sistema(u):
    return u.rol.rol == SISTEMA


def _error(*mensajes, status=400):
    return Response({'errores': list(mensajes)}, status=status)


def _tipo(t, reclamos):
    return {'id': t.pk, 'codigo': t.codigo, 'nombre': t.nombre, 'categoria': t.categoria,
            'descripcion': t.descripcion or '', 'prioridad': t.prioridad, 'icono': t.icono, 'orden': t.orden,
            'activo': t.activo, 'reclamos': reclamos.get(t.pk, 0)}


def _listado():
    reclamos = dict(Reclamo.todos.values('tipo').annotate(n=Count('pk')).values_list('tipo', 'n'))
    tipos = TipoReclamo.objects.order_by('-activo', 'orden', 'pk')
    return {
        'tipos': [_tipo(t, reclamos) for t in tipos],
        'prioridades': [{'valor': v, 'nombre': n} for v, n in TipoReclamo.PRIORIDADES],
        'iconos': [{'valor': v, 'nombre': n} for v, n in ICONOS],
        'categorias': sorted({t.categoria for t in tipos}),
    }


def _codigo(nombre):
    """Código interno único a partir del nombre (también entre los tipos eliminados)."""
    base = unicodedata.normalize('NFKD', nombre).encode('ascii', 'ignore').decode().lower()
    base = re.sub(r'[^a-z0-9]+', '_', base).strip('_')[:24] or 'tipo'
    codigo, n = base, 2
    while TipoReclamo.todos.filter(codigo=codigo).exists():
        codigo, n = f'{base}_{n}', n + 1
    return codigo


def _datos(data, actual=None):
    """Valida los campos del formulario; devuelve (datos, errores)."""
    nombre = ' '.join((data.get('nombre') or '').split())
    categoria = ' '.join((data.get('categoria') or '').split())
    descripcion = ' '.join((data.get('descripcion') or '').split())
    prioridad = data.get('prioridad') or ''
    icono = data.get('icono') or 'bi-exclamation-circle'
    errores = []
    if not 3 <= len(nombre) <= 80:
        errores.append('El nombre tiene que tener entre 3 y 80 caracteres.')
    elif TipoReclamo.objects.filter(nombre__iexact=nombre).exclude(pk=getattr(actual, 'pk', None)).exists():
        errores.append(f'Ya hay un tipo de reclamo que se llama «{nombre}».')
    if not 2 <= len(categoria) <= 40:
        errores.append('La categoría tiene que tener entre 2 y 40 caracteres.')
    if len(descripcion) > 160:
        errores.append('La descripción puede tener hasta 160 caracteres.')
    if prioridad not in PRIORIDADES:
        errores.append('Elegí la prioridad: alta, media o baja.')
    if icono not in CODIGOS_ICONOS:
        errores.append('Elegí un ícono de la lista.')
    return dict(nombre=nombre, categoria=categoria[:1].upper() + categoria[1:], descripcion=descripcion or None,
                prioridad=prioridad, icono=icono), errores


@api_view(['GET', 'POST'])
def tipos(request):
    if not _es_sistema(request.user):
        return _error('Solo el administrador del sistema maneja los tipos de reclamo.', status=403)
    if request.method == 'GET':
        return Response(_listado())
    datos, errores = _datos(request.data)
    if errores:
        return _error(*errores)
    with transaction.atomic():
        orden = (TipoReclamo.objects.aggregate(m=Max('orden'))['m'] or 0) + 1
        t = TipoReclamo.objects.create(codigo=_codigo(datos['nombre']), orden=orden, activo=True, **datos)
    return Response({'ok': True, 'mensaje': f'Agregaste el tipo «{t.nombre}». Ya lo pueden elegir los vecinos en la web y en la app.',
                     **_listado()}, status=201)


def _activos_sin(t):
    return TipoReclamo.objects.filter(activo=True).exclude(pk=t.pk).count()


@api_view(['POST'])
def tipo(request, id_tipo):
    if not _es_sistema(request.user):
        return _error('Solo el administrador del sistema maneja los tipos de reclamo.', status=403)
    t = TipoReclamo.objects.filter(pk=id_tipo).first()
    if t is None:
        return _error('No encontramos ese tipo de reclamo.', status=404)
    accion = request.data.get('accion') or 'editar'
    usados = Reclamo.todos.filter(tipo=t).count()

    if accion == 'editar':
        datos, errores = _datos(request.data, actual=t)
        if errores:
            return _error(*errores)
        cambia_prioridad = datos['prioridad'] != t.prioridad
        for campo, valor in datos.items():
            setattr(t, campo, valor)
        t.save()
        mensaje = f'Guardaste los cambios de «{t.nombre}».'
        if cambia_prioridad:
            mensaje += (f' Los reclamos nuevos de este tipo van a tener prioridad {PRIORIDADES[t.prioridad].lower()};'
                        ' los que ya estaban cargados conservan la suya.')
        return Response({'ok': True, 'mensaje': mensaje, **_listado()})

    if accion in ('baja', 'eliminar') and t.activo and not _activos_sin(t):
        return _error('Tiene que quedar al menos un tipo de reclamo activo para que los vecinos puedan reclamar.')

    if accion == 'baja':
        t.activo = False
        t.save(update_fields=['activo'])
        return Response({'ok': True, 'mensaje': f'Diste de baja «{t.nombre}»: ya no aparece para cargar reclamos.', **_listado()})

    if accion == 'activar':
        t.activo = True
        t.save(update_fields=['activo'])
        return Response({'ok': True, 'mensaje': f'«{t.nombre}» vuelve a aparecer para cargar reclamos.', **_listado()})

    if accion in ('subir', 'bajar'):
        lista = list(TipoReclamo.objects.filter(activo=t.activo).order_by('orden', 'pk'))
        i = next(n for n, x in enumerate(lista) if x.pk == t.pk)
        j = i - 1 if accion == 'subir' else i + 1
        if 0 <= j < len(lista):
            lista[i], lista[j] = lista[j], lista[i]
            with transaction.atomic():
                for n, x in enumerate(lista):
                    if x.orden != n:
                        x.orden = n
                        x.save(update_fields=['orden'])
        return Response({'ok': True, 'mensaje': '', **_listado()})

    if accion == 'eliminar':
        if usados:
            t.activo = False
            t.save(update_fields=['activo'])
            return Response({'ok': True, 'mensaje': (
                f'«{t.nombre}» tiene {usados} reclamo{"s" if usados != 1 else ""} cargado{"s" if usados != 1 else ""}, '
                'así que no se puede borrar: lo dimos de baja. Ya no aparece para reclamar y los reclamos anteriores lo conservan.'),
                **_listado()})
        nombre = t.nombre
        t.delete()
        return Response({'ok': True, 'mensaje': f'Eliminaste el tipo «{nombre}».', **_listado()})

    return _error('Acción no válida.')
