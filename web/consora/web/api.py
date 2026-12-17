"""
API JSON para el front en React (Django REST Framework).

Usa la misma sesión que la web: el usuario logueado se guarda en request.session['usuario_id'].
La lógica de negocio (cuotas, historial, permisos por rol) es la misma que usan las vistas de views.py.
"""
import logging
import os
import unicodedata
from datetime import date, datetime, time, timedelta

from django.db import transaction
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.contrib.messages import get_messages
from django.core.files.storage import default_storage
from django.db.models import Avg, Count, Q, Sum
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from . import alta_asistentes, api_auth, avisos, cambio_cuenta, comprobantes, estado, google_meet, mercadopago, remocion, renovacion, seguridad, views
from .comprobantes import MEDIOS_PAGO, datos_pago
from .models import (
    Usuario, Consorcio, Factura, FormaPagoContrato, ContratoProveedor, Historial, HistorialConsorcio, VotacionContrato,
    AgendaEvento, DocReunion, GoogleCuenta, Reunion, ReunionParticipante, Votacion, VotacionUser,
    Asistente, Chat, CuentaMarketplace, Deuda, MensajeChat, TipoDeuda, EspacioComun, PropietarioConsorcio, Reserva,
    Reclamo, TipoReclamo, DocVotacion, DocumentoConsorcio, BusquedaAdministracion, CargoParticular,
)
from .templatetags.consora_tags import img_url
from .views import (
    ASISTENTE, PROPIETARIO, PROVEEDOR,
    _get_logged_usuario, _es_admin, _rol_permitido, _consorcios_del_usuario, _guardar_archivo, _fecha_o_none,
    _registrar_historial, _crear_contrato, _actualizar_contrato, _contratos_visibles, _con_avance,
    _proveedores_con_info, _pdf_contrato_invalido, _guardar_pdf_contrato,
)


# ---------------------------------------------------------------------------
# Respuestas
# ---------------------------------------------------------------------------

logger = logging.getLogger(__name__)

def _error(*mensajes, status=400):
    return Response({'errores': list(mensajes)}, status=status)


def _num(valor):
    return float(valor) if valor is not None else None


def _fecha(valor):
    return valor.isoformat() if valor else None


# ---------------------------------------------------------------------------
# Sesión
# ---------------------------------------------------------------------------

def _yo(u):
    return {
        'id': u.pk,
        'nombre': u.name_surname,
        'mail': u.mail,
        'img': img_url(u.img),
        'iniciales': u.iniciales,
        'rol': u.rol.rol,
        'es_admin': _es_admin(u),
        'es_asistente': u.rol.rol == ASISTENTE,
        'es_propietario': u.rol.rol == PROPIETARIO,
        'es_proveedor': u.rol.rol == PROVEEDOR,
        'es_sistema': u.rol.rol == 'Administrador del sistema',
        # Si Google no responde, la app muestra un aviso (Meet y Calendar pueden fallar)
        'google_caido': estado.google_caido(),
    }


@api_view(['GET'])
@permission_classes([AllowAny])
@ensure_csrf_cookie
def csrf(request):
    """Deja la cookie csrftoken para que el front la mande en los POST."""
    return Response({'ok': True})


@api_view(['GET'])
@permission_classes([AllowAny])
def estado_servicios(request):
    """Estado de los servicios externos, para la pantalla de login (sin sesión)."""
    return Response({'google_caido': estado.google_caido(), 'mercadopago_caido': estado.mercadopago_caido()})


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def login(request):
    email = (request.data.get('email') or '').strip()
    password = request.data.get('password') or ''
    if seguridad.login_bloqueado(request, email):
        return _error(seguridad.MENSAJE_BLOQUEO, status=429)
    usuario = Usuario.objects.select_related('rol', 'estado_cuenta').filter(mail__iexact=email).first()
    if usuario is None or not usuario.check_password(password):
        seguridad.registrar_fallo(request, email)
        return _error('Email o contraseña incorrectos.', status=401)
    seguridad.limpiar_intentos(request, email)
    if usuario.estado_cuenta and usuario.estado_cuenta.estado != 'Activa':
        return _error('Tu cuenta no está activa. Contactá al soporte.', status=403)
    views.iniciar_sesion(request, usuario, bool(request.data.get('recordar')))
    return Response(_yo(usuario))


@api_view(['POST'])
@permission_classes([AllowAny])
@authentication_classes([])
def login_app(request):
    """Login de la app mobile: mismas reglas que la web, pero devuelve un token en lugar de abrir una sesión."""
    email = (request.data.get('email') or '').strip()
    password = request.data.get('password') or ''
    if seguridad.login_bloqueado(request, email):
        return _error(seguridad.MENSAJE_BLOQUEO, status=429)
    usuario = Usuario.objects.select_related('rol', 'estado_cuenta').filter(mail__iexact=email).first()
    if usuario is None or not usuario.check_password(password):
        seguridad.registrar_fallo(request, email)
        return _error('Email o contraseña incorrectos.', status=401)
    seguridad.limpiar_intentos(request, email)
    if usuario.estado_cuenta and usuario.estado_cuenta.estado != 'Activa':
        return _error('Tu cuenta no está activa. Contactá al soporte.', status=403)
    return Response({'token': api_auth.crear_token(usuario), 'usuario': _yo(usuario)})


def _verificar_id_token_google(token):
    """Valida con las claves públicas de Google la firma, el emisor, el vencimiento y que el token
    sea para el cliente web de CONSORA (la app lo pide con ese ID). Si no es válido, lanza ValueError."""
    from google.auth.transport import requests as google_requests
    from google.oauth2 import id_token
    return id_token.verify_oauth2_token(token, google_requests.Request(), audience=settings.GOOGLE_CLIENT_ID)


@api_view(['POST'])
@permission_classes([AllowAny])
def login_app_google_codigo(request):
    """La app cambia el código que le devolvió el ingreso con Google en el navegador por su token.
    El código vale pocos minutos y se usa una sola vez."""
    from django.core import signing
    from django.core.cache import cache
    codigo = (request.data.get('codigo') or '').strip()
    try:
        datos = signing.loads(codigo, salt=views.SAL_LOGIN_ANDROID, max_age=views.VIGENCIA_CODIGO_ANDROID)
    except signing.BadSignature:
        return _error('El ingreso con Google venció. Probá de nuevo.', status=401)
    if not cache.add(f'login-android:{datos.get("n")}', 1, views.VIGENCIA_CODIGO_ANDROID * 2):
        return _error('Ese ingreso con Google ya se usó. Probá de nuevo.', status=401)
    usuario = Usuario.objects.select_related('rol', 'estado_cuenta').filter(pk=datos.get('u')).first()
    if usuario is None or (usuario.estado_cuenta and usuario.estado_cuenta.estado != 'Activa'):
        return _error('Tu cuenta no está activa. Contactá al soporte.', status=403)
    datos_usuario = _yo(usuario)
    if datos_usuario['es_admin'] and google_meet.disponible() and not GoogleCuenta.objects.filter(usuario=usuario).exists():
        datos_usuario['sugerir_meet'] = datos.get('m')
    return Response({'token': api_auth.crear_token(usuario), 'usuario': datos_usuario})


@api_view(['POST'])
def enlace_web_app(request):
    """Código para abrir la web desde la app con la misma sesión (ver views.entrar_desde_app)."""
    import secrets
    from urllib.parse import urlencode
    from django.core import signing
    destino = request.data.get('ir') or '/app/cuenta'
    if destino not in views.DESTINOS_DESDE_APP:
        return _error('Esa pantalla no se puede abrir desde la app.')
    codigo = signing.dumps({'u': request.user.pk, 'n': secrets.token_hex(8), 'ir': destino}, salt=views.SAL_WEB_DESDE_APP)
    return Response({'ruta': '/desde-app/?' + urlencode({'codigo': codigo})})


@api_view(['POST'])
@permission_classes([AllowAny])
def login_app_google(request):
    """Login de la app con Google: recibe el ID token de Credential Manager, lo valida en el servidor
    y devuelve el token de CONSORA, igual que el login con contraseña. No crea cuentas nuevas."""
    if not settings.GOOGLE_CLIENT_ID:
        return _error('El ingreso con Google todavía no está habilitado en el servidor.', status=503)
    token = (request.data.get('id_token') or '').strip()
    if not token:
        return _error('Falta el token de Google.', status=400)
    try:
        datos = _verificar_id_token_google(token)
    except Exception:  # noqa: BLE001 - firma, vencimiento o audiencia inválidos, o Google sin responder
        logger.info('ID token de Google rechazado')
        return _error('No se pudo validar la cuenta de Google. Probá de nuevo.', status=401)
    email = (datos.get('email') or '').strip()
    if not email or not datos.get('email_verified'):
        return _error('La cuenta de Google no tiene un mail verificado.', status=401)
    usuario = Usuario.objects.select_related('rol', 'estado_cuenta').filter(mail__iexact=email).first()
    if usuario is None:
        return _error(f'Ese mail de Google ({email}) no está vinculado a ninguna cuenta de CONSORA. Creá tu cuenta para empezar.', status=404)
    if usuario.estado_cuenta and usuario.estado_cuenta.estado != 'Activa':
        return _error('Tu cuenta no está activa. Contactá al soporte.', status=403)
    seguridad.limpiar_intentos(request, email)
    datos_usuario = _yo(usuario)
    # Administración sin Meet vinculado: la app le ofrece usar esta misma cuenta de Google (como en la web)
    if datos_usuario['es_admin'] and google_meet.disponible() and not GoogleCuenta.objects.filter(usuario=usuario).exists():
        datos_usuario['sugerir_meet'] = email
    return Response({'token': api_auth.crear_token(usuario), 'usuario': datos_usuario})


@api_view(['POST'])
@permission_classes([AllowAny])
def logout(request):
    request.session.flush()
    return Response({'ok': True})


@api_view(['GET'])
def yo(request):
    datos = _yo(request.user)
    # Una sola vez, después de entrar con Google: ofrecer usar esa cuenta para los Meet
    sugerir = request.session.pop('sugerir_meet', None)
    if sugerir and datos['es_admin']:
        datos['sugerir_meet'] = sugerir
    return Response(datos)


# ---------------------------------------------------------------------------
# Consorcios y facturación
# ---------------------------------------------------------------------------

def _consorcio(c):
    return {'id': c.pk, 'nombre': c.name_consorcio, 'direccion': c.direccion, 'descripcion': c.descripcion,
            'img': img_url(c.img_consorcio)}


@api_view(['GET'])
def consorcios(request):
    u = request.user
    if not _rol_permitido(u, ASISTENTE, PROPIETARIO):
        return _error('No tenés acceso a los consorcios.', status=403)
    lista = (_consorcios_del_usuario(u)
             .annotate(cant_facturas=Count('facturas', distinct=True),
                       cant_pendientes=Count('deudas', filter=Q(deudas__factura__isnull=True, deudas__deleted_at__isnull=True), distinct=True),
                       # Reclamos abiertos por prioridad (rojo, naranja y amarillo)
                       **{f'reclamos_{p}': Count('reclamos', filter=Q(reclamos__prioridad=p) & ~Q(reclamos__estado=Reclamo.RESUELTO),
                                                 distinct=True) for p, _ in TipoReclamo.PRIORIDADES})
             .order_by('name_consorcio'))
    q = (request.query_params.get('q') or '').strip()
    if q:
        lista = lista.filter(Q(name_consorcio__icontains=q) | Q(direccion__icontains=q))
    return Response({
        'puede_gestionar': _es_admin(u),
        'consorcios': [{**_consorcio(c), 'cant_facturas': c.cant_facturas, 'cant_pendientes': c.cant_pendientes,
                        'reclamos': {p: getattr(c, f'reclamos_{p}') for p, _ in TipoReclamo.PRIORIDADES}} for c in lista],
    })


def _factura(f):
    return {
        'id': f.pk, 'descripcion': f.deuda.descripcion, 'tipo': f.deuda.tipo_deuda.nombre, 'proveedor': f.proveedor,
        'nro_comprobante': f.nro_comprobante, 'fecha': _fecha(f.fecha), 'importe': _num(f.importe),
        'archivo': img_url(f.archivo), 'contrato_id': f.deuda.contrato_id,
        'medio_pago': f.medio_pago, 'medio_pago_texto': f.medio_pago_texto,
        'cbu_cvu': f.cbu_cvu, 'alias': f.alias, 'cuit': f.cuit, 'titular': f.titular, 'banco': f.banco,
        'observaciones': f.observaciones,
    }


def _deuda(d):
    return {'id': d.pk, 'descripcion': d.descripcion, 'tipo': d.tipo_deuda.nombre, 'proveedor': d.proveedor,
            'importe': _num(d.importe), 'vencimiento': _fecha(d.vencimiento), 'contrato_id': d.contrato_id}


@api_view(['GET', 'POST'])
def consorcio_facturacion(request, id_consorcio):
    u = request.user
    if not _rol_permitido(u, ASISTENTE, PROPIETARIO):
        return _error('No tenés acceso a este consorcio.', status=403)
    consorcio = _consorcios_del_usuario(u).filter(pk=id_consorcio).first()
    if consorcio is None:
        return _error('Consorcio no encontrado.', status=404)
    pendientes = list(consorcio.deudas.filter(factura__isnull=True).select_related('tipo_deuda'))
    puede_cargar = _rol_permitido(u, ASISTENTE)

    if request.method == 'POST':
        if not puede_cargar:
            return _error('Solo la administración y los asistentes cargan facturas.', status=403)
        datos = request.data
        errores = []
        deuda = next((d for d in pendientes if str(d.pk) == str(datos.get('id_deuda'))), None)
        if deuda is None:
            errores.append('Elegí la deuda a la que corresponde la factura.')
        proveedor = (datos.get('proveedor') or '').strip()
        nro = (datos.get('nro_comprobante') or '').strip()
        if not proveedor or not nro:
            errores.append('Completá el proveedor y el número de comprobante.')
        fecha = _fecha_o_none(datos.get('fecha'))
        if fecha is None:
            errores.append('La fecha no es válida.')
        try:
            importe = Decimal(str(datos.get('importe') or '').replace(',', '.'))
            if importe <= 0:
                raise InvalidOperation
        except InvalidOperation:
            importe = None
            errores.append('El importe tiene que ser un número mayor a cero.')
        pago, errores_pago = datos_pago(datos)
        errores += errores_pago
        if errores:
            return _error(*errores)
        archivo = request.FILES.get('archivo')
        Factura.objects.create(
            consorcio=consorcio, deuda=deuda, usuario=u, proveedor=proveedor, nro_comprobante=nro, fecha=fecha,
            importe=importe, archivo=_guardar_archivo(archivo, 'docs/facturas') if archivo else None, **pago,
        )
        from .templatetags.consora_tags import moneda
        _registrar_historial(consorcio, HistorialConsorcio.PAGO, f'Se pagó "{deuda.descripcion}" a {proveedor} ({moneda(importe)}).', u)
        if deuda.contrato_id:
            _actualizar_contrato(deuda.contrato, u)
        return Response({'ok': True, 'mensaje': 'Factura cargada.'}, status=201)

    facturas = consorcio.facturas.select_related('deuda__tipo_deuda')
    return Response({
        'consorcio': _consorcio(consorcio),
        'facturas': [_factura(f) for f in facturas],
        'pendientes': [_deuda(d) for d in pendientes],
        'puede_cargar': puede_cargar,
        'hoy': _fecha(timezone.localdate()),
        'medios_pago': [{'valor': v, 'texto': t} for v, t in MEDIOS_PAGO],
    })


