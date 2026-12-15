import { useCallback, useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from '../api'
import { useAvisos, useTitulo } from '../componentes/Layout'
import Avatar from '../componentes/Avatar'
import Modal from '../componentes/Modal'
import { Cargando, ErrorCarga, Vacio } from '../componentes/Cargando'
import { useSesion } from '../sesion'
import SelectorEdificio from '../componentes/SelectorEdificio'
import { useSincronizar } from '../sincronizar'

/*
 * Reclamos y notificaciones.
 *  - Propietario/residente: cuenta qué está pasando eligiendo un tipo. No elige la prioridad:
 *    la define la tabla de tipos de reclamo (gas o electricidad = alta, mantenimiento = baja, etc.).
 *  - Administrador/asistente: bandeja dividida por prioridad (rojo, naranja y amarillo).
 */

export const PRIORIDAD = {
  alta: { nombre: 'Alta', clase: 'rojo', icono: 'bi-exclamation-octagon-fill' },
  media: { nombre: 'Media', clase: 'naranja', icono: 'bi-exclamation-triangle-fill' },
  baja: { nombre: 'Baja', clase: 'amarillo', icono: 'bi-info-circle-fill' },
}

const ESTADO = {
  pendiente: { clase: 'text-bg-light border', icono: 'bi-hourglass-split' },
  en_curso: { clase: 'text-bg-primary', icono: 'bi-tools' },
  resuelto: { clase: 'text-bg-success', icono: 'bi-check2-circle' },
}

export function haceCuanto(iso) {
  const min = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000))
  if (min < 1) return 'recién'
  if (min < 60) return `hace ${min} min`
  const h = Math.round(min / 60)
  if (h < 24) return `hace ${h} h`
  const d = Math.round(h / 24)
  return d === 1 ? 'ayer' : `hace ${d} días`
}

function EstadoPill({ r }) {
  const e = ESTADO[r.estado]
  return <span className={'badge rounded-pill ' + e.clase}><i className={'bi me-1 ' + e.icono} />{r.estado_nombre}</span>
}

export default function Reclamos() {
  const { usuario } = useSesion()
  return usuario.es_propietario ? <ReclamosPropietario /> : <BandejaReclamos />
}

/* ------------------------------------------------------------------ */
/* Propietario                                                         */
/* ------------------------------------------------------------------ */

