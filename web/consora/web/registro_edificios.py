"""Alta de edificios pedida por sus vecinos (tablas solicitud_edificio, unidad_solicitada e invitacion_propietario).

1. Un vecino completa /registro/edificio/ con los datos del edificio y un mail por unidad (sin repetir unidades
   ni mails) y la cuenta del consorcio donde se pagan las expensas. Queda una solicitud pendiente y se avisa al administrador del sistema.
2. El administrador del sistema la revisa en /app/solicitudes (pestaña Edificios).
   - Si la aprueba, se crean el consorcio y sus unidades (coeficientes iguales, que la administración ajusta después)
     y a cada mail le llega un enlace para crear su cuenta en su unidad. Si el edificio no tiene administración en
     CONSORA, se publica en el Marketplace de edificios que buscan administración.
   - Si la rechaza, le llega un mail al vecino con el motivo para que lo intente de nuevo.
3. Cada propietario crea su cuenta en /registro/propietario/<token>/ eligiendo su unidad.
"""
import re
import secrets
from datetime import timedelta
from decimal import ROUND_DOWN, Decimal

from django.contrib.auth.hashers import make_password
from django.db import transaction
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from . import avisos
from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import expensas as exp
from .models import (
    BusquedaAdministracion, Consorcio, EstadoCuenta, InvitacionPropietario, PropietarioConsorcio, Rol,
    SolicitudEdificio, UnidadFuncional, UnidadSolicitada, Usuario,
)
from .registro import ADMINISTRADOR, MAIL_OK, _es_sistema, _mail, _sistema
from .views import PROPIETARIO, iniciar_sesion

VALIDEZ_INVITACION = timedelta(days=30)
MAX_UNIDADES = 400
TIPOS = dict(UnidadFuncional.TIPOS)


def clave_unidad(nombre):
    """«4° B», «4 b» y «4ºB» son la misma unidad."""
    return re.sub(r'[\s°º.\-_/]', '', nombre.lower())


def clave_direccion(texto):
    return re.sub(r'[^a-z0-9]', '', texto.lower().replace('av.', 'avenida').replace('av ', 'avenida'))


def _unidades_del_form(post):
    nombres, tipos, mails = post.getlist('unidad_nombre'), post.getlist('unidad_tipo'), post.getlist('unidad_mail')
    filas = []
    for i, nombre in enumerate(nombres):
        nombre = ' '.join(nombre.split())[:30]
        mail = (mails[i] if i < len(mails) else '').strip().lower()[:150]
        tipo = tipos[i] if i < len(tipos) and tipos[i] in TIPOS else UnidadFuncional.DEPARTAMENTO
        if nombre or mail:
            filas.append({'nombre': nombre, 'tipo': tipo, 'mail': mail})
    return filas


