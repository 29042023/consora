import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import { useAvisos, useTitulo } from '../componentes/Layout'
import Avatar from '../componentes/Avatar'
import Modal from '../componentes/Modal'
import { useSesion } from '../sesion'
import SelectorEdificio from '../componentes/SelectorEdificio'
import { useSincronizar } from '../sincronizar'

/*
 * Reservas de espacios comunes.
 *  - Propietario/residente: elige un espacio de su edificio, el día y un turno libre, y reserva.
 *  - Administrador/asistente: define qué espacios y actividades tiene cada edificio y ve quién reservó.
 */

export const ESTILO_TIPO = {
  pileta: { icono: 'bi-water', color: 'celeste' },
  sum: { icono: 'bi-easel2', color: 'violeta' },
  parrilla: { icono: 'bi-fire', color: 'naranja' },
  gimnasio: { icono: 'bi-heart-pulse', color: 'verde' },
  laundry: { icono: 'bi-basket2', color: 'azul' },
  cowork: { icono: 'bi-laptop', color: 'violeta' },
  cancha: { icono: 'bi-dribbble', color: 'verde' },
  otro: { icono: 'bi-stars', color: 'azul' },
}
const estilo = tipo => ESTILO_TIPO[tipo] || ESTILO_TIPO.otro

const DIAS = ['dom', 'lun', 'mar', 'mié', 'jue', 'vie', 'sáb']
const MESES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic']

const aFecha = iso => new Date(iso + 'T00:00')
const sumarDias = (iso, n) => { const d = aFecha(iso); d.setDate(d.getDate() + n); return d.toISOString().slice(0, 10) }
const hora = h => `${String(h % 24).padStart(2, '0')}:00`
const moneda = n => '$ ' + Number(n).toLocaleString('es-AR')
const diaCorto = iso => { const d = aFecha(iso); return `${DIAS[d.getDay()]} ${d.getDate()}/${d.getMonth() + 1}` }

function TarjetaEspacio({ espacio, activo, onElegir, children }) {
  const { icono, color } = estilo(espacio.tipo)
  return (
    <div role="button" tabIndex={0} className={`amenity-card ${color}${activo ? ' active' : ''}${espacio.activo === false ? ' paused' : ''}`}
      onClick={onElegir} onKeyDown={e => e.key === 'Enter' && onElegir?.()}>
      <div className="amenity-cover">
        <i className={'bi ' + icono} />
        {espacio.activo === false
          ? <span className="amenity-badge off">Pausado</span>
          : espacio.costo ? <span className="amenity-badge">{moneda(espacio.costo)}</span> : <span className="amenity-badge free">Sin cargo</span>}
      </div>
      <div className="amenity-body">
        <strong>{espacio.nombre}</strong>
        {espacio.descripcion && <small>{espacio.descripcion}</small>}
        <div className="amenity-meta">
          <span><i className="bi bi-clock" /> {hora(espacio.desde)} a {hora(espacio.hasta)}</span>
          <span><i className="bi bi-people" /> Hasta {espacio.capacidad}</span>
        </div>
        {children}
      </div>
    </div>
  )
}

export default function Reservas() {
  const { usuario } = useSesion()
  return usuario.es_propietario ? <ReservasPropietario /> : <GestionReservas />
}

/* ------------------------------------------------------------------ */
/* Propietario                                                         */
/* ------------------------------------------------------------------ */

