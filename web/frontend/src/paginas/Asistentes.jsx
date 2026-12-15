import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import { useAccion } from '../acciones'
import Avatar from '../componentes/Avatar'
import { Cargando, ErrorCarga, Vacio } from '../componentes/Cargando'
import { useAvisos, useTitulo } from '../componentes/Layout'
import Modal from '../componentes/Modal'
import { fecha, fechaHora, plural } from '../formatos'
import SelectorEdificio from '../componentes/SelectorEdificio'
import { useSincronizar } from '../sincronizar'

const CATEGORIAS = {
  acceso: ['Acceso', 'bi-person-check'],
  mensaje: ['Mensajes', 'bi-chat-dots'],
  solicitud: ['Solicitudes', 'bi-tools'],
  presupuesto: ['Presupuestos', 'bi-file-earmark-check'],
  factura: ['Facturas', 'bi-receipt'],
}
const PERIODOS = [['', 'Todo el historial'], ['7', 'Últimos 7 días'], ['30', 'Últimos 30 días'], ['90', 'Últimos 3 meses']]

function haceDias(n) {
  const d = new Date()
  d.setDate(d.getDate() - Number(n))
  return d.toISOString().slice(0, 10)
}

/** Actividad del asistente con buscador y filtros por tipo y período (se filtra en el servidor). */
function Actividad({ idAsistente }) {
  const [q, setQ] = useState('')
  const [buscado, setBuscado] = useState('')
  const [categoria, setCategoria] = useState('')
  const [periodo, setPeriodo] = useState('')
  const [datos, setDatos] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    const t = setTimeout(() => setBuscado(q.trim()), 300)
    return () => clearTimeout(t)
  }, [q])

  useEffect(() => {
    const params = new URLSearchParams()
    if (buscado) params.set('q', buscado)
    if (categoria) params.set('categoria', categoria)
    if (periodo) params.set('desde', haceDias(periodo))
    let vigente = true
    api.get(`/asistentes/${idAsistente}/historial/?${params}`)
      .then(d => { if (vigente) { setDatos(d); setError('') } })
      .catch(e => vigente && setError(e.message))
    return () => { vigente = false }
  }, [idAsistente, buscado, categoria, periodo])

  const hayFiltros = q || categoria || periodo
  return (
    <>
      <div className="d-flex align-items-center justify-content-between mt-4 mb-2">
        <span className="small fw-semibold text-secondary">Actividad</span>
        {datos && <small className="text-secondary">{plural(datos.total, 'movimiento')}</small>}
      </div>
      <div className="act-filtros">
        <div className="act-buscar">
          <i className="bi bi-search" />
          <input type="search" className="form-control form-control-sm" placeholder="Buscar en la actividad" value={q} onChange={e => setQ(e.target.value)} />
        </div>
        <select className="form-select form-select-sm" value={periodo} onChange={e => setPeriodo(e.target.value)}>
          {PERIODOS.map(([v, t]) => <option key={v} value={v}>{t}</option>)}
        </select>
        {hayFiltros && (
          <button type="button" className="btn btn-link btn-sm p-0" onClick={() => { setQ(''); setCategoria(''); setPeriodo('') }}>Limpiar</button>
        )}
      </div>
      {datos?.categorias.length > 1 && (
        <div className="act-chips">
          <button type="button" className={'vote-chip' + (!categoria ? ' active' : '')} onClick={() => setCategoria('')}>Todo</button>
          {datos.categorias.map(c => (
            <button type="button" key={c} className={'vote-chip' + (categoria === c ? ' active' : '')} onClick={() => setCategoria(c)}>
              {CATEGORIAS[c]?.[0] || c}
            </button>
          ))}
        </div>
      )}
      {error && <p className="small text-danger">{error}</p>}
      {!datos && !error && <p className="small text-secondary">Cargando actividad…</p>}
      {datos && (
        <div className="act-lista">
          {datos.historial.map((h, i) => (
            <div className="act-item" key={i}>
              <div className="act-icono"><i className={'bi ' + (CATEGORIAS[h.categoria]?.[1] || 'bi-clock-history')} /></div>
              <div className="min-w-0">
                <p className="act-texto">{h.descripcion} <span className={'act-tag ' + h.categoria}>{CATEGORIAS[h.categoria]?.[0] || h.categoria}</span></p>
                <span className="act-hora">{fechaHora(h.fecha)}{h.involucrado && ` · con ${h.involucrado}`}</span>
              </div>
            </div>
          ))}
          {!datos.historial.length && (
            <p className="small text-secondary text-center py-3 mb-0">{hayFiltros ? 'No hay actividad para este filtro.' : 'Sin actividad registrada.'}</p>
          )}
        </div>
      )}
    </>
  )
}