def _validar(d, filas):
    errores = []
    if len((d.get('nombre') or '').strip()) < 3:
        errores.append('Escribí el nombre del edificio (por ejemplo, «Edificio Las Acacias»).')
    if len((d.get('direccion') or '').strip()) < 5:
        errores.append('Escribí la dirección con calle y número.')
    if len((d.get('localidad') or '').strip()) < 3:
        errores.append('Escribí la localidad o el barrio.')
    for campo, texto, minimo, maximo in (('personas', 'la cantidad de personas que viven', 1, 5000),
                                         ('pisos', 'la cantidad de pisos', 1, 200), ('antiguedad', 'la antigüedad', 0, 300)):
        valor = (d.get(campo) or '').strip()
        if not valor and campo != 'personas':
            continue
        if not valor.isdigit() or not minimo <= int(valor) <= maximo:
            errores.append(f'Revisá {texto}.')
    errores += exp.validar_cuenta(d.get('cuenta_banco'), d.get('cuenta_titular'), d.get('cuit'),
                                  d.get('cuenta_cbu'), d.get('cuenta_alias'))[1]
    mail_admin = (d.get('mail_administracion') or '').strip()
    if mail_admin and not MAIL_OK.match(mail_admin):
        errores.append('El mail de la administración no es válido.')
    if len((d.get('solicitante_nombre') or '').strip()) < 3:
        errores.append('Escribí tu nombre completo.')
    if not MAIL_OK.match((d.get('solicitante_mail') or '').strip()):
        errores.append('Tu email no es válido.')
    if len(re.sub(r'\D', '', d.get('solicitante_telefono') or '')) < 8:
        errores.append('Escribí un teléfono de contacto con código de área.')
    if d.get('terminos') not in ('1', 'on'):
        errores.append('Tenés que aceptar los términos y condiciones y la política de privacidad.')

    # Unidades: al menos dos, sin nombres ni mails repetidos, un mail válido por unidad
    if len(filas) < 2:
        errores.append('Cargá al menos dos unidades con el mail de su propietario.')
    elif len(filas) > MAX_UNIDADES:
        errores.append(f'Se pueden cargar hasta {MAX_UNIDADES} unidades por solicitud.')
    vistos, mails = {}, {}
    for f in filas:
        if not f['nombre']:
            errores.append(f'Falta el nombre de la unidad del mail {f["mail"]}.')
            continue
        clave = clave_unidad(f['nombre'])
        if clave in vistos:
            errores.append(f'La unidad «{f["nombre"]}» está repetida (ya cargaste «{vistos[clave]}»).')
        vistos[clave] = f['nombre']
        if not MAIL_OK.match(f['mail']):
            errores.append(f'Revisá el mail de la unidad {f["nombre"]}.')
        elif f['mail'] in mails:
            errores.append(f'El mail {f["mail"]} está en dos unidades ({mails[f["mail"]]} y {f["nombre"]}): va uno por unidad.')
        else:
            mails[f['mail']] = f['nombre']
    mi_unidad = clave_unidad(d.get('solicitante_unidad') or '')
    if filas and not errores:
        mia = next((f for f in filas if clave_unidad(f['nombre']) == mi_unidad), None)
        if mia is None:
            errores.append('Elegí tu unidad entre las que cargaste.')
        elif mia['mail'] != (d.get('solicitante_mail') or '').strip().lower():
            errores.append(f'En tu unidad ({mia["nombre"]}) poné tu propio email.')
    if not errores:
        direccion = clave_direccion(f"{d.get('direccion')}")
        if any(clave_direccion(c.direccion.split(',')[0]) == direccion for c in Consorcio.objects.only('direccion')):
            errores.append('Ese edificio ya está en CONSORA. Pedile a la administración que te dé de alta.')
        elif any(clave_direccion(s.direccion) == direccion for s in SolicitudEdificio.objects.filter(estado=SolicitudEdificio.PENDIENTE)):
            errores.append('Ya hay una solicitud en revisión para esa dirección. Te avisamos por mail cuando la revisemos.')
    return errores


# ---------- 1. Solicitud ----------

