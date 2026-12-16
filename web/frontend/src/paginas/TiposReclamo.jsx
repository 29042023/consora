import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import { Cargando, ErrorCarga } from '../componentes/Cargando'
import { useAvisos, useTitulo } from '../componentes/Layout'
import Modal from '../componentes/Modal'
import { useSincronizar } from '../sincronizar'
import { PRIORIDAD } from './Reclamos'

/*
 * Tipos de reclamo (tabla tipo_reclamo). Solo el administrador del sistema.
 * El vecino elige el tipo y la prioridad del reclamo sale de acá: los de prioridad alta le llegan por mail a la
 * administración al instante. Un tipo con reclamos cargados no se borra: se da de baja.
 */

const VACIO = { nombre: '', categoria: '', descripcion: '', prioridad: 'baja', icono: 'bi-exclamation-circle' }

export default function TiposReclamo() {
  const avisar = useAvisos()
  const [d, setD] = useState(null)
  const [error, setError] = useState('')
  const [ocupado, setOcupado] = useState(false)
  const [form, setForm] = useState(null)        // {id?, ...campos} mientras el formulario está abierto
  const [errores, setErrores] = useState([])
  const [filtro, setFiltro] = useState('')
  useTitulo('Tipos de reclamo', 'Qué pueden reclamar los vecinos y con qué prioridad')

  const cargar = useCallback(() => { api.get('/tipos-reclamo/').then(setD).catch(e => setError(e.message)) }, [])
  useEffect(cargar, [cargar])
  useSincronizar(cargar)

  const enviar = async (ruta, datos) => {
    setOcupado(true)
    try {
      const r = await api.post(ruta, datos)
      setD(r)
      if (r.mensaje) avisar(r.mensaje)
      return true
    } catch (e) {
      if (form) setErrores(e.errores || [e.message])
      else (e.errores || [e.message]).forEach(x => avisar(x, 'error'))
      return false
    } finally { setOcupado(false) }
  }

  const guardar = async e => {
    e.preventDefault()
    setErrores([])
    const { id, ...campos } = form
    const ok = await enviar(id ? `/tipos-reclamo/${id}/` : '/tipos-reclamo/', id ? { accion: 'editar', ...campos } : campos)
    if (ok) setForm(null)
  }

  const accion = (t, a) => enviar(`/tipos-reclamo/${t.id}/`, { accion: a })

  const eliminar = t => {
    const texto = t.reclamos
      ? `«${t.nombre}» tiene ${t.reclamos} reclamo${t.reclamos !== 1 ? 's' : ''} cargado${t.reclamos !== 1 ? 's' : ''}, así que no se borra: se da de baja y deja de aparecer para reclamar. ¿Seguís?`
      : `¿Eliminar el tipo «${t.nombre}»?`
    if (window.confirm(texto)) accion(t, 'eliminar')
  }

  if (error) return <ErrorCarga error={error} />
  if (!d) return <Cargando />

  const q = filtro.trim().toLowerCase()
  const visibles = d.tipos.filter(t => !q || (t.nombre + ' ' + t.categoria + ' ' + t.descripcion).toLowerCase().includes(q))
  const activos = visibles.filter(t => t.activo)
  const deBaja = visibles.filter(t => !t.activo)
  const cuenta = p => d.tipos.filter(t => t.activo && t.prioridad === p).length

  return (
    <div>
      <div className="page-header-row d-flex flex-wrap align-items-center justify-content-between gap-3">
        <div>
          <h2>Tipos de reclamo</h2>
          <p>El vecino elige qué le pasa y la prioridad sale de esta lista. Los de prioridad alta le llegan por mail a la administración al instante.</p>
        </div>
        <button type="button" className="btn btn-primary" onClick={() => { setErrores([]); setForm({ ...VACIO }) }}>
          <i className="bi bi-plus-lg me-1" />Agregar tipo
        </button>
      </div>

      <div className="row g-3 mb-4">
        {Object.entries(PRIORIDAD).map(([clave, p]) => (
          <div className="col-12 col-md-4" key={clave}>
            <div className={`prioridad-card ${p.clase}`} style={{ cursor: 'default' }}>
              <i className={'bi ' + p.icono} />
              <div className="text-start">
                <div className="prioridad-num">{cuenta(clave)}</div>
                <div className="prioridad-txt">Tipos de prioridad {p.nombre.toLowerCase()}</div>
              </div>
            </div>
          </div>
        ))}
      </div>

      <div className="mb-3" style={{ maxWidth: 360 }}>
        <div className="input-group">
          <span className="input-group-text"><i className="bi bi-search" /></span>
          <input type="search" className="form-control" placeholder="Buscar por nombre o categoría" value={filtro} onChange={e => setFiltro(e.target.value)} aria-label="Buscar tipo de reclamo" />
        </div>
      </div>

      <div className="d-flex flex-column gap-2 mb-4">
        {activos.map((t, i) => (
          <Fila key={t.id} t={t} ocupado={ocupado} primero={i === 0} ultimo={i === activos.length - 1} ordenable={!q}
            onEditar={() => { setErrores([]); setForm({ id: t.id, nombre: t.nombre, categoria: t.categoria, descripcion: t.descripcion, prioridad: t.prioridad, icono: t.icono }) }}
            onAccion={a => accion(t, a)} onEliminar={() => eliminar(t)} />
        ))}
        {!activos.length && <p className="text-secondary small mb-0">No hay tipos activos que coincidan con la búsqueda.</p>}
      </div>

      {deBaja.length > 0 && (
        <>
          <h6 className="text-secondary mb-2">Dados de baja <small className="fw-normal">· no aparecen para reclamar; los reclamos anteriores los conservan</small></h6>
          <div className="d-flex flex-column gap-2">
            {deBaja.map(t => (
              <Fila key={t.id} t={t} ocupado={ocupado}
                onEditar={() => { setErrores([]); setForm({ id: t.id, nombre: t.nombre, categoria: t.categoria, descripcion: t.descripcion, prioridad: t.prioridad, icono: t.icono }) }}
                onAccion={a => accion(t, a)} onEliminar={() => eliminar(t)} />
            ))}
          </div>
        </>
      )}

      <Modal abierto={!!form} titulo={form?.id ? 'Editar tipo de reclamo' : 'Agregar tipo de reclamo'} onCerrar={() => setForm(null)} onSubmit={guardar} grande
        pie={<>
          <button type="button" className="btn btn-outline-secondary" onClick={() => setForm(null)}>Cancelar</button>
          <button type="submit" className="btn btn-primary" disabled={ocupado}>{form?.id ? 'Guardar cambios' : 'Agregar'}</button>
        </>}>
        {form && <Formulario form={form} setForm={setForm} d={d} errores={errores} />}
      </Modal>
    </div>
  )
}