@api_view(['POST'])
def leer_comprobante(request):
    """Lee un comprobante de pago (PDF o imagen) y devuelve los datos que encontró para autocompletar."""
    if not _rol_permitido(request.user, ASISTENTE):
        return _error('Solo la administración y los asistentes cargan pagos.', status=403)
    archivo = request.FILES.get('archivo')
    if archivo is None:
        return _error('Subí el comprobante.')
    if archivo.size > 15 * 1024 * 1024:
        return _error('El archivo pesa más de 15 MB.')
    try:
        encontrados = comprobantes.leer_comprobante(archivo)
    except comprobantes.ComprobanteIlegible as e:
        return _error(str(e), status=422)
    completos = [k for k, v in encontrados.items() if v]
    return Response({'datos': encontrados, 'encontrados': completos})


# ---------------------------------------------------------------------------
# Contratos con proveedores y trabajos
# ---------------------------------------------------------------------------

def _contrato(c, usuario):
    return {
        'id': c.pk, 'descripcion': c.descripcion, 'precio': _num(c.precio), 'estado': c.estado,
        'estado_texto': c.get_estado_display(), 'fecha': _fecha(c.fecha),
        'cuotas': c.forma_pago.cuotas, 'forma_pago': str(c.forma_pago), 'es_contado': c.forma_pago.tipo == FormaPagoContrato.CONTADO,
        'consorcio': _consorcio(c.consorcio),
        'proveedor': {'id': c.proveedor_id, 'nombre': c.proveedor.name_surname, 'img': img_url(c.proveedor.img),
                      'iniciales': c.proveedor.iniciales},
        'cant_cuotas': c.cant_cuotas, 'cant_pagas': c.cant_pagas, 'pagado': _num(c.pagado), 'saldo': _num(c.saldo),
        'porcentaje': c.porcentaje,
        'proxima': {'importe': _num(c.proxima.importe), 'vencimiento': _fecha(c.proxima.vencimiento)} if c.proxima else None,
        'trabajo_terminado_en': _fecha(c.trabajo_terminado_en),
        'contrato_pdf': img_url(c.contrato_pdf), 'nombre_pdf': c.nombre_pdf,
        'gestiona': c.consorcio.representante_id == usuario.pk,
        'es_el_proveedor': c.proveedor_id == usuario.pk,
    }


# Cuotas que se ofrecen con un toque; otra cantidad se escribe a mano (hasta MAX_CUOTAS_CONTRATO)
CUOTAS_FIJAS = (1, 2, 3, 6, 12)
MAX_CUOTAS_CONTRATO = 120


@api_view(['GET', 'POST'])
def contratos(request):
    u = request.user
    gestionables = Consorcio.objects.filter(representante=u).order_by('name_consorcio')
    puede_gestionar = _es_admin(u) and gestionables.exists()

    if request.method == 'POST':
        if not puede_gestionar:
            return _error('Solo la administración crea contratos.', status=403)
        datos = request.data
        errores = []
        consorcio = gestionables.filter(pk=datos.get('id_consorcio') or None).first()
        proveedor = Usuario.objects.filter(pk=datos.get('id_proveedor') or None, rol__rol=PROVEEDOR).first()
        if str(datos.get('cuotas_otra') or '').strip():
            # Cantidad de cuotas que escribe la administración (por ejemplo 36)
            try:
                n = int(str(datos.get('cuotas_otra')).strip())
            except ValueError:
                n = 0
            forma_pago = None
            if 2 <= n <= MAX_CUOTAS_CONTRATO:
                forma_pago = (FormaPagoContrato.objects.filter(tipo=FormaPagoContrato.CUOTAS, cuotas=n).first()
                              or FormaPagoContrato.objects.create(tipo=FormaPagoContrato.CUOTAS, cuotas=n))
            else:
                errores.append(f'La cantidad de cuotas tiene que ser un número entre 2 y {MAX_CUOTAS_CONTRATO}.')
        else:
            forma_pago = FormaPagoContrato.objects.filter(pk=datos.get('id_forma_pago') or None).first()
        descripcion = (datos.get('descripcion') or '').strip()
        propuesta = None
        if datos.get('id_propuesta'):
            propuesta = VotacionContrato.objects.filter(
                pk=datos['id_propuesta'], contratado=True, votacion__consorcio__in=gestionables, contrato__isnull=True,
            ).select_related('votacion').first()
            if propuesta:
                consorcio, proveedor = propuesta.votacion.consorcio, propuesta.proveedor
        if consorcio is None:
            errores.append('Elegí el consorcio.')
        if proveedor is None:
            errores.append('Elegí el proveedor.')
        if not descripcion:
            errores.append('Describí el trabajo contratado.')
        if forma_pago is None and not str(datos.get('cuotas_otra') or '').strip():
            errores.append('Elegí la forma de pago.')
        try:
            precio = Decimal(str(datos.get('precio') or '').replace(',', '.'))
            if precio <= 0:
                raise InvalidOperation
        except InvalidOperation:
            precio = None
            errores.append('El precio tiene que ser un número mayor a cero.')
        primer_pago = _fecha_o_none(datos.get('fecha'))
        if primer_pago is None:
            errores.append('Elegí la fecha del primer pago.')
        pdf = request.FILES.get('contrato_pdf')
        if pdf and _pdf_contrato_invalido(pdf):
            errores.append(_pdf_contrato_invalido(pdf))
        if errores:
            return _error(*errores)
        contrato = _crear_contrato(consorcio, proveedor, descripcion, precio, forma_pago, primer_pago, u, propuesta)
        if pdf:
            pdf.seek(0)
            _guardar_pdf_contrato(contrato, pdf, u)
        n = forma_pago.cuotas
        return Response({'id': contrato.pk, 'mensaje': 'Contrato creado. ' + (
            'El pago quedó en Facturación como deuda pendiente.' if n == 1
            else f'Las {n} cuotas quedaron en Facturación como deudas pendientes.')}, status=201)

    es_proveedor = u.rol.rol == PROVEEDOR
    lista = _contratos_visibles(u).select_related('consorcio', 'proveedor', 'forma_pago')
    filtro_consorcio = request.query_params.get('consorcio') or ''
    filtro_estado = request.query_params.get('estado') or ''
    if filtro_consorcio:
        lista = lista.filter(consorcio_id=filtro_consorcio)
    if filtro_estado in dict(ContratoProveedor.ESTADOS):
        lista = lista.filter(estado=filtro_estado)
    mis_consorcios = [] if es_proveedor else [_consorcio(c) for c in _consorcios_del_usuario(u).order_by('name_consorcio')]
    return Response({
        'contratos': [_contrato(c, u) for c in _con_avance(lista)],
        'mis_consorcios': mis_consorcios,
        'puede_gestionar': puede_gestionar,
        'es_proveedor': es_proveedor,
        'hoy': _fecha(timezone.localdate()),
    })


@api_view(['GET'])
def contrato_opciones(request):
    """Lo que necesita el formulario de nuevo contrato: consorcios, proveedores con foto e info, formas de pago."""
    u = request.user
    gestionables = Consorcio.objects.filter(representante=u).order_by('name_consorcio')
    propuesta = None
    if request.query_params.get('propuesta'):
        p = VotacionContrato.objects.filter(
            pk=request.query_params['propuesta'], contratado=True, votacion__consorcio__in=gestionables, contrato__isnull=True,
        ).select_related('votacion__consorcio', 'proveedor').first()
        if p:
            propuesta = {'id': p.pk, 'proveedor': p.proveedor.name_surname, 'consorcio': p.votacion.consorcio.name_consorcio,
                         'detalle': p.votacion.detalle}
    return Response({
        'consorcios': [_consorcio(c) for c in gestionables],
        'proveedores': [{'id': p.pk, 'nombre': p.name_surname, 'img': img_url(p.img), 'iniciales': p.iniciales,
                         'info': p.info, 'estrellas': p.estrellas} for p in _proveedores_con_info()],
        'formas_pago': [{'id': f.pk, 'cuotas': f.cuotas, 'texto': str(f)}
                        for f in FormaPagoContrato.objects.filter(cuotas__in=CUOTAS_FIJAS)],
        'max_cuotas': MAX_CUOTAS_CONTRATO,
        'propuesta': propuesta,
        'hoy': _fecha(timezone.localdate()),
    })


@api_view(['GET', 'POST'])
def contrato_detalle(request, id_contrato):
    u = request.user
    base = _contratos_visibles(u).select_related('consorcio', 'proveedor', 'forma_pago', 'propuesta__votacion')
    contrato = base.filter(pk=id_contrato).first()
    if contrato is None:
        return _error('Contrato no encontrado.', status=404)
    gestiona = contrato.consorcio.representante_id == u.pk
    es_el_proveedor = contrato.proveedor_id == u.pk

    if request.method == 'POST':
        accion = request.data.get('accion')
        mensaje = None
        if accion == 'terminar_trabajo' and (gestiona or es_el_proveedor):
            if contrato.trabajo_terminado or contrato.estado == ContratoProveedor.CANCELADO:
                return _error('El trabajo ya está terminado o el contrato está cancelado.')
            fecha = _fecha_o_none(request.data.get('fecha')) or timezone.localdate()
            if fecha > timezone.localdate():
                return _error('La fecha no puede ser futura.')
            contrato.trabajo_terminado_en = fecha
            contrato.save(update_fields=['trabajo_terminado_en'])
            _registrar_historial(contrato.consorcio, HistorialConsorcio.OBRA,
                                 f'{contrato.proveedor.name_surname} terminó el trabajo: {contrato.descripcion}.', u)
            mensaje = 'Trabajo marcado como terminado.'
        elif accion == 'reabrir_trabajo' and gestiona:
            contrato.trabajo_terminado_en = None
            contrato.save(update_fields=['trabajo_terminado_en'])
            mensaje = 'El trabajo volvió a quedar en proceso.'
        elif accion == 'subir_pdf' and gestiona:
            pdf = request.FILES.get('contrato_pdf')
            error = _pdf_contrato_invalido(pdf) if pdf else 'Elegí el PDF del contrato.'
            if error:
                return _error(error)
            pdf.seek(0)
            reemplazo = bool(contrato.contrato_pdf)
            _guardar_pdf_contrato(contrato, pdf, u)
            mensaje = 'Contrato formal reemplazado.' if reemplazo else 'Contrato formal cargado.'
        elif accion == 'quitar_pdf' and gestiona and contrato.contrato_pdf:
            try:
                default_storage.delete(contrato.contrato_pdf)
            except OSError:
                pass
            contrato.contrato_pdf = None
            contrato.save(update_fields=['contrato_pdf'])
            mensaje = 'Se quitó el PDF del contrato.'
        elif accion == 'cancelar' and gestiona and contrato.estado == ContratoProveedor.VIGENTE:
            pendientes = contrato.cuotas.filter(factura__isnull=True)
            cant = pendientes.count()
            pendientes.delete()
            contrato.estado = ContratoProveedor.CANCELADO
            contrato.save(update_fields=['estado'])
            _registrar_historial(contrato.consorcio, HistorialConsorcio.CONTRATO,
                                 f'Se canceló el contrato con {contrato.proveedor.name_surname}: {contrato.descripcion}.', u)
            mensaje = 'Contrato cancelado.' + (f' Se quitaron {cant} cuota{"s" if cant != 1 else ""} sin pagar.' if cant else '')
        elif accion == 'eliminar' and gestiona:
            if contrato.cuotas.filter(factura__isnull=False).exists():
                return _error('No se puede eliminar un contrato con cuotas pagas: cancelalo.')
            contrato.cuotas.all().delete()
            if contrato.contrato_pdf:
                try:
                    default_storage.delete(contrato.contrato_pdf)
                except OSError:
                    pass
            contrato.delete()
            return Response({'ok': True, 'eliminado': True, 'mensaje': 'Contrato eliminado.'})
        else:
            return _error('No podés hacer eso con este contrato.', status=403)
        return Response({'ok': True, 'mensaje': mensaje})

    c = _con_avance(base.filter(pk=contrato.pk))[0]
    facturas = {f.deuda_id: f for f in Factura.objects.filter(deuda__contrato=c)}
    cuotas = []
    for d in c.cuotas.order_by('nro_cuota'):
        f = facturas.get(d.pk)
        cuotas.append({'id': d.pk, 'nro': d.nro_cuota, 'importe': _num(d.importe), 'vencimiento': _fecha(d.vencimiento),
                       'pagada_el': _fecha(f.fecha) if f else None, 'comprobante': f.nro_comprobante if f else None,
                       'archivo': img_url(f.archivo) if f else ''})
    return Response({
        **_contrato(c, u),
        'cuotas_detalle': cuotas,
        'votacion': {'id': c.propuesta.votacion_id, 'detalle': c.propuesta.votacion.detalle} if c.propuesta else None,
        'creado_por': c.creado_por.name_surname if c.creado_por else None,
        'puede_pagar': _rol_permitido(u, ASISTENTE) and _consorcios_del_usuario(u).filter(pk=c.consorcio_id).exists(),
        'hoy': _fecha(timezone.localdate()),
    })


@api_view(['GET'])
def trabajos(request):
    u = request.user
    es_proveedor = u.rol.rol == PROVEEDOR
    base = _contratos_visibles(u).exclude(estado=ContratoProveedor.CANCELADO).select_related('consorcio', 'proveedor', 'forma_pago')
    filtro_consorcio = request.query_params.get('consorcio') or ''
    q = (request.query_params.get('q') or '').strip()
    if filtro_consorcio:
        base = base.filter(consorcio_id=filtro_consorcio)
    if q:
        base = base.filter(Q(descripcion__icontains=q) | Q(proveedor__name_surname__icontains=q))
    en_proceso = base.filter(trabajo_terminado_en__isnull=True)
    terminados = base.filter(trabajo_terminado_en__isnull=False)
    vista = request.query_params.get('vista') or 'proceso'
    lista = _con_avance(terminados.order_by('-trabajo_terminado_en') if vista == 'terminados' else en_proceso.order_by('fecha'))
    hoy = timezone.localdate()
    salida = []
    for c in lista:
        d = _contrato(c, u)
        d['dias'] = ((c.trabajo_terminado_en or hoy) - c.fecha).days
        salida.append(d)
    return Response({
        'trabajos': salida,
        'cant_proceso': en_proceso.count(),
        'cant_terminados': terminados.count(),
        'es_proveedor': es_proveedor,
        'mis_consorcios': [] if es_proveedor else [_consorcio(c) for c in _consorcios_del_usuario(u).order_by('name_consorcio')],
        'hoy': _fecha(hoy),
    })