@require_http_methods(['GET', 'POST'])
def solicitar(request):
    if request.method == 'GET':
        return render(request, 'registro/edificio.html', {'filas': [], 'tipos': UnidadFuncional.TIPOS})
    d = request.POST
    filas = _unidades_del_form(d)
    errores = _validar(d, filas)
    if errores:
        return render(request, 'registro/edificio.html', {'errores': errores, 'datos': d, 'filas': filas, 'tipos': UnidadFuncional.TIPOS})
    num = lambda c: int(d[c]) if (d.get(c) or '').strip().isdigit() else None   # noqa: E731
    cuenta, _ = exp.validar_cuenta(d.get('cuenta_banco'), d.get('cuenta_titular'), d.get('cuit'),
                                   d.get('cuenta_cbu'), d.get('cuenta_alias'))
    with transaction.atomic():
        s = SolicitudEdificio.objects.create(
            nombre=' '.join(d['nombre'].split())[:150], direccion=' '.join(d['direccion'].split())[:255],
            localidad=' '.join(d['localidad'].split())[:120], pisos=num('pisos'), personas=num('personas'),
            antiguedad=num('antiguedad'), cuit=cuenta['cuit'],
            cuenta_banco=cuenta['banco'], cuenta_titular=cuenta['titular'], cuenta_cbu=cuenta['cbu'], cuenta_alias=cuenta['alias'],
            mail_administracion=(d.get('mail_administracion') or '').strip().lower() or None,
            comentarios=(d.get('comentarios') or '').strip()[:2000] or None,
            solicitante_nombre=' '.join(d['solicitante_nombre'].split())[:150],
            solicitante_mail=d['solicitante_mail'].strip().lower(), solicitante_telefono=d['solicitante_telefono'].strip()[:30],
            solicitante_unidad=next(f['nombre'] for f in filas if clave_unidad(f['nombre']) == clave_unidad(d['solicitante_unidad'])),
            acepto_terminos_en=timezone.now())
        UnidadSolicitada.objects.bulk_create([UnidadSolicitada(solicitud=s, **f) for f in filas])
    for admin in _sistema():
        exp.notificar(admin, 'Nueva solicitud de edificio', f'{s.nombre} · {len(filas)} unidades. Revisá los datos.',
                      tipo='sistema', link='/app/solicitudes?tipo=edificios')
        _mail(admin.mail, 'CONSORA · Nueva solicitud de edificio',
              f'{s.solicitante_nombre} pidió el alta de {s.nombre} ({s.direccion}, {s.localidad}), {len(filas)} unidades.\n\n'
              f'Revisala en {avisos.enlace(request, "/app/solicitudes?tipo=edificios")}')
    _mail(s.solicitante_mail, 'CONSORA · Recibimos la solicitud de tu edificio',
          f'Hola, {s.solicitante_nombre.split()[0]}:\n\nRecibimos la solicitud de alta de {s.nombre} con {len(filas)} unidades. '
          'La vamos a revisar y te avisamos por este medio. Si se aprueba, a cada propietario le llega un enlace para crear su cuenta.\n\n'
          'El equipo de CONSORA')
    return render(request, 'registro/edificio.html', {'enviada': s, 'cantidad': len(filas)})


# ---------- 2. Revisión del administrador del sistema ----------

def _solicitud(s):
    unidades = list(s.unidades.all())
    invitaciones = list(InvitacionPropietario.objects.filter(consorcio_id=s.consorcio_id)) if s.consorcio_id else []
    return {
        'id': s.pk, 'nombre': s.nombre, 'direccion': s.direccion, 'localidad': s.localidad, 'pisos': s.pisos,
        'personas': s.personas, 'antiguedad': s.antiguedad, 'cuit': s.cuit, 'mail_administracion': s.mail_administracion,
        'cuenta': {'banco': s.cuenta_banco, 'titular': s.cuenta_titular, 'cbu': s.cuenta_cbu, 'alias': s.cuenta_alias}
        if s.cuenta_cbu else None,
        'comentarios': s.comentarios, 'solicitante': {'nombre': s.solicitante_nombre, 'mail': s.solicitante_mail,
                                                       'telefono': s.solicitante_telefono, 'unidad': s.solicitante_unidad},
        'unidades': [{'nombre': u.nombre, 'tipo': TIPOS[u.tipo], 'mail': u.mail} for u in unidades],
        'estado': s.estado, 'estado_texto': s.get_estado_display(), 'motivo_rechazo': s.motivo_rechazo,
        'creada_en': timezone.localtime(s.creada_en).isoformat(),
        'revisada_en': timezone.localtime(s.revisada_en).isoformat() if s.revisada_en else None,
        'revisada_por': s.revisada_por.name_surname if s.revisada_por else None,
        'administracion': (s.consorcio.representante.name_surname if s.consorcio and s.consorcio.representante_id else None),
        'cuentas_creadas': sum(1 for i in invitaciones if i.estado == InvitacionPropietario.ACEPTADA),
        'invitaciones': len(invitaciones),
    }


