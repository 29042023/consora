"""Fechas de auditoría y borrado lógico para todas las tablas de CONSORA.

Cada tabla tiene tres columnas:
- created_at: cuándo se creó el registro.
- updated_at: cuándo se modificó por última vez.
- deleted_at: cuándo se eliminó. Vacía mientras el registro está vigente.

Borrado lógico: al eliminar, el registro no se borra de la base; se completa deleted_at y deja de aparecer en
el sistema (Model.objects solo devuelve los vigentes; Model.todos devuelve también los eliminados).
Los registros que dependen de él (los que se borrarían en cascada) también se marcan como eliminados, y las
relaciones protegidas siguen impidiendo la eliminación igual que antes.

Las tablas que el sistema borra y vuelve a crear con la misma combinación única (por ejemplo, el voto de un usuario
en una votación, una reacción o la cuenta de Google de un usuario) se borran de verdad (BORRADO_REAL = True). También se borran de
verdad las limpiezas automáticas (solicitudes rechazadas viejas) y las cuentas de prueba, con borrar_definitivo().
"""
from django.db import models, router, transaction
from django.db.models.deletion import Collector
from django.utils import timezone


def _marcar_cambio(modelos):
    try:
        from .sincronizar import _marcar
    except ImportError:   # pragma: no cover
        return
    for modelo in modelos:
        _marcar(modelo)


def borrar_logico(objetos, using=None):
    """Marca como eliminados los objetos (lista o QuerySet) y todo lo que depende de ellos en cascada.
    Devuelve lo mismo que delete(): (cantidad, {modelo: cantidad})."""
    objetos = objetos if isinstance(objetos, models.QuerySet) else list(objetos)
    if not len(objetos):
        return 0, {}
    modelo = objetos.model if isinstance(objetos, models.QuerySet) else type(objetos[0])
    using = using or router.db_for_write(modelo)
    colector = Collector(using=using, origin=objetos)
    colector.collect(objetos)   # mismas reglas que un borrado real: PROTECT y RESTRICT siguen frenando
    ahora = timezone.now()
    total, por_modelo, tocados = 0, {}, set()
    with transaction.atomic(using=using, savepoint=False):
        for qs in colector.fast_deletes:
            if _es_auditable(qs.model):
                n = qs.filter(deleted_at__isnull=True).update(deleted_at=ahora, updated_at=ahora)
                if n:
                    total += n; tocados.add(qs.model)
                    por_modelo[qs.model._meta.label] = por_modelo.get(qs.model._meta.label, 0) + n
        for mod, instancias in colector.data.items():
            if not _es_auditable(mod):
                continue
            ids = [o.pk for o in instancias]
            n = mod._base_manager.using(using).filter(pk__in=ids, deleted_at__isnull=True).update(
                deleted_at=ahora, updated_at=ahora)
            for o in instancias:
                o.deleted_at = ahora
            if n:
                total += n; tocados.add(mod)
                por_modelo[mod._meta.label] = por_modelo.get(mod._meta.label, 0) + n
    _marcar_cambio(tocados)
    return total, por_modelo


def _es_auditable(modelo):
    return issubclass(modelo, Auditable)


class ConsultaAuditable(models.QuerySet):
    def delete(self):
        if self.model._borrado_real():
            return super().delete()
        return borrar_logico(self, using=self.db)
    delete.alters_data = True
    delete.queryset_only = True

    def borrar_definitivo(self):
        """Borra de verdad, sin dejar el registro marcado."""
        return super().delete()
    borrar_definitivo.alters_data = True
    borrar_definitivo.queryset_only = True

    def restaurar(self):
        return self.update(deleted_at=None, updated_at=timezone.now())


class VigentesManager(models.Manager.from_queryset(ConsultaAuditable)):
    """Solo los registros vigentes (sin deleted_at)."""
    def get_queryset(self):
        return super().get_queryset().filter(deleted_at__isnull=True)


class TodosManager(models.Manager.from_queryset(ConsultaAuditable)):
    """Todos los registros, también los eliminados."""


class Auditable(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    deleted_at = models.DateTimeField(blank=True, null=True, db_index=True, editable=False)

    objects = VigentesManager()
    todos = TodosManager()

    class Meta:
        abstract = True

    # Las tablas que el sistema borra y vuelve a crear con la misma combinación única (un voto, una reacción,
    # la cuenta de Google, el contrato de una propuesta...) ponen BORRADO_REAL = True: se borran de verdad.
    BORRADO_REAL = False

    @classmethod
    def _borrado_real(cls):
        return cls.BORRADO_REAL

    def save(self, *args, **kwargs):
        campos = kwargs.get('update_fields')
        if campos is not None:
            kwargs['update_fields'] = set(campos) | {'updated_at'}
        super().save(*args, **kwargs)

    def delete(self, using=None, keep_parents=False):
        if type(self)._borrado_real():
            return super().delete(using=using, keep_parents=keep_parents)
        return borrar_logico([self], using=using)

    def borrar_definitivo(self, using=None, keep_parents=False):
        return super().delete(using=using, keep_parents=keep_parents)

    @property
    def eliminado(self):
        return self.deleted_at is not None