# ---------------------------------------------------------------------------
# Votaciones, reuniones, agenda e historial
#
# Los GET arman los datos para React. Las acciones (crear, votar, invitar, cancelar...) se delegan
# en las vistas de Django de views.py, así la lógica (invitaciones por chat, Google Meet, historial)
# está en un solo lugar: la vista procesa el formulario y sus mensajes se devuelven como JSON.
# Por eso esas acciones se mandan como formulario (FormData), no como JSON.
# ---------------------------------------------------------------------------

def _delegar(request, vista, *args, **kwargs):
    """Ejecuta la vista de Django con el mismo pedido y devuelve sus mensajes y a dónde redirige."""
    if isinstance(request.successful_authenticator, api_auth.TokenConsora):
        request._request.usuario_api = request.user
    respuesta = vista(request._request, *args, **kwargs)
    mensajes = [{'tipo': m.level_tag or 'info', 'texto': str(m)} for m in get_messages(request._request)]
    destino = respuesta.get('Location') if respuesta.status_code in (301, 302) else None
    ok = not any(m['tipo'] == 'error' for m in mensajes)
    return Response({'ok': ok, 'mensajes': mensajes, 'destino': destino}, status=200 if ok else 400)


def _persona(u):
    return {'id': u.pk, 'nombre': u.name_surname, 'img': img_url(u.img), 'iniciales': u.iniciales}


def _hora_local(dt):
    return timezone.localtime(dt).isoformat() if dt else None


def _proveedores_activos(excluir=()):
    return [{**_persona(p), 'info': p.info, 'estrellas': p.estrellas}
            for p in _proveedores_con_info() if p.pk not in set(excluir)]


@api_view(['GET'])
def proveedores(request):
    return Response({'proveedores': _proveedores_activos()})


# ---------- Votaciones ----------

def _votacion(v, usuario=None):
    return {
        'id': v.pk, 'tipo': v.tipo, 'tipo_texto': v.get_tipo_display(), 'detalle': v.detalle,
        'fecha': _hora_local(v.fecha), 'fecha_limite': _hora_local(v.fecha_limite),
        'abierta': v.abierta, 'lanzada': v.lanzada, 'consorcio': _consorcio(v.consorcio),
        'gestiona': usuario is not None and views._gestiona_consorcio(usuario, v.consorcio) and v.tipo not in (Votacion.RENOVACION, Votacion.REMOCION, Votacion.CAMBIO_CUENTA),
    }


@api_view(['GET', 'POST'])
def votaciones(request):
    u = request.user
    if not _rol_permitido(u, ASISTENTE, PROPIETARIO):
        return _error('No tenés acceso a las votaciones.', status=403)
    if request.method == 'POST':
        if not views._gestiona(u):
            return _error('Solo la administración y sus asistentes crean votaciones.', status=403)
        return _delegar(request, views.votaciones)
    renovacion.actualizar()

    mis_consorcios = _consorcios_del_usuario(u).order_by('name_consorcio')
    lista = (Votacion.objects.filter(consorcio__in=mis_consorcios).select_related('consorcio')
             .annotate(cant_votos=Count('votos', distinct=True), cant_propuestas=Count('propuestas', filter=Q(propuestas__deleted_at__isnull=True), distinct=True)))
    filtro_consorcio = request.query_params.get('consorcio') or ''
    estado = request.query_params.get('estado') or ''
    if filtro_consorcio:
        lista = lista.filter(consorcio_id=filtro_consorcio)
    ahora = timezone.now()
    if estado == 'abiertas':
        lista = lista.filter(fecha_limite__gt=ahora)
    elif estado == 'cerradas':
        lista = lista.filter(fecha_limite__lte=ahora)
    lista = list(lista)
    mis_votos = set(VotacionUser.objects.filter(usuario=u, votacion__in=lista).values_list('votacion_id', flat=True))
    return Response({
        'votaciones': [{**_votacion(v, u), 'cant_votos': v.cant_votos, 'cant_propuestas': v.cant_propuestas,
                        'ya_vote': v.pk in mis_votos} for v in lista],
        'mis_consorcios': [_consorcio(c) for c in mis_consorcios],
        'puede_gestionar': views._gestiona(u),
        'proveedores': _proveedores_activos() if views._gestiona(u) else [],
        'limite_sugerido': (timezone.localtime() + timedelta(days=7)).strftime('%Y-%m-%dT%H:%M'),
        'ahora_min': timezone.localtime().strftime('%Y-%m-%dT%H:%M'),
    })


@api_view(['GET', 'POST'])
def votacion_detalle(request, id_votacion):
    u = request.user
    if not _rol_permitido(u, ASISTENTE, PROPIETARIO):
        return _error('No tenés acceso a las votaciones.', status=403)
    v = Votacion.objects.select_related('consorcio').filter(consorcio__in=_consorcios_del_usuario(u), pk=id_votacion).first()
    if v is None:
        return _error('Votación no encontrada.', status=404)
    if request.method == 'POST':
        return _delegar(request, views.votacion_detalle, id_votacion=v.pk)
    renovacion.actualizar()
    if not Votacion.objects.filter(pk=v.pk).exists():
        return _error('Votación no encontrada.', status=404)
    v.refresh_from_db()

    resultados, participacion = views._resultados(v)
    textos = {r['valor']: r['texto'] for r in resultados}
    mi_voto = v.votos.filter(usuario=u).first()
    invitaciones = list(v.propuestas.select_related('proveedor').order_by('proveedor__name_surname'))
    for inv in invitaciones:
        mensaje = inv.mensajes.first()
        inv.chat_id = mensaje.chat_id if mensaje else None
    contrato = ContratoProveedor.objects.filter(propuesta__votacion=v).first()
    contratado = next((i for i in invitaciones if i.contratado), None)
    return Response({
        **_votacion(v, u),
        'resultados': [{k: r[k] for k in ('valor', 'texto', 'cantidad', 'porcentaje', 'gana')} for r in resultados],
        'participacion': participacion,
        'mi_voto': mi_voto.voto if mi_voto else None,
        'puedo_votar': u.pk in views._votantes(v),
        'votos': [{'usuario': _persona(x.usuario), 'voto': textos.get(x.voto, x.voto), 'votado_en': _hora_local(x.votado_en)}
                  for x in v.votos.select_related('usuario').order_by('-votado_en')],
        'documentos': [{'id': d.pk, 'nombre': d.nombre, 'url': img_url(d.doc), 'extension': d.extension} for d in v.documentos.all()],
        'invitaciones': [{'id': i.pk, 'proveedor': _persona(i.proveedor), 'aceptacion': i.aceptacion,
                          'propuesta_pdf': img_url(i.propuesta_pdf), 'contratado': i.contratado, 'chat_id': i.chat_id}
                         for i in invitaciones],
        'proveedores': _proveedores_activos(excluir=[i.proveedor_id for i in invitaciones]) if v.consorcio.representante_id == u.pk else [],
        'contratado': _persona(contratado.proveedor) if contratado else None,
        'id_propuesta_contratada': contratado.pk if contratado else None,
        'contrato_id': contrato.pk if contrato else None,
        'renovacion': renovacion.datos_votacion(v) if v.tipo == Votacion.RENOVACION else None,
        'remocion': remocion.datos_votacion(v, u) if v.tipo == Votacion.REMOCION else None,
        'cambio_cuenta': cambio_cuenta.datos_votacion(v) if v.tipo == Votacion.CAMBIO_CUENTA else None,
    })


# ---------- Reuniones ----------

def _reunion(r):
    return {
        'id': r.pk, 'titulo': r.titulo, 'descripcion': r.descripcion, 'modalidad': r.modalidad,
        'modalidad_texto': r.get_modalidad_display(), 'es_virtual': r.es_virtual, 'lugar': r.lugar,
        'fecha_inicio': _hora_local(r.fecha_inicio), 'fecha_fin': _hora_local(r.fecha_fin),
        'estado': r.estado_actual, 'estado_texto': r.estado_actual_display, 'activa': r.activa,
        'consorcio': _consorcio(r.consorcio),
    }


@api_view(['GET', 'POST'])
def reuniones(request):
    u = request.user
    if request.method == 'POST':
        if not views._gestiona(u):
            return _error('Solo la administración y sus asistentes crean reuniones.', status=403)
        return _delegar(request, views.reuniones)

    mis_consorcios = _consorcios_del_usuario(u).order_by('name_consorcio')
    lista = views._reuniones_visibles(u).select_related('consorcio').annotate(
        cant_confirmados=Count('participantes', filter=Q(participantes__respuesta=ReunionParticipante.ACEPTA), distinct=True),
    )
    filtro_consorcio = request.query_params.get('consorcio') or ''
    if filtro_consorcio:
        lista = lista.filter(consorcio_id=filtro_consorcio)
    ahora = timezone.now()
    if request.query_params.get('estado') == 'pasadas':
        lista = lista.filter(Q(fecha_fin__lte=ahora) | Q(estado=Reunion.CANCELADA)).order_by('-fecha_inicio')
    else:
        lista = lista.filter(fecha_fin__gt=ahora).exclude(estado=Reunion.CANCELADA).order_by('fecha_inicio')
    lista = list(lista)
    respuestas = dict(ReunionParticipante.objects.filter(usuario=u, reunion__in=lista).values_list('reunion_id', 'respuesta'))
    vinculada = views._google_de(u) if views._gestiona(u) else None
    return Response({
        'reuniones': [{**_reunion(r), 'cant_confirmados': r.cant_confirmados, 'tiene_link': bool(r.meet_link),
                       'mi_respuesta': respuestas.get(r.pk)} for r in lista],
        'mis_consorcios': [_consorcio(c) for c in mis_consorcios],
        'puede_gestionar': views._gestiona(u),
        'proveedores': _proveedores_activos() if views._gestiona(u) else [],
        'google_es_propia': vinculada is not None and vinculada.usuario_id == u.pk,
        'puede_vincular': _es_admin(u),  # el asistente usa la cuenta de Google de su administración
        'duraciones': [{'minutos': m, 'texto': t} for m, t in views.DURACIONES_REUNION],
        'inicio_sugerido': (timezone.localtime() + timedelta(days=3)).replace(hour=19, minute=0).strftime('%Y-%m-%dT%H:%M'),
        'ahora_min': timezone.localtime().strftime('%Y-%m-%dT%H:%M'),
        'google_disponible': google_meet.disponible(),
        'google_vinculada': vinculada.google_email if vinculada else None,
    })


@api_view(['GET', 'POST'])
def reunion_detalle(request, id_reunion):
    u = request.user
    r = views._reuniones_visibles(u).select_related('consorcio', 'organizador').filter(pk=id_reunion).first()
    if r is None:
        return _error('Reunión no encontrada.', status=404)
    if request.method == 'POST':
        return _delegar(request, views.reunion_detalle, id_reunion=r.pk)

    gestiona = views._gestiona_reunion(r, u)
    yo = r.participantes.filter(usuario=u).first()
    ve_link = gestiona or (yo is not None and (not yo.es_opcional or yo.acepto)) \
        or (yo is None and _consorcios_del_usuario(u).filter(pk=r.consorcio_id).exists())
    participantes = list(r.participantes.select_related('usuario').order_by('rol_participante', 'usuario__name_surname'))
    for p in participantes:
        mensaje = p.mensajes.first() if p.rol_participante == ReunionParticipante.PROVEEDOR else None
        p.chat_id = mensaje.chat_id if mensaje else None
    return Response({
        **_reunion(r),
        'organizador': r.organizador.name_surname,
        'meet_link': r.meet_link if ve_link else None,
        'meet_codigo': r.meet_codigo if ve_link else None,
        'hay_link': bool(r.meet_link),
        'con_google': bool(r.google_event_id),
        'gestiona': gestiona,
        'yo': {'id': yo.pk, 'respuesta': yo.respuesta, 'es_opcional': yo.es_opcional} if yo else None,
        'participantes': [{'id': p.pk, 'usuario': _persona(p.usuario), 'rol': p.rol_participante,
                           'rol_texto': p.get_rol_participante_display(), 'es_opcional': p.es_opcional,
                           'respuesta': p.respuesta, 'asistio': p.asistio, 'chat_id': p.chat_id} for p in participantes],
        'documentos': [{'id': d.pk, 'nombre': d.nombre, 'url': img_url(d.doc), 'extension': d.extension,
                        'tipo': d.tipo, 'tipo_texto': d.get_tipo_display()} for d in r.documentos.all()],
        'tipos_doc': [{'valor': v, 'texto': t} for v, t in DocReunion.TIPOS],
        'proveedores': _proveedores_activos(excluir=[p.usuario_id for p in participantes]) if gestiona else [],
        'google_disponible': google_meet.disponible(),
        'google_vinculada': (google_meet.cuenta_de(r) or views._google_de(u)) is not None if gestiona else False,
    })


# ---------- Agenda ----------

@api_view(['GET', 'POST'])
def agenda(request):
    u = request.user
    if not _rol_permitido(u, ASISTENTE, PROPIETARIO):
        return _error('No tenés acceso a la agenda.', status=403)
    if request.method == 'POST':
        return _delegar(request, views.agenda)

    hoy = timezone.localdate()
    mis_consorcios = _consorcios_del_usuario(u).order_by('name_consorcio')
    if _es_admin(u):
        eventos = AgendaEvento.objects.filter(usuario=u)
    elif u.rol.rol == PROPIETARIO:
        eventos = AgendaEvento.objects.filter(consorcio__in=mis_consorcios)
    else:
        eventos = AgendaEvento.objects.filter(Q(usuario=u) | Q(consorcio__in=mis_consorcios))
    dias = []
    for e in eventos.filter(fecha__gte=hoy).select_related('consorcio').distinct():
        if not dias or dias[-1]['fecha'] != _fecha(e.fecha):
            dias.append({'fecha': _fecha(e.fecha), 'eventos': []})
        dias[-1]['eventos'].append({
            'id': e.pk, 'titulo': e.titulo, 'descripcion': e.descripcion, 'hora': e.hora.strftime('%H:%M') if e.hora else None,
            'consorcio': e.consorcio.name_consorcio if e.consorcio else None, 'propio': e.usuario_id == u.pk,
        })
    return Response({
        'dias': dias, 'hoy': _fecha(hoy), 'manana': _fecha(hoy + timedelta(days=1)),
        'mis_consorcios': [_consorcio(c) for c in mis_consorcios],
        'puede_agendar': _rol_permitido(u, ASISTENTE),
    })


# ---------- Historial de los edificios ----------