function ReservasPropietario() {
  const avisar = useAvisos()
  const [datos, setDatos] = useState(null)
  const [error, setError] = useState(null)
  const [filtro, setFiltro] = useState({ consorcio: '', espacio: '', fecha: '' })
  const [turno, setTurno] = useState(null)
  const [invitados, setInvitados] = useState(0)
  const [enviando, setEnviando] = useState(false)

  useTitulo('Reservas', 'Turnos de los espacios comunes del edificio')

  const cargar = useCallback(() => {
    const q = new URLSearchParams(Object.entries(filtro).filter(([, v]) => v)).toString()
    return api.get('/reservas/' + (q ? '?' + q : '')).then(d => { setDatos(d); setError(null) })
      .catch(err => setError(err.message))
  }, [filtro])

  useEffect(() => { cargar() }, [cargar])
  useSincronizar(cargar)

  if (error) return <div className="alert alert-warning">{error}</div>
  if (!datos) return <div className="text-center py-5"><div className="spinner-border text-primary" /></div>

  const espacio = datos.espacios.find(e => e.id === datos.espacio)
  const dias = Array.from({ length: datos.dias }, (_, i) => sumarDias(datos.hoy, i))
  const libres = datos.turnos.filter(t => t.estado === 'libre').length

  const elegir = cambios => { setFiltro(f => ({ ...f, ...cambios })); setTurno(null); setInvitados(0) }

  const confirmar = async () => {
    setEnviando(true)
    try {
      const r = await api.post('/reservas/', { consorcio: datos.consorcio.id, espacio: espacio.id, fecha: datos.fecha, desde: turno.desde, invitados })
      avisar(r.mensaje)
      setTurno(null)
      setInvitados(0)
      await cargar()
    } catch (err) {
      err.errores.forEach(e => avisar(e, 'error'))
      await cargar()
    } finally {
      setEnviando(false)
    }
  }

  const cancelar = async r => {
    if (!window.confirm(`¿Cancelar la reserva de ${r.espacio_nombre} del ${diaCorto(r.fecha)}?`)) return
    try {
      const res = await api.post(`/reservas/${r.id}/cancelar/`)
      avisar(res.mensaje)
      await cargar()
    } catch (err) {
      err.errores.forEach(e => avisar(e, 'error'))
    }
  }

  const d = aFecha(datos.fecha)

  return (
    <>
      <div className="page-header-row d-flex flex-wrap align-items-center justify-content-between gap-3">
        <div>
          <h2>Reservas</h2>
          <p>Elegí un espacio común de {datos.consorcio.nombre}{datos.unidad && ` (unidad ${datos.unidad})`}, el día y el horario.</p>
        </div>
        {datos.consorcios.length > 1 && (
          <SelectorEdificio consorcios={datos.consorcios} valor={datos.consorcio.id} onCambiar={v => elegir({ consorcio: v, espacio: '' })} flotante />
        )}
      </div>

      {!datos.espacios.length ? (
        <div className="panel-card text-center py-5" style={{ height: 'auto' }}>
          <i className="bi bi-calendar2-x fs-1 text-secondary" />
          <p className="mt-2 mb-0 text-secondary">Tu edificio todavía no tiene espacios para reservar. Los carga el administrador.</p>
        </div>
      ) : (
        <>
          <div className="amenity-grid mb-4">
            {datos.espacios.map(e => <TarjetaEspacio key={e.id} espacio={e} activo={e.id === espacio.id} onElegir={() => elegir({ espacio: String(e.id) })} />)}
          </div>

          <div className="row g-4">
            <div className="col-lg-8">
              <div className="panel-card" style={{ height: 'auto' }}>
                <div className="reserve-head">
                  <div className={`reserve-icon ${estilo(espacio.tipo).color}`}><i className={'bi ' + estilo(espacio.tipo).icono} /></div>
                  <div className="flex-grow-1 min-w-0">
                    <h5 className="mb-0">{espacio.nombre}</h5>
                    <small className="text-secondary">
                      Turnos de {espacio.duracion} {espacio.duracion === 1 ? 'hora' : 'horas'} · hasta {espacio.max_reservas} reservas activas por vecino
                    </small>
                  </div>
                  <span className="reserve-free">{libres} {libres === 1 ? 'turno libre' : 'turnos libres'}</span>
                </div>

                <div className="day-strip">
                  {dias.map(iso => {
                    const x = aFecha(iso)
                    return (
                      <button type="button" key={iso} className={'day-pill' + (iso === datos.fecha ? ' active' : '')} onClick={() => elegir({ fecha: iso })}>
                        <small>{iso === datos.hoy ? 'hoy' : DIAS[x.getDay()]}</small>
                        <strong>{x.getDate()}</strong>
                        <small>{MESES[x.getMonth()]}</small>
                      </button>
                    )
                  })}
                </div>

                <div className="slot-grid">
                  {datos.turnos.map(t => (
                    <button type="button" key={t.desde} disabled={t.estado !== 'libre'}
                      className={`slot ${t.estado}${turno?.desde === t.desde ? ' selected' : ''}`} onClick={() => setTurno(t)}>
                      <strong>{hora(t.desde)}</strong>
                      <small>{t.estado === 'mia' ? 'Tu reserva' : t.estado === 'ocupado' ? 'Ocupado' : t.estado === 'pasado' ? '—' : `a ${hora(t.hasta)}`}</small>
                    </button>
                  ))}
                </div>
                <div className="slot-legend">
                  <span><i className="dot libre" /> Libre</span>
                  <span><i className="dot selected" /> Elegido</span>
                  <span><i className="dot mia" /> Tu reserva</span>
                  <span><i className="dot ocupado" /> Ocupado</span>
                </div>

                {espacio.normas.length > 0 && (
                  <div className="reserve-rules">
                    <strong><i className="bi bi-clipboard-check" /> Normas del espacio</strong>
                    <ul>{espacio.normas.map(n => <li key={n}>{n}</li>)}</ul>
                  </div>
                )}
              </div>
            </div>

            <div className="col-lg-4">
              <div className="panel-card reserve-summary mb-4" style={{ height: 'auto' }}>
                <div className="panel-card-header"><h5 className="mb-0">Tu reserva</h5></div>
                {turno ? (
                  <>
                    <div className="summary-row"><span>Espacio</span><strong>{espacio.nombre}</strong></div>
                    <div className="summary-row"><span>Día</span><strong>{DIAS[d.getDay()]} {d.getDate()} de {MESES[d.getMonth()]}</strong></div>
                    <div className="summary-row"><span>Horario</span><strong>{hora(turno.desde)} a {hora(turno.hasta)}</strong></div>
                    {espacio.max_invitados > 0 && (
                      <div className="summary-row">
                        <span>Invitados</span>
                        <div className="stepper">
                          <button type="button" onClick={() => setInvitados(n => Math.max(0, n - 1))} disabled={invitados === 0}><i className="bi bi-dash" /></button>
                          <strong>{invitados}</strong>
                          <button type="button" onClick={() => setInvitados(n => Math.min(espacio.max_invitados, n + 1))} disabled={invitados === espacio.max_invitados}><i className="bi bi-plus" /></button>
                        </div>
                      </div>
                    )}
                    <div className="summary-row total">
                      <span>Costo</span>
                      <strong>{espacio.costo ? moneda(espacio.costo) : 'Sin cargo'}</strong>
                    </div>
                    {espacio.costo && <small className="text-secondary d-block mb-3">Se suma a las expensas del próximo mes.</small>}
                    <button type="button" className="btn btn-primary w-100 py-2" onClick={confirmar} disabled={enviando}>
                      <i className="bi bi-check2-circle me-1" /> {enviando ? 'Reservando…' : 'Confirmar reserva'}
                    </button>
                  </>
                ) : (
                  <div className="summary-empty">
                    <i className="bi bi-calendar2-check" />
                    <p>Elegí un día y un horario libre para ver el resumen.</p>
                  </div>
                )}
              </div>

              <div className="panel-card" style={{ height: 'auto' }}>
                <div className="panel-card-header"><h5 className="mb-0">Mis próximas reservas</h5></div>
                {datos.mis_reservas.map(r => {
                  const { icono, color } = estilo(r.tipo)
                  const x = aFecha(r.fecha)
                  return (
                    <div className="my-booking" key={r.id}>
                      <div className={`booking-date ${color}`}>
                        <strong>{x.getDate()}</strong>
                        <small>{MESES[x.getMonth()]}</small>
                      </div>
                      <div className="flex-grow-1 min-w-0">
                        <div className="fw-semibold"><i className={'bi ' + icono} /> {r.espacio_nombre}</div>
                        <small className="text-secondary">
                          {DIAS[x.getDay()]} · {hora(r.desde)} a {hora(r.hasta)}
                          {r.invitados > 0 && ` · ${r.invitados} ${r.invitados === 1 ? 'invitado' : 'invitados'}`}
                        </small>
                      </div>
                      <button type="button" className="btn btn-link btn-sm text-danger p-0" onClick={() => cancelar(r)} title="Cancelar reserva">
                        <i className="bi bi-x-circle" />
                      </button>
                    </div>
                  )
                })}
                {!datos.mis_reservas.length && <p className="small text-secondary mb-0">No tenés reservas próximas.</p>}
              </div>
            </div>
          </div>
        </>
      )}
    </>
  )
}