@api_view(['GET'])
def solicitudes(request):
    if not _es_sistema(request.user):
        return Response({'errores': ['Solo el administrador del sistema revisa las solicitudes.']}, status=403)
    todas = list(SolicitudEdificio.objects.select_related('revisada_por', 'consorcio__representante').prefetch_related('unidades')[:200])
    admins = Usuario.objects.filter(rol__rol=ADMINISTRADOR, estado_cuenta__estado='Activa').select_related('administrador').order_by('name_surname')
    return Response({
        'solicitudes': [_solicitud(s) for s in todas],
        'pendientes': sum(1 for s in todas if s.estado == SolicitudEdificio.PENDIENTE),
        'administraciones': [{'id': a.pk, 'nombre': a.name_surname, 'mail': a.mail,
                              'matricula': getattr(getattr(a, 'administrador', None), 'matricula', None)} for a in admins],
    })


def _coeficientes(n):
    """Coeficientes iguales que suman exactamente 100 (la diferencia del redondeo va a la primera unidad)."""
    base = (Decimal(100) / n).quantize(Decimal('0.0001'), rounding=ROUND_DOWN)
    return [base + (Decimal(100) - base * n) if i == 0 else base for i in range(n)]


def _invitar(request, inv, consorcio):
    inv.token = secrets.token_urlsafe(32)
    inv.vence = timezone.now() + VALIDEZ_INVITACION
    inv.save(update_fields=['token', 'vence'])
    enlace = avisos.enlace(request, reverse('registro_propietario', args=[inv.token]))
    _mail(inv.mail, f'CONSORA · Creá tu cuenta de {consorcio.name_consorcio}',
          f'Hola:\n\n{consorcio.name_consorcio} ({consorcio.direccion}) ya está en CONSORA. Para ver tus expensas, la cartelera, '
          f'las votaciones y más, creá tu cuenta de la unidad {inv.unidad_funcional.nombre} en este enlace (vale {VALIDEZ_INVITACION.days} días):\n\n'
          f'{enlace}\n\nEl equipo de CONSORA')


def aprobar(request, s, revisor, admin=None):
    unidades = list(s.unidades.all())
    sin_invitar, sumados = [], 0
    with transaction.atomic():
        c = Consorcio.objects.create(
            representante=admin, name_consorcio=s.nombre, direccion=f'{s.direccion}, {s.localidad}',
            descripcion=f'{len(unidades)} unidades' + (f' · {s.pisos} pisos' if s.pisos else '') + f' · {s.personas} personas aprox.')
        if s.cuenta_cbu:
            exp.guardar_cuenta(c, {'banco': s.cuenta_banco, 'titular': s.cuenta_titular, 'cuit': s.cuit or '',
                                   'cbu': s.cuenta_cbu, 'alias': s.cuenta_alias})
        for u, coef in zip(unidades, _coeficientes(len(unidades))):
            uf = UnidadFuncional.objects.create(consorcio=c, nombre=u.nombre, tipo=u.tipo, coeficiente=coef)
            existente = Usuario.objects.filter(mail__iexact=u.mail).select_related('rol').first()
            if existente is None:
                inv = InvitacionPropietario.objects.create(consorcio=c, unidad_funcional=uf, mail=u.mail, vence=timezone.now())
                transaction.on_commit(lambda inv=inv: _invitar(request, inv, c))
            elif existente.rol.rol == PROPIETARIO:
                # Ya tiene cuenta: se le suma la unidad directamente
                PropietarioConsorcio.objects.create(usuario=existente, consorcio=c, unidad=uf.nombre, unidad_funcional=uf)
                exp.notificar(existente, f'Sumamos tu unidad de {c.name_consorcio}', f'Unidad {uf.nombre}.', tipo='sistema',
                              link='/app/consorcios', consorcio=c)
                sumados += 1
            else:
                sin_invitar.append(u.mail)
        if admin is None:
            BusquedaAdministracion.objects.create(
                nombre=s.nombre, direccion=f'{s.direccion}, {s.localidad}', zona=s.localidad,
                resumen=f'Edificio de {len(unidades)} unidades dado de alta por sus vecinos. Busca administración.',
                unidades=len(unidades), pisos=s.pisos, antiguedad=s.antiguedad, contacto='Vecinos del edificio',
                consorcio=c, tema=BusquedaAdministracion.TEMAS[c.pk % len(BusquedaAdministracion.TEMAS)])
        s.estado, s.revisada_por, s.revisada_en, s.consorcio = SolicitudEdificio.APROBADA, revisor, timezone.now(), c
        s.save(update_fields=['estado', 'revisada_por', 'revisada_en', 'consorcio'])
    if admin is not None:
        exp.notificar(admin, f'Se sumó {c.name_consorcio}', 'Revisá los coeficientes de las unidades antes de la primera liquidación.',
                      tipo='sistema', link='/app/consorcios', consorcio=c)
        _mail(admin.mail, f'CONSORA · {c.name_consorcio} ya está en tu cuenta',
              f'Los vecinos de {c.name_consorcio} ({c.direccion}) dieron de alta el edificio y quedó a tu cargo. '
              f'Se cargaron {len(unidades)} unidades con coeficientes iguales: revisalos antes de la primera liquidación.')
    _mail(s.solicitante_mail, 'CONSORA · Aprobamos el alta de tu edificio',
          f'Hola, {s.solicitante_nombre.split()[0]}:\n\nAprobamos el alta de {s.nombre}. A cada propietario le mandamos un enlace '
          f'para crear su cuenta, también a vos. '
          + ('El edificio quedó a cargo de ' + admin.name_surname + '.' if admin else
             'Como todavía no tiene administración en CONSORA, lo publicamos para que las administraciones se postulen.')
          + '\n\nEl equipo de CONSORA')
    return c, sin_invitar, sumados