@api_view(['GET', 'POST'])
def historial(request):
    u = request.user
    if not _rol_permitido(u, ASISTENTE, PROPIETARIO):
        return _error('No tenés acceso al historial.', status=403)
    if request.method == 'POST':
        return _delegar(request, views.historial_consorcios)

    mis_consorcios = _consorcios_del_usuario(u).order_by('name_consorcio')
    gestionables = set(Consorcio.objects.filter(representante=u).values_list('pk', flat=True)) if _es_admin(u) else set()
    lista = HistorialConsorcio.objects.filter(consorcio__in=mis_consorcios).select_related('consorcio', 'usuario')
    p = request.query_params
    if p.get('consorcio'):
        lista = lista.filter(consorcio_id=p['consorcio'])
    if p.get('categoria') in dict(HistorialConsorcio.CATEGORIAS):
        lista = lista.filter(categoria=p['categoria'])
    desde, hasta = _fecha_o_none(p.get('desde')), _fecha_o_none(p.get('hasta'))
    if desde:
        lista = lista.filter(fecha__gte=desde)
    if hasta:
        lista = lista.filter(fecha__lte=hasta)
    meses = []
    for h in lista[:300]:
        clave = h.fecha.strftime('%Y-%m')
        if not meses or meses[-1]['clave'] != clave:
            meses.append({'clave': clave, 'titulo': f'{views.MESES[h.fecha.month - 1].capitalize()} {h.fecha.year}', 'eventos': []})
        meses[-1]['eventos'].append({
            'id': h.pk, 'categoria': h.categoria, 'categoria_texto': h.get_categoria_display(), 'descripcion': h.descripcion,
            'consorcio': h.consorcio.name_consorcio, 'fecha': _fecha(h.fecha), 'hora': h.time.strftime('%H:%M') if h.time else None,
            'usuario': h.usuario.name_surname if h.usuario else None, 'manual': h.manual,
            'puede_borrar': h.manual and h.consorcio_id in gestionables,
        })
    return Response({
        'meses': meses,
        'mis_consorcios': [_consorcio(c) for c in mis_consorcios],
        'gestionables': [_consorcio(c) for c in mis_consorcios if c.pk in gestionables],
        'categorias': [{'valor': v, 'texto': t} for v, t in HistorialConsorcio.CATEGORIAS],
        'manuales': [{'valor': v, 'texto': t} for v, t in HistorialConsorcio.CATEGORIAS if v in HistorialConsorcio.MANUALES],
        'hoy': _fecha(timezone.localdate()),
    })


# ---------------------------------------------------------------------------
# Etapa 3: inicios por rol, facturas procesadas, chat, Marketplace, asistentes y cuenta
# ---------------------------------------------------------------------------

@api_view(['GET'])
def mensajes_pendientes(request):
    """Mensajes que dejó Django en la sesión (por ejemplo, al volver de vincular Google)."""
    return Response({'mensajes': [{'tipo': m.level_tag or 'info', 'texto': str(m)} for m in get_messages(request._request)]})


def _evento(e):
    return {'id': e.pk, 'titulo': e.titulo, 'fecha': _fecha(e.fecha), 'hora': e.hora.strftime('%H:%M') if e.hora else None,
            'consorcio': e.consorcio.name_consorcio if e.consorcio else None}


def _reuniones_proximas(u):
    return [_reunion(r) for r in views._proximas_reuniones(u)]


@api_view(['GET', 'POST'])
def inicio(request):
    u = request.user
    if request.method == 'POST':  # el asistente marca sus tareas desde el inicio
        return _delegar(request, views.dashboard)

    hoy = timezone.localdate()
    mis_consorcios = _consorcios_del_usuario(u)
    datos = {'rol': u.rol.rol, 'hoy': _fecha(hoy)}

    if _es_admin(u):
        pendientes = Deuda.objects.filter(consorcio__in=mis_consorcios, factura__isnull=True)
        mes = Factura.objects.filter(consorcio__in=mis_consorcios, fecha__year=hoy.year, fecha__month=hoy.month)
        contratos_vigentes = _contratos_visibles(u).filter(estado=ContratoProveedor.VIGENTE)
        datos.update({
            'metricas': {
                'consorcios': mis_consorcios.count(),
                'deudas_pendientes': pendientes.count(),
                'importe_pendiente': _num(pendientes.aggregate(t=Sum('importe'))['t'] or 0),
                'vencidas': pendientes.filter(vencimiento__lt=hoy).count(),
                'pagado_mes': _num(mes.aggregate(t=Sum('importe'))['t'] or 0),
                'facturas_mes': mes.count(),
                'contratos_vigentes': contratos_vigentes.count(),
                'trabajos_en_proceso': contratos_vigentes.filter(trabajo_terminado_en__isnull=True).count(),
                'votaciones_abiertas': Votacion.objects.filter(consorcio__in=mis_consorcios, fecha_limite__gt=timezone.now()).count(),
                'asistentes': u.asistentes_a_cargo.count(),
            },
            'deudas': [{**_deuda(d), 'consorcio': d.consorcio.name_consorcio}
                       for d in pendientes.select_related('tipo_deuda', 'consorcio').order_by('vencimiento')[:6]],
            'reuniones': _reuniones_proximas(u),
            'eventos': [_evento(e) for e in views._proximos_eventos(AgendaEvento.objects.filter(usuario=u))],
            'consorcios': [{**_consorcio(c), 'cant_pendientes': c.cant} for c in mis_consorcios.annotate(
                cant=Count('deudas', filter=Q(deudas__factura__isnull=True, deudas__deleted_at__isnull=True), distinct=True)).order_by('name_consorcio')],
        })
    elif u.rol.rol == ASISTENTE:
        asistente = getattr(u, 'asistente', None)
        tareas = sorted(u.tareas.all(), key=lambda t: t.completada)
        datos.update({
            'admin': asistente.admin.name_surname if asistente else None,
            'tareas': [{'id': t.pk, 'descripcion': t.descripcion, 'completada': t.completada, 'fecha': _fecha(t.created_at)} for t in tareas],
            'consorcios': [{**_consorcio(c), 'cant_pendientes': c.cant} for c in mis_consorcios.annotate(
                cant=Count('deudas', filter=Q(deudas__factura__isnull=True, deudas__deleted_at__isnull=True), distinct=True)).order_by('name_consorcio')],
            'votaciones': [_votacion(v) for v in Votacion.objects.filter(consorcio__in=mis_consorcios, fecha_limite__gt=timezone.now())
                           .select_related('consorcio').order_by('fecha_limite')],
            'eventos': [_evento(e) for e in views._proximos_eventos(AgendaEvento.objects.filter(Q(usuario=u) | Q(consorcio__in=mis_consorcios)))],
            'reuniones': _reuniones_proximas(u),
        })
    elif u.rol.rol == PROPIETARIO:
        abiertas = list(Votacion.objects.filter(consorcio__in=mis_consorcios, fecha_limite__gt=timezone.now())
                        .select_related('consorcio').order_by('fecha_limite'))
        votadas = set(VotacionUser.objects.filter(usuario=u, votacion__in=abiertas).values_list('votacion_id', flat=True))
        datos.update({
            'unidades': [{'consorcio': _consorcio(x.consorcio), 'unidad': x.unidad,
                          'administrador': _persona(x.consorcio.representante) if x.consorcio.representante_id else None}
                         for x in u.unidades.select_related('consorcio__representante')],
            'votaciones': [{**_votacion(v), 'ya_vote': v.pk in votadas} for v in abiertas],
            'deudas': [{**_deuda(d), 'consorcio': d.consorcio.name_consorcio} for d in Deuda.objects.filter(
                consorcio__in=mis_consorcios, factura__isnull=True).select_related('tipo_deuda', 'consorcio')[:5]],
            'facturas': [_factura(f) for f in Factura.objects.filter(consorcio__in=mis_consorcios).select_related('deuda__tipo_deuda')[:5]],
            'eventos': [_evento(e) for e in views._proximos_eventos(AgendaEvento.objects.filter(consorcio__in=mis_consorcios))],
            'reuniones': _reuniones_proximas(u),
        })
    else:  # proveedor
        cuenta = CuentaMarketplace.objects.filter(dueno=u).first()
        invitaciones = list(VotacionContrato.objects.filter(proveedor=u).select_related('votacion__consorcio').order_by('-votacion__fecha'))
        for inv in invitaciones:
            m = inv.mensajes.first()
            inv.chat_id = m.chat_id if m else None
        participaciones = [p for p in ReunionParticipante.objects.filter(usuario=u).exclude(respuesta=ReunionParticipante.RECHAZA)
                           .select_related('reunion__consorcio').order_by('reunion__fecha_inicio') if p.reunion.activa]
        for p in participaciones:
            m = p.mensajes.first()
            p.chat_id = m.chat_id if m else None
        resenas = list(cuenta.resenas.select_related('autor')[:3]) if cuenta else []
        promedio = cuenta.resenas.aggregate(p=Avg('estrellas'))['p'] if cuenta else None
        inv_dict = lambda i: {'id': i.pk, 'votacion': _votacion(i.votacion), 'aceptacion': i.aceptacion, 'contratado': i.contratado,
                              'propuesta_pdf': img_url(i.propuesta_pdf), 'chat_id': i.chat_id}
        datos.update({
            'marketplace': {'descripcion': cuenta.descripcion if cuenta else None,
                            'publicaciones': cuenta.publicaciones.count() if cuenta else 0,
                            'resenas': cuenta.resenas.count() if cuenta else 0,
                            'promedio': views._formato_estrellas(promedio) if promedio else None},
            'ultimas_resenas': [{'autor': r.autor.name_surname, 'estrellas': r.estrellas, 'descripcion': r.descripcion} for r in resenas],
            'invitaciones_pendientes': [inv_dict(i) for i in invitaciones if i.aceptacion is None and i.votacion.abierta],
            'propuestas': [inv_dict(i) for i in invitaciones if i.aceptacion],
            'reuniones_pendientes': [{**_reunion(p.reunion), 'chat_id': p.chat_id} for p in participaciones if p.respuesta == ReunionParticipante.PENDIENTE],
            'reuniones_confirmadas': [_reunion(p.reunion) for p in participaciones if p.acepto],
            'contratos': [_contrato(c, u) for c in _con_avance(_contratos_visibles(u).filter(estado=ContratoProveedor.VIGENTE)
                                                                .select_related('consorcio', 'proveedor', 'forma_pago'))],
        })
    return Response(datos)


@api_view(['GET'])
def facturas_procesadas(request):
    u = request.user
    if not _rol_permitido(u, ASISTENTE, PROPIETARIO):
        return _error('No tenés acceso a las facturas.', status=403)
    mis_consorcios = _consorcios_del_usuario(u).order_by('name_consorcio')
    lista = Factura.objects.filter(consorcio__in=mis_consorcios).select_related('consorcio', 'deuda__tipo_deuda', 'usuario')
    p = request.query_params
    if p.get('consorcio'):
        lista = lista.filter(consorcio_id=p['consorcio'])
    if p.get('tipo'):
        lista = lista.filter(deuda__tipo_deuda_id=p['tipo'])
    q = (p.get('q') or '').strip()
    if q:
        lista = lista.filter(Q(proveedor__icontains=q) | Q(nro_comprobante__icontains=q) | Q(deuda__descripcion__icontains=q))
    desde, hasta = _fecha_o_none(p.get('desde')), _fecha_o_none(p.get('hasta'))
    if desde:
        lista = lista.filter(fecha__gte=desde)
    if hasta:
        lista = lista.filter(fecha__lte=hasta)
    total = lista.aggregate(t=Sum('importe'))['t'] or Decimal('0')
    por_tipo = list(lista.values('deuda__tipo_deuda__nombre').annotate(total=Sum('importe'), cant=Count('pk')).order_by('-total'))
    return Response({
        'facturas': [{**_factura(f), 'consorcio': _consorcio(f.consorcio), 'cargada_por': f.usuario.name_surname}
                     for f in lista.order_by('-fecha', '-id_factura')[:300]],
        'cantidad': lista.count(),
        'total': _num(total),
        'por_tipo': [{'tipo': t['deuda__tipo_deuda__nombre'], 'total': _num(t['total']), 'cant': t['cant'],
                      'porcentaje': int(t['total'] * 100 / total) if total else 0} for t in por_tipo],
        'mis_consorcios': [_consorcio(c) for c in mis_consorcios],
        'tipos': [{'id': t.pk, 'nombre': t.nombre} for t in TipoDeuda.objects.order_by('nombre')],
    })


# ---------- Chat ----------

def _mensaje(m, u):
    d = {'id': m.pk, 'mio': m.usuario_id == u.pk, 'autor': m.usuario.name_surname, 'texto': m.mensaje,
         'enviado_en': _hora_local(m.enviado_en), 'archivo': img_url(m.archivo), 'nombre_archivo': m.nombre_archivo,
         'es_imagen': bool(m.archivo) and m.es_imagen, 'tipo_archivo': m.tipo_archivo if m.archivo else None}
    inv = m.invitacion
    if inv:
        d['invitacion'] = {'id': inv.pk, 'votacion': _votacion(inv.votacion), 'aceptacion': inv.aceptacion,
                           'contratado': inv.contratado, 'para_mi': inv.proveedor_id == u.pk,
                           'propuesta_pdf': img_url(inv.propuesta_pdf)}
    p = m.invitacion_reunion
    if p:
        d['invitacion_reunion'] = {'id': p.pk, 'reunion': _reunion(p.reunion), 'respuesta': p.respuesta,
                                   'para_mi': p.usuario_id == u.pk}
    return d


@api_view(['GET'])
def chats(request):
    u = request.user
    lista = Chat.objects.filter(miembros__usuario=u).prefetch_related('miembros__usuario').distinct()
    salida = []
    ahora = timezone.now()
    for c in lista:
        otro = next((m.usuario for m in c.miembros.all() if m.usuario_id != u.pk), None)
        ultimo = c.mensajes.order_by('-enviado_en').first()
        salida.append({
            'id': c.pk, 'otro': {**_persona(otro), 'rol': otro.rol.rol} if otro else None,
            'ultimo': ({'texto': ultimo.mensaje or (ultimo.nombre_archivo and '📎 ' + ultimo.nombre_archivo) or '',
                        'enviado_en': _hora_local(ultimo.enviado_en), 'mio': ultimo.usuario_id == u.pk} if ultimo else None),
            '_orden': ultimo.enviado_en if ultimo else ahora,
        })
    salida.sort(key=lambda x: x.pop('_orden'), reverse=True)
    return Response({'chats': salida, 'equipo': _equipo(u, salida)})


def _equipo(u, chats):
    """Compañeros de trabajo para el panel del chat: la administración ve a sus asistentes; el asistente,
    a su administración y a los demás asistentes del mismo equipo. Con el chat que ya tienen, si existe."""
    if _es_admin(u):
        admin_id = u.pk
    else:
        a = Asistente.objects.filter(usuario=u).first()
        if a is None:
            return []
        admin_id = a.admin_id
    personas = [x.usuario for x in Asistente.objects.select_related('usuario__rol').filter(admin_id=admin_id, habilitado=True)
                .order_by('usuario__name_surname') if x.usuario_id != u.pk and not alta_asistentes.pendiente(x.usuario)]
    if admin_id != u.pk:
        personas.insert(0, Usuario.objects.select_related('rol').get(pk=admin_id))
    chat_de = {c['otro']['id']: c['id'] for c in chats if c['otro']}
    return [{**_persona(p), 'rol': p.rol.rol, 'es_admin': p.pk == admin_id, 'chat_id': chat_de.get(p.pk)} for p in personas]