/** Alta de un asistente: se crea su cuenta y le llega un mail para elegir la contraseña. */
function NuevoAsistente({ abierto, onCerrar, misConsorcios, accion, ocupado }) {
  const [form, setForm] = useState({})
  useEffect(() => { if (abierto) setForm({ nombre: '', mail: '', telefono: '', consorcios: [] }) }, [abierto])
  const set = (k, v) => setForm(f => ({ ...f, [k]: v }))
  const alternar = id => set('consorcios', form.consorcios.includes(id) ? form.consorcios.filter(x => x !== id) : [...form.consorcios, id])
  const crear = async e => {
    e.preventDefault()
    if (await accion({ accion: 'nuevo_asistente', ...form }, {}, { quedarse: true })) onCerrar()
  }
  return (
    <Modal titulo="Agregar asistente" abierto={abierto} onCerrar={onCerrar} onSubmit={crear} pie={
      <>
        <button type="button" className="btn btn-outline-secondary btn-sm" onClick={onCerrar}>Cancelar</button>
        <button type="submit" className="btn btn-primary btn-sm px-3" disabled={ocupado || !form.nombre?.trim() || !form.mail?.trim()}>
          {ocupado ? 'Agregando…' : 'Agregar y mandar invitación'}
        </button>
      </>
    }>
      <label className="form-label small fw-semibold">Nombre completo</label>
      <input className="form-control mb-3" maxLength={150} value={form.nombre || ''} onChange={e => set('nombre', e.target.value)} autoFocus />
      <div className="row g-3 mb-3">
        <div className="col-sm-7">
          <label className="form-label small fw-semibold">Email</label>
          <input type="email" className="form-control" maxLength={150} value={form.mail || ''} onChange={e => set('mail', e.target.value)} />
        </div>
        <div className="col-sm-5">
          <label className="form-label small fw-semibold">Teléfono <span className="text-secondary fw-normal">(opcional)</span></label>
          <input type="tel" className="form-control" maxLength={30} value={form.telefono || ''} onChange={e => set('telefono', e.target.value)} />
        </div>
      </div>
      <label className="form-label small fw-semibold">Edificios que le habilitás</label>
      {misConsorcios.map(c => (
        <label className="data-row" key={c.id} style={{ cursor: 'pointer' }}>
          <span className="sr-fila">
            <Avatar img={c.img} iniciales={c.nombre.slice(0, 2).toUpperCase()} clase="sr-avatar" />
            <span className="sr-textos"><span className="sr-titulo">{c.nombre}</span>{c.direccion && <span className="sr-sub">{c.direccion}</span>}</span>
          </span>
          <input type="checkbox" className="form-check-input m-0" checked={form.consorcios?.includes(c.id) || false} onChange={() => alternar(c.id)} />
        </label>
      ))}
      {!misConsorcios.length && <p className="small text-secondary">Todavía no tenés edificios. Se los podés asignar después.</p>}
      <div className="form-text mt-2">
        Le llega un mail con un enlace para elegir su contraseña (vence en 7 días). Cada asistente se suma al costo mensual de tu plan.
      </div>
    </Modal>
  )
}