@api_view(['POST'])
def revisar(request, id_solicitud):
    u = request.user
    if not _es_sistema(u):
        return Response({'errores': ['Solo el administrador del sistema revisa las solicitudes.']}, status=403)
    s = SolicitudEdificio.objects.filter(pk=id_solicitud).first()
    if s is None:
        return Response({'errores': ['No encontramos esa solicitud.']}, status=404)
    if s.estado != SolicitudEdificio.PENDIENTE:
        return Response({'errores': ['Esa solicitud ya fue revisada.']}, status=400)
    accion = request.data.get('accion')
    if accion == 'aprobar':
        admin = None
        if request.data.get('administracion'):
            admin = Usuario.objects.filter(pk=request.data.get('administracion'), rol__rol=ADMINISTRADOR).first()
            if admin is None:
                return Response({'errores': ['Esa administración no existe.']}, status=400)
        c, sin_invitar, sumados = aprobar(request, s, u, admin)
        texto = f'Creamos {c.name_consorcio} con {s.unidades.count()} unidades y mandamos los enlaces a los propietarios.'
        if sumados:
            texto += f' {sumados} ya tenían cuenta y se les sumó la unidad.'
        if sin_invitar:
            texto += f' No invitamos a {", ".join(sin_invitar)}: ese mail ya es de una cuenta que no es de propietario.'
        return Response({'ok': True, 'mensaje': texto})
    if accion == 'rechazar':
        motivo = (request.data.get('motivo') or '').strip()[:255]
        if not motivo:
            return Response({'errores': ['Escribí el motivo: se lo mandamos por mail para que pueda corregirlo.']}, status=400)
        s.estado, s.motivo_rechazo, s.revisada_por, s.revisada_en = SolicitudEdificio.RECHAZADA, motivo, u, timezone.now()
        s.save(update_fields=['estado', 'motivo_rechazo', 'revisada_por', 'revisada_en'])
        _mail(s.solicitante_mail, 'CONSORA · La solicitud de tu edificio no fue aceptada',
              f'Hola, {s.solicitante_nombre.split()[0]}:\n\nRevisamos la solicitud de alta de {s.nombre} y no pudimos aceptarla.\n\n'
              f'Motivo: {motivo}\n\nPodés corregir los datos y enviarla de nuevo desde {avisos.enlace(request, reverse("registro_edificio"))}\n\n'
              'El equipo de CONSORA')
        return Response({'ok': True, 'mensaje': f'Rechazaste la solicitud. Le avisamos a {s.solicitante_mail} por mail con el motivo.'})
    return Response({'errores': ['Acción no válida.']}, status=400)