function ReclamosPropietario() {
  useTitulo('Reclamos', 'Avisale al administrador lo que pasa en el edificio')
  const avisar = useAvisos()
  const [datos, setDatos] = useState(null)
  const [error, setError] = useState('')
  const [tipo, setTipo] = useState(null)
  const [ubicacion, setUbicacion] = useState('')
  const [descripcion, setDescripcion] = useState('')
  const [enviando, setEnviando] = useState(false)
  const formRef = useRef(null)

  // Al elegir un tipo, el formulario (debajo de Mis reclamos) queda a la vista
  useEffect(() => {
    if (tipo) formRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
  }, [tipo])

  const cargar = useCallback(() => api.get('/reclamos/').then(setDatos).catch(err => setError(err.message)), [])
  useEffect(() => { cargar() }, [cargar])
  useSincronizar(cargar)

  if (error) return <ErrorCarga error={error} />
  if (!datos) return <Cargando />

  const categorias = [...new Set(datos.tipos.map(t => t.categoria))]
  const elegido = datos.tipos.find(t => t.id === tipo)

  const enviar = async e => {
    e.preventDefault()
    setEnviando(true)
    try {
      const r = await api.post('/reclamos/', { consorcio: datos.consorcio.id, tipo, ubicacion, descripcion })
      avisar(r.mensaje)
      setTipo(null); setUbicacion(''); setDescripcion('')
      cargar()
    } catch (err) {
      err.errores.forEach(x => avisar(x, 'error'))
    } finally {
      setEnviando(false)
    }
  }

  return (
    <>
      <div className="page-header-row d-flex flex-wrap align-items-center justify-content-between gap-3">
        <div>
          <h2>Reclamos</h2>
          <p>Elegí qué está pasando en {datos.consorcio.nombre} y el administrador recibe el aviso al instante.</p>
        </div>
      </div>

      <div className="row g-4">
        <div className="col-lg-7">
          <div className="panel-card" style={{ height: 'auto' }}>
            <div className="panel-card-header"><h5 className="mb-0">¿Qué está pasando?</h5></div>
            {categorias.map(cat => (
              <div key={cat} className="mb-3">
                <div className="reclamo-cat">{cat}</div>
                <div className="reclamo-tipos">
                  {datos.tipos.filter(t => t.categoria === cat).map(t => (
                    <button type="button" key={t.id} className={'reclamo-tipo' + (t.id === tipo ? ' active' : '')} onClick={() => setTipo(t.id)}>
                      <i className={'bi ' + t.icono} />
                      <span>{t.nombre}</span>
                    </button>
                  ))}
                </div>
              </div>
            ))}

          </div>
        </div>

        <div className="col-lg-5">
          <div className="panel-card" style={{ height: 'auto' }}>
            <div className="panel-card-header"><h5 className="mb-0">Mis reclamos</h5></div>
            {datos.reclamos.length ? datos.reclamos.map(r => (
              <div key={r.id} className="mi-reclamo">
                <div className="d-flex align-items-start gap-2">
                  <div className="mi-reclamo-icono"><i className={'bi ' + r.icono} /></div>
                  <div className="flex-grow-1 min-w-0">
                    <div className="d-flex flex-wrap justify-content-between gap-2">
                      <strong>{r.tipo}</strong>
                      <EstadoPill r={r} />
                    </div>
                    <small className="text-secondary">{haceCuanto(r.creado)}{r.ubicacion && ` · ${r.ubicacion}`}</small>
                    <p className="small mb-0 mt-1">{r.descripcion}</p>
                    {r.respuesta && <div className="reclamo-respuesta"><i className="bi bi-reply me-1" />{r.respuesta}</div>}
                  </div>
                </div>
              </div>
            )) : <Vacio chico icono="bi-check2-circle" texto="No hiciste reclamos todavía." />}
          </div>

          {elegido && (
            <form ref={formRef} className="panel-card mt-4" style={{ height: 'auto' }} onSubmit={enviar} noValidate>
              <div className="panel-card-header d-flex align-items-center justify-content-between gap-2">
                <h5 className="mb-0"><i className={'bi me-2 ' + elegido.icono} />{elegido.nombre}</h5>
                <button type="button" className="btn-close" title="Elegir otro" onClick={() => setTipo(null)} />
              </div>
              <p className="small text-secondary mb-3"><i className="bi bi-info-circle me-1" />{elegido.descripcion}</p>
              <label className="form-label">¿Dónde? (opcional)</label>
              <input className="form-control mb-3" maxLength={80} value={ubicacion} onChange={e => setUbicacion(e.target.value)}
                placeholder="Ej.: palier del 3° piso, cochera, mi unidad" />
              <label className="form-label">Contá qué pasa</label>
              <textarea className="form-control mb-3" rows={4} maxLength={2000} value={descripcion}
                onChange={e => setDescripcion(e.target.value)} placeholder="Desde cuándo pasa, qué viste u oíste…" />
              <button type="submit" className="btn btn-primary w-100" disabled={enviando}>
                <i className="bi bi-send me-1" /> {enviando ? 'Enviando…' : 'Enviar aviso al administrador'}
              </button>
            </form>
          )}
        </div>
      </div>
    </>
  )
}

/* ------------------------------------------------------------------ */
/* Administrador / asistente                                           */
/* ------------------------------------------------------------------ */

