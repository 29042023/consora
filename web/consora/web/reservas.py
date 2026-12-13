"""Espacios comunes de ejemplo (los usa el seed). En la app real los da de alta cada administrador."""

ESPACIOS_EJEMPLO = [
    dict(nombre='Pileta', tipo='pileta', descripcion='Pileta descubierta en la terraza, con solárium y reposeras.',
         capacidad=12, max_invitados=2, duracion_turno=2, hora_desde=10, hora_hasta=20,
         normas='Ducharse antes de ingresar\nMenores de 12 años con un adulto\nSin vidrio ni comida en el borde'),
    dict(nombre='SUM', tipo='sum', descripcion='Salón de usos múltiples con cocina, mesas para 40 personas y TV.',
         capacidad=40, max_invitados=30, duracion_turno=4, hora_desde=10, hora_hasta=22, costo=15000,
         normas='Dejar el salón limpio y ordenado\nMúsica a volumen moderado después de las 22 h'),
    dict(nombre='Parrilla', tipo='parrilla', descripcion='Quincho con parrilla, mesada y mesa para 12 personas.',
         capacidad=12, max_invitados=10, duracion_turno=4, hora_desde=12, hora_hasta=24, costo=8000,
         normas='Traer carbón y elementos de limpieza\nApagar las brasas al terminar\nRetirar la basura'),
    dict(nombre='Gimnasio', tipo='gimnasio', descripcion='Cintas, bicicletas fijas y zona de pesas.',
         capacidad=6, max_invitados=0, duracion_turno=1, hora_desde=7, hora_hasta=23,
         normas='Usar toalla\nDevolver las pesas a su lugar'),
    dict(nombre='Laundry', tipo='laundry', descripcion='2 lavarropas y 2 secarropas industriales.',
         capacidad=2, max_invitados=0, duracion_turno=1, hora_desde=8, hora_hasta=22,
         normas='Retirar la ropa al terminar el turno\nLimpiar el filtro del secarropas'),
]