# ---------- 3. Cada propietario crea su cuenta ----------

def _libres(c):
    return list(UnidadFuncional.objects.filter(consorcio=c, activa=True, ocupantes__isnull=True).order_by('id_unidad'))


@require_http_methods(['GET', 'POST'])
def crear_cuenta(request, token):
    inv = InvitacionPropietario.objects.filter(token=token).select_related('consorcio', 'unidad_funcional').first()
    if inv is None or inv.estado == InvitacionPropietario.ACEPTADA:
        return render(request, 'registro/propietario.html', {'invalido': 'Este enlace ya se usó o no es válido. Si ya creaste tu cuenta, ingresá con tu email y contraseña.'})
    if inv.vence < timezone.now():
        return render(request, 'registro/propietario.html', {'invalido': 'Este enlace venció. Pedile a quien dio de alta el edificio o a la administración que te mande uno nuevo.'})
    c, libres = inv.consorcio, _libres(inv.consorcio)
    errores, d = [], request.POST if request.method == 'POST' else {}
    if request.method == 'POST':
        nombre = ' '.join((d.get('nombre') or '').split())[:150]
        dni = re.sub(r'\D', '', d.get('dni') or '')
        telefono = (d.get('telefono') or '').strip()[:30]
        clave, clave2 = d.get('password') or '', d.get('password2') or ''
        unidad = next((u for u in libres if str(u.pk) == d.get('unidad')), None)
        if len(nombre) < 3:
            errores.append('Escribí tu nombre completo.')
        if not 7 <= len(dni) <= 9:
            errores.append('El DNI tiene que tener entre 7 y 9 números.')
        elif Usuario.objects.filter(dni=dni).exists():
            errores.append('Ya hay una cuenta con ese DNI. Si es tuya, ingresá con tu email y contraseña.')
        if unidad is None:
            errores.append('Elegí tu unidad. Si no aparece, es porque otra persona ya la registró: avisale a la administración.')
        if len(clave) < 8 or not re.search(r'[A-Za-z]', clave) or not re.search(r'\d', clave):
            errores.append('La contraseña tiene que tener al menos 8 caracteres, con letras y números.')
        elif clave != clave2:
            errores.append('Las contraseñas no coinciden.')
        if d.get('terminos') not in ('1', 'on'):
            errores.append('Tenés que aceptar los términos y condiciones y la política de privacidad.')
        if not errores and Usuario.objects.filter(mail__iexact=inv.mail).exists():
            errores.append('Ya hay una cuenta con este email. Ingresá con tu contraseña.')
        if not errores:
            with transaction.atomic():
                usuario = Usuario.objects.create(
                    name_surname=nombre, mail=inv.mail, password=make_password(clave), dni=dni, phone=telefono or None,
                    rol=Rol.objects.get(rol=PROPIETARIO), estado_cuenta=EstadoCuenta.objects.get(estado='Activa'))
                PropietarioConsorcio.objects.create(usuario=usuario, consorcio=c, unidad=unidad.nombre, unidad_funcional=unidad)
                inv.estado, inv.usuario, inv.token = InvitacionPropietario.ACEPTADA, usuario, None
                inv.save(update_fields=['estado', 'usuario', 'token'])
            exp.notificar(usuario, f'¡Bienvenido a {c.name_consorcio}!', f'Tu unidad: {unidad.nombre}.', tipo='sistema', link='/app/', consorcio=c)
            if c.representante_id:
                exp.notificar(c.representante, f'Nuevo vecino en {c.name_consorcio}', f'{nombre} · unidad {unidad.nombre}.',
                              tipo='sistema', link='/app/consorcios', consorcio=c)
            iniciar_sesion(request, usuario, False)
            return redirect('/app/')
    elegida = d.get('unidad') or (str(inv.unidad_funcional_id) if any(u.pk == inv.unidad_funcional_id for u in libres) else '')
    return render(request, 'registro/propietario.html', {'inv': inv, 'c': c, 'libres': libres, 'errores': errores,
                                                         'datos': d, 'elegida': elegida})