function BandejaReclamos() {
  useTitulo('Notificaciones', 'Reclamos de los vecinos ordenados por prioridad')
  const avisar = useAvisos()
  const [params] = useSearchParams()
  const [datos, setDatos] = useState(null)
  const [error, setError] = useState('')
  // Desde la tarjeta de un edificio se llega con ?consorcio= (y a veces ?prioridad=)
  const [consorcio, setConsorcio] = useState(params.get('consorcio') || '')
  // Desde el mail de un reclamo urgente se llega con ?reclamo=: se muestra resaltado aunque ya esté resuelto
  const destacado = params.get('reclamo')
  const enfocado = useRef(false)
  const [estado, setEstado] = useState(destacado ? 'todos' : 'abiertos')
  const [prioridad, setPrioridad] = useState(PRIORIDAD[params.get('prioridad')] ? params.get('prioridad') : '')
  const [resolver, setResolver] = useState(null)
  const [respuesta, setRespuesta] = useState('')

  const cargar = useCallback(() => {
    const q = new URLSearchParams(Object.entries({ consorcio, estado, prioridad }).filter(([, v]) => v)).toString()
    return api.get('/reclamos/?' + q)
      .then(d => { setDatos(d); window.dispatchEvent(new Event('consora:notificaciones')) })
      .catch(err => setError(err.message))
  }, [consorcio, estado, prioridad])
  useEffect(() => { cargar() }, [cargar])
  useSincronizar(cargar)
  useEffect(() => {
    if (!datos || !destacado || enfocado.current) return
    const el = document.getElementById('reclamo-' + destacado)
    if (el) { enfocado.current = true; el.scrollIntoView({ behavior: 'smooth', block: 'center' }) }
  }, [datos, destacado])

  const accion = async (r, a, texto) => {
    try {
      const res = await api.post(`/reclamos/${r.id}/`, { accion: a, respuesta: texto })
      avisar(res.mensaje)
      setResolver(null); setRespuesta('')
      cargar()
      window.dispatchEvent(new Event('consora:notificaciones'))
    } catch (err) {
      err.errores.forEach(x => avisar(x, 'error'))
    }
  }

  if (error) return <ErrorCarga error={error} />
  if (!datos) return <Cargando />

  return (
    <>
      <div className="page-header-row d-flex flex-wrap align-items-center justify-content-between gap-3">
        <div>
          <h2>Notificaciones</h2>
          <p>Lo que reportan los vecinos. La prioridad sale del tipo de reclamo: primero lo urgente.</p>
        </div>
        {datos.consorcios.length > 1 && (
          <SelectorEdificio consorcios={datos.consorcios} valor={consorcio} onCambiar={v => setConsorcio(v)} vacio="Todos los edificios" flotante />
        )}
      </div>

      <div className="row g-3 mb-4">
        {Object.entries(PRIORIDAD).map(([clave, p]) => (
          <div className="col-12 col-md-4" key={clave}>
            <button type="button" className={`prioridad-card ${p.clase}${prioridad === clave ? ' active' : ''}`}
              onClick={() => { setPrioridad(x => (x === clave ? '' : clave)); setEstado('abiertos') }}>
              <i className={'bi ' + p.icono} />
              <div className="text-start">
                <div className="prioridad-num">{datos.conteo[clave]}</div>
                <div className="prioridad-txt">Prioridad {p.nombre.toLowerCase()}</div>
              </div>
            </button>
          </div>
        ))}
      </div>

      <div className="d-flex flex-wrap align-items-center gap-2 mb-3">
        {[['abiertos', 'Abiertos'], ['resueltos', `Resueltos (${datos.resueltos})`], ['todos', 'Todos']].map(([v, t]) => (
          <button type="button" key={v} className={'chip-filtro' + (estado === v ? ' active' : '')} onClick={() => setEstado(v)}>{t}</button>
        ))}
        {prioridad && (
          <button type="button" className="chip-filtro" onClick={() => setPrioridad('')}>
            Prioridad {PRIORIDAD[prioridad].nombre.toLowerCase()} <i className="bi bi-x" />
          </button>
        )}
        {datos.nuevos > 0 && <span className="small text-secondary ms-auto">{datos.nuevos} sin leer</span>}
      </div>

      {datos.reclamos.length ? (
        <div className="d-flex flex-column gap-3">
          {datos.reclamos.map(r => {
            const p = PRIORIDAD[r.prioridad]
            return (
              <div key={r.id} id={'reclamo-' + r.id} className={`reclamo-card ${p.clase}${r.estado === 'resuelto' ? ' resuelto' : ''}${String(r.id) === destacado ? ' destacado' : ''}`}>
                <div className="reclamo-icono"><i className={'bi ' + r.icono} /></div>
                <div className="flex-grow-1 min-w-0">
                  <div className="d-flex flex-wrap align-items-center gap-2 mb-1">
                    <span className={'prioridad-pill ' + p.clase}>{p.nombre}</span>
                    <strong>{r.tipo}</strong>
                    {!r.visto && <span className="badge text-bg-danger">Nuevo</span>}
                    <span className="ms-auto"><EstadoPill r={r} /></span>
                  </div>
                  <div className="d-flex flex-wrap align-items-center gap-2 small text-secondary mb-2">
                    <Avatar img={r.usuario.img} iniciales={r.usuario.iniciales} clase="sr-avatar chico" />
                    <span className="text-body fw-semibold">{r.usuario.nombre}</span>
                    <span>· {r.consorcio}{r.unidad && `, ${r.unidad}`}</span>
                    {r.ubicacion && <span>· <i className="bi bi-geo-alt" /> {r.ubicacion}</span>}
                    <span>· {haceCuanto(r.creado)}</span>
                  </div>
                  <p className="mb-2">{r.descripcion}</p>
                  {r.respuesta && <div className="reclamo-respuesta mb-2"><i className="bi bi-reply me-1" />{r.respuesta}{r.atendido_por && <small className="d-block text-secondary mt-1">{r.atendido_por}</small>}</div>}
                  <div className="d-flex flex-wrap gap-2">
                    {r.estado === 'pendiente' && (
                      <button type="button" className="btn btn-sm btn-outline-primary" onClick={() => accion(r, 'en_curso')}>
                        <i className="bi bi-tools me-1" /> Tomar
                      </button>
                    )}
                    {r.estado !== 'resuelto' ? (
                      <button type="button" className="btn btn-sm btn-success" onClick={() => { setResolver(r); setRespuesta(r.respuesta) }}>
                        <i className="bi bi-check2 me-1" /> Resolver
                      </button>
                    ) : (
                      <button type="button" className="btn btn-sm btn-light" onClick={() => accion(r, 'reabrir')}>
                        <i className="bi bi-arrow-counterclockwise me-1" /> Reabrir
                      </button>
                    )}
                  </div>
                </div>
              </div>
            )
          })}
        </div>
      ) : (
        <div className="panel-card" style={{ height: 'auto' }}>
          <Vacio icono="bi-bell-slash" titulo="Sin reclamos" texto={estado === 'abiertos' ? 'No hay reclamos abiertos con este filtro.' : 'No hay reclamos para mostrar.'} />
        </div>
      )}

      <Modal titulo="Resolver reclamo" abierto={!!resolver} onCerrar={() => setResolver(null)}
        onSubmit={e => { e.preventDefault(); accion(resolver, 'resolver', respuesta) }}
        pie={<>
          <button type="button" className="btn btn-light" onClick={() => setResolver(null)}>Cancelar</button>
          <button type="submit" className="btn btn-success">Marcar como resuelto</button>
        </>}>
        {resolver && (
          <>
            <p className="mb-2"><strong>{resolver.tipo}</strong> · {resolver.usuario.nombre}</p>
            <label className="form-label">Respuesta para el vecino (opcional)</label>
            <textarea className="form-control" rows={4} maxLength={2000} value={respuesta}
              onChange={e => setRespuesta(e.target.value)} placeholder="Qué se hizo o cuándo se va a resolver" />
          </>
        )}
      </Modal>
    </>
  )
}
