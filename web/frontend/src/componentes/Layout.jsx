import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import { Link, NavLink, useLocation, useNavigate } from 'react-router-dom'
import { api, DJANGO } from '../api'
import { useSesion } from '../sesion'
import { useSondeoCambios } from '../sincronizar'
import { useTema } from '../tema'
import Avatar from './Avatar'
import Modal from './Modal'
import { PRIORIDAD, haceCuanto } from '../paginas/Reclamos'

const PaginaContext = createContext(null)

/** Cada página indica su título y subtítulo para la barra superior. */
export function useTitulo(titulo, subtitulo) {
  const { setTitulos } = useContext(PaginaContext)
  useEffect(() => { setTitulos({ titulo, subtitulo }) }, [titulo, subtitulo, setTitulos])
}

/** Avisos de éxito o error arriba del contenido (como los mensajes de Django). */
export function useAvisos() {
  return useContext(PaginaContext).avisar
}

/** Ítem del menú: las secciones ya hechas en React navegan dentro de la app; el resto abre la web en Django. */
/** [marcar]: si viene, decide solo él cuándo el ítem se ve activo (dos ítems que van a la misma página). */
function Item({ a, django, icono, children, activo, exacto, marcar }) {
  if (a) {
    return (
      <NavLink to={a} end={exacto || a === '/'} className={({ isActive }) => 'sidebar-link' + ((marcar ?? (isActive || activo)) ? ' active' : '')}>
        <i className={'bi ' + icono} /> {children}
      </NavLink>
    )
  }
  return (
    <a href={django ? DJANGO + django : '#'} className="sidebar-link">
      <i className={'bi ' + icono} /> {children}
    </a>
  )
}

const ICONO_AVISO = {
  reclamo: 'bi-megaphone', expensa: 'bi-receipt', pago: 'bi-cash-coin', cartelera: 'bi-pin-angle', votacion: 'bi-check2-square',
  reunion: 'bi-camera-video', reserva: 'bi-calendar-check', contrato: 'bi-file-earmark-text', chat: 'bi-chat-dots', sistema: 'bi-info-circle',
}

/** Ruta interna de un aviso: los links se guardan como /app/...; los que no son de la app se abren en Django. */
function rutaAviso(link) {
  if (!link) return null
  return link.startsWith('/app') ? (link.slice(4) || '/') : link
}

/**
 * Campana de la barra superior. Para todos: los avisos (expensas, cartelera, fondo de reserva, altas...).
 * Para la administración y los asistentes, además, los reclamos abiertos con el color de la prioridad más alta.
 */