/* ------------------------------------------------------------------ */
/* Administrador / asistente                                           */
/* ------------------------------------------------------------------ */

const ESPACIO_VACIO = {
  id: null, nombre: '', tipo: 'pileta', descripcion: '', desde: 8, hasta: 22, duracion: 1, capacidad: 10,
  max_invitados: 0, max_reservas: 2, costo: '', normas: '', activo: true,
}

function FormEspacio({ abierto, inicial, tipos, onCerrar, onGuardar }) {
  const [f, setF] = useState(ESPACIO_VACIO)
  const [errores, setErrores] = useState([])
  const [guardando, setGuardando] = useState(false)

  useEffect(() => {
    if (abierto) {
      setF(inicial ? { ...inicial, costo: inicial.costo ?? '', normas: (inicial.normas || []).join('\n') } : ESPACIO_VACIO)
      setErrores([])
    }
  }, [abierto, inicial])

  const set = (k, v) => setF(x => ({ ...x, [k]: v }))
  const horas = Array.from({ length: 25 }, (_, i) => i)
  const turnos = f.desde + Number(f.duracion) <= f.hasta ? Math.floor((f.hasta - f.desde) / f.duracion) : 0

  const enviar = async e => {
    e.preventDefault()
    setGuardando(true)
    try {
      await onGuardar(f)
    } catch (err) {
      setErrores(err.errores || [err.message])
    } finally {
      setGuardando(false)
    }
  }

  return (
    <Modal abierto={abierto} onCerrar={onCerrar} grande onSubmit={enviar}
      titulo={f.id ? `Editar ${inicial?.nombre}` : 'Nuevo espacio o actividad'}
      pie={<>
        <button type="button" className="btn btn-light" onClick={onCerrar}>Cancelar</button>
        <button type="submit" className="btn btn-primary" disabled={guardando}>{guardando ? 'Guardando…' : f.id ? 'Guardar cambios' : 'Crear espacio'}</button>
      </>}>
      {errores.length > 0 && <div className="alert alert-danger py-2">{errores.map(x => <div key={x}>{x}</div>)}</div>}

      <div className="form-section">Qué se reserva</div>
      <div className="tipo-picker mb-3">
        {tipos.map(([valor, nombre]) => (
          <button type="button" key={valor} className={`tipo-opcion ${estilo(valor).color}${f.tipo === valor ? ' active' : ''}`} onClick={() => set('tipo', valor)}>
            <i className={'bi ' + estilo(valor).icono} /><span>{nombre}</span>
          </button>
        ))}
      </div>
      <div className="row g-3 mb-3">
        <div className="col-md-5">
          <label className="form-label">Nombre</label>
          <input className="form-control" value={f.nombre} onChange={e => set('nombre', e.target.value)} placeholder="Ej.: Pileta, SUM, Cancha de pádel" maxLength={60} />
        </div>
        <div className="col-md-7">
          <label className="form-label">Descripción (opcional)</label>
          <input className="form-control" value={f.descripcion} onChange={e => set('descripcion', e.target.value)} placeholder="Qué tiene, dónde está" maxLength={255} />
        </div>
      </div>

      <div className="form-section">Horarios y turnos</div>
      <div className="row g-3 mb-1">
        <div className="col-6 col-md-3">
          <label className="form-label">Abre</label>
          <select className="form-select" value={f.desde} onChange={e => set('desde', Number(e.target.value))}>
            {horas.slice(0, 24).map(h => <option key={h} value={h}>{hora(h)}</option>)}
          </select>
        </div>
        <div className="col-6 col-md-3">
          <label className="form-label">Cierra</label>
          <select className="form-select" value={f.hasta} onChange={e => set('hasta', Number(e.target.value))}>
            {horas.slice(1).map(h => <option key={h} value={h}>{h === 24 ? '24:00' : hora(h)}</option>)}
          </select>
        </div>
        <div className="col-6 col-md-3">
          <label className="form-label">Duración del turno</label>
          <select className="form-select" value={f.duracion} onChange={e => set('duracion', Number(e.target.value))}>
            {[1, 2, 3, 4, 5, 6].map(h => <option key={h} value={h}>{h} {h === 1 ? 'hora' : 'horas'}</option>)}
          </select>
        </div>
        <div className="col-6 col-md-3">
          <label className="form-label">Reservas activas por vecino</label>
          <input type="number" min="1" max="20" className="form-control" value={f.max_reservas} onChange={e => set('max_reservas', e.target.value)} />
        </div>
      </div>
      <small className={turnos ? 'text-secondary' : 'text-danger'}>
        {turnos ? `${turnos} ${turnos === 1 ? 'turno' : 'turnos'} por día.` : 'Con ese horario no entra ningún turno.'}
      </small>

      <div className="form-section">Capacidad y costo</div>
      <div className="row g-3 mb-3">
        <div className="col-6 col-md-4">
          <label className="form-label">Capacidad (personas)</label>
          <input type="number" min="1" className="form-control" value={f.capacidad} onChange={e => set('capacidad', e.target.value)} />
        </div>
        <div className="col-6 col-md-4">
          <label className="form-label">Invitados por reserva</label>
          <input type="number" min="0" className="form-control" value={f.max_invitados} onChange={e => set('max_invitados', e.target.value)} />
        </div>
        <div className="col-md-4">
          <label className="form-label">Costo por turno (opcional)</label>
          <div className="input-group">
            <span className="input-group-text">$</span>
            <input type="number" min="0" className="form-control" value={f.costo} onChange={e => set('costo', e.target.value)} placeholder="Sin cargo" />
          </div>
        </div>
      </div>

      <div className="form-section">Normas (opcional)</div>
      <textarea className="form-control mb-3" rows={3} value={f.normas} onChange={e => set('normas', e.target.value)} placeholder="Una norma por renglón (opcional)" />
      <div className="form-check form-switch">
        <input className="form-check-input" type="checkbox" id="esp-activo" checked={f.activo} onChange={e => set('activo', e.target.checked)} />
        <label className="form-check-label" htmlFor="esp-activo">Disponible para reservar</label>
      </div>
    </Modal>
  )
}