function Fila({ t, ocupado, primero, ultimo, ordenable, onEditar, onAccion, onEliminar }) {
  const p = PRIORIDAD[t.prioridad]
  return (
    <div className={`reclamo-card tipo-fila ${p.clase}${t.activo ? '' : ' resuelto'}`} style={{ alignItems: 'center' }}>
      <div className="reclamo-icono"><i className={'bi ' + t.icono} /></div>
      <div className="flex-grow-1 min-w-0">
        <div className="d-flex flex-wrap align-items-center gap-2">
          <strong>{t.nombre}</strong>
          <span className={'prioridad-pill ' + p.clase}>{p.nombre}</span>
          <span className="chip-soft">{t.categoria}</span>
        </div>
        {t.descripcion && <div className="small text-secondary mt-1">{t.descripcion}</div>}
        <div className="small text-secondary mt-1">{t.reclamos ? `${t.reclamos} reclamo${t.reclamos !== 1 ? 's' : ''} cargado${t.reclamos !== 1 ? 's' : ''}` : 'Sin reclamos todavía'}</div>
      </div>
      <div className="tipo-fila-acciones d-flex flex-nowrap align-items-center gap-1 flex-shrink-0">
        {t.activo && ordenable && <>
          <button type="button" className="btn btn-sm btn-light" title="Subir en la lista" aria-label={`Subir ${t.nombre}`} disabled={ocupado || primero} onClick={() => onAccion('subir')}><i className="bi bi-arrow-up" /></button>
          <button type="button" className="btn btn-sm btn-light" title="Bajar en la lista" aria-label={`Bajar ${t.nombre}`} disabled={ocupado || ultimo} onClick={() => onAccion('bajar')}><i className="bi bi-arrow-down" /></button>
        </>}
        <button type="button" className="btn btn-sm btn-outline-primary" disabled={ocupado} onClick={onEditar}><i className="bi bi-pencil me-1" />Editar</button>
        {t.activo
          ? <button type="button" className="btn btn-sm btn-outline-secondary" disabled={ocupado} onClick={() => onAccion('baja')}>Dar de baja</button>
          : <button type="button" className="btn btn-sm btn-outline-success" disabled={ocupado} onClick={() => onAccion('activar')}>Reactivar</button>}
        <button type="button" className="btn btn-sm btn-outline-danger" title="Eliminar" aria-label={`Eliminar ${t.nombre}`} disabled={ocupado} onClick={onEliminar}><i className="bi bi-trash3" /></button>
      </div>
    </div>
  )
}