@api_view(['GET', 'POST'])
def chat_detalle(request, id_chat):
    u = request.user
    c = Chat.objects.filter(pk=id_chat, miembros__usuario=u).prefetch_related('miembros__usuario').first()
    if c is None:
        return _error('Conversación no encontrada.', status=404)
    if request.method == 'POST':
        return _delegar(request, views.chat)
    otro = next((m.usuario for m in c.miembros.all() if m.usuario_id != u.pk), None)
    mensajes = (MensajeChat.objects.filter(chat=c)
                .select_related('usuario', 'invitacion__votacion__consorcio', 'invitacion_reunion__reunion__consorcio')
                .order_by('enviado_en'))
    return Response({'id': c.pk, 'otro': {**_persona(otro), 'rol': otro.rol.rol} if otro else None,
                     'mensajes': [_mensaje(m, u) for m in mensajes]})


@api_view(['POST'])
def chat_con(request, id_user):
    """Abre (o crea) el chat individual con otro usuario y devuelve su id."""
    otro = Usuario.objects.select_related('rol').filter(pk=id_user).first()
    if otro is None or otro.pk == request.user.pk:
        return _error('No se puede abrir esa conversación.')
    if views.chat_prohibido(request.user, otro):
        return _error('La relación con los proveedores está a cargo de la administración.', status=403)
    return Response({'id': views._chat_entre(request.user, otro).pk})


@api_view(['POST'])
def chat_con_mail(request):
    """Igual que chat_con, pero con el mail {mail}: la app mobile conoce el mail del contacto, no su id en el servidor."""
    mail = (request.data.get('mail') or '').strip()
    otro = Usuario.objects.filter(mail__iexact=mail).first() if mail else None
    if otro is None or otro.pk == request.user.pk:
        return _error('Esa persona todavía no tiene cuenta en el servidor.', status=404)
    if views.chat_prohibido(request.user, otro):
        return _error('La relación con los proveedores está a cargo de la administración.', status=403)
    return Response({'id': views._chat_entre(request.user, otro).pk})


@api_view(['POST'])
def responder_invitacion_votacion(request, id_invitacion):
    return _delegar(request, views.responder_invitacion, id_invitacion=id_invitacion)


@api_view(['POST'])
def responder_invitacion_reunion(request, id_participante):
    return _delegar(request, views.responder_invitacion_reunion, id_participante=id_participante)


# ---------- Marketplace ----------

@api_view(['GET'])
def marketplace(request):
    if request.user.rol.rol == PROPIETARIO:
        return _error('El Marketplace de proveedores es para la administración.', status=403)
    cuentas = (CuentaMarketplace.objects.select_related('dueno')
               .filter(Q(dueno__estado_cuenta__isnull=True) | Q(dueno__estado_cuenta__estado='Activa'))
               .exclude(dueno__rol__rol__in=views.ROLES_ADMIN)
               # Un proveedor no se ve a sí mismo en el listado
               .exclude(dueno=request.user)
               .annotate(promedio=Avg('resenas__estrellas'), cant_resenas=Count('resenas', distinct=True))
               .prefetch_related('publicaciones').order_by('dueno__name_surname'))
    q = (request.query_params.get('q') or '').strip()
    if q:
        cuentas = cuentas.filter(Q(dueno__name_surname__icontains=q) | Q(descripcion__icontains=q))
    salida = []
    for c in cuentas:
        fotos = list(c.publicaciones.all())
        salida.append({**_persona(c.dueno), 'descripcion': c.descripcion or '',
                       'tema': views.TEMAS_MARKETPLACE[c.dueno.id_user % len(views.TEMAS_MARKETPLACE)],
                       'foto': img_url(fotos[0].img) if fotos else '', 'cant_publicaciones': len(fotos),
                       'promedio': views._formato_estrellas(c.promedio) if c.promedio else None, 'cant_resenas': c.cant_resenas})
    return Response({'proveedores': salida})


@api_view(['GET'])
def marketplace_administraciones(request):
    """Administraciones de CONSORA con su perfil del Marketplace: las ve el equipo de CONSORA."""
    if request.user.rol.rol != 'Administrador del sistema':
        return _error('Solo el equipo de CONSORA ve el listado de administraciones.', status=403)
    admins = (Usuario.objects.filter(rol__rol='Administrador/a')
              .filter(Q(estado_cuenta__isnull=True) | Q(estado_cuenta__estado='Activa'))
              .select_related('administrador', 'cuenta_marketplace').order_by('name_surname'))
    q = (request.query_params.get('q') or '').strip().lower()
    salida = []
    for a in admins:
        cuenta = getattr(a, 'cuenta_marketplace', None)
        fotos = list(cuenta.publicaciones.all()) if cuenta else []
        dato = {**_persona(a), 'mail': a.mail, 'descripcion': (cuenta.descripcion if cuenta else '') or '',
                'matricula': getattr(getattr(a, 'administrador', None), 'matricula', None),
                'edificios': a.consorcios_administrados.count(),
                'tema': views.TEMAS_MARKETPLACE[a.id_user % len(views.TEMAS_MARKETPLACE)],
                'foto': img_url(fotos[0].img) if fotos else '', 'cant_publicaciones': len(fotos)}
        if not q or q in (a.name_surname + ' ' + dato['descripcion']).lower():
            salida.append(dato)
    return Response({'administraciones': salida})


def _busqueda_json(b, completa=False):
    datos = {'id': b.id_busqueda, 'nombre': b.nombre, 'zona': b.zona, 'direccion': b.direccion,
             'icono': b.icono, 'tema': b.tema, 'texto': b.resumen,
             'unidades': b.unidades, 'postulaciones': b.postulaciones,
             'vence': b.contrato.fin.isoformat() if b.contrato_id else None}
    if completa:
        datos.update({'descripcion': b.descripcion or '', 'pisos': b.pisos, 'antiguedad': b.antiguedad,
                      'amenities': [a.strip() for a in (b.amenities or '').split(',') if a.strip()],
                      'contacto': b.contacto or '', 'creada_en': b.creada_en.isoformat()})
    return datos


@api_view(['GET'])
def marketplace_consorcios(request):
    if not _es_admin(request.user):
        return _error('Solo para administraciones.', status=403)
    renovacion.actualizar()
    return Response({'edificios': [_busqueda_json(b) for b in BusquedaAdministracion.objects.filter(activa=True).select_related('contrato')]})


@api_view(['GET'])
def marketplace_consorcio_detalle(request, id_busqueda):
    """Ficha de un edificio que busca administración, con su dirección para el mapa."""
    if not _es_admin(request.user):
        return _error('Solo para administraciones.', status=403)
    b = BusquedaAdministracion.objects.filter(pk=id_busqueda, activa=True).first()
    if b is None:
        return _error('No encontramos ese edificio.', status=404)
    return Response({'edificio': {**_busqueda_json(b, completa=True), **renovacion.datos_busqueda(b, request.user)}})


@api_view(['GET', 'POST'])
def perfil_proveedor(request, id_user):
    u = request.user
    dueno = Usuario.objects.select_related('rol').filter(pk=id_user).first()
    if dueno is None or not views._perfil_visible(u, dueno):
        return _error('Perfil no disponible.', status=404)
    if request.method == 'POST':
        return _delegar(request, views.proveedor_perfil, id_user=dueno.pk)
    cuenta = CuentaMarketplace.objects.filter(dueno=dueno).first()
    resenas = list(cuenta.resenas.select_related('autor')) if cuenta else []
    promedio = sum(r.estrellas for r in resenas) / len(resenas) if resenas else None
    mi = next((r for r in resenas if r.autor_id == u.pk), None)
    return Response({
        **_persona(dueno), 'mail': dueno.mail, 'telefono': dueno.phone, 'rol': dueno.rol.rol,
        'tiene_cuenta': cuenta is not None, 'descripcion': cuenta.descripcion if cuenta else None,
        'link': cuenta.link if cuenta else None, 'es_propio': dueno.pk == u.pk,
        'publicaciones': [{'id': x.pk, 'img': img_url(x.img), 'descripcion': x.descripcion} for x in (cuenta.publicaciones.all() if cuenta else [])],
        'resenas': [{'id': r.pk, 'autor': _persona(r.autor), 'estrellas': r.estrellas, 'descripcion': r.descripcion,
                     'fecha': _fecha(r.creation)} for r in resenas],
        'promedio': views._formato_estrellas(promedio) if promedio else None,
        'mi_resena': {'estrellas': mi.estrellas, 'descripcion': mi.descripcion} if mi else None,
        'trabajos': ContratoProveedor.objects.filter(proveedor=dueno).exclude(estado=ContratoProveedor.CANCELADO).count(),
    })


# ---------- Asistentes ----------

@api_view(['GET', 'POST'])
def asistentes(request):
    u = request.user
    if not _es_admin(u):
        return _error('Solo para administraciones.', status=403)
    if request.method == 'POST':
        return _delegar(request, views.asistentes)
    lista = (Asistente.objects.select_related('usuario', 'usuario__estado_cuenta').filter(admin=u)
             .prefetch_related('consorcios_asignados__consorcio').order_by('usuario__name_surname'))
    salida = []
    for a in lista:
        tareas = sorted(a.usuario.tareas.all(), key=lambda t: t.completada)
        historial = a.usuario.historial_generado.select_related('motivo').order_by('-creado_en')[:10]
        pendiente = alta_asistentes.pendiente(a.usuario)
        salida.append({
            'id': a.pk, 'usuario': {**_persona(a.usuario), 'mail': a.usuario.mail, 'telefono': a.usuario.phone},
            'habilitado': a.habilitado, 'creado_en': _fecha(a.creado_en),
            # Todavía no eligió su contraseña: la administración puede reenviarle o copiarle el enlace
            'pendiente': pendiente, 'enlace': alta_asistentes.enlace(request, a.usuario) if pendiente else None,
            'consorcios': [{'id_asignacion': x.pk, **_consorcio(x.consorcio), 'habilitado': x.habilitado}
                           for x in a.consorcios_asignados.all()],
            'tareas': [{'id': t.pk, 'descripcion': t.descripcion, 'completada': t.completada, 'fecha': _fecha(t.created_at)} for t in tareas],
            'historial': [{'descripcion': h.descripcion, 'categoria': h.motivo.categoria, 'fecha': _hora_local(h.creado_en)} for h in historial],
        })
    return Response({
        'asistentes': salida,
        'mis_consorcios': [_consorcio(c) for c in Consorcio.objects.filter(representante=u).order_by('name_consorcio')],
    })


@api_view(['GET'])
def asistente_historial(request, id_asistente):
    """Actividad de un asistente con filtros: texto (q), categoría, desde y hasta (AAAA-MM-DD)."""
    u = request.user
    if not _es_admin(u):
        return _error('Solo para administraciones.', status=403)
    a = Asistente.objects.select_related('usuario').filter(pk=id_asistente, admin=u).first()
    if not a:
        return _error('No encontramos ese asistente.', status=404)
    base = Historial.objects.filter(usuario=a.usuario).select_related('motivo', 'usuario_involucrado')
    lista = base
    q = (request.query_params.get('q') or '').strip()
    if q:
        lista = lista.filter(Q(descripcion__icontains=q) | Q(motivo__motivo__icontains=q)
                             | Q(usuario_involucrado__name_surname__icontains=q))
    categoria = request.query_params.get('categoria')
    if categoria:
        lista = lista.filter(motivo__categoria=categoria)
    desde = _fecha_o_none(request.query_params.get('desde'))
    hasta = _fecha_o_none(request.query_params.get('hasta'))
    # Rango de fecha y hora (no __date: en MySQL depende de las tablas de zonas horarias)
    if desde:
        lista = lista.filter(creado_en__gte=timezone.make_aware(datetime.combine(desde, time.min)))
    if hasta:
        lista = lista.filter(creado_en__lt=timezone.make_aware(datetime.combine(hasta + timedelta(days=1), time.min)))
    total = lista.count()
    return Response({
        'total': total,
        'categorias': sorted(set(base.values_list('motivo__categoria', flat=True))),
        'historial': [{'descripcion': h.descripcion, 'categoria': h.motivo.categoria, 'motivo': h.motivo.motivo,
                       'involucrado': h.usuario_involucrado.name_surname if h.usuario_involucrado else '',
                       'fecha': _hora_local(h.creado_en)}
                      for h in lista.order_by('-creado_en')[:100]],
    })


# ---------- Mi cuenta ----------

@api_view(['POST'])
def google_conectar(request):
    """Vincular Google desde la app: devuelve la dirección (con un pase firmado y de pocos minutos)
    que la app abre en el navegador. Al terminar, el servidor vuelve a la app con consora://google."""
    from django.core import signing
    u = request.user
    if not _es_admin(u):
        return _error('Solo el administrador vincula su cuenta de Google.', status=403)
    if not google_meet.disponible():
        return _error('Google todavía no está configurado en el servidor.', status=503)
    # cuenta: mail de Google que se propone de entrada (la misma con la que entró a la app)
    pase = signing.dumps({'u': u.pk, 'c': (request.data.get('cuenta') or '').strip()[:150]}, salt=views.SAL_GOOGLE_APP)
    return Response({'url': request.build_absolute_uri('/google/app/?t=' + pase)})


@api_view(['GET', 'POST'])
def cuenta(request):
    u = request.user
    if request.method == 'POST':
        if request._request.POST.get('accion') == 'desvincular_google':
            return _delegar(request, views.google_desconectar)
        return _delegar(request, views.cuenta)
    sus = views._suscripcion(u)
    admin = getattr(u, 'administrador', None)
    cm = CuentaMarketplace.objects.filter(dueno=u).first()
    g = GoogleCuenta.objects.filter(usuario=u).first()
    return Response({
        **_yo(u), 'dni': u.dni, 'telefono': u.phone, 'nacimiento': _fecha(u.date_nacimiento),
        'estado': u.estado_cuenta.estado if u.estado_cuenta else None, 'miembro_desde': _fecha(u.created_at),
        'administrador': {'matricula': admin.matricula, 'fecha_alta_matricula': _fecha(admin.fecha_alta_matricula),
                          'ente_otorgante': admin.ente_otorgante} if admin else None,
        'titulos': [{'id': t.pk, 'nombre': t.nombre_archivo, 'url': img_url(t.titulo)} for t in u.titulos.all()],
        'marketplace': {'descripcion': cm.descripcion, 'link': cm.link} if cm else None,
        'suscripcion': {**sus, 'lineas': [{**l, 'importe': _num(l['importe'])} for l in sus['lineas']],
                        'total': _num(sus['total']), 'vencimiento': _fecha(sus['vencimiento']),
                        'pagada_en': _fecha(sus['pagada_en']),
                        'planes': [{**p, 'precio_mensual': _num(p['precio_mensual']), 'precio_edificio': _num(p['precio_edificio'])}
                                   for p in sus['planes']],
                        'plan_proximo': {**sus['plan_proximo'], 'desde': _fecha(sus['plan_proximo']['desde'])} if sus['plan_proximo'] else None,
                        'cambio_desde': _fecha(sus['cambio_desde']),
                        'reparto': {**sus['reparto'], 'por_edificio': _num(sus['reparto']['por_edificio'])} if sus['reparto'] else None,
                        'historial': [{**h, 'total': _num(h['total']), 'pagado_en': _fecha(h['pagado_en'])}
                                      for h in sus['historial']]} if sus else None,
        'consorcios_a_cargo': [_consorcio(c) for c in u.consorcios_administrados.order_by('name_consorcio')],
        'google': {'disponible': google_meet.disponible(), 'email': g.google_email if g else None},
    })