function Campana({ conReclamos }) {
  const [datos, setDatos] = useState(null)
  const [avisos, setAvisos] = useState(null)
  const [pestana, setPestana] = useState('avisos')
  const [abierta, setAbierta] = useState(false)
  const [urgente, setUrgente] = useState(null)
  const { pathname } = useLocation()
  const navegar = useNavigate()

  useEffect(() => {
    const cargar = () => {
      api.get('/avisos/').then(setAvisos).catch(() => {})
      if (!conReclamos) return
      api.get('/notificaciones/').then(d => {
        setDatos(d)
        // Reclamo rojo nuevo (sin ver) que todavía no se avisó en esta sesión del navegador: aviso emergente
        const avisados = JSON.parse(sessionStorage.getItem('consora_urgentes') || '[]')
        const nuevo = d.ultimos.find(r => r.prioridad === 'alta' && !r.visto && !avisados.includes(r.id))
        if (nuevo) {
          sessionStorage.setItem('consora_urgentes', JSON.stringify([...avisados, nuevo.id]))
          setUrgente(nuevo)
        }
      }).catch(() => {})
    }
    cargar()
    const t = setInterval(cargar, 30000)
    window.addEventListener('consora:notificaciones', cargar)
    return () => { clearInterval(t); window.removeEventListener('consora:notificaciones', cargar) }
  }, [pathname, conReclamos])
  useEffect(() => { setAbierta(false) }, [pathname])

  // En la bandeja ya se ve el reclamo: el aviso se cierra solo
  useEffect(() => { if (pathname === '/notificaciones') setUrgente(null) }, [pathname])

  const marcar = ids => api.post('/avisos/leidas/', ids ? { ids } : {}).then(() => api.get('/avisos/').then(setAvisos)).catch(() => {})
  const abrirAviso = a => {
    if (!a.leida) marcar([a.id])
    const ruta = rutaAviso(a.link)
    setAbierta(false)
    if (!ruta) return
    if (a.link.startsWith('/app')) navegar(ruta)
    else window.location.href = DJANGO + ruta
  }

  const reclamos = datos?.total || 0
  const sinLeer = avisos?.sin_leer || 0
  const total = reclamos + sinLeer
  const nivel = datos && ['alta', 'media', 'baja'].find(p => datos.conteo[p] > 0)
  const verReclamos = conReclamos && pestana === 'reclamos'
  return (
    <div className="position-relative">
      <button type="button" className="topbar-icon-btn campana" title="Notificaciones" onClick={() => setAbierta(a => !a)}>
        <i className="bi bi-bell-fill" />
        {total > 0 && <span className={'campana-badge ' + (nivel ? PRIORIDAD[nivel].clase : 'azul')}>{total > 99 ? '99+' : total}</span>}
      </button>
      {abierta && (
        <>
          <div className="campana-fondo" onClick={() => setAbierta(false)} />
          <div className="campana-menu">
            <div className="campana-head">
              <strong>Notificaciones</strong>
              {verReclamos ? (
                <div className="d-flex gap-1">
                  {['alta', 'media', 'baja'].map(p => (
                    <span key={p} className={'prioridad-pill ' + PRIORIDAD[p].clase}>{datos?.conteo[p] || 0}</span>
                  ))}
                </div>
              ) : sinLeer > 0 && (
                <button type="button" className="btn btn-link btn-sm p-0 text-decoration-none" onClick={() => marcar(null)}>Marcar todas como leídas</button>
              )}
            </div>
            {conReclamos && (
              <div className="campana-pestanas">
                <button type="button" className={pestana === 'avisos' ? 'activa' : ''} onClick={() => setPestana('avisos')}>
                  Avisos {sinLeer > 0 && <span>{sinLeer}</span>}</button>
                <button type="button" className={pestana === 'reclamos' ? 'activa' : ''} onClick={() => setPestana('reclamos')}>
                  Reclamos abiertos {reclamos > 0 && <span>{reclamos}</span>}</button>
              </div>
            )}
            {verReclamos ? (
              <>
                {datos?.ultimos.length ? datos.ultimos.map(r => (
                  <Link key={r.id} to="/notificaciones" className={'campana-item ' + PRIORIDAD[r.prioridad].clase}>
                    <i className={'bi ' + r.icono} />
                    <div className="min-w-0">
                      <div className="fw-semibold text-truncate">{r.tipo}{!r.visto && <span className="campana-nuevo" />}</div>
                      <small className="text-secondary d-block text-truncate">{r.usuario.nombre} · {r.consorcio} · {haceCuanto(r.creado)}</small>
                    </div>
                  </Link>
                )) : <p className="text-secondary small text-center py-4 mb-0">No hay reclamos abiertos.</p>}
                <Link to="/notificaciones" className="campana-todas">Ver todos los reclamos</Link>
              </>
            ) : (
              <div className="campana-lista">
                {avisos?.avisos.length ? avisos.avisos.slice(0, 12).map(a => (
                  <button type="button" key={a.id} className={'campana-aviso' + (a.leida ? '' : ' sin-leer')} onClick={() => abrirAviso(a)}>
                    <i className={'bi ' + (ICONO_AVISO[a.tipo] || 'bi-bell')} />
                    <div className="min-w-0 text-start">
                      <div className="fw-semibold text-truncate">{a.titulo}{!a.leida && <span className="campana-nuevo" />}</div>
                      {a.texto && <small className="text-secondary d-block campana-texto">{a.texto}</small>}
                      <small className="text-secondary d-block">{a.consorcio ? `${a.consorcio} · ` : ''}{haceCuanto(a.fecha)}</small>
                    </div>
                  </button>
                )) : <p className="text-secondary small text-center py-4 mb-0">No tenés avisos.</p>}
              </div>
            )}
          </div>
        </>
      )}
      {urgente && (
        <div className="aviso-urgente" role="alert">
          <div className="aviso-urgente-icono"><i className={'bi ' + urgente.icono} /></div>
          <div className="flex-grow-1 min-w-0">
            <div className="aviso-urgente-titulo"><i className="bi bi-exclamation-octagon-fill me-1" />Reclamo urgente</div>
            <div className="fw-semibold">{urgente.tipo}</div>
            <small className="d-block text-secondary">
              {urgente.usuario.nombre} · {urgente.consorcio}{urgente.unidad && `, ${urgente.unidad}`}{urgente.ubicacion && ` · ${urgente.ubicacion}`}
            </small>
            <Link to="/notificaciones" className="btn btn-sm btn-danger mt-2">Ver reclamo</Link>
          </div>
          <button type="button" className="btn-close" aria-label="Cerrar" onClick={() => setUrgente(null)} />
        </div>
      )}
    </div>
  )
}

