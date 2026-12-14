"""Sincronización en vivo (tabla cambio_sistema).
Cada vez que se guarda o se borra un registro de la app, al confirmar la transacción sube el número de versión.
La web y la app mobile consultan GET /api/cambios/ cada pocos segundos y, cuando el número cambia,
vuelven a cargar la pantalla abierta: un reclamo nuevo, una solicitud de alta o un pago aparecen sin recargar."""
from django.db import DatabaseError, connection, transaction
from django.db.models import F
from django.db.models.signals import post_delete, post_save
from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.response import Response


def _subir():
    from .models import CambioSistema
    try:
        with transaction.atomic():
            if not CambioSistema.objects.filter(pk=1).update(version=F('version') + 1, actualizado=timezone.now()):
                CambioSistema.objects.create(pk=1, version=1)
    except DatabaseError:   # la tabla todavía no existe (antes de migrar): no frena el guardado
        pass


def _marcar(sender, **kwargs):
    from .models import CambioSistema
    if sender is CambioSistema or sender._meta.app_label != 'web':
        return
    # Una sola suba por transacción, aunque se guarden muchos registros juntos
    if any(item[1] is _subir for item in connection.run_on_commit):
        return
    transaction.on_commit(_subir)


def conectar():
    post_save.connect(_marcar, dispatch_uid='consora_cambios_guardar')
    post_delete.connect(_marcar, dispatch_uid='consora_cambios_borrar')


@api_view(['GET'])
def cambios(request):
    from .models import CambioSistema
    fila = CambioSistema.objects.filter(pk=1).values_list('version', flat=True).first()
    return Response({'version': fila or 0})