# ---------------------------------------------------------------------------
# Reservas de espacios comunes
#   Propietario: ve los espacios activos de su edificio, reserva turnos y cancela los suyos.
#   Administrador / asistente: da de alta los espacios de cada consorcio y ve (y cancela) las reservas.
# ---------------------------------------------------------------------------

DIAS_RESERVABLES = 14  # se puede reservar desde hoy hasta 13 días adelante


def _espacio(e):
    return {
        'id': e.pk, 'nombre': e.nombre, 'tipo': e.tipo, 'descripcion': e.descripcion or '',
        'capacidad': e.capacidad, 'max_invitados': e.max_invitados, 'duracion': e.duracion_turno,
        'desde': e.hora_desde, 'hasta': e.hora_hasta, 'costo': _num(e.costo) if e.costo else None,
        'normas': [n.strip() for n in (e.normas or '').splitlines() if n.strip()],
        'max_reservas': e.max_reservas_activas, 'activo': e.activo,
    }


def _reserva(r, con_usuario=False):
    datos = {
        'id': r.pk, 'espacio': r.espacio_id, 'espacio_nombre': r.espacio.nombre, 'tipo': r.espacio.tipo,
        'fecha': _fecha(r.fecha), 'desde': r.hora_desde, 'hasta': r.hora_hasta, 'invitados': r.invitados,
        'costo': _num(r.costo) if r.costo else None, 'unidad': r.unidad,
    }
    if con_usuario:
        datos['usuario'] = {'id': r.usuario_id, 'nombre': r.usuario.name_surname, 'img': img_url(r.usuario.img),
                            'iniciales': r.usuario.iniciales}
    return datos


def _reservas_activas(qs):
    """Reservas confirmadas que todavía no terminaron."""
    ahora = timezone.localtime()
    return qs.filter(estado=Reserva.CONFIRMADA).filter(
        Q(fecha__gt=ahora.date()) | Q(fecha=ahora.date(), hora_hasta__gt=ahora.hour)
    )


def _turnos(espacio, fecha, usuario):
    hoy = timezone.localdate()
    hora_actual = timezone.localtime().hour
    tomadas = {r.hora_desde: r for r in espacio.reservas.filter(fecha=fecha, estado=Reserva.CONFIRMADA)}
    turnos = []
    for h in espacio.turnos():
        r = tomadas.get(h)
        if r:
            estado = 'mia' if r.usuario_id == usuario.pk else 'ocupado'
        else:
            estado = 'pasado' if fecha < hoy or (fecha == hoy and h <= hora_actual) else 'libre'
        turnos.append({'desde': h, 'hasta': h + espacio.duracion_turno, 'estado': estado})
    return turnos


@api_view(['GET', 'POST'])
def reservas(request):
    """GET: espacios del edificio del propietario, turnos de un espacio en una fecha y sus reservas.
    POST: reservar un turno {espacio, fecha, desde, invitados}."""
    u = request.user
    if u.rol.rol != PROPIETARIO:
        return _error('Las reservas son para propietarios y residentes.', status=403)
    unidades = list(PropietarioConsorcio.objects.filter(usuario=u).select_related('consorcio'))
    if not unidades:
        return _error('No tenés una unidad asignada en ningún consorcio.', status=404)
    pedido = request.data.get('consorcio') if request.method == 'POST' else request.query_params.get('consorcio')
    unidad = next((x for x in unidades if str(x.consorcio_id) == str(pedido)), unidades[0])
    consorcio = unidad.consorcio
    espacios = list(consorcio.espacios.filter(activo=True))
    hoy = timezone.localdate()

    if request.method == 'POST':
        datos = request.data
        espacio = next((e for e in espacios if str(e.pk) == str(datos.get('espacio'))), None)
        if espacio is None:
            return _error('Elegí un espacio.')
        fecha = _fecha_o_none(datos.get('fecha'))
        try:
            desde = int(datos.get('desde'))
            invitados = int(datos.get('invitados') or 0)
        except (TypeError, ValueError):
            return _error('El horario no es válido.')
        errores = []
        if fecha is None or not (hoy <= fecha < hoy + timedelta(days=DIAS_RESERVABLES)):
            errores.append(f'Se puede reservar desde hoy y hasta {DIAS_RESERVABLES - 1} días adelante.')
        if desde not in espacio.turnos():
            errores.append('Ese horario no es un turno del espacio.')
        elif fecha == hoy and desde <= timezone.localtime().hour:
            errores.append('Ese turno ya pasó.')
        if not 0 <= invitados <= espacio.max_invitados:
            errores.append(f'Podés llevar hasta {espacio.max_invitados} invitados.' if espacio.max_invitados
                           else 'Este espacio no admite invitados.')
        if errores:
            return _error(*errores)
        with transaction.atomic():
            # Bloquea el espacio mientras se reserva, para que dos vecinos no tomen el mismo turno
            EspacioComun.objects.select_for_update().get(pk=espacio.pk)
            if espacio.reservas.filter(fecha=fecha, hora_desde=desde, estado=Reserva.CONFIRMADA).exists():
                return _error('Ese turno acaba de ser reservado por otro vecino. Elegí otro.', status=409)
            if _reservas_activas(espacio.reservas.filter(usuario=u)).count() >= espacio.max_reservas_activas:
                return _error(f'Ya tenés {espacio.max_reservas_activas} reservas activas de {espacio.nombre}. '
                              'Cancelá una o esperá a que pase.')
            r = Reserva.objects.create(
                espacio=espacio, usuario=u, unidad=unidad.unidad, fecha=fecha, hora_desde=desde,
                hora_hasta=desde + espacio.duracion_turno, invitados=invitados, costo=espacio.costo,
            )
            # Si el espacio tiene costo, se suma como cargo particular a la próxima expensa de la unidad
            from . import expensas
            expensas.cargo_por_reserva(r, u)
        return Response({'ok': True, 'reserva': _reserva(r),
                         'mensaje': f'Reservaste {espacio.nombre} el {r.fecha:%d/%m} de {desde:02d}:00 a {r.hora_hasta % 24:02d}:00.'},
                        status=201)

    espacio = next((e for e in espacios if str(e.pk) == request.query_params.get('espacio')), espacios[0] if espacios else None)
    fecha = _fecha_o_none(request.query_params.get('fecha')) or hoy
    mias = _reservas_activas(Reserva.objects.filter(usuario=u, espacio__consorcio=consorcio)).select_related('espacio')
    return Response({
        'consorcio': {'id': consorcio.pk, 'nombre': consorcio.name_consorcio},
        'consorcios': [_consorcio(x.consorcio) for x in unidades],
        'unidad': unidad.unidad,
        'espacios': [_espacio(e) for e in espacios],
        'espacio': espacio.pk if espacio else None,
        'fecha': _fecha(fecha),
        'hoy': _fecha(hoy),
        'dias': DIAS_RESERVABLES,
        'turnos': _turnos(espacio, fecha, u) if espacio else [],
        'mis_reservas': [_reserva(r) for r in mias],
    })


@api_view(['POST'])
def cancelar_reserva(request, id_reserva):
    """El propietario cancela una reserva suya; el administrador o asistente, cualquiera de sus consorcios."""
    u = request.user
    qs = Reserva.objects.filter(pk=id_reserva, estado=Reserva.CONFIRMADA).select_related('espacio')
    if u.rol.rol == PROPIETARIO:
        qs = qs.filter(usuario=u)
    elif _rol_permitido(u, ASISTENTE):
        qs = qs.filter(espacio__consorcio__in=_consorcios_del_usuario(u))
    else:
        qs = qs.none()
    r = qs.first()
    if r is None:
        return _error('No encontramos esa reserva.', status=404)
    r.estado = Reserva.CANCELADA
    r.cancelada_en = timezone.now()
    r.cancelada_por = u
    with transaction.atomic():
        r.save(update_fields=['estado', 'cancelada_en', 'cancelada_por'])
        # El cargo de la reserva se quita si todavía no entró en una liquidación
        CargoParticular.objects.filter(reserva=r, liquidacion__isnull=True).delete()
    return Response({'ok': True, 'mensaje': f'Se canceló la reserva de {r.espacio.nombre} del {r.fecha:%d/%m}.'})


def _datos_espacio(datos):
    """Valida el formulario de un espacio. Devuelve (campos, errores)."""
    errores = []

    def entero(clave, nombre, minimo, maximo, defecto):
        valor = datos.get(clave)
        if valor in (None, ''):
            return defecto
        try:
            n = int(valor)
        except (TypeError, ValueError):
            errores.append(f'{nombre}: tiene que ser un número.')
            return defecto
        if not minimo <= n <= maximo:
            errores.append(f'{nombre}: tiene que estar entre {minimo} y {maximo}.')
        return n

    nombre = (datos.get('nombre') or '').strip()
    if not nombre:
        errores.append('Poné el nombre del espacio o actividad.')
    tipo = datos.get('tipo') if datos.get('tipo') in dict(EspacioComun.TIPOS) else 'otro'
    desde = entero('desde', 'Hora de apertura', 0, 23, 8)
    hasta = entero('hasta', 'Hora de cierre', 1, 24, 22)
    duracion = entero('duracion', 'Duración del turno', 1, 12, 1)
    if not errores and desde + duracion > hasta:
        errores.append('El horario no alcanza para un turno: revisá apertura, cierre y duración.')
    costo = None
    if datos.get('costo') not in (None, '', 0, '0'):
        try:
            costo = Decimal(str(datos.get('costo')).replace(',', '.'))
            if costo < 0:
                raise InvalidOperation
        except InvalidOperation:
            errores.append('El costo no es válido.')
    normas = datos.get('normas') or ''
    if isinstance(normas, list):
        normas = '\n'.join(normas)
    campos = dict(
        nombre=nombre[:60], tipo=tipo, descripcion=(datos.get('descripcion') or '').strip()[:255] or None,
        capacidad=entero('capacidad', 'Capacidad', 1, 500, 10),
        max_invitados=entero('max_invitados', 'Invitados', 0, 200, 0),
        duracion_turno=duracion, hora_desde=desde, hora_hasta=hasta, costo=costo,
        normas='\n'.join(n.strip() for n in normas.splitlines() if n.strip()) or None,
        max_reservas_activas=entero('max_reservas', 'Reservas activas por vecino', 1, 20, 2),
        activo=datos.get('activo') not in (False, 'false', '0', 0),
    )
    return campos, errores


@api_view(['GET', 'POST'])
def espacios(request):
    """Administrador o asistente.
    GET ?consorcio=&espacio=: sus consorcios, los espacios del elegido y las próximas reservas.
    POST: crear o editar un espacio {id?, consorcio, nombre, tipo, ...}."""
    u = request.user
    if not _rol_permitido(u, ASISTENTE):
        return _error('Solo el administrador gestiona los espacios comunes.', status=403)
    mis_consorcios = list(_consorcios_del_usuario(u).order_by('name_consorcio'))
    if not mis_consorcios:
        return Response({'consorcios': [], 'consorcio': None, 'espacios': [], 'reservas': [], 'tipos': EspacioComun.TIPOS})

    if request.method == 'POST':
        consorcio = next((c for c in mis_consorcios if str(c.pk) == str(request.data.get('consorcio'))), None)
        if consorcio is None:
            return _error('Elegí un consorcio.')
        campos, errores = _datos_espacio(request.data)
        if errores:
            return _error(*errores)
        if request.data.get('id'):
            e = EspacioComun.objects.filter(pk=request.data.get('id'), consorcio=consorcio).first()
            if e is None:
                return _error('No encontramos ese espacio.', status=404)
            for k, v in campos.items():
                setattr(e, k, v)
            e.save()
            mensaje = f'Se guardaron los cambios de {e.nombre}.'
        else:
            e = EspacioComun.objects.create(consorcio=consorcio, **campos)
            mensaje = f'{e.nombre} ya se puede reservar en {consorcio.name_consorcio}.'
        return Response({'ok': True, 'mensaje': mensaje, 'espacio': _espacio(e)}, status=200)

    consorcio = next((c for c in mis_consorcios if str(c.pk) == request.query_params.get('consorcio')), mis_consorcios[0])
    lista = list(consorcio.espacios.all())
    activas = _reservas_activas(Reserva.objects.filter(espacio__consorcio=consorcio)).select_related('espacio', 'usuario')
    por_espacio = {row['espacio']: row['n'] for row in activas.values('espacio').annotate(n=Count('pk'))}
    filtro = request.query_params.get('espacio')
    if filtro:
        activas = activas.filter(espacio_id=filtro)
    hoy = timezone.localdate()
    return Response({
        'consorcios': [_consorcio(c) for c in mis_consorcios],
        'consorcio': {'id': consorcio.pk, 'nombre': consorcio.name_consorcio},
        'espacios': [{**_espacio(e), 'proximas': por_espacio.get(e.pk, 0)} for e in lista],
        'reservas': [_reserva(r, con_usuario=True) for r in activas[:200]],
        'hoy_total': activas.filter(fecha=hoy).count(),
        'tipos': EspacioComun.TIPOS,
    })


@api_view(['POST'])
def espacio_accion(request, id_espacio):
    """Pausar / activar / eliminar un espacio {accion}."""
    u = request.user
    if not _rol_permitido(u, ASISTENTE):
        return _error('Solo el administrador gestiona los espacios comunes.', status=403)
    e = EspacioComun.objects.filter(pk=id_espacio, consorcio__in=_consorcios_del_usuario(u)).first()
    if e is None:
        return _error('No encontramos ese espacio.', status=404)
    accion = request.data.get('accion')
    if accion in ('pausar', 'activar'):
        e.activo = accion == 'activar'
        e.save(update_fields=['activo'])
        return Response({'ok': True, 'mensaje': f'{e.nombre} ' + ('vuelve a estar disponible para reservar.' if e.activo
                                                                   else 'quedó pausado: nadie puede reservarlo.')})
    if accion == 'eliminar':
        pendientes = _reservas_activas(e.reservas.all()).count()
        if pendientes:
            return _error(f'{e.nombre} tiene {pendientes} reservas próximas. Cancelalas o pausá el espacio.')
        nombre = e.nombre
        e.delete()
        return Response({'ok': True, 'mensaje': f'Se eliminó {nombre}.'})
    return _error('Acción no válida.')


# ---------------------------------------------------------------------------
# Reclamos y notificaciones
# ---------------------------------------------------------------------------

ORDEN_PRIORIDAD = {TipoReclamo.ALTA: 0, TipoReclamo.MEDIA: 1, TipoReclamo.BAJA: 2}


def _tipo_reclamo(t):
    """Para el vecino: sin la prioridad, que no la elige él."""
    return {'id': t.pk, 'codigo': t.codigo, 'nombre': t.nombre, 'categoria': t.categoria,
            'descripcion': t.descripcion or '', 'icono': t.icono}