function Grupo({ titulo, children }) {
  return (
    <div className="nav-group">
      <div className="nav-group-label">{titulo}</div>
      {children}
    </div>
  )
}

/** El administrador del sistema no gestiona edificios: altas, planes, consultas, Marketplace (solo para mirar) y chat. */
function MenuSistema() {
  const { pathname } = useLocation()
  return (
    <>
      <Grupo titulo="SISTEMA">
        <Item a="/" icono="bi-grid-1x2">Inicio</Item>
        <Item a="/solicitudes" icono="bi-person-check">Solicitudes de alta</Item>
        <Item a="/planes" icono="bi-tags">Planes y precios</Item>
        <Item a="/tipos-reclamo" icono="bi-exclamation-triangle">Tipos de reclamo</Item>
        <Item a="/consultas" icono="bi-chat-square-text">Consultas</Item>
        <Item a="/auditoria" icono="bi-shield-check">Auditoría</Item>
      </Grupo>
      <Grupo titulo="MARKETPLACE">
        <Item a="/marketplace" icono="bi-shop" exacto activo={pathname.startsWith('/marketplace/proveedor')}>Proveedores</Item>
        <Item a="/marketplace/administraciones" icono="bi-person-badge">Administraciones</Item>
        <Item a="/marketplace/consorcios" icono="bi-buildings" activo={pathname.startsWith('/marketplace/consorcios/')}>Edificios</Item>
      </Grupo>
      <Grupo titulo="COMUNICACIÓN">
        <Item a="/chat" icono="bi-chat-dots" activo={pathname.startsWith('/chat')}>Chat</Item>
      </Grupo>
    </>
  )
}

/** Rutas de la app que usa el administrador del sistema; las demás lo llevan al inicio. */
export const RUTAS_SISTEMA = ['/', '/solicitudes', '/planes', '/tipos-reclamo', '/auditoria', '/consultas', '/marketplace', '/chat', '/cuenta', '/manual']

function MenuAdmin() {
  const { pathname, search } = useLocation()
  const enUnidades = pathname === '/expensas' && search.includes('unidades')
  return (
    <>
      <Grupo titulo="MOVIMIENTOS">
        <Item a="/" icono="bi-grid-1x2">Dashboard</Item>
        <Item a="/resumen" icono="bi-file-earmark-bar-graph">Resumen</Item>
        <Item a="/historial" icono="bi-clock-history">Historial</Item>
      </Grupo>
      <Grupo titulo="PROVEEDORES">
        <Item a="/marketplace" icono="bi-shop" exacto activo={pathname.startsWith('/marketplace/proveedor')}>Marketplace</Item>
        <Item a="/contratos" icono="bi-file-earmark-text">Contratos y cuotas</Item>
        <Item a="/trabajos" icono="bi-clipboard-check">Trabajos en proceso y terminados</Item>
        <Item a="/facturas" icono="bi-receipt">Facturas procesadas</Item>
      </Grupo>
      <Grupo titulo="CONSORCIOS">
        <Item a="/consorcios" icono="bi-buildings" activo={pathname.startsWith('/consorcios')}>Edificios</Item>
        <Item a="/expensas" icono="bi-cash-coin" marcar={pathname === '/expensas' && !enUnidades}>Expensas y cobranza</Item>
        {/* Los propietarios de cada unidad se invitan y se cambian en el padrón de unidades de Expensas */}
        <Item a="/expensas?unidades=1" icono="bi-people" marcar={enUnidades}>Propietarios y residentes</Item>
        <Item a="/documentacion" icono="bi-folder2-open">Documentación</Item>
        <Item a="/agenda" icono="bi-calendar-event">Actividades</Item>
        <Item a="/reservas" icono="bi-calendar2-check">Reservas</Item>
        <Item a="/votaciones" icono="bi-check2-square" activo={pathname.startsWith('/votaciones')}>Votaciones</Item>
        <Item a="/reuniones" icono="bi-camera-video" activo={pathname.startsWith('/reuniones')}>Reuniones</Item>
        <Item a="/marketplace/consorcios" icono="bi-shop">Marketplace</Item>
        <Item a="/administracion" icono="bi-arrow-repeat">Contratos de administración</Item>
      </Grupo>
      <Grupo titulo="EQUIPO">
        <Item a="/asistentes" icono="bi-person-badge">Asistentes</Item>
      </Grupo>
      <Grupo titulo="COMUNICACIÓN">
        <Item a="/chat" icono="bi-chat-dots" activo={pathname.startsWith('/chat')}>Chat</Item>
        <Item a="/cartelera" icono="bi-pin-angle">Cartelera</Item>
        <Item a="/notificaciones" icono="bi-bell">Notificaciones</Item>
        <Item a="/consultas" icono="bi-question-circle">Consultas a CONSORA</Item>
      </Grupo>
    </>
  )
}

