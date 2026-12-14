import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../api'
import { Cargando, ErrorCarga, Vacio } from '../componentes/Cargando'
import { useTitulo } from '../componentes/Layout'
import { fecha, moneda, plural } from '../formatos'
import { PRIORIDAD } from './Reclamos'
import SelectorEdificio from '../componentes/SelectorEdificio'
import { useSincronizar } from '../sincronizar'

/*
 * Resumen mensual de los edificios (administración y asistentes): gastos, deudas, contratos,
 * reclamos, reservas y participación. Se puede ver de todos los edificios o de uno, y guardar en PDF.
 */

/** 30 -> "30 h"; 50 -> "2,1 días" */
function duracion(horas) {
  if (horas === null || horas === undefined) return '—'
  if (horas < 24) return `${Math.round(horas)} h`
  return `${(horas / 24).toLocaleString('es-AR', { maximumFractionDigits: 1 })} días`
}

/** 765000 -> "$765 mil"; 1250000 -> "$1,3 M" (para las etiquetas del gráfico) */
function abreviado(valor) {
  if (!valor) return ''
  if (valor >= 1e6) return `$${(valor / 1e6).toLocaleString('es-AR', { maximumFractionDigits: 1 })} M`
  if (valor >= 1e3) return `$${Math.round(valor / 1e3)} mil`
  return moneda(valor)
}

function Metrica({ icono, fondo, color, valor, texto, detalle }) {
  return (
    <div className="metric-card h-100">
      <div className="metric-icon" style={{ background: fondo, color }}><i className={'bi ' + icono} /></div>
      <div className="min-w-0">
        <p className="metric-value">{valor}</p>
        <span className="metric-label small">{texto}</span>
        {detalle && <div className="small mt-1">{detalle}</div>}
      </div>
    </div>
  )
}

function Panel({ titulo, enlace, textoEnlace, children }) {
  return (
    <div className="panel-card resumen-panel">
      <div className="panel-card-header d-flex justify-content-between align-items-center">
        <h5 className="mb-0">{titulo}</h5>
        {enlace && <Link to={enlace} className="small resumen-no-imprimir">{textoEnlace} <i className="bi bi-arrow-right" /></Link>}
      </div>
      {children}
    </div>
  )
}

function Dato({ valor, texto, clase = '' }) {
  return (
    <div className={'resumen-dato ' + clase}>
      <strong>{valor}</strong>
      <span>{texto}</span>
    </div>
  )
}