def _reclamo(r, para_admin=False):
    datos = {
        'id': r.pk, 'tipo': r.tipo.nombre, 'categoria': r.tipo.categoria, 'icono': r.tipo.icono,
        'ubicacion': r.ubicacion or '', 'descripcion': r.descripcion, 'estado': r.estado,
        'estado_nombre': r.get_estado_display(), 'respuesta': r.respuesta or '',
        'creado': r.creado_en.isoformat(), 'actualizado': r.actualizado_en.isoformat(),
        'consorcio': r.consorcio.name_consorcio, 'unidad': r.unidad,
    }
    if para_admin:
        datos.update({
            'prioridad': r.prioridad, 'visto': r.visto,
            'usuario': {'id': r.usuario_id, 'nombre': r.usuario.name_surname, 'img': img_url(r.usuario.img),
                        'iniciales': r.usuario.iniciales},
            'atendido_por': r.atendido_por.name_surname if r.atendido_por_id else None,
        })
    return datos


def _reclamos_visibles(u):
    """Reclamos que puede atender el administrador o asistente (los de sus consorcios)."""
    return Reclamo.objects.filter(consorcio__in=_consorcios_del_usuario(u))


def _ordenados(reclamos):
    """Primero los abiertos, y entre ellos los de mayor prioridad; después los más nuevos."""
    return sorted(reclamos, key=lambda r: (r.estado == Reclamo.RESUELTO, ORDEN_PRIORIDAD[r.prioridad],
                                           -r.creado_en.timestamp()))


@api_view(['GET', 'POST'])
def reclamos(request):
    """Propietario: GET tipos y sus reclamos; POST {consorcio, tipo, ubicacion, descripcion}.
    Administrador o asistente: GET ?consorcio=&estado=abiertos|resueltos|todos&prioridad= con los reclamos de sus edificios."""
    u = request.user
    if u.rol.rol == PROPIETARIO:
        unidades = list(PropietarioConsorcio.objects.filter(usuario=u).select_related('consorcio'))
        if not unidades:
            return _error('No tenés una unidad asignada en ningún consorcio.', status=404)
        pedido = request.data.get('consorcio') if request.method == 'POST' else request.query_params.get('consorcio')
        unidad = next((x for x in unidades if str(x.consorcio_id) == str(pedido)), unidades[0])
        tipos = list(TipoReclamo.objects.filter(activo=True))

        if request.method == 'POST':
            tipo = next((t for t in tipos if str(t.pk) == str(request.data.get('tipo'))), None)
            descripcion = (request.data.get('descripcion') or '').strip()
            errores = []
            if tipo is None:
                errores.append('Elegí qué está pasando.')
            if len(descripcion) < 5:
                errores.append('Contá en pocas palabras qué pasa.')
            if errores:
                return _error(*errores)
            r = Reclamo.objects.create(
                consorcio=unidad.consorcio, usuario=u, unidad=unidad.unidad, tipo=tipo, prioridad=tipo.prioridad,
                ubicacion=(request.data.get('ubicacion') or '').strip()[:80] or None, descripcion=descripcion[:2000],
            )
            avisos.reclamo_nuevo(r)
            mensaje = 'Le avisamos al administrador.'
            if tipo.prioridad == TipoReclamo.ALTA:
                mensaje += ' Si hay riesgo, llamá también a emergencias.'
            return Response({'ok': True, 'mensaje': mensaje, 'prioridad': r.prioridad, 'reclamo': _reclamo(r)}, status=201)

        mios = Reclamo.objects.filter(usuario=u, consorcio=unidad.consorcio).select_related('tipo', 'consorcio')
        return Response({
            'consorcio': {'id': unidad.consorcio_id, 'nombre': unidad.consorcio.name_consorcio},
            'consorcios': [_consorcio(x.consorcio) for x in unidades],
            'unidad': unidad.unidad,
            'tipos': [_tipo_reclamo(t) for t in tipos],
            'reclamos': [_reclamo(r) for r in mios[:100]],
        })

    if not _rol_permitido(u, ASISTENTE):
        return _error('No tenés acceso a los reclamos.', status=403)
    avisos.actualizar()
    if request.method != 'GET':
        return _error('Los reclamos los cargan los propietarios.', status=405)
    mis_consorcios = list(_consorcios_del_usuario(u).order_by('name_consorcio'))
    qs = _reclamos_visibles(u).select_related('tipo', 'consorcio', 'usuario', 'atendido_por')
    filtro_consorcio = request.query_params.get('consorcio')
    if filtro_consorcio:
        qs = qs.filter(consorcio_id=filtro_consorcio)
    abiertos = qs.exclude(estado=Reclamo.RESUELTO)
    conteo = {p: 0 for p, _ in TipoReclamo.PRIORIDADES}
    for row in abiertos.values('prioridad').annotate(n=Count('pk')):
        conteo[row['prioridad']] = row['n']
    estado = request.query_params.get('estado') or 'abiertos'
    lista = abiertos if estado == 'abiertos' else qs.filter(estado=Reclamo.RESUELTO) if estado == 'resueltos' else qs
    prioridad = request.query_params.get('prioridad')
    if prioridad in conteo:
        lista = lista.filter(prioridad=prioridad)
    lista = _ordenados(lista[:300])
    respuesta = Response({
        'consorcios': [_consorcio(c) for c in mis_consorcios],
        'conteo': conteo,
        'nuevos': abiertos.filter(visto=False).count(),
        'resueltos': qs.filter(estado=Reclamo.RESUELTO).count(),
        'reclamos': [_reclamo(r, para_admin=True) for r in lista],
    })
    # Al abrir la bandeja, los reclamos que se mostraron quedan vistos
    Reclamo.objects.filter(pk__in=[r.pk for r in lista if not r.visto]).update(visto=True)
    return respuesta


@api_view(['POST'])
def reclamo_accion(request, id_reclamo):
    """Administrador o asistente: {accion: en_curso|resolver|reabrir, respuesta?}."""
    u = request.user
    if not _rol_permitido(u, ASISTENTE):
        return _error('Solo el administrador atiende los reclamos.', status=403)
    r = _reclamos_visibles(u).select_related('tipo', 'consorcio', 'usuario').filter(pk=id_reclamo).first()
    if r is None:
        return _error('No encontramos ese reclamo.', status=404)
    accion = request.data.get('accion')
    respuesta = (request.data.get('respuesta') or '').strip()
    if accion == 'en_curso':
        r.estado = Reclamo.EN_CURSO
        mensaje = f'El reclamo de {r.usuario.name_surname} quedó en curso.'
    elif accion == 'resolver':
        r.estado = Reclamo.RESUELTO
        r.resuelto_en = timezone.now()
        mensaje = f'Se marcó como resuelto el reclamo de {r.usuario.name_surname}.'
    elif accion == 'reabrir':
        r.estado = Reclamo.PENDIENTE
        r.resuelto_en = None
        mensaje = 'El reclamo volvió a pendientes.'
    else:
        return _error('Acción no válida.')
    if respuesta:
        r.respuesta = respuesta[:2000]
    r.visto = True
    r.atendido_por = u
    r.save()
    return Response({'ok': True, 'mensaje': mensaje, 'reclamo': _reclamo(r, para_admin=True)})


@api_view(['GET'])
def notificaciones(request):
    """Resumen para la campana de la barra superior."""
    u = request.user
    if not _rol_permitido(u, ASISTENTE) or u.rol.rol == PROPIETARIO:
        return Response({'total': 0, 'nuevos': 0, 'conteo': {}, 'ultimos': []})
    abiertos = _reclamos_visibles(u).exclude(estado=Reclamo.RESUELTO).select_related('tipo', 'consorcio', 'usuario', 'atendido_por')
    conteo = {p: 0 for p, _ in TipoReclamo.PRIORIDADES}
    for row in abiertos.values('prioridad').annotate(n=Count('pk')):
        conteo[row['prioridad']] = row['n']
    return Response({
        'total': sum(conteo.values()),
        'nuevos': abiertos.filter(visto=False).count(),
        'conteo': conteo,
        'ultimos': [_reclamo(r, para_admin=True) for r in _ordenados(abiertos[:50])[:6]],
    })


# ---------------------------------------------------------------------------
# Resumen mensual de los edificios
# ---------------------------------------------------------------------------

MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre',
         'octubre', 'noviembre', 'diciembre']


def _primero_del_mes(valor):
    """'2026-11' -> 1/11/2026; si no es válido, el mes actual."""
    try:
        anio, mes = (int(x) for x in (valor or '').split('-')[:2])
        return date(anio, mes, 1)
    except (TypeError, ValueError):
        return timezone.localdate().replace(day=1)