function MenuRoles({ usuario }) {
  const { pathname } = useLocation()
  const titulo = usuario.es_asistente ? 'MI TRABAJO' : usuario.es_proveedor ? 'MI EMPRESA' : 'MI CONSORCIO'
  return (
    <Grupo titulo={titulo}>
      <Item a="/" icono="bi-house">Inicio</Item>
      {usuario.es_asistente && <Item a="/consorcios" icono="bi-buildings" activo={pathname.startsWith('/consorcios')}>Edificios habilitados</Item>}
      {usuario.es_propietario && <Item a="/consorcios" icono="bi-building" activo={pathname.startsWith('/consorcios')}>Mi edificio</Item>}
      {(usuario.es_propietario || usuario.es_asistente) && <Item a="/expensas" icono="bi-cash-coin">{usuario.es_asistente ? 'Expensas y cobranza' : 'Expensas'}</Item>}
      {(usuario.es_propietario || usuario.es_asistente) && <Item a="/reservas" icono="bi-calendar2-check">Reservas</Item>}
      {usuario.es_propietario && <Item a="/reclamos" icono="bi-megaphone">Reclamos</Item>}
      {usuario.es_asistente && <Item a="/notificaciones" icono="bi-bell">Reclamos de vecinos</Item>}
      {usuario.es_asistente && <Item a="/resumen" icono="bi-file-earmark-bar-graph">Resumen del mes</Item>}
      {(usuario.es_propietario || usuario.es_asistente) && <Item a="/documentacion" icono="bi-folder2-open">Documentación</Item>}
      {!usuario.es_proveedor && (
        <>
          <Item a="/votaciones" icono="bi-check2-square" activo={pathname.startsWith('/votaciones')}>Votaciones</Item>
          {usuario.es_propietario && <Item a="/administracion" icono="bi-arrow-repeat">Administración del edificio</Item>}
          <Item a="/agenda" icono="bi-calendar-event">Agenda</Item>
          <Item a="/historial" icono="bi-clock-history">Historial {usuario.es_propietario ? 'del edificio' : 'de los edificios'}</Item>
        </>
      )}
      <Item a="/reuniones" icono="bi-camera-video" activo={pathname.startsWith('/reuniones')}>Reuniones</Item>
      <Item a="/contratos" icono="bi-file-earmark-text">{usuario.es_proveedor ? 'Mis contratos' : 'Contratos'}</Item>
      {usuario.es_proveedor && (
        <>
          <Item a="/trabajos" icono="bi-clipboard-check">Mis trabajos</Item>
          <Item a={`/marketplace/proveedor/${usuario.id}`} icono="bi-person-badge">Mi perfil del Marketplace</Item>
        </>
      )}
    </Grupo>
  )
}

