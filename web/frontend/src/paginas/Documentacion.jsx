import { useCallback, useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../api'
import { Cargando, ErrorCarga, Vacio } from '../componentes/Cargando'
import { useAvisos, useTitulo } from '../componentes/Layout'
import Modal from '../componentes/Modal'
import { fecha, iconoArchivo, plural } from '../formatos'
import SelectorEdificio from '../componentes/SelectorEdificio'
import { useSincronizar } from '../sincronizar'

/*
 * Documentación de los edificios: en un solo lugar, los documentos propios del edificio (reglamento,
 * actas, seguro, planos, certificados) y los archivos que se subieron en otras secciones
 * (contratos, propuestas de proveedores, votaciones, reuniones y comprobantes de pago).
 * La administración y los asistentes suben y gestionan los propios; los propietarios los consultan.
 */

const FILTROS = [
  ['', 'Todos'],
  ['edificio', 'Del edificio'],
  ['contrato', 'Contratos'],
  ['propuesta', 'Propuestas'],
  ['votacion', 'Votaciones'],
  ['reunion', 'Reuniones'],
  ['comprobante', 'Comprobantes'],
]

function Vencimiento({ dias, vencimiento }) {
  if (dias === null || dias === undefined) return null
  if (dias < 0) return <span className="badge text-bg-danger">Vencido el {fecha(vencimiento)}</span>
  if (dias <= 30) return <span className="badge text-bg-warning">Vence en {plural(dias, 'día')}</span>
  return <span className="badge text-bg-light border">Vence el {fecha(vencimiento)}</span>
}

function SubirDocumento({ abierto, onCerrar, datos, onSubido }) {
  const inicial = { consorcio: datos.mis_consorcios[0]?.id || '', categoria: 'reglamento', titulo: '', vencimiento: '', visible: true }
  const [f, setF] = useState(inicial)
  const [archivo, setArchivo] = useState(null)
  const [errores, setErrores] = useState([])
  const [enviando, setEnviando] = useState(false)
  const set = (k, v) => setF(x => ({ ...x, [k]: v }))

  useEffect(() => {
    if (abierto) { setF(inicial); setArchivo(null); setErrores([]) }
  }, [abierto]) // eslint-disable-line react-hooks/exhaustive-deps

  const enviar = async e => {
    e.preventDefault()
    const fd = new FormData()
    fd.append('consorcio', f.consorcio)
    fd.append('categoria', f.categoria)
    fd.append('titulo', f.titulo)
    fd.append('vencimiento', f.vencimiento)
    fd.append('visible_propietarios', f.visible ? 'true' : 'false')
    if (archivo) fd.append('archivo', archivo)
    setEnviando(true)
    try {
      const r = await api.post('/documentos/', fd)
      onSubido(r.mensaje)
    } catch (err) {
      setErrores(err.errores || [err.message])
    } finally {
      setEnviando(false)
    }
  }

  return (
    <Modal abierto={abierto} onCerrar={onCerrar} grande onSubmit={enviar} titulo="Subir documento del edificio"
      pie={<>
        <button type="button" className="btn btn-light" onClick={onCerrar}>Cancelar</button>
        <button type="submit" className="btn btn-primary" disabled={enviando}>{enviando ? 'Subiendo…' : 'Subir documento'}</button>
      </>}>
      {errores.length > 0 && <div className="alert alert-danger py-2">{errores.map(x => <div key={x}>{x}</div>)}</div>}
      <div className="form-section">Qué documento es</div>
      <div className="tipo-picker mb-3">
        {datos.categorias_propias.map(c => (
          <button type="button" key={c.valor} className={'tipo-opcion azul' + (f.categoria === c.valor ? ' active' : '')} onClick={() => set('categoria', c.valor)}>
            <i className={'bi ' + c.icono} /><span>{c.texto}</span>
          </button>
        ))}
      </div>
      <div className="row g-3 mb-3">
        <div className="col-md-5">
          <label className="form-label">Edificio</label>
          <SelectorEdificio consorcios={datos.mis_consorcios} valor={f.consorcio} onCambiar={v => set('consorcio', v)} />
        </div>
        <div className="col-md-7">
          <label className="form-label">Título</label>
          <input className="form-control" value={f.titulo} onChange={e => set('titulo', e.target.value)} maxLength={150}
            placeholder="Ej.: Reglamento de copropiedad, Póliza integral 2026" />
        </div>
        <div className="col-md-7">
          <label className="form-label">Archivo</label>
          <input type="file" className="form-control" accept=".pdf,.doc,.docx,.xls,.xlsx,.csv,.jpg,.jpeg,.png,.webp"
            onChange={e => setArchivo(e.target.files[0] || null)} />
          <small className="text-secondary">PDF, Word, Excel o imagen, de hasta 15 MB.</small>
        </div>
        <div className="col-md-5">
          <label className="form-label">Vencimiento <span className="text-secondary fw-normal">(opcional)</span></label>
          <input type="date" className="form-control" value={f.vencimiento} onChange={e => set('vencimiento', e.target.value)} />
          <small className="text-secondary">Para seguros y certificados: avisa 30 días antes.</small>
        </div>
      </div>
      <div className="form-check form-switch">
        <input className="form-check-input" type="checkbox" id="doc-visible" checked={f.visible} onChange={e => set('visible', e.target.checked)} />
        <label className="form-check-label" htmlFor="doc-visible">Lo pueden ver los propietarios del edificio</label>
      </div>
    </Modal>
  )
}

export default function Documentacion() {
  const avisar = useAvisos()
  const [params, setParams] = useSearchParams()
  const [q, setQ] = useState(params.get('q') || '')
  const [datos, setDatos] = useState(null)
  const [error, setError] = useState('')
  const [subir, setSubir] = useState(false)

  useTitulo('Documentación', 'Los archivos de tus edificios en un solo lugar')

  const cargar = useCallback(() => {
    const p = new URLSearchParams(params)
    if (q.trim()) p.set('q', q.trim()); else p.delete('q')
    return api.get('/documentos/?' + p).then(setDatos).catch(e => setError(e.message))
  }, [params, q])

  useEffect(() => {
    const t = setTimeout(cargar, 250)
    return () => clearTimeout(t)
  }, [cargar])
  useSincronizar(cargar)

  const filtro = (k, v) => {
    const p = new URLSearchParams(params)
    if (v) p.set(k, v); else p.delete(k)
    setParams(p)
  }

  const accion = async (d, tipo) => {
    if (tipo === 'eliminar' && !window.confirm(`¿Eliminar "${d.titulo}"? El archivo se borra y no se puede recuperar.`)) return
    try {
      const r = await api.post(`/documentos/${d.pk}/`, { accion: tipo })
      avisar(r.mensaje)
      cargar()
    } catch (err) {
      (err.errores || [err.message]).forEach(e => avisar(e, 'error'))
    }
  }

  if (error) return <ErrorCarga error={error} />
  if (!datos) return <Cargando />
  const categoria = params.get('categoria') || ''
  const filtros = FILTROS.filter(([valor]) => !valor || datos.conteo[valor] || valor === categoria || (valor === 'edificio' && datos.puede_subir))

  return (
    <>
      <div className="page-header-row d-flex flex-wrap align-items-end justify-content-between gap-3">
        <div>
          <h2>Documentación</h2>
          <p>Reglamento, actas, seguros y planos del edificio, junto con los contratos, propuestas y documentos de votaciones y reuniones.</p>
        </div>
        {datos.puede_subir && (
          <button type="button" className="btn btn-primary" onClick={() => setSubir(true)}>
            <i className="bi bi-cloud-arrow-up me-1" /> Subir documento
          </button>
        )}
      </div>

      {datos.puede_subir && datos.por_vencer.length > 0 && (
        <div className="doc-aviso mb-4">
          <i className="bi bi-alarm" />
          <div className="flex-grow-1">
            <strong>Documentos por vencer</strong>
            {datos.por_vencer.map(d => (
              <div key={d.id} className="small">
                {d.titulo} · {d.consorcio.nombre} · {d.dias_para_vencer < 0 ? `venció el ${fecha(d.vencimiento)}` : `vence el ${fecha(d.vencimiento)}`}
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="vote-filters">
        {datos.mis_consorcios.length > 1 && (
          <SelectorEdificio consorcios={datos.mis_consorcios} valor={params.get('consorcio') || ''} onCambiar={v => filtro('consorcio', v)} vacio="Todos los edificios" flotante compacto />
        )}
        <input type="search" className="form-control form-control-sm" style={{ maxWidth: 260 }} placeholder="Buscar por nombre o título" value={q} onChange={e => setQ(e.target.value)} />
      </div>
      <div className="d-flex flex-wrap gap-2 mb-3">
        {filtros.map(([valor, texto]) => (
          <button type="button" key={valor} className={'chip-filtro' + (categoria === valor ? ' active' : '')} onClick={() => filtro('categoria', valor)}>
            {texto} {valor ? `(${datos.conteo[valor] || 0})` : `(${datos.cantidad})`}
          </button>
        ))}
      </div>

      <div className="panel-card" style={{ height: 'auto' }}>
        {datos.documentos.map(d => (
          <div className="doc-fila" key={d.id}>
            <div className="doc-icono"><i className={'bi ' + iconoArchivo(d.extension)} /></div>
            <div className="flex-grow-1 min-w-0">
              <a href={d.url} target="_blank" rel="noreferrer" className="doc-titulo">{d.propio ? d.titulo : d.nombre}</a>
              <div className="small text-secondary text-truncate">{d.propio ? d.nombre : d.titulo}</div>
              <div className="d-flex flex-wrap align-items-center gap-2 mt-1 small">
                <span className="chip-soft"><i className={'bi ' + d.icono + ' me-1'} />{d.categoria_texto}</span>
                <span className="text-secondary">{d.consorcio.nombre} · {fecha(d.fecha)}</span>
                {d.ganadora && <span className="badge text-bg-success">Contratada</span>}
                <Vencimiento dias={d.dias_para_vencer} vencimiento={d.vencimiento} />
                {d.propio && datos.puede_subir && !d.visible_propietarios && <span className="badge text-bg-secondary">Solo administración</span>}
              </div>
            </div>
            <div className="d-flex gap-1 flex-shrink-0">
              <a href={d.url} target="_blank" rel="noreferrer" className="btn btn-sm btn-light" title="Ver o descargar"><i className="bi bi-download" /></a>
              {d.enlace && <Link to={d.enlace} className="btn btn-sm btn-light" title="Ir a donde se subió"><i className="bi bi-box-arrow-up-right" /></Link>}
              {d.propio && datos.puede_subir && (
                <>
                  <button type="button" className="btn btn-sm btn-light" title={d.visible_propietarios ? 'Ocultar a los propietarios' : 'Mostrar a los propietarios'}
                    onClick={() => accion(d, 'visibilidad')}><i className={'bi ' + (d.visible_propietarios ? 'bi-eye' : 'bi-eye-slash')} /></button>
                  <button type="button" className="btn btn-sm btn-light text-danger" title="Eliminar" onClick={() => accion(d, 'eliminar')}><i className="bi bi-trash" /></button>
                </>
              )}
            </div>
          </div>
        ))}
        {!datos.documentos.length && (
          <Vacio chico icono="bi-folder2-open"
            texto={q || categoria ? 'No hay documentos con esos filtros.' : datos.puede_subir ? 'Todavía no hay documentos. Subí el reglamento o la póliza del edificio para empezar.' : 'Todavía no hay documentos del edificio.'} />
        )}
      </div>

      {datos.puede_subir && (
        <SubirDocumento abierto={subir} onCerrar={() => setSubir(false)} datos={datos}
          onSubido={mensaje => { setSubir(false); avisar(mensaje); cargar() }} />
      )}
    </>
  )
}