function Formulario({ form, setForm, d, errores }) {
  const cambiar = (k, v) => setForm(f => ({ ...f, [k]: v }))
  const p = PRIORIDAD[form.prioridad]
  return (
    <>
      {errores.length > 0 && <div className="alert alert-danger py-2 small">{errores.map(e => <div key={e}>{e}</div>)}</div>}
      <div className="row g-3">
        <div className="col-md-7">
          <label className="form-label" htmlFor="tr-nombre">Nombre <small className="text-secondary">· lo que ve el vecino</small></label>
          <input id="tr-nombre" className="form-control" maxLength={80} value={form.nombre} onChange={e => cambiar('nombre', e.target.value)} placeholder="Ej.: Pérdida de gas en la cocina" autoFocus />
        </div>
        <div className="col-md-5">
          <label className="form-label" htmlFor="tr-categoria">Categoría</label>
          <input id="tr-categoria" className="form-control" maxLength={40} list="tr-categorias" value={form.categoria} onChange={e => cambiar('categoria', e.target.value)} placeholder="Ej.: Gas" />
          <datalist id="tr-categorias">{d.categorias.map(c => <option key={c} value={c} />)}</datalist>
        </div>
        <div className="col-12">
          <label className="form-label" htmlFor="tr-descripcion">Descripción <small className="text-secondary">· ayuda al vecino a elegir ({160 - (form.descripcion || '').length} caracteres libres)</small></label>
          <input id="tr-descripcion" className="form-control" maxLength={160} value={form.descripcion || ''} onChange={e => cambiar('descripcion', e.target.value)} placeholder="Ej.: Olor a gas en pasillos, cocheras o en una unidad." />
        </div>
        <div className="col-12">
          <span className="form-label d-block">Prioridad</span>
          <div className="d-flex flex-wrap gap-2">
            {d.prioridades.map(x => (
              <button type="button" key={x.valor} className={`prioridad-pill ${PRIORIDAD[x.valor].clase}`}
                style={{ border: form.prioridad === x.valor ? '2px solid currentColor' : '2px solid transparent', padding: '6px 14px', cursor: 'pointer', opacity: form.prioridad === x.valor ? 1 : 0.6 }}
                aria-pressed={form.prioridad === x.valor} onClick={() => cambiar('prioridad', x.valor)}>
                <i className={'bi ' + PRIORIDAD[x.valor].icono + ' me-1'} />{x.nombre}
              </button>
            ))}
          </div>
          <small className="text-secondary d-block mt-1">
            {form.prioridad === 'alta' ? 'Riesgo para las personas: le llega un mail a la administración apenas se carga y otro si a las 2 horas sigue sin atender.'
              : form.prioridad === 'media' ? 'Algo roto que afecta al edificio, sin riesgo inmediato.'
                : 'Quejas, convivencia, limpieza y mantenimiento.'}
            {form.id ? ' El cambio vale para los reclamos nuevos.' : ''}
          </small>
        </div>
        <div className="col-12">
          <span className="form-label d-block">Ícono</span>
          <div className="d-flex flex-wrap gap-2">
            {d.iconos.map(x => (
              <button type="button" key={x.valor} title={x.nombre} aria-label={x.nombre} aria-pressed={form.icono === x.valor}
                className={'btn btn-sm ' + (form.icono === x.valor ? 'btn-primary' : 'btn-light')} style={{ width: 42, height: 42 }}
                onClick={() => cambiar('icono', x.valor)}><i className={'bi ' + x.valor} /></button>
            ))}
          </div>
        </div>
        <div className="col-12">
          <span className="form-label d-block">Así lo ve la administración</span>
          <div className={`reclamo-card ${p.clase}`} style={{ alignItems: 'center' }}>
            <div className="reclamo-icono"><i className={'bi ' + form.icono} /></div>
            <div><span className={'prioridad-pill ' + p.clase}>{p.nombre}</span> <strong className="ms-1">{form.nombre || 'Nombre del tipo'}</strong>
              <div className="small text-secondary">{form.descripcion || 'Descripción'}</div></div>
          </div>
        </div>
      </div>
    </>
  )
}