function MenuComunicacion({ usuario }) {
  const { pathname } = useLocation()
  return (
    <Grupo titulo="COMUNICACIÓN">
      <Item a="/chat" icono="bi-chat-dots" activo={pathname.startsWith('/chat')}>Chat</Item>
      {!usuario.es_proveedor && <Item a="/cartelera" icono="bi-pin-angle">Cartelera</Item>}
      {/* El Marketplace de proveedores es para la administración, sus asistentes y los proveedores, no para los propietarios */}
      {!usuario.es_propietario && <Item a="/marketplace" icono="bi-shop" activo={pathname.startsWith('/marketplace')}>Marketplace</Item>}
      <Item a="/consultas" icono="bi-question-circle">Consultas a CONSORA</Item>
    </Grupo>
  )
}

/** Después de entrar con Google, a la administración sin Meet vinculado: usar esa misma cuenta para las reuniones. */
function SugerirMeet({ cuenta }) {
  const [abierto, setAbierto] = useState(true)
  const cerrar = useCallback(() => setAbierto(false), [])
  return (
    <Modal titulo="Reuniones con Google Meet" abierto={abierto} onCerrar={cerrar} pie={
      <>
        <button type="button" className="btn btn-outline-secondary btn-sm" onClick={cerrar}>Ahora no</button>
        <a className="btn btn-primary btn-sm" href={`${DJANGO}/google/conectar/?volver=app&cuenta=${encodeURIComponent(cuenta)}`}>
          <i className="bi bi-google me-1" /> Vincular
        </a>
      </>
    }>
      <div className="text-center mb-3"><img src="/static/img/google_meet.svg" alt="" style={{ width: 56 }} /></div>
      <p className="mb-2">¿Querés usar esta cuenta de Google (<strong>{cuenta}</strong>) para crear las reuniones virtuales?</p>
      <p className="small text-secondary mb-0">Cada reunión virtual que crees vos o tus asistentes se va a agendar en su Google Calendar con su link de Meet. Google te va a pedir permiso para el calendario. Lo podés cambiar cuando quieras desde Mi cuenta.</p>
    </Modal>
  )
}

/** Aviso cuando Google no responde: Meet y Calendar pueden fallar, el resto funciona normal. */
function AvisoGoogle() {
  const [cerrado, setCerrado] = useState(() => sessionStorage.getItem('aviso-google-cerrado') === '1')
  if (cerrado) return null
  return (
    <div className="aviso-google" role="status">
      <i className="bi bi-exclamation-triangle-fill" />
      <div className="flex-grow-1">
        <strong>Google está funcionando mal en este momento</strong>
        <span>Crear reuniones de Google Meet y sincronizar con Google Calendar puede no funcionar correctamente.
          Todas las demás funciones de CONSORA (consorcios, facturas, votaciones, chat, reservas…) andan con normalidad.</span>
      </div>
      <button type="button" className="btn-close" title="Cerrar" onClick={() => { sessionStorage.setItem('aviso-google-cerrado', '1'); setCerrado(true) }} />
    </div>
  )
}

