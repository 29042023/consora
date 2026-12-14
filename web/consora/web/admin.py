from django.contrib import admin
from .models import (
    Rol, EstadoCuenta, TipoReclamo, Reclamo, DocumentoConsorcio, Usuario, Administrador, Asistente, Consorcio,
    AsistenteConsorcio, MotivoHistorial, Historial, HistorialDoc,
    TipoChat, Chat, MiembroChat, MensajeChat,
    PropietarioConsorcio, TareaAsistente, CuentaMarketplace, ImgCuentaMarketplace, Resena,
    TipoDeuda, Deuda, Factura, AgendaEvento, TituloAdministrador,
    Votacion, VotacionUser, VotacionContrato, DocVotacion,
    GoogleCuenta, Reunion, ReunionParticipante, DocReunion,
    FormaPagoContrato, ContratoProveedor, HistorialConsorcio, EspacioComun, Reserva,
    UnidadFuncional, CuentaBancariaConsorcio, RubroExpensa, LiquidacionExpensa, GastoLiquidacion, CargoParticular,
    ExpensaUnidad, PagoExpensa, CarteleraConsorcio, CategoriaCartelera, PublicacionCartelera, ReaccionCartelera,
    Notificacion, PlanSuscripcion, Suscripcion, PagoSuscripcion,
)


@admin.register(Rol)
class RolAdmin(admin.ModelAdmin):
    list_display = ('id_rol', 'rol')


@admin.register(EstadoCuenta)
class EstadoCuentaAdmin(admin.ModelAdmin):
    list_display = ('id_estado_cuenta', 'estado', 'motivo')


@admin.register(Usuario)
class UsuarioAdmin(admin.ModelAdmin):
    list_display = ('id_user', 'name_surname', 'mail', 'rol', 'estado_cuenta', 'created_at')
    search_fields = ('name_surname', 'mail', 'dni')
    list_filter = ('rol', 'estado_cuenta')

    def save_model(self, request, obj, form, change):
        if 'password' in form.changed_data:
            obj.set_password(obj.password)
        super().save_model(request, obj, form, change)


@admin.register(Administrador)
class AdministradorAdmin(admin.ModelAdmin):
    list_display = ('id_administrador', 'usuario', 'matricula', 'fecha_alta_matricula')


@admin.register(Asistente)
class AsistenteAdmin(admin.ModelAdmin):
    list_display = ('id_asistente', 'usuario', 'admin', 'habilitado', 'creado_en')


@admin.register(Consorcio)
class ConsorcioAdmin(admin.ModelAdmin):
    list_display = ('id_consorcio', 'name_consorcio', 'representante', 'direccion')
    search_fields = ('name_consorcio', 'direccion')


@admin.register(AsistenteConsorcio)
class AsistenteConsorcioAdmin(admin.ModelAdmin):
    list_display = ('id_asistente_consorcio', 'asistente', 'consorcio', 'habilitado', 'asignado_en')
    list_filter = ('habilitado',)


@admin.register(MotivoHistorial)
class MotivoHistorialAdmin(admin.ModelAdmin):
    list_display = ('id_motivo_historial', 'categoria', 'motivo')
    list_filter = ('categoria',)


@admin.register(Historial)
class HistorialAdmin(admin.ModelAdmin):
    list_display = ('id_historial', 'usuario', 'motivo', 'descripcion', 'usuario_involucrado', 'creado_en')
    list_filter = ('motivo__categoria',)
    search_fields = ('descripcion',)


@admin.register(HistorialDoc)
class HistorialDocAdmin(admin.ModelAdmin):
    list_display = ('id_historial_doc', 'historial', 'doc')


@admin.register(TipoChat)
class TipoChatAdmin(admin.ModelAdmin):
    list_display = ('id_tipo_chat', 'name_chat')


@admin.register(Chat)
class ChatAdmin(admin.ModelAdmin):
    list_display = ('id_chat', 'tipo_chat')


@admin.register(MiembroChat)
class MiembroChatAdmin(admin.ModelAdmin):
    list_display = ('id_miembro', 'chat', 'usuario')


@admin.register(MensajeChat)
class MensajeChatAdmin(admin.ModelAdmin):
    list_display = ('id_mensaje', 'chat', 'usuario', 'mensaje', 'enviado_en')
    search_fields = ('mensaje',)


@admin.register(PropietarioConsorcio)
class PropietarioConsorcioAdmin(admin.ModelAdmin):
    list_display = ('id_propietario_consorcio', 'usuario', 'consorcio', 'unidad')


@admin.register(TareaAsistente)
class TareaAsistenteAdmin(admin.ModelAdmin):
    list_display = ('id_tarea', 'usuario', 'descripcion', 'estado', 'created_at')
    list_filter = ('estado',)


@admin.register(CuentaMarketplace)
class CuentaMarketplaceAdmin(admin.ModelAdmin):
    list_display = ('id_cuentas_marketplace', 'dueno', 'link')