/** Un asistente del equipo: acceso general, edificios habilitados, tareas e historial de actividad. */
function TarjetaAsistente({ a, misConsorcios, accion, ocupado, abrir }) {
  const avisar = useAvisos()
  const [abierto, setAbierto] = useState(abrir)
  const [tarea, setTarea] = useState('')
  const [asignar, setAsignar] = useState('')
  const hacer = (campos, opciones) => accion({ id_asistente: a.id, ...campos }, {}, { quedarse: true, ...opciones })
  const sinAsignar = misConsorcios.filter(c => !a.consorcios.some(x => x.id === c.id))
  const enProceso = a.tareas.filter(t => !t.completada).length

  return (
    <div className="panel-card mb-3" style={{ height: 'auto' }}>
      <div className="d-flex align-items-center gap-3 flex-wrap">
        <Avatar img={a.usuario.img} iniciales={a.usuario.iniciales} clase="sr-avatar redondo" />
        <div className="flex-grow-1 min-w-0">
          <div className="fw-bold">{a.usuario.nombre}</div>
          <div className="small text-secondary">{a.usuario.mail}{a.usuario.telefono && ` · ${a.usuario.telefono}`} · desde el {fecha(a.creado_en)}</div>
          <div className="small mt-1">
            <span className="chip-soft">{a.consorcios.filter(c => c.habilitado).length} edificio(s)</span>{' '}
            <span className="chip-soft">{enProceso} tarea(s) en proceso</span>
            {a.pendiente && <>{' '}<span className="chip-soft text-warning-emphasis"><i className="bi bi-hourglass-split" /> Falta activar la cuenta</span></>}
          </div>
          {a.pendiente && (
            <div className="d-flex gap-2 mt-2 flex-wrap">
              <button type="button" className="btn btn-outline-primary btn-sm" disabled={ocupado}
                onClick={() => hacer({ accion: 'reenviar_enlace' })}><i className="bi bi-envelope" /> Reenviar invitación</button>
              <button type="button" className="btn btn-outline-secondary btn-sm"
                onClick={() => navigator.clipboard.writeText(a.enlace).then(() => avisar('Enlace copiado. Pasáselo al asistente para que elija su contraseña.', 'success'))}>
                <i className="bi bi-link-45deg" /> Copiar enlace
              </button>
            </div>
          )}
        </div>
        <div className="form-check form-switch m-0" title="Acceso a CONSORA">
          <input className="form-check-input" type="checkbox" checked={a.habilitado} disabled={ocupado}
            onChange={() => hacer({ accion: 'habilitar_asistente' })} />
          <label className="form-check-label small">{a.habilitado ? 'Habilitado' : 'Deshabilitado'}</label>
        </div>
        <button type="button" className="btn btn-outline-primary btn-sm" onClick={() => setAbierto(x => !x)}>
          {abierto ? 'Cerrar' : 'Gestionar'} <i className={'bi ' + (abierto ? 'bi-chevron-up' : 'bi-chevron-down')} />
        </button>
      </div>

      {abierto && (
        <div className="row g-4 mt-1">
          <div className="col-md-6">
            <div className="small fw-semibold text-secondary mb-2">Edificios</div>
            {a.consorcios.map(c => (
              <label className="data-row" key={c.id_asignacion} style={{ cursor: 'pointer' }}>
                <span className="sr-fila">
                  <Avatar img={c.img} iniciales={c.nombre.slice(0, 2).toUpperCase()} clase="sr-avatar" />
                  <span className="sr-textos">
                    <span className="sr-titulo">{c.nombre}</span>
                    {c.direccion && <span className="sr-sub">{c.direccion}</span>}
                  </span>
                </span>
                <span className="form-check form-switch m-0">
                  <input className="form-check-input" type="checkbox" checked={c.habilitado} disabled={ocupado}
                    onChange={() => hacer({ accion: 'habilitar_consorcio', id_asignacion: c.id_asignacion })} />
                </span>
              </label>
            ))}
            {!a.consorcios.length && <p className="small text-secondary">Todavía no tiene edificios asignados.</p>}
            {sinAsignar.length > 0 && (
              <div className="d-flex gap-2 mt-2">
                <SelectorEdificio consorcios={sinAsignar} valor={asignar} onCambiar={v => setAsignar(v)} flotante compacto />
                <button type="button" className="btn btn-outline-primary btn-sm" disabled={!asignar || ocupado}
                  onClick={async () => { await hacer({ accion: 'asignar_consorcio', id_consorcio: asignar }); setAsignar('') }}>Asignar</button>
              </div>
            )}

            <Actividad idAsistente={a.id} />
          </div>

          <div className="col-md-6">
            <div className="small fw-semibold text-secondary mb-2">Tareas</div>
            {a.tareas.map(t => (
              <div className="data-row" key={t.id}>
                <label className={'small ' + (t.completada ? 'text-decoration-line-through text-secondary' : '')} style={{ cursor: 'pointer' }}>
                  <input type="checkbox" className="form-check-input me-2" checked={t.completada} disabled={ocupado}
                    onChange={() => hacer({ accion: 'cambiar_tarea', id_tarea: t.id })} />
                  {t.descripcion}
                </label>
                <button type="button" className="btn-icon-soft" title="Eliminar" disabled={ocupado}
                  onClick={() => hacer({ accion: 'borrar_tarea', id_tarea: t.id }, { confirmar: '¿Eliminar la tarea?' })}><i className="bi bi-trash" /></button>
              </div>
            ))}
            {!a.tareas.length && <p className="small text-secondary">No tiene tareas.</p>}
            <div className="d-flex gap-2 mt-2">
              <input className="form-control form-control-sm" placeholder="Nueva tarea" value={tarea} onChange={e => setTarea(e.target.value)} />
              <button type="button" className="btn btn-primary btn-sm text-nowrap" disabled={!tarea.trim() || ocupado}
                onClick={async () => { await hacer({ accion: 'nueva_tarea', descripcion: tarea }); setTarea('') }}><i className="bi bi-plus-lg" /> Agregar</button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

export default function Asistentes() {
  const [datos, setDatos] = useState(null)
  const [error, setError] = useState('')
  const cargar = useCallback(() => { api.get('/asistentes/').then(setDatos).catch(e => setError(e.message)) }, [])
  useEffect(cargar, [cargar])
  useSincronizar(cargar)
  const [accion, ocupado] = useAccion('/asistentes/', cargar)
  const [nuevo, setNuevo] = useState(false)
  useTitulo('Asistentes', 'Gestioná las cuentas de tu equipo y sus permisos')

  if (error) return <ErrorCarga error={error} />
  if (!datos) return <Cargando />
  const activos = datos.asistentes.filter(a => a.habilitado).length

  return (
    <>
      <div className="d-flex justify-content-end mb-3">
        <button type="button" className="btn btn-primary btn-sm px-3" onClick={() => setNuevo(true)}>
          <i className="bi bi-person-plus me-1" /> Agregar asistente
        </button>
      </div>
      <div className="row g-3 mb-4">
        {[['bi-people', datos.asistentes.length, 'Asistentes'], ['bi-person-check', activos, 'Habilitados'],
          ['bi-buildings', datos.mis_consorcios.length, 'Tus consorcios']].map(([i, v, t]) => (
          <div className="col-4" key={t}>
            <div className="panel-card d-flex align-items-center gap-3" style={{ height: 'auto' }}>
              <div className="invoice-icon"><i className={'bi ' + i} /></div>
              <div><div className="fw-bold fs-5">{v}</div><div className="small text-secondary">{t}</div></div>
            </div>
          </div>
        ))}
      </div>
      {datos.asistentes.map(a => <TarjetaAsistente key={a.id} a={a} misConsorcios={datos.mis_consorcios} accion={accion} ocupado={ocupado} abrir={false} />)}
      {!datos.asistentes.length && <Vacio icono="bi-person-badge" titulo="Todavía no tenés asistentes" texto='Sumá a tu equipo con "Agregar asistente".' />}
      <NuevoAsistente abierto={nuevo} onCerrar={() => setNuevo(false)} misConsorcios={datos.mis_consorcios} accion={accion} ocupado={ocupado} />
    </>
  )
}