function GestionReservas() {
  const avisar = useAvisos()
  const [datos, setDatos] = useState(null)
  const [consorcio, setConsorcio] = useState('')
  const [filtroEspacio, setFiltroEspacio] = useState('')
  const [form, setForm] = useState({ abierto: false, espacio: null })

  useTitulo('Reservas', 'Espacios comunes y turnos reservados')

  const cargar = useCallback(() => {
    const q = new URLSearchParams(Object.entries({ consorcio, espacio: filtroEspacio }).filter(([, v]) => v)).toString()
    return api.get('/espacios/' + (q ? '?' + q : '')).then(setDatos).catch(err => avisar(err.message, 'error'))
  }, [consorcio, filtroEspacio, avisar])

  useEffect(() => { cargar() }, [cargar])
  useSincronizar(cargar)

  if (!datos) return <div className="text-center py-5"><div className="spinner-border text-primary" /></div>
  if (!datos.consorcio) return <div className="alert alert-info">No tenés consorcios a cargo.</div>

  const guardar = async f => {
    const r = await api.post('/espacios/', { ...f, consorcio: datos.consorcio.id })
    avisar(r.mensaje)
    setForm({ abierto: false, espacio: null })
    await cargar()
  }

  const accion = async (e, nombre, pregunta) => {
    if (pregunta && !window.confirm(pregunta)) return
    try {
      const r = await api.post(`/espacios/${e.id}/`, { accion: nombre })
      avisar(r.mensaje)
      await cargar()
    } catch (err) {
      err.errores.forEach(x => avisar(x, 'error'))
    }
  }

  const cancelar = async r => {
    if (!window.confirm(`¿Cancelar la reserva de ${r.usuario.nombre} (${r.espacio_nombre}, ${diaCorto(r.fecha)})? Se le va a liberar el turno.`)) return
    try {
      const res = await api.post(`/reservas/${r.id}/cancelar/`)
      avisar(res.mensaje)
      await cargar()
    } catch (err) {
      err.errores.forEach(x => avisar(x, 'error'))
    }
  }

  const activos = datos.espacios.filter(e => e.activo).length
  const proximas = datos.espacios.reduce((n, e) => n + e.proximas, 0)
  const recaudacion = datos.reservas.reduce((n, r) => n + (r.costo || 0), 0)

  return (
    <>
      <div className="page-header-row d-flex flex-wrap align-items-center justify-content-between gap-3">
        <div>
          <h2>Reservas</h2>
          <p>Definí qué espacios y actividades se pueden reservar en cada edificio y mirá quién reservó.</p>
        </div>
        <div className="d-flex gap-2 flex-wrap">
          {datos.consorcios.length > 1 && (
            <SelectorEdificio consorcios={datos.consorcios} valor={datos.consorcio.id} onCambiar={v => { setConsorcio(v); setFiltroEspacio('') }} flotante />
          )}
          <button type="button" className="btn btn-primary" onClick={() => setForm({ abierto: true, espacio: null })}>
            <i className="bi bi-plus-lg me-1" /> Nuevo espacio
          </button>
        </div>
      </div>

      <div className="row g-3 mb-4">
        {[
          ['bi-grid-1x2', '#eff6ff', '#2563eb', activos, `de ${datos.espacios.length} espacios habilitados`],
          ['bi-calendar2-check', '#ecfdf5', '#059669', proximas, 'reservas próximas'],
          ['bi-sun', '#fff7ed', '#ea580c', datos.hoy_total, 'reservas para hoy'],
          ['bi-cash-coin', '#f5f3ff', '#7c3aed', moneda(recaudacion), 'a sumar en expensas'],
        ].map(([icono, fondo, color, valor, texto]) => (
          <div className="col-6 col-xl-3" key={texto}>
            <div className="metric-card">
              <div className="metric-icon" style={{ background: fondo, color }}><i className={'bi ' + icono} /></div>
              <div><p className="metric-value">{valor}</p><span className="metric-label small">{texto}</span></div>
            </div>
          </div>
        ))}
      </div>

      <h5 className="fw-bold mb-3">Espacios de {datos.consorcio.nombre}</h5>
      {datos.espacios.length ? (
        <div className="amenity-grid mb-4">
          {datos.espacios.map(e => (
            <TarjetaEspacio key={e.id} espacio={e} activo={String(e.id) === filtroEspacio}
              onElegir={() => setFiltroEspacio(f => (f === String(e.id) ? '' : String(e.id)))}>
              <div className="amenity-admin" onClick={ev => ev.stopPropagation()}>
                <span className="small text-secondary">{e.proximas} {e.proximas === 1 ? 'reserva' : 'reservas'}</span>
                <div className="ms-auto d-flex gap-1">
                  <button type="button" className="btn btn-sm btn-light" title="Editar" onClick={() => setForm({ abierto: true, espacio: e })}><i className="bi bi-pencil" /></button>
                  <button type="button" className="btn btn-sm btn-light" title={e.activo ? 'Pausar' : 'Activar'}
                    onClick={() => accion(e, e.activo ? 'pausar' : 'activar')}><i className={'bi ' + (e.activo ? 'bi-pause-circle' : 'bi-play-circle')} /></button>
                  <button type="button" className="btn btn-sm btn-light text-danger" title="Eliminar"
                    onClick={() => accion(e, 'eliminar', `¿Eliminar ${e.nombre}? Se borra también su historial de reservas.`)}><i className="bi bi-trash" /></button>
                </div>
              </div>
            </TarjetaEspacio>
          ))}
        </div>
      ) : (
        <div className="panel-card text-center py-5 mb-4" style={{ height: 'auto' }}>
          <i className="bi bi-calendar2-plus fs-1 text-secondary" />
          <p className="mt-2 text-secondary">{datos.consorcio.nombre} todavía no tiene espacios para reservar.</p>
          <button type="button" className="btn btn-primary" onClick={() => setForm({ abierto: true, espacio: null })}>Crear el primero</button>
        </div>
      )}

      <div className="panel-card" style={{ height: 'auto' }}>
        <div className="panel-card-header d-flex flex-wrap align-items-center gap-2">
          <h5 className="mb-0 me-auto">Próximas reservas</h5>
          <div className="d-flex flex-wrap gap-1">
            <button type="button" className={'chip-filtro' + (!filtroEspacio ? ' active' : '')} onClick={() => setFiltroEspacio('')}>Todas</button>
            {datos.espacios.map(e => (
              <button type="button" key={e.id} className={'chip-filtro' + (filtroEspacio === String(e.id) ? ' active' : '')} onClick={() => setFiltroEspacio(String(e.id))}>
                <i className={'bi ' + estilo(e.tipo).icono} /> {e.nombre}
              </button>
            ))}
          </div>
        </div>
        {datos.reservas.length ? (
          <div className="table-responsive">
            <table className="table align-middle mb-0 tabla-reservas">
              <thead>
                <tr><th>Día</th><th>Horario</th><th>Espacio</th><th>Vecino</th><th className="text-center">Invitados</th><th className="text-end">Costo</th><th /></tr>
              </thead>
              <tbody>
                {datos.reservas.map(r => (
                  <tr key={r.id}>
                    <td className="fw-semibold">{r.fecha === new Date().toISOString().slice(0, 10) ? 'Hoy' : diaCorto(r.fecha)}</td>
                    <td>{hora(r.desde)} a {hora(r.hasta)}</td>
                    <td><span className={`tipo-tag ${estilo(r.tipo).color}`}><i className={'bi ' + estilo(r.tipo).icono} /> {r.espacio_nombre}</span></td>
                    <td>
                      <div className="d-flex align-items-center gap-2">
                        <Avatar img={r.usuario.img} iniciales={r.usuario.iniciales} clase="sr-avatar redondo chico" />
                        <div className="lh-sm">
                          <div>{r.usuario.nombre}</div>
                          {r.unidad && <small className="text-secondary">Unidad {r.unidad}</small>}
                        </div>
                      </div>
                    </td>
                    <td className="text-center">{r.invitados || '—'}</td>
                    <td className="text-end">{r.costo ? moneda(r.costo) : <span className="text-secondary">Sin cargo</span>}</td>
                    <td className="text-end">
                      <button type="button" className="btn btn-link btn-sm text-danger p-0" title="Cancelar reserva" onClick={() => cancelar(r)}>
                        <i className="bi bi-x-circle" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : <p className="text-secondary small mb-0">No hay reservas próximas{filtroEspacio ? ' para este espacio' : ''}.</p>}
      </div>

      <FormEspacio abierto={form.abierto} inicial={form.espacio} tipos={datos.tipos}
        onCerrar={() => setForm({ abierto: false, espacio: null })} onGuardar={guardar} />
    </>
  )
}
