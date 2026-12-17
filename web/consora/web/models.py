import os

from django.db import models
from django.contrib.auth.hashers import make_password, check_password
from django.utils import timezone

from .auditoria import Auditable


class Rol(Auditable):
    id_rol = models.AutoField(primary_key=True)
    rol = models.CharField(max_length=50, unique=True)

    class Meta:
        db_table = 'roles'

    def __str__(self):
        return self.rol


class EstadoCuenta(Auditable):
    id_estado_cuenta = models.AutoField(primary_key=True)
    estado = models.CharField(max_length=50)
    motivo = models.CharField(max_length=255, blank=True, null=True)

    class Meta:
        db_table = 'estados_cuenta'

    def __str__(self):
        return self.estado


class Usuario(Auditable):
    id_user = models.AutoField(primary_key=True)
    img = models.CharField(max_length=255, blank=True, null=True)
    name_surname = models.CharField(max_length=150)
    password = models.CharField(max_length=255)  # se guarda el hash, nunca texto plano
    mail = models.EmailField(max_length=150, unique=True)
    rol = models.ForeignKey(
        Rol, on_delete=models.PROTECT, related_name='usuarios', db_column='role',
    )
    dni = models.CharField(max_length=20, blank=True, null=True, unique=True)
    phone = models.CharField(max_length=30, blank=True, null=True)
    date_nacimiento = models.DateField(blank=True, null=True)
    estado_cuenta = models.ForeignKey(
        EstadoCuenta, on_delete=models.PROTECT, related_name='usuarios',
        blank=True, null=True, db_column='id_estado_cuenta',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'user'

    def set_password(self, raw_password):
        self.password = make_password(raw_password)

    def check_password(self, raw_password):
        return check_password(raw_password, self.password)

    @property
    def iniciales(self):
        partes = self.name_surname.split()[:2]
        return "".join(p[0] for p in partes).upper() if partes else "?"

    def __str__(self):
        return f"{self.name_surname} ({self.mail})"


class Administrador(Auditable):
    id_administrador = models.AutoField(primary_key=True)
    usuario = models.OneToOneField(
        Usuario, on_delete=models.CASCADE, related_name='administrador', db_column='id_user',
    )
    matricula = models.CharField(max_length=50, unique=True)
    fecha_alta_matricula = models.DateField(blank=True, null=True)
    ente_otorgante = models.CharField(max_length=150, blank=True, null=True)

    class Meta:
        db_table = 'administrador'

    def __str__(self):
        return f"Administrador: {self.usuario.name_surname}"


class Asistente(Auditable):
    id_asistente = models.AutoField(primary_key=True)
    usuario = models.OneToOneField(
        Usuario, on_delete=models.CASCADE, related_name='asistente', db_column='id_user',
    )
    admin = models.ForeignKey(
        Usuario, on_delete=models.CASCADE, related_name='asistentes_a_cargo', db_column='id_admin',
    )
    creado_en = models.DateTimeField(auto_now_add=True)
    habilitado = models.BooleanField(default=True)

    class Meta:
        db_table = 'asistente'

    def __str__(self):
        return f"Asistente: {self.usuario.name_surname}"


class Consorcio(Auditable):
    id_consorcio = models.AutoField(primary_key=True)
    # Puede quedar vacío: un edificio dado de alta por sus vecinos que todavía busca administración
    representante = models.ForeignKey(
        Usuario, on_delete=models.PROTECT, related_name='consorcios_administrados',
        db_column='representante', blank=True, null=True,
    )
    name_consorcio = models.CharField(max_length=150)
    img_consorcio = models.CharField(max_length=255, blank=True, null=True)
    descripcion = models.TextField(blank=True, null=True)
    direccion = models.CharField(max_length=255)

    class Meta:
        db_table = 'consorcio'

    def __str__(self):
        return self.name_consorcio


class AsistenteConsorcio(Auditable):
    """Qué consorcios puede gestionar cada asistente, y si ese acceso puntual está habilitado."""
    BORRADO_REAL = True   # se vuelve a crear con la misma combinación única
    id_asistente_consorcio = models.AutoField(primary_key=True)
    asistente = models.ForeignKey(
        Asistente, on_delete=models.CASCADE, related_name='consorcios_asignados',
    )
    consorcio = models.ForeignKey(
        Consorcio, on_delete=models.CASCADE, related_name='asistentes_asignados',
    )
    habilitado = models.BooleanField(default=True)
    asignado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'asistente_consorcio'
        constraints = [
            models.UniqueConstraint(fields=['asistente', 'consorcio'], name='uq_asistente_consorcio'),
        ]

    def __str__(self):
        return f"{self.asistente.usuario.name_surname} → {self.consorcio.name_consorcio}"


class MotivoHistorial(Auditable):
    """Catálogo de motivos posibles de un evento de historial, agrupados por categoría
    (la categoría es lo que se usa para el filtro por tipo en la interfaz)."""
    id_motivo_historial = models.AutoField(primary_key=True)
    categoria = models.CharField(max_length=30)  # 'acceso' | 'mensaje' | 'solicitud' | 'presupuesto' | ...
    motivo = models.CharField(max_length=150)

    class Meta:
        db_table = 'motivo_historial'

    def __str__(self):
        return f"[{self.categoria}] {self.motivo}"


class Historial(Auditable):
    id_historial = models.AutoField(primary_key=True)
    motivo = models.ForeignKey(
        MotivoHistorial, on_delete=models.PROTECT, related_name='eventos',
        db_column='id_motivo_historial',
    )
    descripcion = models.CharField(max_length=255)
    usuario = models.ForeignKey(
        Usuario, on_delete=models.CASCADE, related_name='historial_generado', db_column='id_user',
    )
    usuario_involucrado = models.ForeignKey(
        Usuario, on_delete=models.SET_NULL, related_name='historial_involucrado',
        db_column='id_user_involucrado', blank=True, null=True,
    )
    # No se usa auto_now_add a propósito: así el seed_data puede cargar eventos
    # con fecha pasada para tener datos de ejemplo realistas. Si no se especifica
    # al crear un evento nuevo, toma la fecha/hora actual igual.
    creado_en = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = 'historial'
        ordering = ['-creado_en']

    def __str__(self):
        return f"{self.descripcion} ({self.creado_en:%d/%m/%Y})"


class HistorialDoc(Auditable):
    id_historial_doc = models.AutoField(primary_key=True)
    historial = models.ForeignKey(
        Historial, on_delete=models.CASCADE, related_name='documentos', db_column='id_historial',
    )
    doc = models.CharField(max_length=255)

    class Meta:
        db_table = 'historial_doc'

    def __str__(self):
        return self.doc


class TipoChat(Auditable):
    id_tipo_chat = models.AutoField(primary_key=True)
    name_chat = models.CharField(max_length=50)  # 'Individual' | 'Grupal'

    class Meta:
        db_table = 'tipo_chat'

    def __str__(self):
        return self.name_chat


class Chat(Auditable):
    id_chat = models.AutoField(primary_key=True)
    tipo_chat = models.ForeignKey(
        TipoChat, on_delete=models.PROTECT, related_name='chats', db_column='id_tipo_chat',
    )

    class Meta:
        db_table = 'chat'

    def __str__(self):
        return f"Chat #{self.id_chat}"


class MiembroChat(Auditable):
    BORRADO_REAL = True   # se vuelve a crear con la misma combinación única
    id_miembro = models.AutoField(primary_key=True)
    chat = models.ForeignKey(
        Chat, on_delete=models.CASCADE, related_name='miembros', db_column='id_chat',
    )
    usuario = models.ForeignKey(
        Usuario, on_delete=models.CASCADE, related_name='chats_de_los_que_participa', db_column='id_user',
    )
    # Hasta cuándo leyó la conversación: los mensajes de otros posteriores a esta fecha
    # son "no leídos". Vacío = nunca la abrió (todos los mensajes de otros cuentan).
    ultimo_leido = models.DateTimeField(blank=True, null=True)

    class Meta:
        db_table = 'miembros_chat'
        constraints = [
            models.UniqueConstraint(fields=['chat', 'usuario'], name='uq_miembro_por_chat'),
        ]

    def __str__(self):
        return f"{self.usuario.name_surname} en chat #{self.chat_id}"


class MensajeChat(Auditable):
    id_mensaje = models.AutoField(primary_key=True)
    chat = models.ForeignKey(
        Chat, on_delete=models.CASCADE, related_name='mensajes', db_column='id_chat',
    )
    usuario = models.ForeignKey(
        Usuario, on_delete=models.CASCADE, related_name='mensajes_enviados', db_column='id_user',
    )
    mensaje = models.TextField(blank=True)  # puede quedar vacío si el mensaje es solo un archivo
    # Archivo adjunto (PDF, Word, Excel o foto), guardado en MEDIA_ROOT/docs/chats
    archivo = models.CharField(max_length=255, blank=True, null=True)
    nombre_archivo = models.CharField(max_length=255, blank=True, null=True)  # nombre original, para mostrarlo
    # Invitación a una votación de contratación (el proveedor la acepta o rechaza desde el chat)
    invitacion = models.ForeignKey(
        'VotacionContrato', on_delete=models.SET_NULL, related_name='mensajes',
        db_column='id_votacion_contrato', blank=True, null=True,
    )
    # Invitación a una reunión (el proveedor la acepta o rechaza desde el chat)
    invitacion_reunion = models.ForeignKey(
        'ReunionParticipante', on_delete=models.SET_NULL, related_name='mensajes',
        db_column='id_reunion_participante', blank=True, null=True,
    )
    # DATETIME en vez de TIME: con solo la hora se pierde la fecha del mensaje.
    # default=timezone.now (no auto_now_add) para que el seed_data pueda cargar
    # mensajes con fecha pasada, igual que hicimos con Historial.
    enviado_en = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = 'mensaje_chat'
        ordering = ['enviado_en']

    @property
    def extension(self):
        return os.path.splitext(self.nombre_archivo or self.archivo or '')[1].lower()

    @property
    def es_imagen(self):
        return self.extension in ('.jpg', '.jpeg', '.png', '.gif', '.webp')

    @property
    def tipo_archivo(self):
        """'pdf' | 'word' | 'excel' | 'imagen', para elegir el ícono y el color."""
        if self.es_imagen:
            return 'imagen'
        return {'.pdf': 'pdf', '.doc': 'word', '.docx': 'word', '.xls': 'excel', '.xlsx': 'excel', '.csv': 'excel'}.get(self.extension, 'archivo')

    def __str__(self):
        return f"{self.usuario.name_surname}: {self.mensaje[:30] or self.nombre_archivo}"

    @classmethod
    def sin_leer_para(cls, usuario):
        """Mensajes de otros, en chats del usuario, posteriores a la última vez que abrió cada chat.
        Todo va en un solo filter() para que las dos condiciones usen la misma fila de miembros_chat."""
        return cls.objects.filter(
            models.Q(chat__miembros__usuario=usuario)
            & (models.Q(chat__miembros__ultimo_leido__isnull=True)
               | models.Q(enviado_en__gt=models.F('chat__miembros__ultimo_leido')))
        ).exclude(usuario=usuario)

class PropietarioConsorcio(Auditable):
    """Unidad que ocupa cada propietario/residente en un consorcio."""
    BORRADO_REAL = True   # se vuelve a crear con la misma combinación única
    id_propietario_consorcio = models.AutoField(primary_key=True)
    usuario = models.ForeignKey(
        Usuario, on_delete=models.CASCADE, related_name='unidades', db_column='id_user',
    )
    consorcio = models.ForeignKey(
        Consorcio, on_delete=models.CASCADE, related_name='propietarios', db_column='id_consorcio',
    )
    unidad = models.CharField(max_length=30, blank=True, null=True)  # ej. "4° B"
    # Unidad funcional con su coeficiente (para las expensas). El texto de arriba queda para mostrar.
    unidad_funcional = models.ForeignKey(
        'UnidadFuncional', on_delete=models.SET_NULL, related_name='ocupantes',
        db_column='id_unidad', blank=True, null=True,
    )

    class Meta:
        db_table = 'propietario_consorcio'
        constraints = [
            models.UniqueConstraint(fields=['usuario', 'consorcio'], name='uq_propietario_consorcio'),
        ]

    def __str__(self):
        return f"{self.usuario.name_surname} · {self.consorcio.name_consorcio} {self.unidad or ''}"


class TareaAsistente(Auditable):
    """Tarea que el administrador le asigna a un asistente."""
    EN_PROCESO = 'en proceso'
    COMPLETADO = 'completado'
    ESTADOS = [(EN_PROCESO, 'En proceso'), (COMPLETADO, 'Completado')]

    id_tarea = models.AutoField(primary_key=True)
    usuario = models.ForeignKey(
        Usuario, on_delete=models.CASCADE, related_name='tareas', db_column='id_user',
    )
    descripcion = models.CharField(max_length=255)
    estado = models.CharField(max_length=20, choices=ESTADOS, default=EN_PROCESO)
    # default (no auto_now_add) para que el seed_data pueda cargar tareas con fecha pasada
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = 'tareas_asistente'
        ordering = ['-created_at']

    @property
    def completada(self):
        return self.estado == self.COMPLETADO

    def __str__(self):
        return self.descripcion


class CuentaMarketplace(Auditable):
    """Perfil del Marketplace: el dueño puede ser un proveedor o un administrador."""
    BORRADO_REAL = True   # se vuelve a crear con la misma combinación única
    id_cuentas_marketplace = models.AutoField(primary_key=True)
    dueno = models.OneToOneField(
        Usuario, on_delete=models.CASCADE, related_name='cuenta_marketplace', db_column='dueno',
    )
    descripcion = models.TextField(blank=True, null=True)
    link = models.URLField(max_length=255, blank=True, null=True)  # web propia, si tiene

    class Meta:
        db_table = 'cuentas_marketplace'

    def __str__(self):
        return f"Marketplace: {self.dueno.name_surname}"


class ImgCuentaMarketplace(Auditable):
    """Publicación de una cuenta del Marketplace: una foto con su texto."""
    id_img_cuentas_marketplace = models.AutoField(primary_key=True)
    cuenta = models.ForeignKey(
        CuentaMarketplace, on_delete=models.CASCADE, related_name='publicaciones', db_column='cuenta',
    )
    img = models.CharField(max_length=255)
    descripcion = models.TextField(blank=True, null=True)
    creation = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = 'img_cuentas_marketplace'
        ordering = ['-creation']

    def __str__(self):
        return self.img


class Resena(Auditable):
    """Reseña de una cuenta del Marketplace; cada usuario deja una sola por cuenta."""
    id_resenas_cuentas_marketplace = models.AutoField(primary_key=True)
    cuenta = models.ForeignKey(
        CuentaMarketplace, on_delete=models.CASCADE, related_name='resenas', db_column='cuentas_marketplace',
    )
    autor = models.ForeignKey(
        Usuario, on_delete=models.CASCADE, related_name='resenas_escritas', db_column='autor',
    )
    estrellas = models.PositiveSmallIntegerField()  # 1 a 5
    descripcion = models.TextField(blank=True, null=True)
    creation = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = 'resenas'
        ordering = ['-creation']
        constraints = [
            models.UniqueConstraint(fields=['cuenta', 'autor'], name='uq_resena_por_autor'),
            models.CheckConstraint(condition=models.Q(estrellas__gte=1, estrellas__lte=5), name='ck_resena_estrellas'),
        ]

    def __str__(self):
        return f"{self.estrellas}★ de {self.autor.name_surname}"


class TipoDeuda(Auditable):
    id_tipo_deuda = models.AutoField(primary_key=True)
    nombre = models.CharField(max_length=80, unique=True)  # Luz, Agua, Ascensor...

    class Meta:
        db_table = 'tipo_deuda'

    def __str__(self):
        return self.nombre


class Deuda(Auditable):
    """Deuda de un consorcio (servicio, impuesto, trabajo...). Queda pendiente hasta que se le carga su factura."""
    id_deuda = models.AutoField(primary_key=True)
    consorcio = models.ForeignKey(
        Consorcio, on_delete=models.CASCADE, related_name='deudas', db_column='id_consorcio',
    )
    tipo_deuda = models.ForeignKey(
        TipoDeuda, on_delete=models.PROTECT, related_name='deudas', db_column='id_tipo_deuda',
    )
    descripcion = models.CharField(max_length=255)
    proveedor = models.CharField(max_length=150, blank=True, null=True)
    importe = models.DecimalField(max_digits=12, decimal_places=2)
    vencimiento = models.DateField(blank=True, null=True)
    # Si la deuda es una cuota de un contrato con un proveedor
    contrato = models.ForeignKey(
        'ContratoProveedor', on_delete=models.SET_NULL, related_name='cuotas',
        db_column='id_contrato_proveedor', blank=True, null=True,
    )
    nro_cuota = models.PositiveSmallIntegerField(blank=True, null=True)

    class Meta:
        db_table = 'deuda'
        ordering = ['vencimiento']

    def __str__(self):
        return f"{self.tipo_deuda} · {self.descripcion}"


class Factura(Auditable):
    id_factura = models.AutoField(primary_key=True)
    consorcio = models.ForeignKey(
        Consorcio, on_delete=models.CASCADE, related_name='facturas', db_column='id_consorcio',
    )
    deuda = models.OneToOneField(
        Deuda, on_delete=models.PROTECT, related_name='factura', db_column='id_deuda',
    )
    usuario = models.ForeignKey(
        Usuario, on_delete=models.PROTECT, related_name='facturas_cargadas', db_column='id_user',
    )
    proveedor = models.CharField(max_length=150)
    nro_comprobante = models.CharField(max_length=50)
    fecha = models.DateField()
    importe = models.DecimalField(max_digits=12, decimal_places=2)
    archivo = models.CharField(max_length=255, blank=True, null=True)  # ruta dentro de MEDIA_ROOT
    # Datos del pago (se pueden completar solos leyendo el comprobante)
    medio_pago = models.CharField(max_length=20, blank=True, null=True)  # ver comprobantes.MEDIOS_PAGO
    cbu_cvu = models.CharField('CBU/CVU', max_length=22, blank=True, null=True)
    alias = models.CharField(max_length=60, blank=True, null=True)
    cuit = models.CharField('CUIT/CUIL', max_length=13, blank=True, null=True)
    titular = models.CharField('Titular de la cuenta destino', max_length=150, blank=True, null=True)
    banco = models.CharField('Banco o billetera', max_length=100, blank=True, null=True)
    observaciones = models.TextField(blank=True, null=True)
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'factura'
        ordering = ['-fecha', '-id_factura']

    def __str__(self):
        return f"{self.proveedor} {self.nro_comprobante}"

    @property
    def medio_pago_texto(self):
        from .comprobantes import MEDIOS_PAGO
        return dict(MEDIOS_PAGO).get(self.medio_pago)


class AgendaEvento(Auditable):
    id_evento = models.AutoField(primary_key=True)
    usuario = models.ForeignKey(
        Usuario, on_delete=models.CASCADE, related_name='eventos_agenda', db_column='id_user',
    )
    consorcio = models.ForeignKey(
        Consorcio, on_delete=models.SET_NULL, related_name='eventos_agenda',
        db_column='id_consorcio', blank=True, null=True,
    )
    titulo = models.CharField(max_length=150)
    descripcion = models.TextField(blank=True, null=True)
    fecha = models.DateField()
    hora = models.TimeField(blank=True, null=True)

    class Meta:
        db_table = 'agenda_evento'
        ordering = ['fecha', 'hora']

    def __str__(self):
        return f"{self.fecha:%d/%m} {self.titulo}"


class TituloAdministrador(Auditable):
    """Título habilitante de un administrador: el PDF subido (ruta dentro de MEDIA_ROOT/docs/titulos)."""
    id_titulo = models.AutoField(primary_key=True)
    usuario = models.ForeignKey(
        Usuario, on_delete=models.CASCADE, related_name='titulos', db_column='id_user',
    )
    titulo = models.CharField(max_length=255)

    class Meta:
        db_table = 'titulo_administrador'
        ordering = ['-id_titulo']

    @property
    def nombre_archivo(self):
        return self.titulo.rsplit('/', 1)[-1]

    def __str__(self):
        return f"{self.usuario.name_surname}: {self.nombre_archivo}"


class Votacion(Auditable):
    """Votación de un consorcio. COMUN: se vota Sí / No / Abstención.
    CONTRATACION: se vota entre las propuestas de proveedores (VotacionContrato)."""
    COMUN = 'comun'
    CONTRATACION = 'contratacion'
    RENOVACION = 'renovacion'   # renovación del contrato de administración (se crea sola, ver renovacion.py)
    REMOCION = 'remocion'       # remoción de la administración, pedida por los propietarios (ver remocion.py)
    CAMBIO_CUENTA = 'cambio_cuenta'   # cambio de la cuenta del consorcio, unánime (ver cambio_cuenta.py)
    TIPOS = [(COMUN, 'Común'), (CONTRATACION, 'Contratación'), (RENOVACION, 'Renovación de administración'),
             (REMOCION, 'Remoción de administración'), (CAMBIO_CUENTA, 'Cambio de cuenta del consorcio')]

    id_votacion = models.AutoField(primary_key=True)
    # No está en el diagrama, pero cada votación pertenece a un consorcio
    consorcio = models.ForeignKey(
        Consorcio, on_delete=models.CASCADE, related_name='votaciones', db_column='id_consorcio',
    )
    tipo = models.CharField(max_length=20, choices=TIPOS, default=COMUN)
    detalle = models.TextField()
    fecha = models.DateTimeField(default=timezone.now)
    fecha_limite = models.DateTimeField()

    class Meta:
        db_table = 'votacion'
        ordering = ['-fecha']

    @property
    def abierta(self):
        return timezone.now() < self.fecha_limite

    @property
    def lanzada(self):
        """Una votación común arranca al crearla; una de contratación, cuando
        al menos un proveedor invitado acepta participar."""
        return self.tipo != self.CONTRATACION or self.propuestas.filter(aceptacion=True).exists()

    def __str__(self):
        return f"{self.get_tipo_display()}: {self.detalle[:40]}"


class VotacionUser(Auditable):
    """Voto de un propietario o del administrador. En una votación COMUN, voto es
    'si' | 'no' | 'abstencion'; en una de CONTRATACION, es el id de la propuesta elegida."""
    BORRADO_REAL = True   # se vuelve a crear con la misma combinación única
    SI, NO, ABSTENCION = 'si', 'no', 'abstencion'
    OPCIONES_COMUN = [(SI, 'Sí'), (NO, 'No'), (ABSTENCION, 'Abstención')]

    id_votacion_user = models.AutoField(primary_key=True)
    usuario = models.ForeignKey(
        Usuario, on_delete=models.CASCADE, related_name='votos', db_column='id_user',
    )
    votacion = models.ForeignKey(
        Votacion, on_delete=models.CASCADE, related_name='votos', db_column='id_votacion',
    )
    voto = models.CharField(max_length=20)
    votado_en = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = 'votacion_user'
        constraints = [
            models.UniqueConstraint(fields=['votacion', 'usuario'], name='uq_un_voto_por_usuario'),
        ]

    def __str__(self):
        return f"{self.usuario.name_surname}: {self.voto}"


class VotacionContrato(Auditable):
    """Proveedor invitado a una votación de contratación. La invitación le llega por chat:
    aceptacion es None mientras no responde, True si aceptó participar y False si rechazó.
    Al aceptar puede adjuntar su propuesta en PDF (docs/votaciones)."""
    id_votacion_contrato = models.AutoField(primary_key=True)
    proveedor = models.ForeignKey(
        Usuario, on_delete=models.CASCADE, related_name='propuestas', db_column='id_proveedor',
    )
    votacion = models.ForeignKey(
        Votacion, on_delete=models.CASCADE, related_name='propuestas', db_column='id_votacion',
    )
    propuesta_pdf = models.CharField(max_length=255, blank=True, null=True)
    aceptacion = models.BooleanField(null=True, blank=True)
    contratado = models.BooleanField(default=False)  # el proveedor que se contrató al cerrar

    class Meta:
        db_table = 'votacion_contrato'

    def __str__(self):
        return f"{self.proveedor.name_surname} en votación #{self.votacion_id}"


class DocVotacion(Auditable):
    """Documento de una votación (presupuesto, plano, acta...), en docs/votaciones/votacion_<id>/.
    El archivo se guarda como "<código>_<nombre original>" para poder mostrar su nombre."""
    id_doc_votacion = models.AutoField(primary_key=True)
    votacion = models.ForeignKey(
        Votacion, on_delete=models.CASCADE, related_name='documentos', db_column='id_votacion',
    )
    doc = models.CharField(max_length=255)

    class Meta:
        db_table = 'doc_votacion'
        ordering = ['id_doc_votacion']

    @property
    def nombre(self):
        archivo = os.path.basename(self.doc)
        return archivo.split('_', 1)[1] if '_' in archivo else archivo

    @property
    def extension(self):
        return os.path.splitext(self.doc)[1].lower()

    def __str__(self):
        return self.nombre


class GoogleCuenta(Auditable):
    """Cuenta de Google vinculada a un usuario, para crear las reuniones en Google Calendar con su link de Meet.
    Los tokens se guardan cifrados (ver google_meet.py)."""
    BORRADO_REAL = True   # se vuelve a crear con la misma combinación única
    id_google_cuenta = models.AutoField(primary_key=True)
    usuario = models.OneToOneField(
        Usuario, on_delete=models.CASCADE, related_name='google_cuenta', db_column='id_user',
    )
    google_email = models.EmailField(max_length=150)
    access_token = models.TextField()
    refresh_token = models.TextField(blank=True, null=True)
    token_expira = models.DateTimeField(blank=True, null=True)
    scopes = models.CharField(max_length=500, blank=True, null=True)
    vinculado_en = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = 'google_cuenta'

    def __str__(self):
        return f"{self.usuario.name_surname} → {self.google_email}"


class Reunion(Auditable):
    """Reunión de un consorcio (virtual con Google Meet, o presencial). La crea el administrador;
    participan los propietarios, los asistentes habilitados y los proveedores que acepten la invitación."""
    VIRTUAL = 'virtual'
    PRESENCIAL = 'presencial'
    MODALIDADES = [(VIRTUAL, 'Virtual'), (PRESENCIAL, 'Presencial')]

    PROGRAMADA = 'programada'
    EN_CURSO = 'en_curso'
    FINALIZADA = 'finalizada'
    CANCELADA = 'cancelada'
    ESTADOS = [(PROGRAMADA, 'Programada'), (EN_CURSO, 'En curso'), (FINALIZADA, 'Finalizada'), (CANCELADA, 'Cancelada')]

    id_reunion = models.AutoField(primary_key=True)
    consorcio = models.ForeignKey(
        Consorcio, on_delete=models.CASCADE, related_name='reuniones', db_column='id_consorcio',
    )
    organizador = models.ForeignKey(
        Usuario, on_delete=models.PROTECT, related_name='reuniones_organizadas', db_column='id_organizador',
    )
    # Evento de la agenda del consorcio, para que la reunión aparezca en la agenda
    evento = models.OneToOneField(
        AgendaEvento, on_delete=models.SET_NULL, related_name='reunion', db_column='id_evento',
        blank=True, null=True,
    )
    titulo = models.CharField(max_length=150)
    descripcion = models.TextField(blank=True, null=True)
    modalidad = models.CharField(max_length=20, choices=MODALIDADES, default=VIRTUAL)
    lugar = models.CharField(max_length=255, blank=True, null=True)  # solo si es presencial
    fecha_inicio = models.DateTimeField()
    fecha_fin = models.DateTimeField()
    meet_link = models.URLField(max_length=255, blank=True, null=True)
    meet_codigo = models.CharField(max_length=50, blank=True, null=True)
    google_event_id = models.CharField(max_length=255, blank=True, null=True)
    estado = models.CharField(max_length=20, choices=ESTADOS, default=PROGRAMADA)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = 'reunion'
        ordering = ['fecha_inicio']

    @property
    def estado_actual(self):
        """El estado guardado solo cambia al cancelarla; en curso / finalizada salen de la hora."""
        if self.estado == self.CANCELADA:
            return self.CANCELADA
        ahora = timezone.now()
        if ahora >= self.fecha_fin:
            return self.FINALIZADA
        if ahora >= self.fecha_inicio:
            return self.EN_CURSO
        return self.PROGRAMADA

    @property
    def estado_actual_display(self):
        return dict(self.ESTADOS)[self.estado_actual]

    @property
    def activa(self):
        """Todavía se puede invitar, responder o unirse."""
        return self.estado_actual in (self.PROGRAMADA, self.EN_CURSO)

    @property
    def es_virtual(self):
        return self.modalidad == self.VIRTUAL

    def __str__(self):
        return f"{self.titulo} ({self.fecha_inicio:%d/%m/%Y %H:%M})"


class ReunionParticipante(Auditable):
    """Quién participa de una reunión y su respuesta. Los proveedores se invitan como opcionales:
    la invitación les llega por chat y solo pasan a participar si la aceptan."""
    BORRADO_REAL = True   # se vuelve a crear con la misma combinación única
    PROPIETARIO = 'propietario'
    ASISTENTE = 'asistente'
    PROVEEDOR = 'proveedor'
    ADMINISTRADOR = 'administrador'
    ROLES = [(PROPIETARIO, 'Propietario'), (ASISTENTE, 'Asistente'), (PROVEEDOR, 'Proveedor'), (ADMINISTRADOR, 'Administrador')]

    PENDIENTE = 'pendiente'
    ACEPTA = 'acepta'
    RECHAZA = 'rechaza'
    RESPUESTAS = [(PENDIENTE, 'Pendiente'), (ACEPTA, 'Acepta'), (RECHAZA, 'Rechaza')]

    id_reunion_participante = models.AutoField(primary_key=True)
    reunion = models.ForeignKey(
        Reunion, on_delete=models.CASCADE, related_name='participantes', db_column='id_reunion',
    )
    usuario = models.ForeignKey(
        Usuario, on_delete=models.CASCADE, related_name='participaciones_reunion', db_column='id_user',
    )
    invitado_por = models.ForeignKey(
        Usuario, on_delete=models.SET_NULL, related_name='invitaciones_reunion_enviadas',
        db_column='invitado_por', blank=True, null=True,
    )
    rol_participante = models.CharField(max_length=20, choices=ROLES)
    es_opcional = models.BooleanField(default=False)
    respuesta = models.CharField(max_length=20, choices=RESPUESTAS, default=PENDIENTE)
    respondido_en = models.DateTimeField(blank=True, null=True)
    asistio = models.BooleanField(blank=True, null=True)
    notificado_en = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = 'reunion_participante'
        constraints = [
            models.UniqueConstraint(fields=['reunion', 'usuario'], name='uq_participante_por_reunion'),
        ]

    @property
    def acepto(self):
        return self.respuesta == self.ACEPTA

    def __str__(self):
        return f"{self.usuario.name_surname} en {self.reunion.titulo}: {self.respuesta}"


class DocReunion(Auditable):
    """Documento de una reunión (orden del día, acta...), en docs/reuniones/reunion_<id>/,
    guardado como "<código>_<nombre original>" igual que los de las votaciones."""
    ORDEN_DEL_DIA = 'orden_del_dia'
    ACTA = 'acta'
    OTRO = 'otro'
    TIPOS = [(ORDEN_DEL_DIA, 'Orden del día'), (ACTA, 'Acta'), (OTRO, 'Otro')]

    id_doc_reunion = models.AutoField(primary_key=True)
    reunion = models.ForeignKey(
        Reunion, on_delete=models.CASCADE, related_name='documentos', db_column='id_reunion',
    )
    doc = models.CharField(max_length=255)
    tipo = models.CharField(max_length=20, choices=TIPOS, default=OTRO)
    subido_en = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = 'doc_reunion'
        ordering = ['id_doc_reunion']

    @property
    def nombre(self):
        archivo = os.path.basename(self.doc)
        return archivo.split('_', 1)[1] if '_' in archivo else archivo

    @property
    def extension(self):
        return os.path.splitext(self.doc)[1].lower()

    def __str__(self):
        return self.nombre


class FormaPagoContrato(Auditable):
    """Catálogo de formas de pago de un contrato: al contado (1 pago) o en N cuotas."""
    CONTADO = 'contado'
    CUOTAS = 'cuotas'
    TIPOS = [(CONTADO, 'Contado'), (CUOTAS, 'Cuotas')]

    id_forma_pago_contrato = models.AutoField(primary_key=True)
    tipo = models.CharField(max_length=20, choices=TIPOS)
    cuotas = models.PositiveSmallIntegerField(default=1)

    class Meta:
        db_table = 'forma_pago_contrato'
        ordering = ['cuotas']
        constraints = [
            models.UniqueConstraint(fields=['tipo', 'cuotas'], name='uq_forma_pago'),
        ]

    def __str__(self):
        return 'Contado' if self.tipo == self.CONTADO else f'{self.cuotas} cuotas'


class ContratoProveedor(Auditable):
    """Trabajo contratado a un proveedor por un consorcio. Al crearlo se genera una deuda
    por cuota (una sola si es al contado), que se paga cargándole su factura."""
    BORRADO_REAL = True   # se vuelve a crear con la misma combinación única
    VIGENTE = 'vigente'
    FINALIZADO = 'finalizado'
    CANCELADO = 'cancelado'
    ESTADOS = [(VIGENTE, 'Vigente'), (FINALIZADO, 'Finalizado'), (CANCELADO, 'Cancelado')]

    id_contrato_proveedor = models.AutoField(primary_key=True)
    proveedor = models.ForeignKey(
        Usuario, on_delete=models.PROTECT, related_name='contratos', db_column='id_proveedor',
    )
    consorcio = models.ForeignKey(
        Consorcio, on_delete=models.CASCADE, related_name='contratos', db_column='id_consorcio',
    )
    # Propuesta ganadora de la votación de contratación, si el contrato salió de una
    propuesta = models.OneToOneField(
        VotacionContrato, on_delete=models.SET_NULL, related_name='contrato',
        db_column='id_votacion_contrato', blank=True, null=True,
    )
    descripcion = models.CharField(max_length=255)
    precio = models.DecimalField(max_digits=12, decimal_places=2)
    forma_pago = models.ForeignKey(
        FormaPagoContrato, on_delete=models.PROTECT, related_name='contratos', db_column='id_forma_pago',
    )
    estado = models.CharField(max_length=20, choices=ESTADOS, default=VIGENTE)
    fecha = models.DateField(default=timezone.localdate)   # vencimiento de la primera cuota
    # El trabajo en sí (independiente de los pagos): en proceso hasta que se marca terminado
    trabajo_terminado_en = models.DateField(blank=True, null=True)
    # Contrato formal firmado, en PDF (ruta dentro de MEDIA_ROOT/docs/contratos)
    contrato_pdf = models.CharField(max_length=255, blank=True, null=True)
    time = models.TimeField(default=timezone.localtime)     # hora en que se registró
    creado_por = models.ForeignKey(
        Usuario, on_delete=models.SET_NULL, related_name='contratos_creados',
        db_column='id_user', blank=True, null=True,
    )

    class Meta:
        db_table = 'contratos_proveedores'
        ordering = ['-fecha', '-id_contrato_proveedor']

    @property
    def nombre_pdf(self):
        if not self.contrato_pdf:
            return ''
        archivo = os.path.basename(self.contrato_pdf)
        return archivo.split('_', 1)[1] if '_' in archivo else archivo

    @property
    def trabajo_terminado(self):
        return self.trabajo_terminado_en is not None

    def __str__(self):
        return f"{self.proveedor.name_surname} · {self.descripcion}"


class HistorialConsorcio(Auditable):
    """Lo que pasó en un edificio: contratos, pagos, votaciones, reuniones y obras.
    Se registra solo desde cada sección; el administrador también puede cargar entradas a mano."""
    CONTRATO = 'contrato'
    PAGO = 'pago'
    VOTACION = 'votacion'
    REUNION = 'reunion'
    OBRA = 'obra'
    OTRO = 'otro'
    CATEGORIAS = [(CONTRATO, 'Contrato'), (PAGO, 'Pago'), (VOTACION, 'Votación'),
                  (REUNION, 'Reunión'), (OBRA, 'Obra / mantenimiento'), (OTRO, 'Otro')]
    MANUALES = [OBRA, OTRO]

    id_historial_consorcio = models.AutoField(primary_key=True)
    consorcio = models.ForeignKey(
        Consorcio, on_delete=models.CASCADE, related_name='historial', db_column='id_consorcio',
    )
    categoria = models.CharField(max_length=20, choices=CATEGORIAS, default=OTRO)
    descripcion = models.CharField(max_length=255)
    usuario = models.ForeignKey(
        Usuario, on_delete=models.SET_NULL, related_name='historial_consorcios',
        db_column='id_user', blank=True, null=True,
    )
    fecha = models.DateField(default=timezone.localdate)
    time = models.TimeField(default=timezone.localtime)
    manual = models.BooleanField(default=False)

    class Meta:
        db_table = 'historial_consorcio'
        ordering = ['-fecha', '-time', '-id_historial_consorcio']

    def __str__(self):
        return f"{self.fecha:%d/%m/%Y} {self.descripcion}"


class EspacioComun(Auditable):
    """Espacio o actividad reservable de un consorcio (pileta, SUM, parrilla, gimnasio...).
    Lo da de alta el administrador; los propietarios reservan sus turnos."""
    TIPOS = [
        ('pileta', 'Pileta'), ('sum', 'SUM'), ('parrilla', 'Parrilla'), ('gimnasio', 'Gimnasio'),
        ('laundry', 'Laundry'), ('cowork', 'Cowork'), ('cancha', 'Cancha'), ('otro', 'Otro'),
    ]
    id_espacio = models.AutoField(primary_key=True)
    consorcio = models.ForeignKey(
        Consorcio, on_delete=models.CASCADE, related_name='espacios', db_column='id_consorcio',
    )
    nombre = models.CharField(max_length=60)
    tipo = models.CharField(max_length=20, choices=TIPOS, default='otro')
    descripcion = models.CharField(max_length=255, blank=True, null=True)
    capacidad = models.PositiveSmallIntegerField(default=10)
    max_invitados = models.PositiveSmallIntegerField(default=0)
    duracion_turno = models.PositiveSmallIntegerField(default=1)  # horas
    hora_desde = models.PositiveSmallIntegerField(default=8)       # 0 a 23
    hora_hasta = models.PositiveSmallIntegerField(default=22)      # 1 a 24 (24 = medianoche)
    costo = models.DecimalField(max_digits=12, decimal_places=2, blank=True, null=True)
    normas = models.TextField(blank=True, null=True)               # una norma por línea
    max_reservas_activas = models.PositiveSmallIntegerField(default=2)  # por usuario
    activo = models.BooleanField(default=True)
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'espacio_comun'
        ordering = ['id_espacio']

    def __str__(self):
        return f"{self.nombre} — {self.consorcio}"

    def turnos(self):
        """Horas de inicio de los turnos del día."""
        return list(range(self.hora_desde, self.hora_hasta - self.duracion_turno + 1, self.duracion_turno))


class Reserva(Auditable):
    """Turno de un espacio común reservado por un propietario o residente."""
    CONFIRMADA = 'confirmada'
    CANCELADA = 'cancelada'
    ESTADOS = [(CONFIRMADA, 'Confirmada'), (CANCELADA, 'Cancelada')]

    id_reserva = models.AutoField(primary_key=True)
    espacio = models.ForeignKey(
        EspacioComun, on_delete=models.CASCADE, related_name='reservas', db_column='id_espacio',
    )
    usuario = models.ForeignKey(
        Usuario, on_delete=models.CASCADE, related_name='reservas', db_column='id_user',
    )
    unidad = models.CharField(max_length=30, blank=True, null=True)
    fecha = models.DateField()
    hora_desde = models.PositiveSmallIntegerField()
    hora_hasta = models.PositiveSmallIntegerField()
    invitados = models.PositiveSmallIntegerField(default=0)
    costo = models.DecimalField(max_digits=12, decimal_places=2, blank=True, null=True)
    estado = models.CharField(max_length=12, choices=ESTADOS, default=CONFIRMADA)
    creada_en = models.DateTimeField(auto_now_add=True)
    cancelada_en = models.DateTimeField(blank=True, null=True)
    cancelada_por = models.ForeignKey(
        Usuario, on_delete=models.SET_NULL, related_name='reservas_canceladas',
        db_column='cancelada_por', blank=True, null=True,
    )

    class Meta:
        db_table = 'reserva'
        ordering = ['fecha', 'hora_desde']
        indexes = [models.Index(fields=['espacio', 'fecha'], name='idx_reserva_espacio_fecha')]

    def __str__(self):
        return f"{self.espacio.nombre} {self.fecha} {self.hora_desde}:00"


class TipoReclamo(Auditable):
    """Qué le pasa al vecino. Cada tipo tiene su prioridad: el propietario elige el tipo y
    la prioridad del reclamo sale de esta tabla."""
    ALTA = 'alta'
    MEDIA = 'media'
    BAJA = 'baja'
    PRIORIDADES = [(ALTA, 'Alta'), (MEDIA, 'Media'), (BAJA, 'Baja')]

    id_tipo_reclamo = models.AutoField(primary_key=True)
    codigo = models.CharField(max_length=30, unique=True)
    nombre = models.CharField(max_length=80)
    categoria = models.CharField(max_length=40)
    descripcion = models.CharField(max_length=160, blank=True, null=True)
    prioridad = models.CharField(max_length=5, choices=PRIORIDADES, default=BAJA)
    icono = models.CharField(max_length=40, default='bi-exclamation-circle')
    orden = models.PositiveSmallIntegerField(default=0)
    activo = models.BooleanField(default=True)

    class Meta:
        db_table = 'tipo_reclamo'
        ordering = ['orden', 'id_tipo_reclamo']

    def __str__(self):
        return f"{self.nombre} ({self.prioridad})"


class Reclamo(Auditable):
    """Aviso de un propietario o residente al administrador. La prioridad se copia del tipo al crearlo."""
    PENDIENTE = 'pendiente'
    EN_CURSO = 'en_curso'
    RESUELTO = 'resuelto'
    ESTADOS = [(PENDIENTE, 'Pendiente'), (EN_CURSO, 'En curso'), (RESUELTO, 'Resuelto')]

    id_reclamo = models.AutoField(primary_key=True)
    consorcio = models.ForeignKey(
        Consorcio, on_delete=models.CASCADE, related_name='reclamos', db_column='id_consorcio',
    )
    usuario = models.ForeignKey(
        Usuario, on_delete=models.CASCADE, related_name='reclamos', db_column='id_user',
    )
    unidad = models.CharField(max_length=30, blank=True, null=True)
    tipo = models.ForeignKey(
        TipoReclamo, on_delete=models.PROTECT, related_name='reclamos', db_column='id_tipo_reclamo',
    )
    prioridad = models.CharField(max_length=5, choices=TipoReclamo.PRIORIDADES)
    ubicacion = models.CharField(max_length=80, blank=True, null=True)
    descripcion = models.TextField()
    estado = models.CharField(max_length=10, choices=ESTADOS, default=PENDIENTE)
    visto = models.BooleanField(default=False)
    respuesta = models.TextField(blank=True, null=True)
    resuelto_en = models.DateTimeField(blank=True, null=True)  # para medir cuánto se tarda en resolver
    atendido_por = models.ForeignKey(
        Usuario, on_delete=models.SET_NULL, related_name='reclamos_atendidos',
        db_column='atendido_por', blank=True, null=True,
    )
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'reclamo'
        ordering = ['-creado_en']
        indexes = [models.Index(fields=['consorcio', 'estado'], name='idx_reclamo_consorcio_estado')]

    def __str__(self):
        return f"{self.tipo.nombre} — {self.consorcio}"


class DocumentoConsorcio(Auditable):
    """Documento propio de un edificio (reglamento, actas, seguro, planos, certificados...).
    Lo sube la administración o un asistente; si tiene vencimiento, avisa antes de que venza."""
    REGLAMENTO = 'reglamento'
    ACTA = 'acta'
    SEGURO = 'seguro'
    PLANO = 'plano'
    CERTIFICADO = 'certificado'
    OTRO = 'otro'
    CATEGORIAS = [(REGLAMENTO, 'Reglamento'), (ACTA, 'Acta de asamblea'), (SEGURO, 'Seguro'),
                  (PLANO, 'Plano'), (CERTIFICADO, 'Certificado'), (OTRO, 'Otro')]

    id_documento = models.AutoField(primary_key=True)
    consorcio = models.ForeignKey(
        Consorcio, on_delete=models.CASCADE, related_name='documentos', db_column='id_consorcio',
    )
    categoria = models.CharField(max_length=20, choices=CATEGORIAS, default=OTRO)
    titulo = models.CharField(max_length=150)
    archivo = models.CharField(max_length=255)                 # ruta dentro de MEDIA_ROOT/docs/consorcios
    nombre_archivo = models.CharField(max_length=255)          # nombre original, para mostrarlo
    vencimiento = models.DateField(blank=True, null=True)
    visible_propietarios = models.BooleanField(default=True)
    subido_por = models.ForeignKey(
        Usuario, on_delete=models.SET_NULL, related_name='documentos_subidos',
        db_column='id_user', blank=True, null=True,
    )
    subido_en = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = 'documento_consorcio'
        ordering = ['-subido_en']

    @property
    def extension(self):
        return os.path.splitext(self.nombre_archivo or self.archivo)[1].lower()

    def __str__(self):
        return f"{self.titulo} — {self.consorcio}"


class ContratoAdministracion(Auditable):
    """Contrato entre un consorcio y su administración (por defecto, un año).
    A 2 meses del fin el edificio se publica en el Marketplace; a 2 semanas se abre la votación
    de renovación; al vencer gana la opción más votada (ver renovacion.py)."""
    VIGENTE = 'vigente'
    EN_RENOVACION = 'en_renovacion'
    FINALIZADO = 'finalizado'
    ESTADOS = [(VIGENTE, 'Vigente'), (EN_RENOVACION, 'En renovación'), (FINALIZADO, 'Finalizado')]

    id_contrato_admin = models.AutoField(primary_key=True)
    consorcio = models.ForeignKey(
        Consorcio, on_delete=models.CASCADE, related_name='contratos_administracion', db_column='id_consorcio',
    )
    administrador = models.ForeignKey(
        Usuario, on_delete=models.PROTECT, related_name='contratos_administracion', db_column='id_administrador',
    )
    inicio = models.DateField()
    fin = models.DateField()
    honorarios = models.DecimalField(max_digits=12, decimal_places=2, blank=True, null=True)
    contrato_pdf = models.CharField(max_length=255, blank=True, null=True)
    estado = models.CharField(max_length=15, choices=ESTADOS, default=VIGENTE)
    prorrogas = models.PositiveSmallIntegerField(default=0)
    # Los propietarios votaron la remoción: la administración sigue solo hasta que asuma la nueva
    rescindido = models.BooleanField(default=False)
    votacion = models.ForeignKey(
        'Votacion', on_delete=models.SET_NULL, related_name='+', db_column='id_votacion', blank=True, null=True,
    )
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'contrato_administracion'
        ordering = ['-inicio']

    def __str__(self):
        return f"{self.consorcio.name_consorcio}: {self.administrador.name_surname} ({self.inicio} a {self.fin})"


class PostulacionAdministracion(Auditable):
    """Propuesta de una administración para un edificio del Marketplace, con su PDF (obligatorio).
    La administración actual también se postula: su propuesta es la renovación."""
    id_postulacion = models.AutoField(primary_key=True)
    busqueda = models.ForeignKey(
        'BusquedaAdministracion', on_delete=models.CASCADE, related_name='propuestas', db_column='id_busqueda',
    )
    administrador = models.ForeignKey(
        Usuario, on_delete=models.CASCADE, related_name='postulaciones_administracion', db_column='id_administrador',
    )
    honorarios = models.DecimalField(max_digits=12, decimal_places=2)
    mensaje = models.TextField(blank=True, null=True)
    propuesta_pdf = models.CharField(max_length=255)
    creada_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'postulacion_administracion'
        ordering = ['creada_en']
        constraints = [
            models.UniqueConstraint(fields=['busqueda', 'administrador'], name='uq_postulacion_administracion'),
        ]

    def __str__(self):
        return f"{self.administrador.name_surname} para {self.busqueda.nombre}"


class PedidoRemocion(Auditable):
    """Pedido de los propietarios para remover a la administración (ver remocion.py).
    Necesita adhesiones (20 % de los propietarios en 7 días) para pasar a votación; la administración
    puede subir su descargo; se aprueba con más de la mitad de todos los propietarios."""
    ADHESIONES = 'adhesiones'
    VOTACION = 'votacion'
    APROBADO = 'aprobado'
    RECHAZADO = 'rechazado'
    SIN_APOYO = 'sin_apoyo'
    ESTADOS = [(ADHESIONES, 'Juntando adhesiones'), (VOTACION, 'En votación'), (APROBADO, 'Aprobado'),
               (RECHAZADO, 'Rechazado'), (SIN_APOYO, 'Sin apoyo suficiente')]

    id_pedido = models.AutoField(primary_key=True)
    consorcio = models.ForeignKey(
        Consorcio, on_delete=models.CASCADE, related_name='pedidos_remocion', db_column='id_consorcio',
    )
    contrato = models.ForeignKey(
        ContratoAdministracion, on_delete=models.CASCADE, related_name='pedidos_remocion', db_column='id_contrato_admin',
    )
    solicitante = models.ForeignKey(
        Usuario, on_delete=models.CASCADE, related_name='pedidos_remocion', db_column='id_solicitante',
    )
    motivo = models.TextField()
    prueba = models.CharField(max_length=255, blank=True, null=True)   # PDF o foto opcional
    indicadores = models.JSONField(default=dict)                       # foto de los reclamos al pedirlo
    estado = models.CharField(max_length=12, choices=ESTADOS, default=ADHESIONES)
    vence_adhesiones = models.DateTimeField()
    descargo = models.TextField(blank=True, null=True)
    descargo_pdf = models.CharField(max_length=255, blank=True, null=True)
    descargo_en = models.DateTimeField(blank=True, null=True)
    votacion = models.ForeignKey(
        Votacion, on_delete=models.SET_NULL, related_name='+', db_column='id_votacion', blank=True, null=True,
    )
    creado_en = models.DateTimeField(auto_now_add=True)
    resuelto_en = models.DateTimeField(blank=True, null=True)

    class Meta:
        db_table = 'pedido_remocion'
        ordering = ['-creado_en']

    def __str__(self):
        return f"Remoción en {self.consorcio.name_consorcio} ({self.estado})"


class CambioCuentaConsorcio(Auditable):
    """Pedido de la administración para cambiar la cuenta donde se pagan las expensas (ver cambio_cuenta.py).
    Para evitar que se cambie por una cuenta propia, solo se aplica si todos los propietarios votan "Sí"."""
    VOTACION = 'votacion'
    APROBADO = 'aprobado'
    RECHAZADO = 'rechazado'
    CANCELADO = 'cancelado'
    ESTADOS = [(VOTACION, 'En votación'), (APROBADO, 'Aprobado'), (RECHAZADO, 'Rechazado'), (CANCELADO, 'Cancelado')]

    id_cambio_cuenta = models.AutoField(primary_key=True)
    consorcio = models.ForeignKey(
        Consorcio, on_delete=models.CASCADE, related_name='cambios_cuenta', db_column='id_consorcio',
    )
    solicitante = models.ForeignKey(
        Usuario, on_delete=models.CASCADE, related_name='cambios_cuenta', db_column='id_solicitante',
    )
    banco = models.CharField(max_length=100)
    titular = models.CharField(max_length=150)
    cuit = models.CharField('CUIT', max_length=13)
    cbu = models.CharField('CBU/CVU', max_length=22)
    alias = models.CharField(max_length=60, blank=True, null=True)
    motivo = models.CharField(max_length=255, blank=True, null=True)
    estado = models.CharField(max_length=10, choices=ESTADOS, default=VOTACION)
    votacion = models.ForeignKey(
        Votacion, on_delete=models.SET_NULL, related_name='+', db_column='id_votacion', blank=True, null=True,
    )
    creado_en = models.DateTimeField(auto_now_add=True)
    resuelto_en = models.DateTimeField(blank=True, null=True)

    class Meta:
        db_table = 'cambio_cuenta_consorcio'
        ordering = ['-creado_en']

    def __str__(self):
        return f"Cambio de cuenta en {self.consorcio.name_consorcio} ({self.estado})"


class AdhesionRemocion(Auditable):
    BORRADO_REAL = True   # se vuelve a crear con la misma combinación única
    id_adhesion = models.AutoField(primary_key=True)
    pedido = models.ForeignKey(PedidoRemocion, on_delete=models.CASCADE, related_name='adhesiones', db_column='id_pedido')
    usuario = models.ForeignKey(Usuario, on_delete=models.CASCADE, related_name='+', db_column='id_user')
    creada_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'adhesion_remocion'
        constraints = [models.UniqueConstraint(fields=['pedido', 'usuario'], name='uq_adhesion_remocion')]


class BusquedaAdministracion(Auditable):
    """
    Marketplace de consorcios: edificios que publican que buscan administración.
    La dirección se usa para mostrar el edificio en Google Maps dentro de su ficha.
    """
    TEMAS = ['blue', 'indigo', 'green', 'slate', 'teal', 'sky', 'amber', 'orange', 'rose', 'lime', 'cyan', 'red']

    id_busqueda = models.AutoField(primary_key=True)
    nombre = models.CharField(max_length=150)
    direccion = models.CharField(max_length=255, help_text='Calle, número y localidad, tal como se busca en Google Maps')
    zona = models.CharField(max_length=120, help_text='Barrio y ciudad, para mostrar en la tarjeta')
    resumen = models.CharField(max_length=255)
    descripcion = models.TextField(blank=True, null=True)
    unidades = models.PositiveIntegerField(default=0)
    pisos = models.PositiveIntegerField(blank=True, null=True)
    antiguedad = models.PositiveIntegerField(blank=True, null=True, help_text='Años del edificio')
    amenities = models.CharField(max_length=255, blank=True, null=True, help_text='Separados por coma')
    contacto = models.CharField(max_length=150, blank=True, null=True, help_text='Quién publica (por ejemplo, el consejo de propietarios)')
    postulaciones = models.PositiveIntegerField(default=0)
    # Edificio ya cargado en CONSORA (alta pedida por sus vecinos) que todavía no tiene administración
    consorcio = models.ForeignKey(
        Consorcio, on_delete=models.SET_NULL, related_name='busquedas_administracion',
        db_column='id_consorcio', blank=True, null=True,
    )
    # Si el edificio ya tiene administración y su contrato está por vencer, es la búsqueda de la renovación
    contrato = models.ForeignKey(
        ContratoAdministracion, on_delete=models.SET_NULL, related_name='busquedas',
        db_column='id_contrato_admin', blank=True, null=True,
    )
    icono = models.CharField(max_length=40, default='bi-building')
    tema = models.CharField(max_length=20, default='blue')
    activa = models.BooleanField(default=True)
    creada_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'busqueda_administracion'
        ordering = ['id_busqueda']

    def __str__(self):
        return f"{self.nombre} ({self.zona})"


# ---------------------------------------------------------------------------
# Expensas: unidades funcionales, liquidación mensual, cargos y pagos de los propietarios
# ---------------------------------------------------------------------------

class UnidadFuncional(Auditable):
    """Departamento, local o cochera de un consorcio, con su coeficiente (porcentaje de los gastos
    que le toca pagar). Los coeficientes de las unidades activas de un consorcio suman 100."""
    DEPARTAMENTO = 'departamento'
    LOCAL = 'local'
    COCHERA = 'cochera'
    BAULERA = 'baulera'
    OTRO = 'otro'
    TIPOS = [(DEPARTAMENTO, 'Departamento'), (LOCAL, 'Local'), (COCHERA, 'Cochera'),
             (BAULERA, 'Baulera'), (OTRO, 'Otro')]

    id_unidad = models.AutoField(primary_key=True)
    consorcio = models.ForeignKey(
        Consorcio, on_delete=models.CASCADE, related_name='unidades_funcionales', db_column='id_consorcio',
    )
    nombre = models.CharField(max_length=30)                    # "4° B", "Local 1", "Cochera 12"
    piso = models.CharField(max_length=10, blank=True, null=True)
    tipo = models.CharField(max_length=12, choices=TIPOS, default=DEPARTAMENTO)
    superficie = models.DecimalField(max_digits=8, decimal_places=2, blank=True, null=True)  # m²
    coeficiente = models.DecimalField(max_digits=7, decimal_places=4)                         # %: 3.8500
    activa = models.BooleanField(default=True)
    creada_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'unidad_funcional'
        ordering = ['consorcio', 'nombre']
        constraints = [
            models.UniqueConstraint(fields=['consorcio', 'nombre'], name='uq_unidad_funcional_nombre'),
        ]

    def __str__(self):
        return f"{self.nombre} · {self.consorcio} ({self.coeficiente} %)"


class CuentaBancariaConsorcio(Auditable):
    """Cuenta a la que los propietarios transfieren las expensas."""
    id_cuenta_bancaria = models.AutoField(primary_key=True)
    consorcio = models.ForeignKey(
        Consorcio, on_delete=models.CASCADE, related_name='cuentas_bancarias', db_column='id_consorcio',
    )
    banco = models.CharField(max_length=100)
    titular = models.CharField(max_length=150)
    cuit = models.CharField('CUIT', max_length=13)
    cbu = models.CharField('CBU/CVU', max_length=22)
    alias = models.CharField(max_length=60, blank=True, null=True)
    principal = models.BooleanField(default=True)   # la que se muestra para pagar
    activa = models.BooleanField(default=True)

    class Meta:
        db_table = 'cuenta_bancaria_consorcio'
        ordering = ['-principal', 'banco']

    def __str__(self):
        return f"{self.banco} · {self.alias or self.cbu} ({self.consorcio})"


class RubroExpensa(Auditable):
    """Rubro de gasto que aparece en la liquidación: sueldos, servicios, abonos, fondo de reserva..."""
    ORDINARIA = 'ordinaria'
    EXTRAORDINARIA = 'extraordinaria'
    GRUPOS = [(ORDINARIA, 'Ordinarias'), (EXTRAORDINARIA, 'Extraordinarias')]

    id_rubro = models.AutoField(primary_key=True)
    codigo = models.CharField(max_length=30, unique=True)
    nombre = models.CharField(max_length=120)
    grupo = models.CharField(max_length=15, choices=GRUPOS, default=ORDINARIA)
    icono = models.CharField(max_length=40, default='bi-receipt')
    orden = models.PositiveSmallIntegerField(default=0)
    activo = models.BooleanField(default=True)

    class Meta:
        db_table = 'rubro_expensa'
        ordering = ['grupo', 'orden', 'id_rubro']

    def __str__(self):
        return f"{self.nombre} ({self.get_grupo_display()})"


class LiquidacionExpensa(Auditable):
    """Liquidación mensual de un consorcio: los gastos del mes, que al emitirse se reparten
    entre las unidades según su coeficiente (una ExpensaUnidad por unidad)."""
    BORRADO_REAL = True   # se vuelve a crear con la misma combinación única
    BORRADOR = 'borrador'
    EMITIDA = 'emitida'
    CERRADA = 'cerrada'
    ESTADOS = [(BORRADOR, 'Borrador'), (EMITIDA, 'Emitida'), (CERRADA, 'Cerrada')]

    id_liquidacion = models.AutoField(primary_key=True)
    consorcio = models.ForeignKey(
        Consorcio, on_delete=models.CASCADE, related_name='liquidaciones', db_column='id_consorcio',
    )
    periodo = models.DateField(help_text='Primer día del mes liquidado')
    estado = models.CharField(max_length=10, choices=ESTADOS, default=BORRADOR)
    primer_vencimiento = models.DateField()
    segundo_vencimiento = models.DateField(blank=True, null=True)
    # % que se suma si se paga entre el 1.er y el 2.º vencimiento
    recargo_segundo_vencimiento = models.DecimalField(max_digits=5, decimal_places=2, default=3)
    # % mensual que se cobra sobre lo que quedó sin pagar de liquidaciones anteriores
    interes_mora = models.DecimalField(max_digits=5, decimal_places=2, default=3)
    notas = models.TextField(blank=True, null=True)
    creada_por = models.ForeignKey(
        Usuario, on_delete=models.SET_NULL, related_name='liquidaciones_creadas',
        db_column='creada_por', blank=True, null=True,
    )
    creada_en = models.DateTimeField(auto_now_add=True)
    emitida_por = models.ForeignKey(
        Usuario, on_delete=models.SET_NULL, related_name='liquidaciones_emitidas',
        db_column='emitida_por', blank=True, null=True,
    )
    emitida_en = models.DateTimeField(blank=True, null=True)

    class Meta:
        db_table = 'liquidacion_expensa'
        ordering = ['-periodo']
        constraints = [
            models.UniqueConstraint(fields=['consorcio', 'periodo'], name='uq_liquidacion_consorcio_periodo'),
        ]

    @property
    def total_gastos(self):
        return self.gastos.aggregate(t=models.Sum('importe'))['t'] or 0

    def __str__(self):
        return f"{self.consorcio} · {self.periodo:%m/%Y} ({self.get_estado_display()})"


class GastoLiquidacion(Auditable):
    """Gasto del edificio incluido en una liquidación. Puede venir de una factura ya cargada."""
    COEFICIENTE = 'coeficiente'
    PARTES_IGUALES = 'partes_iguales'
    PRORRATEOS = [(COEFICIENTE, 'Según coeficiente'), (PARTES_IGUALES, 'En partes iguales')]

    id_gasto = models.AutoField(primary_key=True)
    liquidacion = models.ForeignKey(
        LiquidacionExpensa, on_delete=models.CASCADE, related_name='gastos', db_column='id_liquidacion',
    )
    rubro = models.ForeignKey(
        RubroExpensa, on_delete=models.PROTECT, related_name='gastos', db_column='id_rubro',
    )
    descripcion = models.CharField(max_length=255)
    importe = models.DecimalField(max_digits=12, decimal_places=2)
    prorrateo = models.CharField(max_length=15, choices=PRORRATEOS, default=COEFICIENTE)
    factura = models.ForeignKey(
        Factura, on_delete=models.SET_NULL, related_name='gastos_liquidados',
        db_column='id_factura', blank=True, null=True,
    )
    # Gastos que se agregan solos en cada liquidación: el uso de la plataforma, el sueldo fijo y el aporte al fondo de reserva
    PLATAFORMA = 'plataforma'
    SUELDO = 'sueldo'
    FONDO = 'fondo'
    ORIGENES = [(PLATAFORMA, 'Uso de la plataforma'), (SUELDO, 'Sueldo fijo'), (FONDO, 'Aporte al fondo de reserva')]
    origen = models.CharField(max_length=12, choices=ORIGENES, blank=True, default='')

    class Meta:
        db_table = 'gasto_liquidacion'
        ordering = ['rubro__grupo', 'rubro__orden', 'id_gasto']

    def __str__(self):
        return f"{self.descripcion} ({self.importe})"


class GastosFijosConsorcio(Auditable):
    """Gastos que la administración fija una vez y se suman solos en cada liquidación del edificio."""
    id_gastos_fijos = models.AutoField(primary_key=True)
    consorcio = models.OneToOneField(
        Consorcio, on_delete=models.CASCADE, related_name='gastos_fijos', db_column='id_consorcio',
    )
    sueldo_concepto = models.CharField(max_length=120, default='Sueldo de la administración')
    sueldo_importe = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    # Repartir entre los propietarios el costo de CONSORA del edificio (cargo del edificio + parte del plan)
    incluir_plataforma = models.BooleanField(default=True)
    # Aporte mensual al fondo de reserva: ninguno, un importe fijo o un % de los gastos ordinarios del mes
    FONDO_NO = 'no'
    FONDO_FIJO = 'fijo'
    FONDO_PORCENTAJE = 'porcentaje'
    MODOS_FONDO = [(FONDO_NO, 'Sin aporte automático'), (FONDO_FIJO, 'Importe fijo'), (FONDO_PORCENTAJE, '% de los gastos ordinarios')]
    fondo_modo = models.CharField(max_length=10, choices=MODOS_FONDO, default=FONDO_NO)
    fondo_valor = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    actualizado_por = models.ForeignKey(
        Usuario, on_delete=models.SET_NULL, related_name='+', db_column='actualizado_por', blank=True, null=True,
    )
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'gastos_fijos_consorcio'

    def __str__(self):
        return f"Gastos fijos · {self.consorcio}"


class CargoParticular(Auditable):
    """Cargo que paga solo una unidad (reserva de un espacio con costo, una multa, un arreglo propio...).
    Queda pendiente hasta que entra en la próxima liquidación."""
    id_cargo = models.AutoField(primary_key=True)
    unidad = models.ForeignKey(
        UnidadFuncional, on_delete=models.CASCADE, related_name='cargos_particulares', db_column='id_unidad',
    )
    liquidacion = models.ForeignKey(
        LiquidacionExpensa, on_delete=models.SET_NULL, related_name='cargos_particulares',
        db_column='id_liquidacion', blank=True, null=True,
    )
    concepto = models.CharField(max_length=150)
    importe = models.DecimalField(max_digits=12, decimal_places=2)
    icono = models.CharField(max_length=40, default='bi-receipt')
    reserva = models.OneToOneField(
        Reserva, on_delete=models.SET_NULL, related_name='cargo', db_column='id_reserva', blank=True, null=True,
    )
    creado_por = models.ForeignKey(
        Usuario, on_delete=models.SET_NULL, related_name='cargos_creados',
        db_column='creado_por', blank=True, null=True,
    )
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'cargo_particular'
        ordering = ['-creado_en']

    def __str__(self):
        return f"{self.concepto} · {self.unidad.nombre} ({self.importe})"


class MovimientoFondoReserva(Auditable):
    """Movimientos del fondo de reserva de un consorcio. El saldo es saldo inicial + aportes − usos.
    Los aportes se registran al emitir cada liquidación, con lo liquidado en el rubro Fondo de reserva."""
    SALDO_INICIAL = 'saldo_inicial'
    APORTE = 'aporte'
    USO = 'uso'
    TIPOS = [(SALDO_INICIAL, 'Saldo inicial'), (APORTE, 'Aporte'), (USO, 'Uso')]

    id_movimiento = models.AutoField(primary_key=True)
    consorcio = models.ForeignKey(
        Consorcio, on_delete=models.CASCADE, related_name='movimientos_fondo', db_column='id_consorcio',
    )
    tipo = models.CharField(max_length=15, choices=TIPOS)
    importe = models.DecimalField(max_digits=12, decimal_places=2)   # siempre positivo
    concepto = models.CharField(max_length=255)
    fecha = models.DateField(default=timezone.localdate)
    liquidacion = models.OneToOneField(
        LiquidacionExpensa, on_delete=models.SET_NULL, related_name='aporte_fondo',
        db_column='id_liquidacion', blank=True, null=True,
    )
    comprobante = models.CharField(max_length=255, blank=True, null=True)
    creado_por = models.ForeignKey(
        Usuario, on_delete=models.SET_NULL, related_name='+', db_column='creado_por', blank=True, null=True,
    )
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'movimiento_fondo_reserva'
        ordering = ['-fecha', '-id_movimiento']

    def __str__(self):
        return f"{self.get_tipo_display()} {self.importe} · {self.consorcio}"


class ExpensaUnidad(Auditable):
    """Lo que le toca pagar a una unidad en una liquidación (la "boleta" de expensas)."""
    BORRADO_REAL = True   # se vuelve a crear con la misma combinación única
    PENDIENTE = 'pendiente'
    INFORMADA = 'informada'     # el propietario informó una transferencia y falta revisarla
    PAGADA = 'pagada'
    ARRASTRADA = 'arrastrada'   # quedó impaga y su saldo pasó a la expensa del mes siguiente
    ESTADOS = [(PENDIENTE, 'Pendiente'), (INFORMADA, 'Informada, en revisión'), (PAGADA, 'Pagada'),
               (ARRASTRADA, 'Pasó a la expensa siguiente')]

    id_expensa = models.AutoField(primary_key=True)
    liquidacion = models.ForeignKey(
        LiquidacionExpensa, on_delete=models.CASCADE, related_name='expensas', db_column='id_liquidacion',
    )
    unidad = models.ForeignKey(
        UnidadFuncional, on_delete=models.PROTECT, related_name='expensas', db_column='id_unidad',
    )
    coeficiente = models.DecimalField(max_digits=7, decimal_places=4)   # el de la unidad al liquidar
    ordinarias = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    extraordinarias = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    particulares = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    saldo_anterior = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    intereses = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    estado = models.CharField(max_length=10, choices=ESTADOS, default=PENDIENTE)
    pagada_en = models.DateTimeField(blank=True, null=True)

    class Meta:
        db_table = 'expensa_unidad'
        ordering = ['-liquidacion__periodo', 'unidad__nombre']
        constraints = [
            models.UniqueConstraint(fields=['liquidacion', 'unidad'], name='uq_expensa_liquidacion_unidad'),
        ]
        indexes = [models.Index(fields=['unidad', 'estado'], name='idx_expensa_unidad_estado')]

    @property
    def pagado(self):
        return self.pagos.filter(estado=PagoExpensa.APROBADO).aggregate(t=models.Sum('importe'))['t'] or 0

    def __str__(self):
        return f"{self.unidad.nombre} · {self.liquidacion.periodo:%m/%Y} ({self.total})"


class PagoExpensa(Auditable):
    """Pago de una expensa: por Mercado Pago (se aprueba solo), transferencia informada por el
    propietario (la revisa la administración) o efectivo registrado por la administración."""
    MERCADO_PAGO = 'mercado_pago'
    TRANSFERENCIA = 'transferencia'
    EFECTIVO = 'efectivo'
    OTRO = 'otro'
    MEDIOS = [(MERCADO_PAGO, 'Mercado Pago'), (TRANSFERENCIA, 'Transferencia'), (EFECTIVO, 'Efectivo'), (OTRO, 'Otro')]
    EN_REVISION = 'en_revision'
    APROBADO = 'aprobado'
    RECHAZADO = 'rechazado'
    ESTADOS = [(EN_REVISION, 'En revisión'), (APROBADO, 'Aprobado'), (RECHAZADO, 'Rechazado')]

    id_pago = models.AutoField(primary_key=True)
    expensa = models.ForeignKey(
        ExpensaUnidad, on_delete=models.CASCADE, related_name='pagos', db_column='id_expensa',
    )
    usuario = models.ForeignKey(
        Usuario, on_delete=models.SET_NULL, related_name='pagos_expensas',
        db_column='id_user', blank=True, null=True,
    )
    importe = models.DecimalField(max_digits=12, decimal_places=2)
    recargo = models.DecimalField(max_digits=12, decimal_places=2, default=0)   # incluido en el importe
    medio = models.CharField(max_length=15, choices=MEDIOS)
    estado = models.CharField(max_length=12, choices=ESTADOS, default=EN_REVISION)
    fecha_pago = models.DateField()
    comprobante = models.CharField(max_length=255, blank=True, null=True)   # ruta dentro de MEDIA_ROOT
    nro_operacion = models.CharField(max_length=60, blank=True, null=True)
    mp_payment_id = models.CharField(max_length=40, blank=True, null=True, unique=True)
    revisado_por = models.ForeignKey(
        Usuario, on_delete=models.SET_NULL, related_name='pagos_expensas_revisados',
        db_column='revisado_por', blank=True, null=True,
    )
    revisado_en = models.DateTimeField(blank=True, null=True)
    motivo_rechazo = models.CharField(max_length=255, blank=True, null=True)
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'pago_expensa'
        ordering = ['-fecha_pago', '-id_pago']

    def __str__(self):
        return f"{self.get_medio_display()} {self.importe} · {self.expensa} ({self.get_estado_display()})"


# ---------------------------------------------------------------------------
# Cartelera (muro de anuncios) de cada edificio
# ---------------------------------------------------------------------------

class CarteleraConsorcio(Auditable):
    """Configuración de la cartelera de un edificio. Si un consorcio no tiene fila, está habilitada."""
    consorcio = models.OneToOneField(
        Consorcio, on_delete=models.CASCADE, related_name='cartelera', primary_key=True, db_column='id_consorcio',
    )
    habilitada = models.BooleanField(default=True)
    # Si está activo, los avisos de los vecinos quedan pendientes hasta que la administración los apruebe
    requiere_aprobacion = models.BooleanField(default=False)
    permite_ventas = models.BooleanField(default=True)
    actualizada_por = models.ForeignKey(
        Usuario, on_delete=models.SET_NULL, related_name='carteleras_configuradas',
        db_column='actualizada_por', blank=True, null=True,
    )
    actualizada_en = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'cartelera_consorcio'

    def __str__(self):
        return f"Cartelera de {self.consorcio} ({'habilitada' if self.habilitada else 'deshabilitada'})"


class CategoriaCartelera(Auditable):
    id_categoria = models.AutoField(primary_key=True)
    codigo = models.CharField(max_length=20, unique=True)
    nombre = models.CharField(max_length=60)
    corto = models.CharField(max_length=30)
    icono = models.CharField(max_length=40)
    color = models.CharField(max_length=9)
    fondo = models.CharField(max_length=9)
    solo_administracion = models.BooleanField(default=False)   # comunicados: solo los publica la administración
    permite_precio = models.BooleanField(default=False)
    orden = models.PositiveSmallIntegerField(default=0)

    class Meta:
        db_table = 'categoria_cartelera'
        ordering = ['orden', 'id_categoria']

    def __str__(self):
        return self.nombre


class PublicacionCartelera(Auditable):
    """Aviso de la cartelera: comunicado de la administración o aviso de un vecino."""
    PENDIENTE = 'pendiente'     # espera aprobación (si la cartelera la pide)
    PUBLICADA = 'publicada'
    OCULTA = 'oculta'           # la administración la ocultó a los vecinos sin borrarla
    ELIMINADA = 'eliminada'     # se conserva para saber quién la borró y por qué
    ESTADOS = [(PENDIENTE, 'Pendiente de aprobación'), (PUBLICADA, 'Publicada'), (OCULTA, 'Oculta'),
               (ELIMINADA, 'Eliminada')]

    id_publicacion = models.AutoField(primary_key=True)
    consorcio = models.ForeignKey(
        Consorcio, on_delete=models.CASCADE, related_name='publicaciones_cartelera', db_column='id_consorcio',
    )
    autor = models.ForeignKey(
        Usuario, on_delete=models.CASCADE, related_name='publicaciones_cartelera', db_column='id_user',
    )
    unidad = models.CharField(max_length=30, blank=True, null=True)   # la del autor al publicar
    es_administracion = models.BooleanField(default=False)
    categoria = models.ForeignKey(
        CategoriaCartelera, on_delete=models.PROTECT, related_name='publicaciones', db_column='id_categoria',
    )
    titulo = models.CharField(max_length=120)
    texto = models.TextField()
    precio = models.DecimalField(max_digits=12, decimal_places=2, blank=True, null=True)
    img = models.CharField(max_length=255, blank=True, null=True)   # ruta dentro de MEDIA_ROOT/img/cartelera
    estado = models.CharField(max_length=10, choices=ESTADOS, default=PUBLICADA)
    fijada = models.BooleanField(default=False)
    vence_en = models.DateField(blank=True, null=True)   # pasado este día deja de mostrarse
    moderada_por = models.ForeignKey(
        Usuario, on_delete=models.SET_NULL, related_name='publicaciones_moderadas',
        db_column='moderada_por', blank=True, null=True,
    )
    motivo_moderacion = models.CharField(max_length=255, blank=True, null=True)
    moderada_en = models.DateTimeField(blank=True, null=True)
    creada_en = models.DateTimeField(default=timezone.now)
    editada_en = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'publicacion_cartelera'
        ordering = ['-fijada', '-creada_en']
        indexes = [models.Index(fields=['consorcio', 'estado'], name='idx_cartelera_consorcio_estado')]

    def __str__(self):
        return f"{self.titulo} — {self.consorcio}"


class ReaccionCartelera(Auditable):
    """"Me sirve" de un vecino en un aviso (uno por persona)."""
    BORRADO_REAL = True   # se vuelve a crear con la misma combinación única
    id_reaccion = models.AutoField(primary_key=True)
    publicacion = models.ForeignKey(
        PublicacionCartelera, on_delete=models.CASCADE, related_name='reacciones', db_column='id_publicacion',
    )
    usuario = models.ForeignKey(
        Usuario, on_delete=models.CASCADE, related_name='reacciones_cartelera', db_column='id_user',
    )
    creada_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'reaccion_cartelera'
        constraints = [
            models.UniqueConstraint(fields=['publicacion', 'usuario'], name='uq_reaccion_cartelera'),
        ]

    def __str__(self):
        return f"{self.usuario.name_surname} → {self.publicacion.titulo}"


# ---------------------------------------------------------------------------
# Notificaciones (la campana): un aviso por persona, con su link y si ya lo leyó
# ---------------------------------------------------------------------------

class Notificacion(Auditable):
    TIPOS = [(t, t.capitalize()) for t in (
        'reclamo', 'expensa', 'pago', 'cartelera', 'votacion', 'reunion', 'reserva', 'contrato', 'chat', 'sistema')]

    id_notificacion = models.AutoField(primary_key=True)
    usuario = models.ForeignKey(
        Usuario, on_delete=models.CASCADE, related_name='notificaciones', db_column='id_user',
    )
    consorcio = models.ForeignKey(
        Consorcio, on_delete=models.CASCADE, related_name='notificaciones',
        db_column='id_consorcio', blank=True, null=True,
    )
    tipo = models.CharField(max_length=12, choices=TIPOS, default='sistema')
    titulo = models.CharField(max_length=150)
    texto = models.CharField(max_length=255, blank=True, null=True)
    link = models.CharField(max_length=255, blank=True, null=True)   # ruta relativa, ej. /app/expensas
    leida_en = models.DateTimeField(blank=True, null=True)
    creada_en = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = 'notificacion'
        ordering = ['-creada_en']
        indexes = [models.Index(fields=['usuario', 'leida_en'], name='idx_notificacion_usuario_leida')]

    @property
    def leida(self):
        return self.leida_en is not None

    def __str__(self):
        return f"{self.titulo} → {self.usuario.name_surname}"


# ---------------------------------------------------------------------------
# Suscripción a CONSORA (lo que pagan administradores y proveedores por usar el sistema)
# ---------------------------------------------------------------------------

class PlanSuscripcion(Auditable):
    ADMINISTRADOR = 'administrador'
    PROVEEDOR = 'proveedor'
    DESTINATARIOS = [(ADMINISTRADOR, 'Administración'), (PROVEEDOR, 'Proveedor')]

    id_plan = models.AutoField(primary_key=True)
    nombre = models.CharField(max_length=30)                      # Base / Bronce, Oro
    destinatario = models.CharField(max_length=15, choices=DESTINATARIOS)
    precio_mensual = models.DecimalField(max_digits=12, decimal_places=2)   # sin IVA
    precio_asistente = models.DecimalField(max_digits=12, decimal_places=2, default=0)  # por asistente, sin IVA
    # Cargo mensual por cada edificio administrado, sin IVA (solo administraciones)
    precio_edificio = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    descripcion = models.CharField(max_length=255, blank=True, null=True)
    activo = models.BooleanField(default=True)
    orden = models.PositiveSmallIntegerField(default=0)
    # Cambio de precios que programa el administrador del sistema: rige desde el 1.º de un mes siguiente,
    # para que las cuentas se enteren antes. Hasta esa fecha se factura con los precios de arriba.
    precio_mensual_nuevo = models.DecimalField(max_digits=12, decimal_places=2, blank=True, null=True)
    precio_edificio_nuevo = models.DecimalField(max_digits=12, decimal_places=2, blank=True, null=True)
    precio_asistente_nuevo = models.DecimalField(max_digits=12, decimal_places=2, blank=True, null=True)
    precios_nuevos_desde = models.DateField(blank=True, null=True)
    precios_actualizados_por = models.ForeignKey(
        'Usuario', on_delete=models.SET_NULL, related_name='planes_actualizados', db_column='precios_actualizados_por',
        blank=True, null=True,
    )

    class Meta:
        db_table = 'plan_suscripcion'
        ordering = ['destinatario', 'orden']
        constraints = [
            models.UniqueConstraint(fields=['destinatario', 'nombre'], name='uq_plan_destinatario_nombre'),
        ]

    def __str__(self):
        return f"{self.nombre} ({self.get_destinatario_display()})"


class Suscripcion(Auditable):
    ACTIVA = 'activa'
    SUSPENDIDA = 'suspendida'   # por falta de pago
    CANCELADA = 'cancelada'
    ESTADOS = [(ACTIVA, 'Activa'), (SUSPENDIDA, 'Suspendida'), (CANCELADA, 'Cancelada')]

    id_suscripcion = models.AutoField(primary_key=True)
    usuario = models.OneToOneField(
        Usuario, on_delete=models.CASCADE, related_name='suscripcion', db_column='id_user',
    )
    plan = models.ForeignKey(
        PlanSuscripcion, on_delete=models.PROTECT, related_name='suscripciones', db_column='id_plan',
    )
    estado = models.CharField(max_length=10, choices=ESTADOS, default=ACTIVA)
    desde = models.DateField(default=timezone.localdate)
    dia_vencimiento = models.PositiveSmallIntegerField(default=10)   # vence ese día del mes siguiente
    # Cambio de plan que pidió la cuenta desde Mi cuenta: rige desde el 1.º del mes siguiente
    plan_proximo = models.ForeignKey(
        PlanSuscripcion, on_delete=models.SET_NULL, related_name='+', db_column='id_plan_proximo', blank=True, null=True,
    )
    plan_proximo_desde = models.DateField(blank=True, null=True)
    actualizada_en = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'suscripcion'

    def __str__(self):
        return f"{self.usuario.name_surname} · {self.plan} ({self.get_estado_display()})"


class PagoSuscripcion(Auditable):
    """Factura mensual de la suscripción. Guarda los importes del momento (si cambia el precio
    del plan, lo ya facturado no cambia)."""
    PENDIENTE = 'pendiente'
    PAGADO = 'pagado'
    ANULADO = 'anulado'
    ESTADOS = [(PENDIENTE, 'Pendiente'), (PAGADO, 'Pagado'), (ANULADO, 'Anulado')]

    id_pago_suscripcion = models.AutoField(primary_key=True)
    suscripcion = models.ForeignKey(
        Suscripcion, on_delete=models.CASCADE, related_name='pagos', db_column='id_suscripcion',
    )
    periodo = models.DateField(help_text='Primer día del mes facturado')
    plan_nombre = models.CharField(max_length=30)
    precio_plan = models.DecimalField(max_digits=12, decimal_places=2, blank=True, null=True)
    edificios = models.PositiveSmallIntegerField(default=0)
    precio_edificio = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    asistentes = models.PositiveSmallIntegerField(default=0)
    subtotal = models.DecimalField(max_digits=12, decimal_places=2)
    iva = models.DecimalField(max_digits=12, decimal_places=2)
    total = models.DecimalField(max_digits=12, decimal_places=2)
    vencimiento = models.DateField()
    estado = models.CharField(max_length=10, choices=ESTADOS, default=PENDIENTE)
    medio = models.CharField(max_length=15, choices=PagoExpensa.MEDIOS, blank=True, null=True)
    mp_payment_id = models.CharField(max_length=40, blank=True, null=True, unique=True)
    pagado_en = models.DateTimeField(blank=True, null=True)
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'pago_suscripcion'
        ordering = ['-periodo']
        constraints = [
            models.UniqueConstraint(fields=['suscripcion', 'periodo'], name='uq_pago_suscripcion_periodo'),
        ]

    def __str__(self):
        return f"{self.suscripcion.usuario.name_surname} · {self.periodo:%m/%Y} ({self.get_estado_display()})"


# ---------------------------------------------------------------------------
# Alta de administraciones con verificación
# ---------------------------------------------------------------------------

class SolicitudAdministrador(Auditable):
    """Pedido de alta de una administración. El administrador del sistema revisa el certificado y la aprueba
    o la rechaza; si la aprueba, se le manda un enlace por mail para completar los datos y ahí se crea la cuenta."""
    PENDIENTE = 'pendiente'
    APROBADA = 'aprobada'
    RECHAZADA = 'rechazada'
    COMPLETADA = 'completada'
    ESTADOS = [(PENDIENTE, 'Pendiente de revisión'), (APROBADA, 'Aprobada, falta completar los datos'),
               (RECHAZADA, 'Rechazada'), (COMPLETADA, 'Cuenta creada')]

    id_solicitud = models.AutoField(primary_key=True)
    name_surname = models.CharField(max_length=150)
    mail = models.EmailField(max_length=150)
    password = models.CharField(max_length=255)   # hash, se pasa tal cual a la cuenta
    dni = models.CharField(max_length=20)
    phone = models.CharField(max_length=30, blank=True, null=True)
    matricula = models.CharField(max_length=50)
    ente_otorgante = models.CharField(max_length=150)
    certificado = models.CharField(max_length=255)   # docs/certificados/...
    acepto_terminos_en = models.DateTimeField()
    estado = models.CharField(max_length=12, choices=ESTADOS, default=PENDIENTE)
    motivo_rechazo = models.CharField(max_length=255, blank=True, null=True)
    revisada_por = models.ForeignKey(
        Usuario, on_delete=models.SET_NULL, related_name='+', db_column='revisada_por', blank=True, null=True,
    )
    revisada_en = models.DateTimeField(blank=True, null=True)
    token = models.CharField(max_length=64, unique=True, blank=True, null=True)
    token_vence = models.DateTimeField(blank=True, null=True)
    usuario = models.OneToOneField(
        Usuario, on_delete=models.SET_NULL, related_name='solicitud_alta', db_column='id_user', blank=True, null=True,
    )
    creada_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'solicitud_administrador'
        ordering = ['-creada_en']

    def __str__(self):
        return f"{self.name_surname} ({self.mail}) · {self.estado}"


class SolicitudEdificio(Auditable):
    """Pedido de alta de un edificio que hace uno de sus vecinos, con un mail por unidad. Si el administrador
    del sistema la aprueba se crean el consorcio y sus unidades, y a cada mail le llega un enlace para crear su cuenta."""
    PENDIENTE = 'pendiente'
    APROBADA = 'aprobada'
    RECHAZADA = 'rechazada'
    ESTADOS = [(PENDIENTE, 'Pendiente de revisión'), (APROBADA, 'Aprobada'), (RECHAZADA, 'Rechazada')]

    id_solicitud = models.AutoField(primary_key=True)
    nombre = models.CharField(max_length=150)
    direccion = models.CharField(max_length=255)
    localidad = models.CharField(max_length=120)
    pisos = models.PositiveIntegerField(blank=True, null=True)
    personas = models.PositiveIntegerField()                       # cuántas personas viven, aproximado
    antiguedad = models.PositiveIntegerField(blank=True, null=True)
    cuit = models.CharField(max_length=11, blank=True, null=True)
    mail_administracion = models.EmailField(max_length=150, blank=True, null=True)   # si ya tiene administración en CONSORA
    comentarios = models.TextField(blank=True, null=True)
    # Cuenta del consorcio donde los propietarios pagan las expensas (banco o Mercado Pago)
    cuenta_banco = models.CharField(max_length=100, blank=True, null=True)
    cuenta_titular = models.CharField(max_length=150, blank=True, null=True)
    cuenta_cbu = models.CharField('CBU/CVU', max_length=22, blank=True, null=True)
    cuenta_alias = models.CharField(max_length=60, blank=True, null=True)
    solicitante_nombre = models.CharField(max_length=150)
    solicitante_mail = models.EmailField(max_length=150)
    solicitante_telefono = models.CharField(max_length=30)
    solicitante_unidad = models.CharField(max_length=30)
    acepto_terminos_en = models.DateTimeField()
    estado = models.CharField(max_length=12, choices=ESTADOS, default=PENDIENTE)
    motivo_rechazo = models.CharField(max_length=255, blank=True, null=True)
    revisada_por = models.ForeignKey(
        Usuario, on_delete=models.SET_NULL, related_name='+', db_column='revisada_por', blank=True, null=True,
    )
    revisada_en = models.DateTimeField(blank=True, null=True)
    consorcio = models.OneToOneField(
        Consorcio, on_delete=models.SET_NULL, related_name='solicitud_alta', db_column='id_consorcio', blank=True, null=True,
    )
    creada_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'solicitud_edificio'
        ordering = ['-creada_en']

    def __str__(self):
        return f"{self.nombre} ({self.direccion}) · {self.estado}"


class UnidadSolicitada(Auditable):
    """Unidad de una solicitud de alta de edificio con el mail de su propietario (uno por unidad)."""
    id_unidad_solicitada = models.AutoField(primary_key=True)
    solicitud = models.ForeignKey(
        SolicitudEdificio, on_delete=models.CASCADE, related_name='unidades', db_column='id_solicitud',
    )
    nombre = models.CharField(max_length=30)
    tipo = models.CharField(max_length=12, choices=UnidadFuncional.TIPOS, default=UnidadFuncional.DEPARTAMENTO)
    mail = models.EmailField(max_length=150)

    class Meta:
        db_table = 'unidad_solicitada'
        ordering = ['id_unidad_solicitada']
        constraints = [
            models.UniqueConstraint(fields=['solicitud', 'nombre'], name='uq_unidad_solicitada_nombre'),
            models.UniqueConstraint(fields=['solicitud', 'mail'], name='uq_unidad_solicitada_mail'),
        ]

    def __str__(self):
        return f"{self.nombre} · {self.mail}"


class InvitacionPropietario(Auditable):
    """Enlace que le llega a cada propietario de un edificio aprobado para crear su cuenta en su unidad."""
    PENDIENTE = 'pendiente'
    ACEPTADA = 'aceptada'
    ESTADOS = [(PENDIENTE, 'Pendiente'), (ACEPTADA, 'Aceptada')]

    id_invitacion = models.AutoField(primary_key=True)
    consorcio = models.ForeignKey(
        Consorcio, on_delete=models.CASCADE, related_name='invitaciones', db_column='id_consorcio',
    )
    unidad_funcional = models.ForeignKey(
        UnidadFuncional, on_delete=models.CASCADE, related_name='invitaciones', db_column='id_unidad',
    )
    mail = models.EmailField(max_length=150)
    token = models.CharField(max_length=64, unique=True, blank=True, null=True)
    vence = models.DateTimeField()
    estado = models.CharField(max_length=10, choices=ESTADOS, default=PENDIENTE)
    usuario = models.ForeignKey(
        Usuario, on_delete=models.SET_NULL, related_name='+', db_column='id_user', blank=True, null=True,
    )
    creada_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'invitacion_propietario'
        ordering = ['id_invitacion']

    def __str__(self):
        return f"{self.mail} → {self.unidad_funcional}"


class CambioPropietario(Auditable):
    """Pedido de la administración para pasar una unidad a otro propietario (por ejemplo, por una venta).
    El propietario actual lo confirma desde el enlace que le llega por mail: recién ahí deja la unidad
    y se invita al nuevo."""
    PENDIENTE = 'pendiente'
    CONFIRMADO = 'confirmado'
    RECHAZADO = 'rechazado'
    CANCELADO = 'cancelado'
    ESTADOS = [(PENDIENTE, 'Pendiente'), (CONFIRMADO, 'Confirmado'), (RECHAZADO, 'Rechazado'), (CANCELADO, 'Cancelado')]

    id_cambio = models.AutoField(primary_key=True)
    consorcio = models.ForeignKey(
        Consorcio, on_delete=models.CASCADE, related_name='cambios_propietario', db_column='id_consorcio',
    )
    unidad_funcional = models.ForeignKey(
        UnidadFuncional, on_delete=models.CASCADE, related_name='cambios_propietario', db_column='id_unidad',
    )
    anterior = models.ForeignKey(
        Usuario, on_delete=models.CASCADE, related_name='+', db_column='id_user_anterior',
    )
    pedido_por = models.ForeignKey(
        Usuario, on_delete=models.SET_NULL, related_name='+', db_column='id_user_pedido', blank=True, null=True,
    )
    mail_nuevo = models.EmailField(max_length=150)
    token = models.CharField(max_length=64, unique=True, blank=True, null=True)
    vence = models.DateTimeField()
    estado = models.CharField(max_length=10, choices=ESTADOS, default=PENDIENTE)
    creado_en = models.DateTimeField(auto_now_add=True)
    resuelto_en = models.DateTimeField(blank=True, null=True)

    class Meta:
        db_table = 'cambio_propietario'
        ordering = ['id_cambio']

    def __str__(self):
        return f"{self.unidad_funcional}: {self.anterior} → {self.mail_nuevo}"


class AvisoEnviado(Auditable):
    """Registro de los avisos automáticos ya mandados (recordatorios de expensas, reclamos sin atender),
    para no repetirlos. La clave identifica el aviso, por ejemplo "expensa-mora-15-1"."""
    BORRADO_REAL = True   # registro técnico de avisos: se borra de verdad para poder repetirlos
    id_aviso = models.AutoField(primary_key=True)
    clave = models.CharField(max_length=150, unique=True)
    usuario = models.ForeignKey(
        Usuario, on_delete=models.SET_NULL, related_name='avisos_enviados', db_column='id_user', blank=True, null=True,
    )
    enviado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'aviso_enviado'
        ordering = ['-enviado_en']

    def __str__(self):
        return self.clave


class ConsultaSoporte(Auditable):
    """Consultas que le hacen al equipo de CONSORA los usuarios de la plataforma (desde «Consultas») o los
    visitantes del sitio (desde el formulario de contacto). Las responde el administrador del sistema."""
    id_consulta = models.AutoField(primary_key=True)
    usuario = models.ForeignKey(
        Usuario, on_delete=models.SET_NULL, related_name='consultas', db_column='id_user', blank=True, null=True,
    )
    nombre = models.CharField(max_length=150)
    mail = models.CharField(max_length=150)
    asunto = models.CharField(max_length=150)
    mensaje = models.TextField()
    creada_en = models.DateTimeField(auto_now_add=True)
    respuesta = models.TextField(blank=True, null=True)
    respondida_en = models.DateTimeField(blank=True, null=True)
    respondida_por = models.ForeignKey(
        Usuario, on_delete=models.SET_NULL, related_name='consultas_respondidas', db_column='id_respondida_por',
        blank=True, null=True,
    )

    class Meta:
        db_table = 'consulta_soporte'
        ordering = ['-creada_en']

    def __str__(self):
        return f'{self.asunto} ({self.mail})'


class SolicitudProveedor(Auditable):
    """Pedido de alta de un proveedor. El administrador del sistema revisa sus datos y la aprueba o la rechaza;
    si la aprueba, se crean la cuenta de proveedor y su perfil del Marketplace y le llega un mail para ingresar."""
    PENDIENTE = 'pendiente'
    APROBADA = 'aprobada'
    RECHAZADA = 'rechazada'
    ESTADOS = [(PENDIENTE, 'Pendiente de revisión'), (APROBADA, 'Aprobada, cuenta creada'), (RECHAZADA, 'Rechazada')]

    id_solicitud = models.AutoField(primary_key=True)
    name_surname = models.CharField(max_length=150)
    mail = models.EmailField(max_length=150)
    password = models.CharField(max_length=255)   # hash, se pasa tal cual a la cuenta
    dni = models.CharField(max_length=20)          # DNI o CUIT, solo números
    phone = models.CharField(max_length=30)
    servicio = models.CharField(max_length=100)    # rubro: plomería, electricidad, limpieza...
    zona = models.CharField(max_length=150)        # dónde trabaja
    descripcion = models.TextField()
    link = models.URLField(max_length=255, blank=True, null=True)
    acepto_terminos_en = models.DateTimeField()
    estado = models.CharField(max_length=12, choices=ESTADOS, default=PENDIENTE)
    motivo_rechazo = models.CharField(max_length=255, blank=True, null=True)
    revisada_por = models.ForeignKey(
        Usuario, on_delete=models.SET_NULL, related_name='+', db_column='revisada_por', blank=True, null=True,
    )
    revisada_en = models.DateTimeField(blank=True, null=True)
    usuario = models.OneToOneField(
        Usuario, on_delete=models.SET_NULL, related_name='solicitud_proveedor', db_column='id_user', blank=True, null=True,
    )
    creada_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'solicitud_proveedor'
        ordering = ['-creada_en']

    def __str__(self):
        return f"{self.name_surname} ({self.servicio}) · {self.estado}"


class CambioSistema(Auditable):
    """Una sola fila con un número que sube cada vez que se guarda o se borra algo en la base.
    La web y la app la consultan seguido y, si el número cambió, vuelven a cargar la pantalla abierta."""
    id = models.PositiveSmallIntegerField(primary_key=True, default=1)
    version = models.BigIntegerField(default=0)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'cambio_sistema'