@admin.register(ImgCuentaMarketplace)
class ImgCuentaMarketplaceAdmin(admin.ModelAdmin):
    list_display = ('id_img_cuentas_marketplace', 'cuenta', 'img', 'creation')


@admin.register(Resena)
class ResenaAdmin(admin.ModelAdmin):
    list_display = ('id_resenas_cuentas_marketplace', 'cuenta', 'autor', 'estrellas', 'creation')


@admin.register(TipoDeuda)
class TipoDeudaAdmin(admin.ModelAdmin):
    list_display = ('id_tipo_deuda', 'nombre')


@admin.register(Deuda)
class DeudaAdmin(admin.ModelAdmin):
    list_display = ('id_deuda', 'consorcio', 'tipo_deuda', 'descripcion', 'importe', 'vencimiento')
    list_filter = ('tipo_deuda',)


@admin.register(Factura)
class FacturaAdmin(admin.ModelAdmin):
    list_display = ('id_factura', 'consorcio', 'proveedor', 'nro_comprobante', 'fecha', 'importe')


@admin.register(AgendaEvento)
class AgendaEventoAdmin(admin.ModelAdmin):
    list_display = ('id_evento', 'usuario', 'consorcio', 'titulo', 'fecha', 'hora')


@admin.register(TituloAdministrador)
class TituloAdministradorAdmin(admin.ModelAdmin):
    list_display = ('id_titulo', 'usuario', 'titulo')


@admin.register(Votacion)
class VotacionAdmin(admin.ModelAdmin):
    list_display = ('id_votacion', 'consorcio', 'tipo', 'detalle', 'fecha', 'fecha_limite')
    list_filter = ('tipo', 'consorcio')


@admin.register(VotacionUser)
class VotacionUserAdmin(admin.ModelAdmin):
    list_display = ('id_votacion_user', 'votacion', 'usuario', 'voto', 'votado_en')


@admin.register(VotacionContrato)
class VotacionContratoAdmin(admin.ModelAdmin):
    list_display = ('id_votacion_contrato', 'votacion', 'proveedor', 'propuesta_pdf', 'aceptacion')


@admin.register(DocVotacion)
class DocVotacionAdmin(admin.ModelAdmin):
    list_display = ('id_doc_votacion', 'votacion', 'doc')


@admin.register(GoogleCuenta)
class GoogleCuentaAdmin(admin.ModelAdmin):
    list_display = ('id_google_cuenta', 'usuario', 'google_email', 'token_expira', 'vinculado_en')
    exclude = ('access_token', 'refresh_token')


@admin.register(Reunion)
class ReunionAdmin(admin.ModelAdmin):
    list_display = ('id_reunion', 'consorcio', 'titulo', 'modalidad', 'fecha_inicio', 'estado', 'meet_link')
    list_filter = ('modalidad', 'estado', 'consorcio')


@admin.register(ReunionParticipante)
class ReunionParticipanteAdmin(admin.ModelAdmin):
    list_display = ('id_reunion_participante', 'reunion', 'usuario', 'rol_participante', 'es_opcional', 'respuesta', 'asistio')
    list_filter = ('rol_participante', 'respuesta')


@admin.register(DocReunion)
class DocReunionAdmin(admin.ModelAdmin):
    list_display = ('id_doc_reunion', 'reunion', 'tipo', 'doc', 'subido_en')


@admin.register(FormaPagoContrato)
class FormaPagoContratoAdmin(admin.ModelAdmin):
    list_display = ('id_forma_pago_contrato', 'tipo', 'cuotas')


@admin.register(ContratoProveedor)
class ContratoProveedorAdmin(admin.ModelAdmin):
    list_display = ('id_contrato_proveedor', 'consorcio', 'proveedor', 'descripcion', 'precio', 'forma_pago', 'estado', 'fecha')
    list_filter = ('estado', 'consorcio')


@admin.register(HistorialConsorcio)
class HistorialConsorcioAdmin(admin.ModelAdmin):
    list_display = ('consorcio', 'categoria', 'descripcion', 'fecha', 'time', 'manual')
    list_filter = ('categoria', 'consorcio')


@admin.register(EspacioComun)
class EspacioComunAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'tipo', 'consorcio', 'hora_desde', 'hora_hasta', 'duracion_turno', 'costo', 'activo')
    list_filter = ('tipo', 'activo', 'consorcio')


@admin.register(Reserva)
class ReservaAdmin(admin.ModelAdmin):
    list_display = ('espacio', 'usuario', 'unidad', 'fecha', 'hora_desde', 'hora_hasta', 'invitados', 'estado')
    list_filter = ('estado', 'espacio__consorcio')


@admin.register(TipoReclamo)
class TipoReclamoAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'categoria', 'prioridad', 'orden', 'activo')
    list_filter = ('prioridad', 'categoria', 'activo')
    list_editable = ('prioridad', 'orden', 'activo')