export default function Resumen() {
  const [params, setParams] = useSearchParams()
  const [datos, setDatos] = useState(null)
  const [error, setError] = useState('')

  useTitulo('Resumen', 'Cómo estuvo el mes en tus edificios')

  useEffect(() => {
    setDatos(null)
    api.get('/resumen/?' + params).then(setDatos).catch(e => setError(e.message))
  }, [params])
  // Con cambios en la base se actualiza sin vaciar la pantalla
  useSincronizar(() => api.get('/resumen/?' + params).then(setDatos).catch(() => {}))

  const filtro = (k, v) => {
    const p = new URLSearchParams(params)
    if (v) p.set(k, v); else p.delete(k)
    setParams(p)
  }

  if (error) return <ErrorCarga error={error} />
  if (!datos) return <Cargando />
  const { gastos, deudas, contratos, reclamos, reservas, participacion } = datos
  const maximo = Math.max(...gastos.evolucion.map(m => m.total), 1)
  const variacion = gastos.variacion
  const edificios = datos.edificios.length === 1 ? datos.edificios[0] : `${plural(datos.edificios.length, 'edificio')}`

  return (
    <div className="resumen">
      <div className="page-header-row d-flex flex-wrap align-items-end justify-content-between gap-3">
        <div>
          <h2>Resumen de {datos.nombre_mes.toLowerCase()}</h2>
          <p>{edificios} · gastos, deudas, reclamos, reservas y participación del mes.</p>
        </div>
        <div className="d-flex flex-wrap gap-2 resumen-no-imprimir">
          {datos.mis_consorcios.length > 1 && (
            <SelectorEdificio consorcios={datos.mis_consorcios} valor={params.get('consorcio') || ''} onCambiar={v => filtro('consorcio', v)} vacio="Todos los edificios" flotante />
          )}
          <select className="form-select w-auto" value={datos.mes} onChange={e => filtro('mes', e.target.value)}>
            {datos.meses.map(m => <option key={m.valor} value={m.valor}>{m.nombre}</option>)}
          </select>
          <button type="button" className="btn btn-primary" onClick={() => window.print()}>
            <i className="bi bi-file-earmark-pdf me-1" /> Descargar PDF
          </button>
        </div>
      </div>
      <p className="resumen-solo-imprimir small text-secondary">Generado por CONSORA el {fecha(datos.generado)}.</p>

      <div className="row g-3 mb-4">
        <div className="col-6 col-xl-3">
          <Metrica icono="bi-cash-stack" fondo="#eff6ff" color="#2563eb" valor={moneda(Math.round(gastos.total))}
            texto={`gastado en ${plural(gastos.cantidad, 'pago')}`}
            detalle={variacion !== null && (
              <span className={variacion > 0 ? 'text-danger' : 'text-success'}>
                <i className={'bi ' + (variacion > 0 ? 'bi-arrow-up-right' : 'bi-arrow-down-right')} /> {Math.abs(variacion)}% que el mes anterior
              </span>
            )} />
        </div>
        <div className="col-6 col-xl-3">
          <Metrica icono="bi-hourglass-split" fondo="#fef2f2" color="#dc2626" valor={moneda(Math.round(deudas.total_vencidas))}
            texto={`en ${plural(deudas.vencidas, 'deuda vencida', 'deudas vencidas')}`} />
        </div>
        <div className="col-6 col-xl-3">
          <Metrica icono="bi-megaphone" fondo="#fff7ed" color="#ea580c" valor={reclamos.recibidos}
            texto={`${reclamos.recibidos === 1 ? 'reclamo recibido' : 'reclamos recibidos'} · ${reclamos.resueltos} ${reclamos.resueltos === 1 ? 'resuelto' : 'resueltos'}`} />
        </div>
        <div className="col-6 col-xl-3">
          <Metrica icono="bi-calendar2-check" fondo="#ecfdf5" color="#059669" valor={reservas.cantidad}
            texto={`${reservas.cantidad === 1 ? 'reserva' : 'reservas'} · ${moneda(reservas.importe)} a expensas`} />
        </div>
      </div>

      <div className="row g-4 mb-4">
        <div className="col-lg-8">
          <Panel titulo="Gastos" enlace="/facturas" textoEnlace="Facturas procesadas">
            <div className="resumen-barras" aria-label="Gastos de los últimos seis meses">
              {gastos.evolucion.map(m => (
                <div key={m.mes} className={'resumen-barra' + (m.mes === datos.mes ? ' actual' : '')} title={moneda(m.total)}>
                  <span className="resumen-barra-valor">{abreviado(m.total)}</span>
                  <div className="resumen-barra-fondo"><div style={{ height: `${(m.total / maximo) * 100}%` }} /></div>
                  <span className="resumen-barra-mes">{m.nombre}</span>
                </div>
              ))}
            </div>
            <h6 className="fw-bold mt-3 mb-2">Por tipo de gasto</h6>
            {gastos.por_tipo.map(t => (
              <div className="type-sum" key={t.tipo}>
                <div className="d-flex justify-content-between small">
                  <span className="fw-semibold">{t.tipo} <span className="text-secondary fw-normal">({t.cant})</span></span>
                  <span>{moneda(t.total)} · {t.porcentaje}%</span>
                </div>
                <div className="progress mt-1" style={{ height: 6 }}><div className="progress-bar" style={{ width: t.porcentaje + '%' }} /></div>
              </div>
            ))}
            {!gastos.por_tipo.length && <p className="small text-secondary mb-0">No se registraron pagos en el mes.</p>}
          </Panel>
        </div>
        <div className="col-lg-4">
          <Panel titulo="Deudas sin pagar">
            <div className="resumen-datos">
              <Dato valor={moneda(deudas.total)} texto={plural(deudas.pendientes, 'deuda pendiente', 'deudas pendientes')} />
              <Dato valor={moneda(deudas.total_proximas)} texto={`${plural(deudas.proximas, 'vence', 'vencen')} en 30 días`} />
            </div>
            <h6 className="fw-bold mt-3 mb-2">Vencidas</h6>
            {deudas.lista_vencidas.map(d => (
              <div key={d.id} className="resumen-fila">
                <div className="min-w-0">
                  <div className="fw-semibold text-truncate">{d.descripcion}</div>
                  <div className="small text-secondary">{d.consorcio} · venció el {fecha(d.vencimiento)}</div>
                </div>
                <span className="text-danger fw-semibold text-nowrap">{moneda(d.importe)}</span>
              </div>
            ))}
            {!deudas.lista_vencidas.length && <p className="small text-secondary mb-0">No hay deudas vencidas.</p>}
          </Panel>
        </div>
      </div>

      <div className="row g-4 mb-4">
        <div className="col-lg-6">
          <Panel titulo="Reclamos" enlace="/notificaciones" textoEnlace="Ver reclamos">
            <p className="small text-secondary mb-2">Recibidos en el mes, por prioridad</p>
            <div className="d-flex gap-2 mb-3">
              {Object.entries(PRIORIDAD).map(([clave, p]) => (
                <div key={clave} className={'resumen-prioridad ' + p.clase}>
                  <strong>{reclamos.recibidos_prioridad[clave]}</strong><span>{p.nombre}</span>
                </div>
              ))}
            </div>
            <div className="resumen-datos">
              <Dato valor={reclamos.resueltos} texto={reclamos.resueltos === 1 ? 'resuelto en el mes' : 'resueltos en el mes'} />
              <Dato valor={duracion(reclamos.horas_promedio)} texto="tiempo promedio de resolución" />
              <Dato valor={Object.values(reclamos.abiertos).reduce((a, b) => a + b, 0)} texto="abiertos hoy" />
            </div>
            {reclamos.por_tipo.length > 0 && <h6 className="fw-bold mt-3 mb-2">Lo más reclamado</h6>}
            {reclamos.por_tipo.map(t => (
              <div key={t.tipo} className="resumen-fila">
                <span className="min-w-0 text-truncate"><i className={`bi ${t.icono} me-2 ${PRIORIDAD[t.prioridad].clase} resumen-icono`} />{t.tipo}</span>
                <span className="fw-semibold">{t.cant}</span>
              </div>
            ))}
          </Panel>
        </div>
        <div className="col-lg-6">
          <Panel titulo="Contratos y trabajos" enlace="/contratos" textoEnlace="Ver contratos">
            <div className="resumen-datos">
              <Dato valor={contratos.vigentes} texto={contratos.vigentes === 1 ? 'contrato vigente' : 'contratos vigentes'} />
              <Dato valor={moneda(contratos.saldo)} texto="saldo por pagar en cuotas" />
              <Dato valor={contratos.en_proceso} texto={contratos.en_proceso === 1 ? 'trabajo en proceso' : 'trabajos en proceso'} />
              <Dato valor={contratos.terminados_mes} texto="terminados en el mes" />
            </div>
          </Panel>
          <div className="mt-4">
            <Panel titulo="Participación" enlace="/votaciones" textoEnlace="Ver votaciones">
              <div className="resumen-datos">
                <Dato valor={participacion.participacion === null ? '—' : participacion.participacion + '%'} texto="votaron en las votaciones cerradas" />
                <Dato valor={participacion.votaciones_cerradas} texto="votaciones cerradas en el mes" />
                <Dato valor={participacion.votaciones_abiertas} texto="votaciones abiertas hoy" />
                <Dato valor={participacion.reuniones} texto={`reuniones (${participacion.reuniones_virtuales} virtuales)`} />
              </div>
            </Panel>
          </div>
        </div>
      </div>

      <div className="row g-4">
        <div className="col-lg-5">
          <Panel titulo="Reservas por espacio" enlace="/reservas" textoEnlace="Ver reservas">
            {reservas.por_espacio.map(e => (
              <div key={e.espacio} className="resumen-fila">
                <span>{e.espacio}</span>
                <span className="text-secondary small">{plural(e.cant, 'reserva')}{e.total ? ` · ${moneda(e.total)}` : ''}</span>
              </div>
            ))}
            {!reservas.por_espacio.length && <p className="small text-secondary mb-0">No hubo reservas en el mes.</p>}
          </Panel>
        </div>
        <div className="col-lg-7">
          <Panel titulo="Lo que pasó en el mes" enlace="/historial" textoEnlace="Historial completo">
            {datos.hechos.map(h => (
              <div key={h.id} className="resumen-fila align-items-start">
                <div className="min-w-0">
                  <div>{h.descripcion}</div>
                  <div className="small text-secondary">{fecha(h.fecha)} · {h.categoria}{datos.edificios.length > 1 ? ` · ${h.consorcio}` : ''}</div>
                </div>
              </div>
            ))}
            {!datos.hechos.length && <Vacio chico icono="bi-clock-history" texto="No hay movimientos registrados en el mes." />}
          </Panel>
        </div>
      </div>
    </div>
  )
}