def _sumar_meses(dia, n):
    m = dia.month - 1 + n
    return date(dia.year + m // 12, m % 12 + 1, 1)


def _nombre_mes(dia, con_anio=True):
    nombre = MESES[dia.month - 1].capitalize()
    return f'{nombre} {dia.year}' if con_anio else nombre[:3]


def _total(qs, campo='importe'):
    return qs.aggregate(t=Sum(campo))['t'] or Decimal('0')


def _por_prioridad(qs):
    conteo = {p: 0 for p, _ in TipoReclamo.PRIORIDADES}
    for fila in qs.values('prioridad').annotate(n=Count('pk')):
        conteo[fila['prioridad']] = fila['n']
    return conteo


@api_view(['GET'])
def resumen(request):
    """Resumen de un mes (?mes=AAAA-MM) de todos los edificios o de uno (?consorcio=)."""
    u = request.user
    if not _rol_permitido(u, ASISTENTE):
        return _error('El resumen es para la administración y los asistentes.', status=403)
    mis_consorcios = _consorcios_del_usuario(u).order_by('name_consorcio')
    p = request.query_params
    edificios = mis_consorcios.filter(pk=p['consorcio']) if p.get('consorcio') else mis_consorcios
    desde = _primero_del_mes(p.get('mes'))
    hasta = _sumar_meses(desde, 1)
    en_el_mes = {'fecha__gte': desde, 'fecha__lt': hasta}
    # Límites del mes como fecha y hora local (la base no siempre puede filtrar por __date)
    inicio_mes = timezone.make_aware(timezone.datetime.combine(desde, timezone.datetime.min.time()))
    fin_mes = timezone.make_aware(timezone.datetime.combine(hasta, timezone.datetime.min.time()))
    hoy = timezone.localdate()
    ahora = timezone.now()

    # Gastos: facturas pagadas en el mes
    facturas = Factura.objects.filter(consorcio__in=edificios)
    del_mes = facturas.filter(**en_el_mes)
    gastado = _total(del_mes)
    mes_anterior = _sumar_meses(desde, -1)
    gastado_antes = _total(facturas.filter(fecha__gte=mes_anterior, fecha__lt=desde))
    por_tipo = list(del_mes.values('deuda__tipo_deuda__nombre').annotate(total=Sum('importe'), cant=Count('pk')).order_by('-total'))
    evolucion = []
    for i in range(5, -1, -1):
        inicio = _sumar_meses(desde, -i)
        evolucion.append({'mes': inicio.strftime('%Y-%m'), 'nombre': _nombre_mes(inicio, False),
                          'total': _num(_total(facturas.filter(fecha__gte=inicio, fecha__lt=_sumar_meses(inicio, 1))))})

    # Deudas sin pagar
    deudas = Deuda.objects.filter(consorcio__in=edificios, factura__isnull=True).select_related('consorcio', 'tipo_deuda')
    vencidas = deudas.filter(vencimiento__lt=hoy)
    proximas = deudas.filter(vencimiento__gte=hoy, vencimiento__lte=hoy + timedelta(days=30))

    # Contratos y trabajos
    contratos = ContratoProveedor.objects.filter(consorcio__in=edificios)
    vigentes = contratos.filter(estado=ContratoProveedor.VIGENTE)

    # Reclamos
    reclamos = Reclamo.objects.filter(consorcio__in=edificios)
    recibidos = reclamos.filter(creado_en__gte=inicio_mes, creado_en__lt=fin_mes)
    resueltos = list(reclamos.filter(resuelto_en__gte=inicio_mes, resuelto_en__lt=fin_mes).values('creado_en', 'resuelto_en'))
    horas = [(r['resuelto_en'] - r['creado_en']).total_seconds() / 3600 for r in resueltos if r['resuelto_en'] > r['creado_en']]
    tipos_reclamo = list(recibidos.values('tipo__nombre', 'tipo__icono', 'prioridad').annotate(n=Count('pk')).order_by('-n', 'tipo__nombre')[:5])

    # Reservas de espacios comunes
    reservas = Reserva.objects.filter(espacio__consorcio__in=edificios, estado=Reserva.CONFIRMADA, **en_el_mes)
    por_espacio = list(reservas.values('espacio__nombre').annotate(n=Count('pk'), total=Sum('costo')).order_by('-n'))

    # Votaciones y reuniones
    votaciones = Votacion.objects.filter(consorcio__in=edificios)
    cerradas = list(votaciones.filter(fecha_limite__gte=inicio_mes, fecha_limite__lt=fin_mes, fecha_limite__lte=ahora)
                    .annotate(cant_votos=Count('votos', distinct=True), cant_vecinos=Count('consorcio__propietarios', distinct=True)))
    participacion = [min(100, v.cant_votos * 100 // v.cant_vecinos) for v in cerradas if v.cant_vecinos]
    reuniones = (Reunion.objects.filter(consorcio__in=edificios, fecha_inicio__gte=inicio_mes, fecha_inicio__lt=fin_mes)
                 .exclude(estado=Reunion.CANCELADA))

    hechos = HistorialConsorcio.objects.filter(consorcio__in=edificios, **en_el_mes).select_related('consorcio')[:8]

    actual = timezone.localdate().replace(day=1)
    return Response({
        'mes': desde.strftime('%Y-%m'),
        'nombre_mes': _nombre_mes(desde),
        'es_mes_actual': desde == actual,
        'meses': [{'valor': _sumar_meses(actual, -i).strftime('%Y-%m'), 'nombre': _nombre_mes(_sumar_meses(actual, -i))} for i in range(12)],
        'mis_consorcios': [_consorcio(c) for c in mis_consorcios],
        'edificios': [c.name_consorcio for c in edificios],
        'generado': _fecha(hoy),
        'gastos': {
            'total': _num(gastado), 'cantidad': del_mes.count(), 'mes_anterior': _num(gastado_antes),
            'variacion': int((gastado - gastado_antes) * 100 / gastado_antes) if gastado_antes else None,
            'por_tipo': [{'tipo': t['deuda__tipo_deuda__nombre'], 'total': _num(t['total']), 'cant': t['cant'],
                          'porcentaje': int(t['total'] * 100 / gastado) if gastado else 0} for t in por_tipo],
            'evolucion': evolucion,
        },
        'deudas': {
            'pendientes': deudas.count(), 'total': _num(_total(deudas)),
            'vencidas': vencidas.count(), 'total_vencidas': _num(_total(vencidas)),
            'proximas': proximas.count(), 'total_proximas': _num(_total(proximas)),
            'lista_vencidas': [{**_deuda(d), 'consorcio': d.consorcio.name_consorcio} for d in vencidas.order_by('vencimiento')[:5]],
        },
        'contratos': {
            'vigentes': vigentes.count(),
            'saldo': _num(_total(Deuda.objects.filter(contrato__in=vigentes, factura__isnull=True))),
            'en_proceso': contratos.exclude(estado=ContratoProveedor.CANCELADO).filter(trabajo_terminado_en__isnull=True).count(),
            'terminados_mes': contratos.filter(trabajo_terminado_en__gte=desde, trabajo_terminado_en__lt=hasta).count(),
        },
        'reclamos': {
            'recibidos': recibidos.count(),
            'recibidos_prioridad': _por_prioridad(recibidos),
            'abiertos': _por_prioridad(reclamos.exclude(estado=Reclamo.RESUELTO)),
            'resueltos': len(resueltos),
            'horas_promedio': round(sum(horas) / len(horas), 1) if horas else None,
            'por_tipo': [{'tipo': t['tipo__nombre'], 'icono': t['tipo__icono'], 'prioridad': t['prioridad'], 'cant': t['n']}
                         for t in tipos_reclamo],
        },
        'reservas': {
            'cantidad': reservas.count(), 'importe': _num(_total(reservas, 'costo')),
            'por_espacio': [{'espacio': e['espacio__nombre'], 'cant': e['n'], 'total': _num(e['total'] or 0)} for e in por_espacio],
        },
        'participacion': {
            'votaciones_cerradas': len(cerradas),
            'votaciones_abiertas': votaciones.filter(fecha_limite__gt=ahora).count(),
            'participacion': sum(participacion) // len(participacion) if participacion else None,
            'reuniones': reuniones.count(),
            'reuniones_virtuales': reuniones.filter(modalidad=Reunion.VIRTUAL).count(),
        },
        'hechos': [{'id': h.pk, 'fecha': _fecha(h.fecha), 'categoria': h.get_categoria_display(),
                    'descripcion': h.descripcion, 'consorcio': h.consorcio.name_consorcio} for h in hechos],
    })


# ---------------------------------------------------------------------------
# Documentación: todos los archivos de los edificios en un solo lugar
# ---------------------------------------------------------------------------

CATEGORIAS_DOC = {
    'contrato': ('Contrato', 'bi-file-earmark-text'),
    'propuesta': ('Propuesta de proveedor', 'bi-briefcase'),
    'votacion': ('Votación', 'bi-check2-square'),
    'reunion': ('Reunión', 'bi-camera-video'),
    'comprobante': ('Comprobante de pago', 'bi-receipt'),
    DocumentoConsorcio.REGLAMENTO: ('Reglamento', 'bi-journal-text'),
    DocumentoConsorcio.ACTA: ('Acta de asamblea', 'bi-file-earmark-check'),
    DocumentoConsorcio.SEGURO: ('Seguro', 'bi-shield-check'),
    DocumentoConsorcio.PLANO: ('Plano', 'bi-rulers'),
    DocumentoConsorcio.CERTIFICADO: ('Certificado', 'bi-patch-check'),
    DocumentoConsorcio.OTRO: ('Otro documento', 'bi-folder2'),
}
PROPIOS = [c for c, _ in DocumentoConsorcio.CATEGORIAS]
EXTENSIONES_DOC = {'.pdf', '.doc', '.docx', '.xls', '.xlsx', '.csv', '.jpg', '.jpeg', '.png', '.webp'}


def _sin_tildes(texto):
    """Para buscar sin importar tildes ni mayúsculas."""
    return ''.join(c for c in unicodedata.normalize('NFD', texto.strip().lower()) if not unicodedata.combining(c))


def _doc(ident, categoria, nombre, titulo, consorcio, fecha, ruta, enlace=None, **extra):
    texto, icono = CATEGORIAS_DOC[categoria]
    return {
        'id': ident, 'categoria': categoria, 'categoria_texto': texto, 'icono': icono,
        'propio': categoria in PROPIOS, 'nombre': nombre, 'titulo': titulo,
        'consorcio': {'id': consorcio.pk, 'nombre': consorcio.name_consorcio},
        'fecha': _fecha(fecha.date() if hasattr(fecha, 'date') else fecha),
        'url': img_url(ruta), 'extension': os.path.splitext(nombre or ruta)[1].lower(), 'enlace': enlace, **extra,
    }


def _documentos(u, edificios):
    """Todos los archivos de los edificios: los propios y los que se subieron en otras secciones."""
    es_gestion = _rol_permitido(u, ASISTENTE)
    hoy = timezone.localdate()
    docs = []
    propios = DocumentoConsorcio.objects.filter(consorcio__in=edificios).select_related('consorcio', 'subido_por')
    if not es_gestion:
        propios = propios.filter(visible_propietarios=True)
    for d in propios:
        dias = (d.vencimiento - hoy).days if d.vencimiento else None
        docs.append(_doc(f'doc-{d.pk}', d.categoria, d.nombre_archivo, d.titulo, d.consorcio, d.subido_en, d.archivo,
                         pk=d.pk, vencimiento=_fecha(d.vencimiento), dias_para_vencer=dias,
                         visible_propietarios=d.visible_propietarios,
                         subido_por=d.subido_por.name_surname if d.subido_por else ''))
    for c in ContratoProveedor.objects.filter(consorcio__in=edificios).exclude(contrato_pdf__isnull=True).exclude(contrato_pdf='').select_related('consorcio', 'proveedor'):
        docs.append(_doc(f'contrato-{c.pk}', 'contrato', c.nombre_pdf, f'{c.descripcion} · {c.proveedor.name_surname}',
                         c.consorcio, c.fecha, c.contrato_pdf, f'/contratos/{c.pk}'))
    for v in VotacionContrato.objects.filter(votacion__consorcio__in=edificios, aceptacion=True).exclude(propuesta_pdf__isnull=True).exclude(propuesta_pdf='').select_related('votacion__consorcio', 'proveedor'):
        docs.append(_doc(f'propuesta-{v.pk}', 'propuesta', f'Propuesta de {v.proveedor.name_surname}.pdf',
                         v.votacion.detalle[:120], v.votacion.consorcio, v.votacion.fecha, v.propuesta_pdf,
                         f'/votaciones/{v.votacion_id}', ganadora=v.contratado))
    for d in DocVotacion.objects.filter(votacion__consorcio__in=edificios).select_related('votacion__consorcio'):
        docs.append(_doc(f'votacion-{d.pk}', 'votacion', d.nombre, d.votacion.detalle[:120], d.votacion.consorcio,
                         d.votacion.fecha, d.doc, f'/votaciones/{d.votacion_id}'))
    for d in DocReunion.objects.filter(reunion__consorcio__in=edificios).select_related('reunion__consorcio'):
        docs.append(_doc(f'reunion-{d.pk}', 'reunion', d.nombre, f'{d.get_tipo_display()} · {d.reunion.titulo}',
                         d.reunion.consorcio, d.subido_en, d.doc, f'/reuniones/{d.reunion_id}'))
    if es_gestion:
        for f in Factura.objects.filter(consorcio__in=edificios).exclude(archivo__isnull=True).exclude(archivo='').select_related('consorcio', 'deuda'):
            extension = os.path.splitext(f.archivo)[1].lower()
            docs.append(_doc(f'comprobante-{f.pk}', 'comprobante', f'Comprobante {f.nro_comprobante}{extension}',
                             f'{f.deuda.descripcion} · {f.proveedor}', f.consorcio, f.fecha, f.archivo,
                             f'/consorcios/{f.consorcio_id}/facturacion'))
    docs.sort(key=lambda d: (d['fecha'] or '', d['id']), reverse=True)
    return docs


@api_view(['GET', 'POST'])
def documentos(request):
    """GET ?consorcio=&categoria=&q=: los documentos de los edificios del usuario.
    POST (administración o asistente): sube un documento propio {consorcio, categoria, titulo, archivo, vencimiento?, visible_propietarios}."""
    u = request.user
    if not _rol_permitido(u, ASISTENTE, PROPIETARIO):
        return _error('No tenés acceso a la documentación de los edificios.', status=403)
    mis_consorcios = _consorcios_del_usuario(u).order_by('name_consorcio')
    puede_subir = _rol_permitido(u, ASISTENTE)

    if request.method == 'POST':
        if not puede_subir:
            return _error('Solo la administración y los asistentes suben documentos.', status=403)
        datos = request.data
        errores = []
        consorcio = mis_consorcios.filter(pk=datos.get('consorcio') or 0).first()
        if consorcio is None:
            errores.append('Elegí el edificio.')
        categoria = datos.get('categoria')
        if categoria not in PROPIOS:
            errores.append('Elegí el tipo de documento.')
        titulo = (datos.get('titulo') or '').strip()
        if not titulo:
            errores.append('Poné un título para el documento.')
        archivo = request.FILES.get('archivo')
        if archivo is None:
            errores.append('Elegí el archivo.')
        elif os.path.splitext(archivo.name)[1].lower() not in EXTENSIONES_DOC:
            errores.append('El archivo tiene que ser PDF, Word, Excel o una imagen.')
        elif archivo.size > 15 * 1024 * 1024:
            errores.append('El archivo pesa más de 15 MB.')
        vencimiento = None
        if datos.get('vencimiento'):
            vencimiento = _fecha_o_none(datos.get('vencimiento'))
            if vencimiento is None:
                errores.append('La fecha de vencimiento no es válida.')
        if errores:
            return _error(*errores)
        visible = str(datos.get('visible_propietarios', 'true')).lower() in ('1', 'true', 'si', 'on')
        doc = DocumentoConsorcio.objects.create(
            consorcio=consorcio, categoria=categoria, titulo=titulo[:150],
            archivo=_guardar_archivo(archivo, 'docs/consorcios'), nombre_archivo=os.path.basename(archivo.name)[:255],
            vencimiento=vencimiento, visible_propietarios=visible, subido_por=u,
        )
        _registrar_historial(consorcio, HistorialConsorcio.OTRO, f'Se subió el documento "{doc.titulo}".', u)
        return Response({'ok': True, 'mensaje': 'Documento subido.'}, status=201)

    p = request.query_params
    edificios = mis_consorcios.filter(pk=p['consorcio']) if p.get('consorcio') else mis_consorcios
    todos = _documentos(u, edificios)
    conteo = {}
    for d in todos:
        clave = 'edificio' if d['propio'] else d['categoria']
        conteo[clave] = conteo.get(clave, 0) + 1
    lista = todos
    categoria = p.get('categoria')
    if categoria == 'edificio':
        lista = [d for d in lista if d['propio']]
    elif categoria:
        lista = [d for d in lista if d['categoria'] == categoria]
    q = _sin_tildes(p.get('q') or '')
    if q:
        lista = [d for d in lista if q in _sin_tildes(f"{d['nombre']} {d['titulo']} {d['consorcio']['nombre']}")]
    por_vencer = sorted((d for d in todos if d.get('dias_para_vencer') is not None and d['dias_para_vencer'] <= 30),
                        key=lambda d: d['dias_para_vencer'])
    return Response({
        'documentos': lista,
        'cantidad': len(todos),
        'conteo': conteo,
        'por_vencer': por_vencer,
        'puede_subir': puede_subir,
        'mis_consorcios': [_consorcio(c) for c in mis_consorcios],
        'categorias_propias': [{'valor': c, 'texto': t, 'icono': CATEGORIAS_DOC[c][1]} for c, t in DocumentoConsorcio.CATEGORIAS],
    })


@api_view(['POST'])
def documento_accion(request, id_documento):
    """Administración o asistente: {accion: eliminar | visibilidad} sobre un documento propio del edificio."""
    u = request.user
    if not _rol_permitido(u, ASISTENTE):
        return _error('Solo la administración y los asistentes gestionan los documentos.', status=403)
    doc = DocumentoConsorcio.objects.filter(pk=id_documento, consorcio__in=_consorcios_del_usuario(u)).select_related('consorcio').first()
    if doc is None:
        return _error('No encontramos ese documento.', status=404)
    accion = request.data.get('accion')
    if accion == 'eliminar':
        ruta, titulo, consorcio = doc.archivo, doc.titulo, doc.consorcio
        doc.delete()
        try:
            default_storage.delete(ruta)
        except Exception:
            pass  # si el archivo ya no estaba, alcanza con borrar el registro
        _registrar_historial(consorcio, HistorialConsorcio.OTRO, f'Se eliminó el documento "{titulo}".', u)
        return Response({'ok': True, 'mensaje': 'Documento eliminado.'})
    if accion == 'visibilidad':
        doc.visible_propietarios = not doc.visible_propietarios
        doc.save(update_fields=['visible_propietarios'])
        texto = 'Ahora lo ven los propietarios.' if doc.visible_propietarios else 'Ahora solo lo ve la administración.'
        return Response({'ok': True, 'mensaje': texto})
    return _error('Acción no válida.')


# ---------------------------------------------------------------------------
# Mercado Pago (modo de prueba)
# ---------------------------------------------------------------------------

@api_view(['POST'])
def pago_mercadopago(request):
    """Crea el checkout de Mercado Pago para pagar una expensa desde la app de React.
    Si Mercado Pago no está configurado responde configurado=False y la pantalla simula el pago."""
    if not mercadopago.configurado():
        return Response({'configurado': False})
    u = request.user
    datos = request.data
    try:
        monto = Decimal(str(datos.get('monto', '')))
    except (InvalidOperation, ValueError):
        return _error('El importe no es válido.')
    if monto <= 0 or monto > Decimal('10000000'):
        return _error('El importe no es válido.')
    periodo = str(datos.get('periodo', ''))[:40]
    # Las expensas todavía son de demostración: el importe llega de la pantalla.
    # Cuando estén en la base, el importe se tiene que tomar de ahí y no del pedido.
    url = views._iniciar_pago_mp(request._request, u, f'Expensa {periodo}'.strip(), monto,
                                 f'expensa-{u.pk}-{periodo.replace(" ", "-").lower()}', '/app/expensas',
                                 # Desde la app mobile (token) la vuelta del checkout abre la app
                                 origen='app' if isinstance(request.successful_authenticator, api_auth.TokenConsora) else 'web')
    if not url:
        return _error('No se pudo conectar con Mercado Pago. Probá de nuevo en unos minutos.', status=502)
    return Response({'configurado': True, 'url': url})


@api_view(['GET', 'POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def webhook_mercadopago(request):
    """Aviso de Mercado Pago cuando cambia un pago. Se consulta el pago a la API (no se confía en el aviso)."""
    tipo = request.query_params.get('type') or request.query_params.get('topic') or request.data.get('type')
    id_pago = request.query_params.get('data.id') or (request.data.get('data') or {}).get('id')         or request.query_params.get('id')
    if tipo == 'payment' and id_pago and mercadopago.configurado():
        try:
            pago = mercadopago.consultar_pago(id_pago)
            logger.info('Mercado Pago: pago %s %s (%s)', pago['id'], pago['estado'], pago['referencia'])
            if pago['estado'] == 'approved':
                views._pago_mp_aprobado(request._request, pago)
        except (mercadopago.MercadoPagoError, ValueError):
            logger.warning('Mercado Pago: no se pudo consultar el pago %s', id_pago)
    return Response({'ok': True})