@admin.register(Reclamo)
class ReclamoAdmin(admin.ModelAdmin):
    list_display = ('tipo', 'prioridad', 'consorcio', 'usuario', 'unidad', 'estado', 'creado_en')
    list_filter = ('prioridad', 'estado', 'consorcio')


@admin.register(DocumentoConsorcio)
class DocumentoConsorcioAdmin(admin.ModelAdmin):
    list_display = ('titulo', 'categoria', 'consorcio', 'vencimiento', 'visible_propietarios', 'subido_en')
    list_filter = ('categoria', 'consorcio', 'visible_propietarios')


# ---------- Expensas ----------

@admin.register(UnidadFuncional)
class UnidadFuncionalAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'consorcio', 'tipo', 'piso', 'superficie', 'coeficiente', 'activa')
    list_filter = ('consorcio', 'tipo', 'activa')
    search_fields = ('nombre',)


@admin.register(CuentaBancariaConsorcio)
class CuentaBancariaConsorcioAdmin(admin.ModelAdmin):
    list_display = ('consorcio', 'banco', 'titular', 'alias', 'principal', 'activa')
    list_filter = ('consorcio', 'activa')


@admin.register(RubroExpensa)
class RubroExpensaAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'grupo', 'icono', 'orden', 'activo')
    list_filter = ('grupo', 'activo')
    list_editable = ('orden', 'activo')


class GastoLiquidacionInline(admin.TabularInline):
    model = GastoLiquidacion
    extra = 0


@admin.register(LiquidacionExpensa)
class LiquidacionExpensaAdmin(admin.ModelAdmin):
    list_display = ('consorcio', 'periodo', 'estado', 'primer_vencimiento', 'segundo_vencimiento', 'emitida_en')
    list_filter = ('estado', 'consorcio')
    inlines = [GastoLiquidacionInline]


@admin.register(CargoParticular)
class CargoParticularAdmin(admin.ModelAdmin):
    list_display = ('concepto', 'unidad', 'importe', 'liquidacion', 'creado_en')
    list_filter = ('unidad__consorcio',)


class PagoExpensaInline(admin.TabularInline):
    model = PagoExpensa
    extra = 0
    fk_name = 'expensa'


@admin.register(ExpensaUnidad)
class ExpensaUnidadAdmin(admin.ModelAdmin):
    list_display = ('unidad', 'liquidacion', 'coeficiente', 'ordinarias', 'extraordinarias', 'particulares',
                    'saldo_anterior', 'intereses', 'total', 'estado')
    list_filter = ('estado', 'liquidacion__consorcio')
    inlines = [PagoExpensaInline]


@admin.register(PagoExpensa)
class PagoExpensaAdmin(admin.ModelAdmin):
    list_display = ('expensa', 'usuario', 'medio', 'importe', 'estado', 'fecha_pago', 'revisado_por')
    list_filter = ('estado', 'medio')


# ---------- Cartelera ----------

@admin.register(CarteleraConsorcio)
class CarteleraConsorcioAdmin(admin.ModelAdmin):
    list_display = ('consorcio', 'habilitada', 'requiere_aprobacion', 'permite_ventas', 'actualizada_en')


@admin.register(CategoriaCartelera)
class CategoriaCarteleraAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'codigo', 'solo_administracion', 'permite_precio', 'orden')
    list_editable = ('orden',)


@admin.register(PublicacionCartelera)
class PublicacionCarteleraAdmin(admin.ModelAdmin):
    list_display = ('titulo', 'consorcio', 'autor', 'categoria', 'estado', 'fijada', 'creada_en')
    list_filter = ('estado', 'categoria', 'consorcio', 'fijada')
    search_fields = ('titulo', 'texto')


@admin.register(ReaccionCartelera)
class ReaccionCarteleraAdmin(admin.ModelAdmin):
    list_display = ('publicacion', 'usuario', 'creada_en')


# ---------- Notificaciones y suscripciones ----------

@admin.register(Notificacion)
class NotificacionAdmin(admin.ModelAdmin):
    list_display = ('titulo', 'usuario', 'tipo', 'consorcio', 'leida_en', 'creada_en')
    list_filter = ('tipo',)


@admin.register(PlanSuscripcion)
class PlanSuscripcionAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'destinatario', 'precio_mensual', 'precio_edificio', 'precio_asistente', 'precios_nuevos_desde', 'activo')
    list_filter = ('destinatario', 'activo')


@admin.register(Suscripcion)
class SuscripcionAdmin(admin.ModelAdmin):
    list_display = ('usuario', 'plan', 'estado', 'desde', 'dia_vencimiento')
    list_filter = ('estado', 'plan')


@admin.register(PagoSuscripcion)
class PagoSuscripcionAdmin(admin.ModelAdmin):
    list_display = ('suscripcion', 'periodo', 'total', 'estado', 'medio', 'pagado_en')
    list_filter = ('estado',)
