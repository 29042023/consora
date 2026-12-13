"""Catálogo de tipos de reclamo con la prioridad que le corresponde a cada uno.

El vecino elige qué le pasa; la prioridad no la elige él, sale de esta tabla:
- alta (rojo): riesgo para las personas (gas, electricidad, agua en cantidad, fuego, alguien atrapado).
- media (naranja): algo roto que afecta a todo el edificio pero sin riesgo inmediato.
- baja (amarillo): quejas, convivencia, limpieza, mantenimiento y servicios básicos.
"""

# (código, nombre, categoría, descripción, prioridad, ícono de Bootstrap)
TIPOS_RECLAMO = [
    ('gas', 'Olor o pérdida de gas', 'Gas', 'Olor a gas en pasillos, cocheras o en una unidad.', 'alta', 'bi-fire'),
    ('electricidad', 'Problema eléctrico', 'Electricidad', 'Chispas, cables a la vista, tablero que salta o huele a quemado.', 'alta', 'bi-lightning-charge-fill'),
    ('inundacion', 'Pérdida de agua grande', 'Agua', 'Caño roto, inundación o agua que cae por la instalación eléctrica.', 'alta', 'bi-water'),
    ('incendio', 'Humo o principio de incendio', 'Seguridad', 'Humo en el edificio, olor a quemado o fuego.', 'alta', 'bi-exclamation-octagon-fill'),
    ('atrapado', 'Persona atrapada en el ascensor', 'Ascensor', 'El ascensor se detuvo con alguien adentro.', 'alta', 'bi-person-fill-lock'),
    ('luz_comun', 'Sin luz en espacios comunes', 'Electricidad', 'Pasillos, escaleras o cocheras sin luz.', 'media', 'bi-lightbulb-off'),
    ('ascensor', 'Ascensor fuera de servicio', 'Ascensor', 'No funciona o hace ruidos raros.', 'media', 'bi-arrow-down-up'),
    ('filtracion', 'Filtración o humedad', 'Agua', 'Manchas de humedad o goteras desde otra unidad o el techo.', 'media', 'bi-droplet-half'),
    ('acceso', 'Puerta o portón de entrada roto', 'Seguridad', 'La puerta no cierra, el portón no abre o falla el portero.', 'media', 'bi-door-open'),
    ('pasillo', 'Queja de pasillo o espacios comunes', 'Convivencia', 'Objetos en el pasillo, bicicletas, basura fuera de lugar.', 'baja', 'bi-signpost-split'),
    ('ruidos', 'Ruidos molestos', 'Convivencia', 'Música alta, obras fuera de horario o mascotas.', 'baja', 'bi-volume-up'),
    ('limpieza', 'Limpieza', 'Limpieza', 'Espacios comunes sucios o falta de limpieza.', 'baja', 'bi-stars'),
    ('mantenimiento', 'Mantenimiento general', 'Mantenimiento', 'Lámpara quemada, pintura, picaportes, plantas.', 'baja', 'bi-tools'),
    ('servicio', 'Servicio básico', 'Servicios', 'Agua caliente, presión de agua, cable o internet del edificio.', 'baja', 'bi-plug'),
    ('otro', 'Otro', 'Otros', 'Algo que no está en la lista.', 'baja', 'bi-three-dots'),
]


def cargar_tipos(TipoReclamo):
    """Crea o actualiza los tipos del catálogo (se usa en la migración y en seed_data)."""
    for orden, (codigo, nombre, categoria, descripcion, prioridad, icono) in enumerate(TIPOS_RECLAMO):
        TipoReclamo.objects.update_or_create(codigo=codigo, defaults=dict(
            nombre=nombre, categoria=categoria, descripcion=descripcion,
            prioridad=prioridad, icono=icono, orden=orden, activo=True,
        ))