export default function Layout({ children }) {
  const { usuario, salir } = useSesion()
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const [titulos, setTitulos] = useState({ titulo: '', subtitulo: '' })
  const [avisos, setAvisos] = useState([])
  const [menuAbierto, setMenuAbierto] = useState(false)
  // Sincronización en vivo de todas las pantallas
  useSondeoCambios(!!usuario)
  const [tema, alternarTema] = useTema()

  const avisar = useCallback((texto, tipo = 'success') => {
    const id = Date.now() + Math.random()
    // Con una ventana abierta, el aviso se muestra dentro de ella y no detrás, en la página
    const enVentana = !!document.querySelector('.modal.d-block .modal-avisos')
    setAvisos(a => [...a, { id, texto, tipo, enVentana }])
    setTimeout(() => setAvisos(a => a.filter(x => x.id !== id)), 6000)
  }, [])

  const dibujarAviso = a => (
    <div key={a.id} className={`alert alert-${a.tipo === 'error' ? 'danger' : a.tipo} alert-dismissible py-2`} role="alert">
      {a.texto}
      <button type="button" className="btn-close py-2" onClick={() => setAvisos(x => x.filter(y => y.id !== a.id))} />
    </div>
  )
  const lugarVentana = typeof document !== 'undefined' ? document.querySelector('.modal.d-block .modal-avisos') : null
  const avisosVentana = lugarVentana ? avisos.filter(a => a.enVentana) : []
  const avisosPagina = avisos.filter(a => !avisosVentana.includes(a))
  // El aviso nuevo dentro de la ventana queda a la vista aunque se haya bajado en el formulario
  useEffect(() => {
    if (avisosVentana.length) document.querySelector('.modal.d-block .modal-avisos')?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
  }, [avisosVentana.length])

  // Avisos que dejó Django en la sesión (por ejemplo, al volver de vincular la cuenta de Google)
  useEffect(() => {
    api.get('/mensajes/').then(r => r.mensajes.forEach(m => avisar(m.texto, m.tipo))).catch(() => {})
  }, [avisar])

  // Al cambiar de página se cierra el menú (celular) y se vuelve arriba
  useEffect(() => { setMenuAbierto(false); window.scrollTo(0, 0) }, [pathname])
  useEffect(() => {
    document.body.classList.toggle('menu-abierto', menuAbierto)
    return () => document.body.classList.remove('menu-abierto')
  }, [menuAbierto])

  const cerrarSesion = async () => {
    await salir()
    navigate('/login')
  }

  return (
    <PaginaContext.Provider value={{ setTitulos, avisar }}>
      <div className="admin-shell">
        <aside className={'admin-sidebar' + (menuAbierto ? ' open' : '')}>
          <Link to="/" className="sidebar-brand">
            <img src="/static/img/logo.png" alt="Consora" />
            <span>Consora</span>
          </Link>
          <nav className="sidebar-nav">
            {usuario.es_sistema ? <MenuSistema /> : usuario.es_admin ? <MenuAdmin /> : <><MenuRoles usuario={usuario} /><MenuComunicacion usuario={usuario} /></>}
            <Grupo titulo="CUENTA">
              <Item a="/cuenta" icono="bi-person-circle">Mi cuenta</Item>
              <Item a="/manual" icono="bi-book">Manual de usuario</Item>
              <button type="button" className="sidebar-link border-0 bg-transparent w-100 text-start" onClick={cerrarSesion}>
                <i className="bi bi-box-arrow-left" /> Cerrar sesión
              </button>
            </Grupo>
          </nav>
          <div className="sidebar-footer">© 2026 Consora</div>
        </aside>
        {menuAbierto && <div className="app-sidebar-fondo" onClick={() => setMenuAbierto(false)} />}

        <div className="admin-main">
          <header className="admin-topbar">
            <button type="button" className="sidebar-toggle" onClick={() => setMenuAbierto(a => !a)}>
              <i className="bi bi-list" />
            </button>
            <div className="topbar-title flex-grow-1">
              <h4>{titulos.titulo}</h4>
              <small>{titulos.subtitulo}</small>
            </div>
            <button type="button" className="topbar-icon-btn tema-btn" onClick={alternarTema}
              title={tema === 'oscuro' ? 'Pasar al modo claro' : 'Pasar al modo oscuro'} aria-label="Cambiar el tema">
              <i className={tema === 'oscuro' ? 'bi bi-sun-fill' : 'bi bi-moon-stars-fill'} />
            </button>
            <Campana conReclamos={usuario.es_admin || usuario.es_asistente} />
            <Link to="/chat" className="topbar-icon-btn" title="Chat">
              <i className="bi bi-chat-dots-fill" />
            </Link>
            <Link to="/cuenta" className="user-chip text-decoration-none text-reset">
              <Avatar img={usuario.img} iniciales={usuario.iniciales} clase="user-avatar" />
              <div className="d-none d-md-block">
                <div style={{ fontWeight: 600, fontSize: '0.88rem' }}>{usuario.nombre}</div>
                <small className="text-secondary">{usuario.mail}</small>
              </div>
            </Link>
          </header>

          <main className="admin-content">
            {usuario.google_caido && <AvisoGoogle />}
            {usuario.sugerir_meet && <SugerirMeet cuenta={usuario.sugerir_meet} />}
            {avisosPagina.length > 0 && <div className="page-messages">{avisosPagina.map(dibujarAviso)}</div>}
            {lugarVentana && avisosVentana.length > 0 && createPortal(avisosVentana.map(dibujarAviso), lugarVentana)}
            {children}
          </main>
        </div>
      </div>
    </PaginaContext.Provider>
  )
}
