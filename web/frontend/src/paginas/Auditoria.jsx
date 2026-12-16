import { useCallback, useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from '../api'
import { Cargando, ErrorCarga, Vacio } from '../componentes/Cargando'
import { useTitulo } from '../componentes/Layout'
import SelectorEdificio from '../componentes/SelectorEdificio'
import { fechaHora } from '../formatos'
import { useSincronizar } from '../sincronizar'

// Registro de auditoría (RF-34), solo para el administrador del sistema: el historial de todos los edificios,
// las cuentas nuevas y las bajas (que no borran nada: el registro queda guardado con la fecha).
const ESTILO = {
  historial: { icono: 'bi-clock-history', clase: 'votacion' },
  alta: { icono: 'bi-person-plus', clase: 'pago' },
  baja: { icono: 'bi-archive', clase: 'reunion' },
}

export default function Auditoria() {
  const [params, setParams] = useSearchParams()
  const [datos, setDatos] = useState(null)
  const [error, setError] = useState('')
  const [aviso, setAviso] = useState('')
  const [texto, setTexto] = useState(params.get('q') || '')

  useTitulo('Auditoría', 'Lo que pasó en la plataforma: historial de los edificios, cuentas nuevas y bajas')

  const cargar = useCallback(() => {
    api.get('/auditoria/?' + params)
      .then(d => { setDatos(d); setAviso('') })
      .catch(e => (datos ? setAviso(e.message) : setError(e.message)))
  }, [params]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(cargar, [cargar])
  useSincronizar(cargar)

  const filtro = (k, v) => {
    const q = new URLSearchParams(params)
    if (v) q.set(k, v); else q.delete(k)
    if (k !== 'pagina') q.delete('pagina')
    setParams(q)
  }
  // La búsqueda se aplica al dejar de escribir
  useEffect(() => {
    const t = setTimeout(() => { if (texto !== (params.get('q') || '')) filtro('q', texto.trim()) }, 400)
    return () => clearTimeout(t)
  }, [texto]) // eslint-disable-line react-hooks/exhaustive-deps

  if (error) return <ErrorCarga error={error} />
  if (!datos) return <Cargando />
  const hayFiltros = ['tipo', 'consorcio', 'desde', 'hasta', 'q'].some(k => params.get(k))
  const r = datos.resumen

  return (
    <>
      <div className="page-header-row">
        <h2>Registro de auditoría</h2>
        <p>Del {datos.desde.split('-').reverse().join('/')} al {datos.hasta.split('-').reverse().join('/')}: {r.historial} del historial, {r.alta} cuentas nuevas y {r.baja} bajas.</p>
      </div>

      <div className="vote-filters">
        <input type="search" className="form-control form-control-sm" style={{ maxWidth: 260 }} maxLength={100}
          placeholder="Buscar en el registro" value={texto} onChange={e => setTexto(e.target.value)} aria-label="Buscar en el registro" />
        <select className="form-select form-select-sm" style={{ maxWidth: 220 }} value={params.get('tipo') || ''} onChange={e => filtro('tipo', e.target.value)} aria-label="Tipo de registro">
          <option value="">Todo</option>
          {datos.tipos.map(t => <option key={t.valor} value={t.valor}>{t.texto}</option>)}
        </select>
        <SelectorEdificio consorcios={datos.consorcios} valor={params.get('consorcio') || ''} onCambiar={v => filtro('consorcio', v)} vacio="Todos los edificios" flotante compacto />
        <div className="d-flex flex-wrap align-items-center gap-2 small">
          <span className="text-secondary">Desde</span>
          <input type="date" className="form-control form-control-sm" style={{ width: 160 }} value={params.get('desde') || datos.desde} max={datos.hasta} onChange={e => filtro('desde', e.target.value)} />
          <span className="text-secondary">hasta</span>
          <input type="date" className="form-control form-control-sm" style={{ width: 160 }} value={params.get('hasta') || datos.hasta} onChange={e => filtro('hasta', e.target.value)} />
        </div>
        {hayFiltros && <button type="button" className="btn btn-link btn-sm p-0" onClick={() => { setTexto(''); setParams({}) }}>Limpiar filtros</button>}
      </div>
      {aviso && <div className="alert alert-warning py-2 small">{aviso}</div>}

      {datos.eventos.length > 0 ? (
        <div className="panel-card mb-3" style={{ height: 'auto' }}>
          {datos.eventos.map((e, i) => (
            <div className="history-row" key={`${e.tipo}-${e.momento}-${i}`}>
              <div className={'history-icon ' + ESTILO[e.tipo].clase}><i className={'bi ' + ESTILO[e.tipo].icono} /></div>
              <div className="flex-grow-1 min-w-0">
                <div className="history-text">{e.titulo}</div>
                <div className="invoice-meta">
                  <span className="chip-soft">{e.tipo_texto}</span>{' '}
                  {fechaHora(e.momento)}
                  {e.edificio && ` · ${e.edificio}`}
                  {e.detalle && ` · ${e.detalle}`}
                  {e.tipo === 'historial' && e.usuario && ` · ${e.usuario}`}
                  {e.tipo === 'historial' && e.borrado && ' · eliminada del historial'}
                </div>
              </div>
            </div>
          ))}
        </div>
      ) : <Vacio icono="bi-shield-check" titulo="No hay registros" texto={hayFiltros ? 'Probá con otros filtros o un período más largo.' : 'Todavía no hay movimientos en este período.'} />}

      {datos.paginas > 1 && (
        <div className="d-flex align-items-center justify-content-center gap-3 mb-4 small">
          <button type="button" className="btn btn-outline-primary btn-sm" disabled={datos.pagina <= 1} onClick={() => filtro('pagina', String(datos.pagina - 1))}>
            <i className="bi bi-chevron-left" /> Anteriores
          </button>
          <span className="text-secondary">Página {datos.pagina} de {datos.paginas} · {datos.total} registros</span>
          <button type="button" className="btn btn-outline-primary btn-sm" disabled={datos.pagina >= datos.paginas} onClick={() => filtro('pagina', String(datos.pagina + 1))}>
            Siguientes <i className="bi bi-chevron-right" />
          </button>
        </div>
      )}
    </>
  )
}
