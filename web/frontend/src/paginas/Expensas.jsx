import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../api'
import { Cargando, ErrorCarga, Vacio } from '../componentes/Cargando'
import { useAvisos, useTitulo } from '../componentes/Layout'
import Modal from '../componentes/Modal'
import AvisoMercadoPago, { useMercadoPagoCaido } from '../componentes/AvisoMercadoPago'
import { fecha, moneda } from '../formatos'
import { useSesion } from '../sesion'
import SelectorEdificio from '../componentes/SelectorEdificio'
import { useSincronizar } from '../sincronizar'

/*
 * Expensas (tablas liquidacion_expensa, expensa_unidad y pago_expensa).
 * Propietario: la expensa del mes con el detalle por rubro, el historial y el pago.
 * Administración: liquidaciones del edificio, cobranza por unidad, transferencias a revisar, recordatorios a las
 * unidades morosas y conciliación del extracto bancario.
 */

const ESTADO = {
  pendiente: { texto: 'Pendiente', clase: 'pendiente', icono: 'bi-clock' },
  informada: { texto: 'Informada, en revisión', clase: 'revision', icono: 'bi-hourglass-split' },
  pagada: { texto: 'Pagada', clase: 'pagada', icono: 'bi-check-circle-fill' },
  arrastrada: { texto: 'Pasó al mes siguiente', clase: 'arrastrada', icono: 'bi-arrow-return-right' },
}

const ESTADO_LIQUIDACION = {
  borrador: { texto: 'Borrador', clase: 'revision', icono: 'bi-pencil' },
  emitida: { texto: 'Emitida', clase: 'pagada', icono: 'bi-send-check' },
  cerrada: { texto: 'Cerrada', clase: 'arrastrada', icono: 'bi-lock' },
}

const MEDIOS = [
  { id: 'mercado_pago', nombre: 'Mercado Pago', logo: '/static/img/logos/logo_mercado_pago.png', detalle: 'Con dinero en cuenta, tarjeta de débito o crédito.' },
  { id: 'transferencia', nombre: 'Transferencia bancaria', icono: 'bi-bank', detalle: 'Desde tu banco o desde Mercado Pago, a la cuenta del consorcio; después adjuntás el comprobante.' },
]

function Metrica({ icono, fondo, color, valor, texto }) {
  return (
    <div className="metric-card h-100">
      <div className="metric-icon" style={{ background: fondo, color }}><i className={'bi ' + icono} /></div>
      <div className="min-w-0">
        <p className="metric-value text-nowrap" style={String(valor).length > 12 ? { fontSize: '1.2rem' } : undefined}>{valor}</p>
        <span className="metric-label small">{texto}</span>
      </div>
    </div>
  )
}

function Estado({ estado, tabla = ESTADO }) {
  const e = tabla[estado] || { texto: estado, clase: '', icono: 'bi-circle' }
  return <span className={'expensa-estado ' + e.clase}><i className={'bi ' + e.icono} /> {e.texto}</span>
}

export default function Expensas() {
  const { usuario } = useSesion()
  return usuario.es_propietario ? <ExpensasPropietario /> : <ExpensasAdministracion />
}

/* ------------------------------------------------------------------------ */
/* Propietario                                                              */
/* ------------------------------------------------------------------------ */

const aprobado = e => e.pagos.find(p => p.estado === 'aprobado')
/** Recargo incluido en los pagos aprobados: lo pagado es el total más ese recargo. */
const recargoPagado = e => e.pagos.filter(p => p.estado === 'aprobado').reduce((a, p) => a + p.recargo, 0)

function ExpensasPropietario() {
  const avisar = useAvisos()
  const [d, setD] = useState(null)
  const [error, setError] = useState('')
  const [unidad, setUnidad] = useState('')
  const [pagando, setPagando] = useState(false)
  const [verPago, setVerPago] = useState(null)

  useTitulo('Expensas', 'Lo que pagás cada mes por tu unidad')

  const cargar = useCallback(() => {
    api.get('/expensas/' + (unidad ? `?unidad=${unidad}` : '')).then(setD).catch(e => setError(e.message))
  }, [unidad])
  useEffect(cargar, [cargar])
  useSincronizar(cargar)

  // Vuelta desde el checkout de Mercado Pago (?pago=aprobado|pendiente|rechazado): el pago ya quedó registrado
  const [params, setParams] = useSearchParams()
  useEffect(() => {
    const resultado = params.get('pago')
    if (!resultado) return
    if (resultado === 'aprobado') avisar('Pagaste la expensa con Mercado Pago.')
    else if (resultado === 'pendiente') avisar('El pago quedó pendiente de acreditación en Mercado Pago.', 'info')
    else avisar('El pago con Mercado Pago no se completó.', 'error')
    setParams({}, { replace: true })
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  // Desde la app (botón Mercado Pago): abre el pago de la expensa del mes
  const irAPagar = params.get('pagar') === '1'
  useEffect(() => {
    if (!irAPagar || !d) return
    if (d.actual && !aprobado(d.actual)) setPagando(true)
    setParams({}, { replace: true })
  }, [irAPagar, d]) // eslint-disable-line react-hooks/exhaustive-deps

  if (error) return <ErrorCarga error={error} />
  if (!d) return <Cargando />
  if (!d.unidad) return <Vacio icono="bi-cash-coin" titulo="Todavía no tenés una unidad asignada" texto="Cuando la administración te asigne tu unidad vas a ver acá tus expensas." />
  if (!d.actual) return <Vacio icono="bi-cash-coin" titulo="Todavía no hay expensas" texto={`La administración de ${d.consorcio.nombre} todavía no emitió ninguna liquidación.`} />

  const actual = d.actual
  const det = actual.detalle
  const coef = d.unidad.coeficiente.toLocaleString('es-AR')
  const historial = d.historial
  const pagos = historial.flatMap(h => h.pagos.filter(p => p.estado === 'aprobado'))
  const ultimoPago = pagos[0]
  const anteriores = historial.slice(1, 4)
  const promedio = anteriores.length ? anteriores.reduce((a, h) => a + h.total, 0) / anteriores.length : null
  const variacion = historial[1] ? Math.round((actual.total / historial[1].total - 1) * 1000) / 10 : null
  const rechazado = actual.estado === 'pendiente' && actual.pagos.find(p => p.estado === 'rechazado')
  const informado = actual.pagos.find(p => p.estado === 'en_revision')
  const puedePagar = actual.estado === 'pendiente' && actual.a_pagar > 0

  const pagado = async () => { setPagando(false); cargar() }

  return (
    <div className="expensas">
      <div className="page-header-row d-flex flex-wrap align-items-end justify-content-between gap-3">
        <div>
          <h2>Expensas</h2>
          <p>{d.consorcio.nombre} · Unidad {d.unidad.nombre} · Coeficiente {coef}%</p>
        </div>
        {d.unidades.length > 1 && (
          <select className="form-select w-auto" value={d.unidad.id} onChange={e => setUnidad(e.target.value)}>
            {d.unidades.map(u => <option key={u.id} value={u.id}>{u.consorcio} · {u.nombre}</option>)}
          </select>
        )}
      </div>

      {rechazado && (
        <div className="alert alert-danger small d-flex gap-2 align-items-start">
          <i className="bi bi-x-octagon-fill mt-1" />
          <div><strong>La administración rechazó la transferencia que informaste.</strong> Motivo: {rechazado.motivo_rechazo}. Podés volver a pagar.</div>
        </div>
      )}

      {/* Expensa del mes */}
      <div className={'expensa-hero mb-4' + (actual.estado === 'pagada' ? ' al-dia' : '')}>
        <div className="flex-grow-1 min-w-0">
          <div className="expensa-hero-etiqueta">Expensa de {actual.periodo_texto.toLowerCase()}</div>
          <div className="expensa-hero-importe">{moneda(puedePagar ? actual.a_pagar : actual.total + recargoPagado(actual))}</div>
          <div className="expensa-hero-vence">
            {actual.estado === 'pendiente' ? (
              <>
                <span><i className="bi bi-calendar-event" /> 1.er vencimiento: <strong>{fecha(actual.vencimiento)}</strong>
                  {actual.recargo_hoy > 0 && <> · vencido, recargo {moneda(actual.recargo_hoy)}</>}</span>
                <span><i className="bi bi-calendar-plus" /> 2.º vencimiento: <strong>{fecha(actual.segundo_vencimiento)}</strong> · {moneda(actual.importe_segundo)} (+{actual.recargo_pct.toLocaleString('es-AR')}%)</span>
                {actual.pagado > 0 && <span><i className="bi bi-wallet2" /> Ya pagaste {moneda(actual.pagado)} de {moneda(actual.total)}.</span>}
              </>
            ) : actual.estado === 'informada' ? (
              <span><i className="bi bi-hourglass-split" /> Informaste el pago por transferencia el {fecha(informado?.fecha)}. La administración lo está revisando.</span>
            ) : (
              <span><i className="bi bi-check-circle-fill" /> Pagada el {fecha(actual.pagada_en)}{aprobado(actual) && <> con {aprobado(actual).medio_texto}</>}. ¡Estás al día!</span>
            )}
          </div>
        </div>
        <div className="expensa-hero-acciones">
          {puedePagar
            ? <button type="button" className="btn btn-light btn-lg fw-semibold" onClick={() => setPagando(true)}><i className="bi bi-credit-card me-2" />Pagar expensa</button>
            : aprobado(actual) && <button type="button" className="btn btn-light fw-semibold" onClick={() => setVerPago({ expensa: actual, pago: aprobado(actual) })}><i className="bi bi-receipt me-2" />Ver comprobante</button>}
          <button type="button" className="btn btn-outline-light" onClick={() => window.print()}>
            <i className="bi bi-printer me-2" />Imprimir liquidación
          </button>
        </div>
      </div>

      <div className="row g-3 mb-4">
        <div className="col-12 col-sm-6 col-xl-3">
          <Metrica icono="bi-wallet2" fondo="#fef2f2" color="#dc2626" valor={moneda(puedePagar ? actual.a_pagar : 0)} texto="saldo a pagar" />
        </div>
        <div className="col-12 col-sm-6 col-xl-3">
          <Metrica icono="bi-graph-up-arrow" fondo="#fff7ed" color="#ea580c" valor={variacion === null ? '—' : `${variacion > 0 ? '+' : ''}${variacion.toLocaleString('es-AR')}%`} texto="respecto del mes anterior" />
        </div>
        <div className="col-12 col-sm-6 col-xl-3">
          <Metrica icono="bi-check2-circle" fondo="#ecfdf5" color="#059669" valor={ultimoPago ? fecha(ultimoPago.fecha) : '—'} texto={ultimoPago ? `último pago · ${ultimoPago.medio_texto}` : 'último pago'} />
        </div>
        <div className="col-12 col-sm-6 col-xl-3">
          <Metrica icono="bi-bar-chart" fondo="#eff6ff" color="#2563eb" valor={promedio === null ? '—' : moneda(Math.round(promedio))} texto={`promedio de los últimos ${anteriores.length || 3} meses`} />
        </div>
      </div>

      <div className="row g-4">
        {/* Detalle de la liquidación */}
        <div className="col-lg-7">
          <div className="panel-card" style={{ height: 'auto' }}>
            <div className="panel-card-header d-flex justify-content-between align-items-center">
              <h5 className="mb-0">Detalle de {actual.periodo_texto.toLowerCase()}</h5>
              <span className="chip-soft">Tu parte: {coef}%</span>
            </div>
            <div className="expensa-rubro expensa-rubro-cabecera">
              <span>Rubro</span><span>Total del edificio</span><span>Tu parte</span>
            </div>
            {['ordinaria', 'extraordinaria'].map(g => det.rubros.some(r => r.grupo === g) && (
              <div key={g}>
                <div className="expensa-grupo">Expensas {g}s</div>
                {det.rubros.filter(r => r.grupo === g).map((r, i) => (
                  <div className="expensa-rubro" key={i}>
                    <span className="d-flex align-items-center gap-2 min-w-0"><i className={'bi ' + r.icono + ' expensa-rubro-icono'} />
                      <span>{r.nombre}{r.prorrateo === 'partes_iguales' && <small className="text-secondary"> · en partes iguales</small>}</span></span>
                    <span className="text-secondary">{moneda(r.total)}</span>
                    <span className="fw-semibold">{moneda(r.parte)}</span>
                  </div>
                ))}
              </div>
            ))}
            {(det.particulares.length > 0 || det.saldo_anterior > 0) && <div className="expensa-grupo">Cargos de tu unidad</div>}
            {det.particulares.map((p, i) => (
              <div className="expensa-rubro" key={i}>
                <span className="d-flex align-items-center gap-2 min-w-0"><i className={'bi ' + (p.icono || 'bi-receipt') + ' expensa-rubro-icono'} /><span>{p.nombre}</span></span>
                <span className="text-secondary">—</span>
                <span className="fw-semibold">{moneda(p.importe)}</span>
              </div>
            ))}
            {det.saldo_anterior > 0 && (
              <div className="expensa-rubro">
                <span className="d-flex align-items-center gap-2 min-w-0"><i className="bi bi-arrow-return-right expensa-rubro-icono" /><span>Saldo impago del mes anterior</span></span>
                <span className="text-secondary">—</span>
                <span className="fw-semibold text-danger">{moneda(det.saldo_anterior)}</span>
              </div>
            )}
            {det.intereses > 0 && (
              <div className="expensa-rubro">
                <span className="d-flex align-items-center gap-2 min-w-0"><i className="bi bi-percent expensa-rubro-icono" /><span>Intereses por mora</span></span>
                <span className="text-secondary">—</span>
                <span className="fw-semibold text-danger">{moneda(det.intereses)}</span>
              </div>
            )}
            <div className="data-row total mt-2"><span>Total del mes</span><span>{moneda(det.total)}</span></div>
          </div>
        </div>

        {/* Historial */}
        <div className="col-lg-5">
          <div className="panel-card" style={{ height: 'auto' }}>
            <div className="panel-card-header"><h5 className="mb-0">Historial de expensas</h5></div>
            {historial.map(h => {
              const p = aprobado(h)
              const recargo = recargoPagado(h)
              return (
                <div className="invoice-row" key={h.id}>
                  <div className={'invoice-icon' + (h.estado === 'pendiente' ? ' pending' : '')}><i className={'bi ' + (h.estado === 'pagada' ? 'bi-receipt' : h.estado === 'arrastrada' ? 'bi-arrow-return-right' : 'bi-hourglass-split')} /></div>
                  <div className="flex-grow-1 min-w-0">
                    <div className="invoice-title">{h.periodo_texto}</div>
                    <div className="invoice-meta">
                      {h.estado === 'pagada' ? `Pagada el ${fecha(h.pagada_en)}${p ? ` · ${p.medio_texto}` : ''}`
                        : h.estado === 'arrastrada' ? 'Impaga: el saldo pasó al mes siguiente' : `Vence el ${fecha(h.vencimiento)}`}
                      {recargo > 0 && <span className="text-danger"> · recargo {moneda(recargo)}</span>}
                    </div>
                  </div>
                  <div className="text-end">
                    <div className="fw-semibold text-nowrap">{moneda(h.total + recargo)}</div>
                    <Estado estado={h.estado} />
                  </div>
                  {p && (
                    <button type="button" className="btn-icon-soft" title="Ver comprobante" onClick={() => setVerPago({ expensa: h, pago: p })}><i className="bi bi-eye" /></button>
                  )}
                </div>
              )
            })}
          </div>

          {d.fondo?.hay_movimientos && (
            <div className="panel-card mt-4" style={{ height: 'auto' }}>
              <div className="panel-card-header d-flex justify-content-between align-items-center">
                <h5 className="mb-0">Fondo de reserva del edificio</h5>
                <span className="fw-bold text-success text-nowrap">{moneda(d.fondo.saldo)}</span>
              </div>
              <p className="small text-secondary mb-1">Se forma con el aporte de cada expensa. En los últimos 12 meses se aportaron {moneda(d.fondo.aportado_12m)} y se usaron {moneda(d.fondo.usado_12m)}.</p>
              <MovimientosFondo movimientos={d.fondo.movimientos} />
            </div>
          )}

          {d.cuenta && (
            <div className="panel-card mt-4" style={{ height: 'auto' }}>
              <div className="panel-card-header"><h5 className="mb-0">Cuenta del consorcio</h5></div>
              <p className="small text-secondary mb-2">Para pagar por transferencia desde tu banco o desde Mercado Pago.</p>
              <DatosCuenta cuenta={d.cuenta} avisar={avisar} />
            </div>
          )}
        </div>
      </div>

      <PagoExpensa abierto={pagando} onCerrar={() => setPagando(false)} expensa={actual} cuenta={d.cuenta}
        mercadopago={d.mercadopago} onPagado={pagado} avisar={avisar} />

      <Modal titulo={verPago ? `Comprobante · ${verPago.expensa.periodo_texto}` : ''} abierto={!!verPago} onCerrar={() => setVerPago(null)}>
        {verPago && (
          <div className="expensa-comprobante">
            <div className="expensa-comprobante-ok"><i className="bi bi-check-circle-fill" /></div>
            <h5 className="fw-bold text-center mb-1">{moneda(verPago.pago.importe)}</h5>
            <p className="text-center text-secondary small mb-3">Expensa de {verPago.expensa.periodo_texto.toLowerCase()}</p>
            <div className="data-row"><span>Unidad</span><span>{d.unidad.nombre} · {d.consorcio.nombre}</span></div>
            <div className="data-row"><span>Fecha de pago</span><span>{fecha(verPago.pago.fecha)}</span></div>
            <div className="data-row"><span>Medio</span><span>{verPago.pago.medio_texto}</span></div>
            <div className="data-row"><span>N.º de operación</span><span>{verPago.pago.nro_operacion}</span></div>
            {verPago.pago.recargo > 0 && <div className="data-row"><span>Recargo por pago fuera de término</span><span>{moneda(verPago.pago.recargo)}</span></div>}
            {verPago.pago.comprobante && <div className="data-row"><span>Comprobante</span><span><a href={verPago.pago.comprobante} target="_blank" rel="noreferrer">Ver archivo</a></span></div>}
          </div>
        )}
      </Modal>
    </div>
  )
}

function DatosCuenta({ cuenta, avisar }) {
  const copiar = (texto, que) => {
    navigator.clipboard?.writeText(texto)
    avisar(`${que} copiado.`, 'info')
  }
  return (
    <>
      <div className="data-row"><span>Banco</span><span>{cuenta.banco}</span></div>
      <div className="data-row"><span>Titular</span><span>{cuenta.titular}</span></div>
      <div className="data-row"><span>CUIT</span><span>{cuenta.cuit}</span></div>
      <div className="data-row align-items-center">
        <span>CBU</span>
        <span className="d-flex align-items-center gap-1">{cuenta.cbu}
          <button type="button" className="btn-icon-soft" title="Copiar CBU" onClick={() => copiar(cuenta.cbu, 'CBU')}><i className="bi bi-copy" /></button>
        </span>
      </div>
      {cuenta.alias && (
        <div className="data-row align-items-center">
          <span>Alias</span>
          <span className="d-flex align-items-center gap-1">{cuenta.alias}
            <button type="button" className="btn-icon-soft" title="Copiar alias" onClick={() => copiar(cuenta.alias, 'Alias')}><i className="bi bi-copy" /></button>
          </span>
        </div>
      )}
    </>
  )
}

/** Pago de la expensa en pasos: elegir el medio, (transferencia: adjuntar comprobante), procesando y listo. */
function PagoExpensa({ abierto, onCerrar, expensa, cuenta, mercadopago, onPagado, avisar }) {
  const [paso, setPaso] = useState('medio') // medio | transferencia | procesando | listo
  const [medio, setMedio] = useState(null)
  const [archivo, setArchivo] = useState(null)
  const [nro, setNro] = useState('')
  const [pago, setPago] = useState(null)
  const mpCaido = useMercadoPagoCaido()

  useEffect(() => { if (abierto) { setPaso('medio'); setMedio(null); setArchivo(null); setNro(''); setPago(null) } }, [abierto])

  const fallo = e => { avisar(e.errores?.[0] || e.message, 'error'); setPaso(medio === 'transferencia' ? 'transferencia' : 'medio') }

  const pagar = async m => {
    setMedio(m)
    if (m === 'transferencia') { setPaso('transferencia'); return }
    setPaso('procesando')
    try {
      const r = await api.post(`/expensas/${expensa.id}/pagar/`, { medio: 'mercado_pago' })
      // Con Mercado Pago configurado se va a su checkout; el pago se registra al volver
      if (r.configurado && r.url) { window.location.href = r.url; return }
      setPago(r.pago); setPaso('listo'); avisar(r.mensaje)
    } catch (e) { avisar(e.errores?.[0] || e.message, 'error'); setPaso('medio') }
  }

  const informar = async () => {
    setPaso('procesando')
    const datos = new FormData()
    datos.append('medio', 'transferencia')
    if (archivo) datos.append('comprobante', archivo)
    if (nro.trim()) datos.append('nro_operacion', nro.trim())
    try {
      const r = await api.post(`/expensas/${expensa.id}/pagar/`, datos)
      setPago(r.pago); setPaso('listo'); avisar(r.mensaje)
    } catch (e) { fallo(e) }
  }

  const cerrar = () => { if (paso === 'listo') onPagado(); else onCerrar() }
  const titulo = { medio: 'Pagar expensa', transferencia: 'Pagar por transferencia', procesando: 'Procesando el pago', listo: medio === 'transferencia' ? 'Pago informado' : 'Pago realizado' }[paso]
  const transferencia = medio === 'transferencia'

  return (
    <Modal titulo={titulo} abierto={abierto} onCerrar={paso === 'procesando' ? () => {} : cerrar} pie={
      paso === 'transferencia' ? (
        <>
          <button type="button" className="btn btn-outline-secondary btn-sm" onClick={() => setPaso('medio')}>Volver</button>
          <button type="button" className="btn btn-primary btn-sm px-3" disabled={!archivo && !nro.trim()} onClick={informar}>Informar pago</button>
        </>
      ) : paso === 'listo' ? <button type="button" className="btn btn-primary btn-sm px-3" onClick={cerrar}>Listo</button> : null
    }>
      {paso === 'medio' && (
        <>
          <div className="expensa-pago-resumen">
            <span className="text-secondary small">Expensa de {expensa.periodo_texto.toLowerCase()} · vence el {fecha(expensa.vencimiento)}</span>
            <strong>{moneda(expensa.a_pagar)}</strong>
            {expensa.recargo_hoy > 0 && <small className="text-danger">Incluye {moneda(expensa.recargo_hoy)} de recargo por pago fuera de término</small>}
          </div>
          {mpCaido && <AvisoMercadoPago />}
          <p className="small fw-semibold mb-2">¿Cómo querés pagar?</p>
          {MEDIOS.filter(m => m.id !== 'transferencia' || cuenta).map(m => (
            <button type="button" key={m.id} className="expensa-medio" onClick={() => pagar(m.id)}
              disabled={mpCaido && m.id === 'mercado_pago'} style={mpCaido && m.id === 'mercado_pago' ? { opacity: 0.5, cursor: 'not-allowed' } : undefined}>
              <span className="expensa-medio-logo">{m.logo ? <img src={m.logo} alt={m.nombre} /> : <i className={'bi ' + m.icono} />}</span>
              <span className="flex-grow-1 text-start">
                <span className="d-block fw-semibold">{m.nombre}</span>
                <small className="text-secondary">{m.detalle}</small>
              </span>
              <i className="bi bi-chevron-right text-secondary" />
            </button>
          ))}
          {!mercadopago && <p className="small text-secondary text-center mt-3 mb-0">Mercado Pago no está configurado en este servidor: el pago se aprueba directamente.</p>}
        </>
      )}

      {paso === 'transferencia' && cuenta && (
        <>
          <div className="expensa-pago-resumen">
            <span className="text-secondary small">Transferí exactamente</span>
            <strong>{moneda(expensa.a_pagar)}</strong>
          </div>
          <DatosCuenta cuenta={cuenta} avisar={avisar} />
          <label className="expensa-adjuntar mt-3">
            <i className={'bi ' + (archivo ? 'bi-file-earmark-check text-success' : 'bi-cloud-arrow-up')} />
            <span className="fw-semibold">{archivo ? archivo.name : 'Adjuntá el comprobante de la transferencia'}</span>
            <small className="text-secondary">{archivo ? 'Tocá para cambiarlo' : 'PDF o imagen, hasta 10 MB'}</small>
            <input type="file" accept="application/pdf,image/*" hidden onChange={e => setArchivo(e.target.files[0] || null)} />
          </label>
          <label className="form-label small fw-semibold mt-3">N.º de operación (opcional si adjuntás el comprobante)</label>
          <input className="form-control" maxLength={60} value={nro} onChange={e => setNro(e.target.value)} />
        </>
      )}

      {paso === 'procesando' && (
        <div className="text-center py-4">
          <div className="spinner-border text-primary mb-3" />
          <p className="mb-0 fw-semibold">{transferencia ? 'Enviando el comprobante…' : 'Conectando con Mercado Pago…'}</p>
          <small className="text-secondary">No cierres esta ventana.</small>
        </div>
      )}

      {paso === 'listo' && pago && (
        <div className="expensa-comprobante">
          <div className={'expensa-comprobante-ok' + (transferencia ? ' revision' : '')}>
            <i className={'bi ' + (transferencia ? 'bi-hourglass-split' : 'bi-check-circle-fill')} />
          </div>
          <h5 className="fw-bold text-center mb-1">{moneda(pago.importe)}</h5>
          <p className="text-center text-secondary small mb-3">
            {transferencia
              ? 'La administración va a revisar el comprobante y te avisa cuando lo acredite.'
              : `Expensa de ${expensa.periodo_texto.toLowerCase()} pagada con Mercado Pago.`}
          </p>
          <div className="data-row"><span>Fecha</span><span>{fecha(pago.fecha)}</span></div>
          <div className="data-row"><span>Medio</span><span>{pago.medio_texto}</span></div>
          <div className="data-row"><span>{transferencia && archivo ? 'Comprobante' : 'N.º de operación'}</span><span>{transferencia && archivo ? archivo.name : pago.nro_operacion}</span></div>
        </div>
      )}
    </Modal>
  )
}

/* ------------------------------------------------------------------------ */
/* Administración                                                           */
/* ------------------------------------------------------------------------ */

function ExpensasAdministracion() {
  const avisar = useAvisos()
  const [d, setD] = useState(null)
  const [error, setError] = useState('')
  const [consorcio, setConsorcio] = useState('')
  const [liquidacion, setLiquidacion] = useState('')
  const [ocupado, setOcupado] = useState(false)
  const [rechazando, setRechazando] = useState(null)
  const [nuevoGasto, setNuevoGasto] = useState(false)
  const [periodo, setPeriodo] = useState(new Date().toLocaleDateString('en-CA').slice(0, 7))

  useTitulo('Expensas', 'Liquidaciones y cobranza de los edificios')

  const cargar = useCallback(() => {
    const q = new URLSearchParams()
    if (consorcio) q.set('consorcio', consorcio)
    if (liquidacion) q.set('liquidacion', liquidacion)
    api.get('/expensas/administracion/?' + q).then(setD).catch(e => setError(e.message))
  }, [consorcio, liquidacion])
  useEffect(cargar, [cargar])
  useSincronizar(cargar)

  const enviar = async (url, datos, { recargar = true } = {}) => {
    setOcupado(true)
    try {
      const r = await api.post(url, datos)
      avisar(r.mensaje)
      if (recargar) cargar()
      return r
    } catch (e) {
      avisar(e.errores?.[0] || e.message, 'error')
      return null
    } finally { setOcupado(false) }
  }
  const accion = (accion, extra = {}) => enviar('/expensas/administracion/', { consorcio: d.consorcio.id, liquidacion: d.actual?.id, accion, ...extra })

  if (error) return <ErrorCarga error={error} />
  if (!d) return <Cargando />
  if (!d.consorcio) return <Vacio icono="bi-cash-coin" titulo="No tenés edificios" texto="Cuando tengas edificios a cargo vas a ver acá sus liquidaciones." />

  const a = d.actual
  const borrador = a?.estado === 'borrador'
  const generar = async () => {
    const r = await accion('generar', { periodo, liquidacion: undefined })
    if (r?.id) setLiquidacion(String(r.id))
  }

  return (
    <div className="expensas">
      <div className="page-header-row d-flex flex-wrap align-items-end justify-content-between gap-3">
        <div>
          <h2>Expensas</h2>
          <p>{d.consorcio.nombre} · {d.coeficientes.unidades} unidades{!d.coeficientes.ok && <span className="text-danger"> · los coeficientes suman {d.coeficientes.suma.toLocaleString('es-AR')}%</span>}</p>
        </div>
        <div className="d-flex flex-wrap gap-2 align-items-center">
          {d.consorcios.length > 1 && (
            <SelectorEdificio consorcios={d.consorcios} valor={d.consorcio.id} onCambiar={v => { setConsorcio(v); setLiquidacion('') }} flotante />
          )}
          <input type="month" className="form-control w-auto" value={periodo} onChange={e => setPeriodo(e.target.value)} />
          <button type="button" className="btn btn-primary" disabled={ocupado} onClick={generar}><i className="bi bi-plus-lg me-1" /> Nueva liquidación</button>
        </div>
      </div>

      {d.a_revisar.length > 0 && (
        <div className="panel-card mb-4" style={{ height: 'auto' }}>
          <div className="panel-card-header d-flex align-items-center justify-content-between">
            <h5 className="mb-0">Transferencias para revisar</h5>
            <span className="chip-soft">{d.a_revisar.length}</span>
          </div>
          {d.a_revisar.map(p => (
            <div className="invoice-row" key={p.id}>
              <div className="invoice-icon pending"><i className="bi bi-bank" /></div>
              <div className="flex-grow-1 min-w-0">
                <div className="invoice-title">Unidad {p.unidad} · {p.periodo_texto}</div>
                <div className="invoice-meta">{p.vecino || 'Sin ocupante'} · informada el {fecha(p.fecha)}{p.nro_operacion && ` · operación ${p.nro_operacion}`}
                  {p.comprobante && <> · <a href={p.comprobante} target="_blank" rel="noreferrer">ver comprobante</a></>}</div>
              </div>
              <div className="fw-semibold text-nowrap">{moneda(p.importe)}</div>
              <button type="button" className="btn btn-success btn-sm" disabled={ocupado} onClick={() => enviar(`/expensas/pagos/${p.id}/`, { accion: 'aprobar' })}>Aprobar</button>
              <button type="button" className="btn btn-outline-danger btn-sm" disabled={ocupado} onClick={() => setRechazando(p)}>Rechazar</button>
            </div>
          ))}
        </div>
      )}

      <ConciliacionBancaria key={'cb' + d.consorcio.id} ocupado={ocupado}
        onLeer={archivo => { const f = new FormData(); f.append('consorcio', d.consorcio.id); f.append('accion', 'conciliar_leer'); f.append('extracto', archivo); return enviar('/expensas/administracion/', f, { recargar: false }) }}
        onConfirmar={items => accion('conciliar_confirmar', { items })} />
      <CuentaConsorcio key={'c' + d.consorcio.id} cuenta={d.cuenta} editable={d.cuenta_editable} ocupado={ocupado} avisar={avisar}
        cambio={d.cambio_cuenta} onGuardar={campos => accion('cuenta', campos)} onCancelarCambio={() => accion('cancelar_cambio_cuenta')} />
      <GastosFijos key={d.consorcio.id} datos={d.gastos_fijos} ocupado={ocupado} onGuardar={campos => accion('gastos_fijos', campos)} />
      <FondoReserva key={'f' + d.consorcio.id} datos={d.fondo} ocupado={ocupado}
        onEnviar={datos => { datos.append('consorcio', d.consorcio.id); return enviar('/expensas/administracion/', datos) }} />
      <PadronUnidades key={'p' + d.consorcio.id} datos={d.padron} ocupado={ocupado}
        onGuardar={coeficientes => accion('coeficientes', { coeficientes })}
        onInvitar={(unidad, mail) => accion('invitar', { unidad, mail })}
        onCambiar={(unidad, mail) => accion('cambiar_propietario', { unidad, mail })}
        onCancelarCambio={unidad => accion('cancelar_cambio_propietario', { unidad })} />

      {!a ? (
        <Vacio icono="bi-receipt" titulo="Todavía no hay liquidaciones" texto="Elegí el mes y tocá «Nueva liquidación»: se arma un borrador con las facturas cargadas en ese mes." />
      ) : (
        <>
          <div className="d-flex flex-wrap gap-2 mb-3">
            {d.liquidaciones.map(l => (
              <button key={l.id} type="button" className={'cartelera-filtro' + (l.id === a.id ? ' activo' : '')} onClick={() => setLiquidacion(String(l.id))}>
                {l.periodo_texto} {l.estado === 'borrador' && <span>borrador</span>}
              </button>
            ))}
          </div>

          <div className="row g-3 mb-4">
            <div className="col-12 col-sm-6 col-xl-3"><Metrica icono="bi-receipt" fondo="#eff6ff" color="#2563eb" valor={moneda(a.gastos)} texto={`gastos del mes · ${a.cant_gastos}`} /></div>
            <div className="col-12 col-sm-6 col-xl-3"><Metrica icono="bi-cash-stack" fondo="#fff7ed" color="#ea580c" valor={moneda(a.total)} texto="total a cobrar (con saldos)" /></div>
            <div className="col-12 col-sm-6 col-xl-3"><Metrica icono="bi-check2-circle" fondo="#ecfdf5" color="#059669" valor={moneda(a.cobrado)} texto="cobrado" /></div>
            <div className="col-12 col-sm-6 col-xl-3"><Metrica icono="bi-house-check" fondo="#f5f3ff" color="#7c3aed" valor={`${a.pagadas} / ${a.unidades}`} texto="unidades al día" /></div>
          </div>

          <div className="row g-4">
            <div className="col-lg-6">
              <div className="panel-card" style={{ height: 'auto' }}>
                <div className="panel-card-header d-flex justify-content-between align-items-center gap-2">
                  <h5 className="mb-0">Gastos de {a.periodo_texto.toLowerCase()}</h5>
                  <Estado estado={a.estado} tabla={ESTADO_LIQUIDACION} />
                </div>
                {d.gastos.map(g => (
                  <div className="expensa-rubro" key={g.id} style={{ gridTemplateColumns: borrador ? '1fr 120px 32px' : '1fr 120px' }}>
                    <span className="d-flex align-items-center gap-2 min-w-0"><i className={'bi ' + g.icono + ' expensa-rubro-icono'} />
                      <span>{g.descripcion}<small className="d-block text-secondary">{[g.rubro !== g.descripcion && g.rubro, g.prorrateo === 'partes_iguales' && 'en partes iguales', g.factura && 'desde factura', ORIGEN[g.origen]].filter(Boolean).join(' · ')}</small></span></span>
                    <span className="fw-semibold">{moneda(g.importe)}</span>
                    {borrador && <button type="button" className="btn-icon-soft" title="Quitar" disabled={ocupado} onClick={() => accion('quitar_gasto', { gasto: g.id })}><i className="bi bi-x-lg" /></button>}
                  </div>
                ))}
                {!d.gastos.length && <Vacio chico icono="bi-receipt" texto="Sin gastos. Agregalos a mano o cargá facturas de este mes." />}
                <div className="data-row total mt-2"><span>Total de gastos</span><span>{moneda(a.gastos)}</span></div>
                {borrador && (
                  <div className="d-flex flex-wrap gap-2 mt-3">
                    <button type="button" className="btn btn-outline-primary btn-sm" onClick={() => setNuevoGasto(true)}><i className="bi bi-plus-lg" /> Agregar gasto</button>
                    <button type="button" className="btn btn-outline-danger btn-sm" disabled={ocupado}
                      onClick={async () => { if (window.confirm('¿Eliminar el borrador?') && await accion('eliminar')) setLiquidacion('') }}>Eliminar borrador</button>
                    <button type="button" className="btn btn-primary btn-sm ms-auto px-3" disabled={ocupado || !d.gastos.length}
                      onClick={() => window.confirm(`¿Emitir la liquidación de ${a.periodo_texto.toLowerCase()}? Se calculan las expensas de cada unidad y se avisa a los vecinos.`) && accion('emitir')}>
                      <i className="bi bi-send me-1" /> Emitir
                    </button>
                  </div>
                )}
              </div>
            </div>

            <div className="col-lg-6">
              <div className="panel-card" style={{ height: 'auto' }}>
                <div className="panel-card-header d-flex align-items-center justify-content-between gap-2">
                  <h5 className="mb-0">Cobranza por unidad</h5>
                  {d.morosas > 0 && <span className="chip-soft text-danger" title="Unidades con expensas vencidas e impagas en el edificio">{d.morosas} con deuda vencida</span>}
                </div>
                {!d.unidades.length && <Vacio chico icono="bi-house" texto={borrador ? 'Las expensas de cada unidad se calculan al emitir.' : 'Sin expensas.'} />}
                <div style={{ maxHeight: 520, overflowY: 'auto' }}>
                  {d.unidades.map(u => (
                    <div className="invoice-row" key={u.id}>
                      <div className="invoice-icon"><i className="bi bi-house" /></div>
                      <div className="flex-grow-1 min-w-0">
                        <div className="invoice-title">{u.unidad} <small className="text-secondary">· {u.coeficiente.toLocaleString('es-AR')}%</small></div>
                        <div className="invoice-meta text-truncate">{u.vecino || 'Sin ocupante registrado'}{u.saldo_anterior > 0 && <span className="text-danger"> · arrastra {moneda(u.saldo_anterior)}</span>}</div>
                      </div>
                      <div className="text-end">
                        <div className="fw-semibold">{moneda(u.total)}</div>
                        {u.vencida ? <span className="expensa-estado pendiente text-danger"><i className="bi bi-exclamation-circle" /> Vencida</span> : <Estado estado={u.estado} />}
                      </div>
                      {u.vencida && u.vecino && (
                        <button type="button" className="btn-icon-soft" title="Mandar recordatorio de pago (por la plataforma y por mail)" disabled={ocupado}
                          onClick={() => accion('recordatorio', { expensa: u.id })}><i className="bi bi-bell" /></button>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        </>
      )}

      <Rechazar pago={rechazando} onCerrar={() => setRechazando(null)}
        onRechazar={async motivo => { if (await enviar(`/expensas/pagos/${rechazando.id}/`, { accion: 'rechazar', motivo })) setRechazando(null) }} />
      <NuevoGasto abierto={nuevoGasto} rubros={d.rubros} onCerrar={() => setNuevoGasto(false)}
        onAgregar={async g => { if (await accion('agregar_gasto', g)) setNuevoGasto(false) }} />
    </div>
  )
}

const TIPO_MOVIMIENTO = {
  pago_informado: { texto: 'Transferencia informada', clase: 'pagada' },
  expensa: { texto: 'Expensa de una unidad', clase: 'pagada' },
  varias: { texto: 'Varias posibles', clase: 'revision' },
  sin_coincidencia: { texto: 'Sin coincidencia', clase: 'pendiente' },
  ya_registrado: { texto: 'Ya registrado', clase: 'arrastrada' },
  egreso: { texto: 'Egreso', clase: 'arrastrada' },
}

/** Conciliación del extracto bancario: el sistema propone a qué pago o expensa corresponde cada ingreso. */
function ConciliacionBancaria({ ocupado, onLeer, onConfirmar }) {
  const [archivo, setArchivo] = useState(null)
  const [movs, setMovs] = useState(null)
  const [eleccion, setEleccion] = useState({})   // fila -> "tipo:id" o ''

  const leer = async () => {
    const r = await onLeer(archivo)
    if (!r) return
    setMovs(r.movimientos)
    setEleccion(Object.fromEntries(r.movimientos.map(m => [m.fila, m.propuesta ? `${m.propuesta.tipo}:${m.propuesta.id}` : ''])))
  }
  const confirmar = async () => {
    const items = movs.filter(m => eleccion[m.fila]).map(m => {
      const [tipo, id] = eleccion[m.fila].split(':')
      return { tipo, id: Number(id), importe: String(m.importe), fecha: m.fecha, referencia: m.referencia }
    })
    if (await onConfirmar(items)) { setMovs(null); setArchivo(null) }
  }
  const elegidos = movs ? movs.filter(m => eleccion[m.fila]).length : 0

  return (
    <div className="panel-card mb-4" style={{ height: 'auto' }}>
      <div className="panel-card-header d-flex flex-wrap align-items-center justify-content-between gap-2">
        <h5 className="mb-0">Conciliación bancaria</h5>
        {movs && <button type="button" className="btn btn-outline-secondary btn-sm" onClick={() => { setMovs(null); setArchivo(null) }}>Cargar otro extracto</button>}
      </div>
      {!movs ? (
        <>
          <p className="text-secondary small mb-2">Subí el extracto de la cuenta del consorcio en CSV (en el home banking: exportar movimientos; en Excel: Guardar como → CSV).
            Con columnas de fecha, descripción, importe (o crédito y débito) y número de operación, CONSORA propone a qué transferencia informada o a qué expensa corresponde cada ingreso, y vos confirmás.</p>
          <div className="d-flex flex-wrap gap-2 align-items-center">
            <input type="file" accept=".csv,.txt" className="form-control w-auto" onChange={e => setArchivo(e.target.files[0] || null)} />
            <button type="button" className="btn btn-primary btn-sm" disabled={ocupado || !archivo} onClick={leer}><i className="bi bi-search me-1" />Leer extracto</button>
          </div>
        </>
      ) : (
        <>
          <div className="table-responsive" style={{ maxHeight: 460, overflowY: 'auto' }}>
            <table className="table table-sm align-middle mb-2">
              <thead><tr><th>Fecha</th><th>Movimiento</th><th className="text-end">Importe</th><th>Resultado</th><th style={{ minWidth: 260 }}>Asociar con</th></tr></thead>
              <tbody>
                {movs.map(m => {
                  const t = TIPO_MOVIMIENTO[m.tipo]
                  const opciones = [...(m.propuesta ? [m.propuesta] : []), ...m.opciones.filter(o => !m.propuesta || o.id !== m.propuesta.id || o.tipo !== m.propuesta.tipo)]
                  const cerrado = m.tipo === 'egreso' || m.tipo === 'ya_registrado'
                  return (
                    <tr key={m.fila} className={cerrado ? 'text-secondary' : ''}>
                      <td className="text-nowrap">{fecha(m.fecha)}</td>
                      <td><div className="text-truncate" style={{ maxWidth: 260 }} title={m.descripcion}>{m.descripcion || '—'}</div>{m.referencia && <small className="text-secondary">Op. {m.referencia}</small>}</td>
                      <td className={'text-end text-nowrap fw-semibold' + (m.importe < 0 ? ' text-danger' : '')}>{moneda(m.importe)}</td>
                      <td><span className={'expensa-estado ' + t.clase}>{t.texto}</span></td>
                      <td>{cerrado ? <small>No se asocia</small> : (
                        <select className="form-select form-select-sm" value={eleccion[m.fila] || ''} onChange={e => setEleccion({ ...eleccion, [m.fila]: e.target.value })}>
                          <option value="">No asociar</option>
                          {opciones.map(o => <option key={o.tipo + o.id} value={`${o.tipo}:${o.id}`}>{o.texto}</option>)}
                        </select>
                      )}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
          <div className="d-flex flex-wrap align-items-center justify-content-between gap-2">
            <small className="text-secondary">Al confirmar, las transferencias informadas se aprueban y las expensas quedan pagadas por transferencia. Se avisa a cada propietario.</small>
            <button type="button" className="btn btn-primary btn-sm px-3" disabled={ocupado || !elegidos} onClick={confirmar}>
              <i className="bi bi-check2-all me-1" />Confirmar {elegidos} pago{elegidos !== 1 ? 's' : ''}</button>
          </div>
        </>
      )}
    </div>
  )
}

/** Unidades del edificio: coeficientes editables (tienen que sumar 100) e invitaciones a los propietarios. */
function PadronUnidades({ datos, ocupado, onGuardar, onInvitar, onCambiar, onCancelarCambio }) {
  const inicial = () => Object.fromEntries(datos.unidades.map(u => [u.id, String(u.coeficiente).replace('.', ',')]))
  // Desde el menú «Propietarios y residentes» (?unidades=1): el padrón se abre y se muestra
  const [params] = useSearchParams()
  const desdeMenu = params.has('unidades')
  const caja = useRef(null)
  const [abierto, setAbierto] = useState(desdeMenu)
  useEffect(() => {
    if (!desdeMenu) return
    setAbierto(true)
    setTimeout(() => caja.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 150)
  }, [desdeMenu])
  const [coef, setCoef] = useState(inicial)
  const [invitando, setInvitando] = useState(null)
  const [cambiando, setCambiando] = useState(null)
  const [mail, setMail] = useState('')
  useEffect(() => { setCoef(inicial()) }, [datos])  // eslint-disable-line react-hooks/exhaustive-deps

  const valor = v => Number(String(v).replace(',', '.'))
  const suma = Object.values(coef).reduce((t, v) => t + (valor(v) || 0), 0)
  const sumaOk = Math.abs(suma - 100) <= 0.01
  const cambio = datos.unidades.some(u => valor(coef[u.id]) !== u.coeficiente)
  const sinCuenta = datos.unidades.filter(u => !u.ocupantes.length).length
  const vencidas = datos.unidades.filter(u => u.invitacion?.vencida).length
  const iguales = () => {
    const n = datos.unidades.length
    const base = Math.floor(10000 / n) / 100
    setCoef(Object.fromEntries(datos.unidades.map((u, i) => [u.id, (i === 0 ? +(100 - base * (n - 1)).toFixed(2) : base).toString().replace('.', ',')])))
  }
  const guardar = () => onGuardar(datos.unidades.map(u => ({ id: u.id, coeficiente: valor(coef[u.id]) })))
  const editar = datos.puede_editar

  return (
    <div ref={caja} className="panel-card mb-4" style={{ height: 'auto', scrollMarginTop: 90 }}>
      <div className="panel-card-header d-flex flex-wrap align-items-center justify-content-between gap-2">
        <div>
          <h5 className="mb-0">Unidades y coeficientes</h5>
          <small className="text-secondary">{datos.unidades.length} unidades · {sinCuenta ? `${sinCuenta} sin cuenta todavía` : 'todas con cuenta'}{vencidas > 0 && <span className="text-danger"> · {vencidas} invitación{vencidas === 1 ? '' : 'es'} vencida{vencidas === 1 ? '' : 's'}</span>}</small>
        </div>
        <button type="button" className="btn btn-outline-primary btn-sm" onClick={() => setAbierto(a => !a)}>
          <i className={'bi me-1 ' + (abierto ? 'bi-chevron-up' : 'bi-chevron-down')} />{abierto ? 'Ocultar' : 'Ver unidades'}
        </button>
      </div>
      {abierto && (
        <>
          <div className="table-responsive">
            <table className="table align-middle mb-2 padron">
              <thead><tr><th>Unidad</th><th style={{ width: 130 }}>Coeficiente</th><th>Propietario</th><th className="text-end"></th></tr></thead>
              <tbody>
                {datos.unidades.map(u => (
                  <tr key={u.id}>
                    <td><span className="fw-semibold">{u.nombre}</span> <small className="text-secondary">· {u.tipo}</small></td>
                    <td>
                      <div className="input-group input-group-sm">
                        <input className="form-control" inputMode="decimal" value={coef[u.id] ?? ''} disabled={!editar || ocupado}
                          onChange={e => setCoef({ ...coef, [u.id]: e.target.value })} />
                        <span className="input-group-text">%</span>
                      </div>
                    </td>
                    <td className="small">
                      {u.ocupantes.length ? <>
                        {u.ocupantes.join(', ')}
                        {u.cambio?.estado === 'pendiente' && <div className={u.cambio.vencido ? 'text-danger' : 'text-warning-emphasis'}>
                          <i className="bi bi-arrow-left-right me-1" />Cambio a {u.cambio.mail} · {u.cambio.vencido ? 'el enlace venció' : `esperando que lo confirme, vence el ${fecha(u.cambio.vence)}`}</div>}
                        {u.cambio?.estado === 'rechazado' && <div className="text-danger">
                          <i className="bi bi-x-circle me-1" />Rechazó el cambio a {u.cambio.mail} el {fecha(u.cambio.fecha)}</div>}
                      </>
                        : u.invitacion ? <span className={u.invitacion.vencida ? 'text-danger' : 'text-secondary'}>
                          <i className="bi bi-envelope me-1" />{u.invitacion.mail} · {u.invitacion.vencida ? 'el enlace venció' : `invitado, vence el ${fecha(u.invitacion.vence)}`}</span>
                          : <span className="text-secondary">Sin cuenta</span>}
                    </td>
                    <td className="text-end text-nowrap">
                      {editar && !u.ocupantes.length && (
                        <button type="button" className="btn btn-link btn-sm p-0" disabled={ocupado}
                          onClick={() => { setInvitando(u); setMail(u.invitacion?.mail || '') }}>
                          {u.invitacion ? 'Reenviar invitación' : 'Invitar'}
                        </button>
                      )}
                      {editar && u.ocupantes.length > 0 && (u.cambio?.estado === 'pendiente' ? (
                        <span className="d-inline-flex gap-2">
                          <button type="button" className="btn btn-link btn-sm p-0" disabled={ocupado}
                            onClick={() => { setCambiando(u); setMail(u.cambio.mail) }}>Reenviar</button>
                          <button type="button" className="btn btn-link btn-sm p-0 text-danger" disabled={ocupado}
                            onClick={() => window.confirm(`¿Cancelar el cambio de propietario de la unidad ${u.nombre}?`) && onCancelarCambio(u.id)}>Cancelar</button>
                        </span>
                      ) : (
                        <button type="button" className="btn btn-link btn-sm p-0" disabled={ocupado}
                          onClick={() => { setCambiando(u); setMail('') }}>Cambiar propietario</button>
                      ))}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="d-flex flex-wrap justify-content-between align-items-center gap-2">
            <span className={'fw-semibold ' + (sumaOk ? 'text-success' : 'text-danger')}>
              <i className={'bi me-1 ' + (sumaOk ? 'bi-check-circle' : 'bi-exclamation-circle')} />
              Suman {suma.toLocaleString('es-AR', { maximumFractionDigits: 4 })} %{!sumaOk && ' · tienen que sumar 100 %'}
            </span>
            {editar && (
              <div className="d-flex gap-2">
                <button type="button" className="btn btn-light btn-sm" disabled={ocupado} onClick={iguales}>Repartir en partes iguales</button>
                <button type="button" className="btn btn-primary btn-sm" disabled={ocupado || !sumaOk || !cambio} onClick={guardar}>Guardar coeficientes</button>
              </div>
            )}
          </div>
          <p className="small text-secondary mt-2 mb-0">Los coeficientes se usan desde la próxima liquidación que emitas. Las unidades sin cuenta se pueden invitar con el email de su propietario. Si una unidad se vende, usá «Cambiar propietario»: el propietario actual lo tiene que confirmar.</p>
        </>
      )}

      <Modal titulo={invitando ? `${invitando.invitacion ? 'Reenviar invitación' : 'Invitar'} · Unidad ${invitando.nombre}` : ''} abierto={!!invitando} onCerrar={() => setInvitando(null)}>
        {invitando && (
          <div>
            <p className="small text-secondary">Le mandamos un enlace (vale 30 días) para que cree su cuenta en esta unidad. Si el email ya es de un propietario de CONSORA, le sumamos la unidad directamente.</p>
            <label className="form-label small fw-semibold">Email del propietario</label>
            <input type="email" className="form-control mb-3" value={mail} onChange={e => setMail(e.target.value)} placeholder="propietario@mail.com" />
            <div className="d-flex justify-content-end gap-2">
              <button type="button" className="btn btn-light" onClick={() => setInvitando(null)}>Cancelar</button>
              <button type="button" className="btn btn-primary" disabled={ocupado || !mail.trim()}
                onClick={async () => { if (await onInvitar(invitando.id, mail.trim())) setInvitando(null) }}>Mandar el enlace</button>
            </div>
          </div>
        )}
      </Modal>

      <Modal titulo={cambiando ? `Cambiar propietario · Unidad ${cambiando.nombre}` : ''} abierto={!!cambiando} onCerrar={() => setCambiando(null)}>
        {cambiando && (
          <div>
            <p className="small mb-2">Propietario actual: <strong>{cambiando.ocupantes.join(', ')}</strong></p>
            <p className="small text-secondary">Le mandamos un mail al propietario actual para que confirme el cambio (tiene 7 días). Cuando lo confirme, deja la unidad e invitamos al nuevo propietario. Las expensas pendientes quedan en la unidad.</p>
            <label className="form-label small fw-semibold">Email del nuevo propietario</label>
            <input type="email" className="form-control mb-3" value={mail} onChange={e => setMail(e.target.value)} placeholder="nuevo.propietario@mail.com" />
            <div className="d-flex justify-content-end gap-2">
              <button type="button" className="btn btn-light" onClick={() => setCambiando(null)}>Cancelar</button>
              <button type="button" className="btn btn-primary" disabled={ocupado || !mail.trim()}
                onClick={async () => { if (await onCambiar(cambiando.id, mail.trim())) setCambiando(null) }}>Pedir confirmación</button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  )
}

const ORIGEN = { plataforma: 'se suma solo cada mes', sueldo: 'sueldo fijo, se suma solo cada mes', fondo: 'aporte al fondo, se suma solo cada mes' }

/** Gastos que la administración fija una vez y se agregan solos en cada liquidación del edificio. */
/** Cuenta del consorcio donde los propietarios pagan las expensas. La maneja la administración por fuera de CONSORA. */
function CuentaConsorcio({ cuenta, editable, ocupado, avisar, cambio, onGuardar, onCancelarCambio }) {
  const vacia = { banco: '', titular: '', cuit: '', cbu: '', alias: '', motivo: '' }
  const enVotacion = cambio?.estado === 'votacion'
  const [editando, setEditando] = useState(false)
  const [f, setF] = useState(vacia)
  const abrir = () => { setF(cuenta ? { ...vacia, ...cuenta, alias: cuenta.alias || '', motivo: '' } : vacia); setEditando(true) }
  const campo = (nombre, etiqueta, extra = {}) => (
    <div className={extra.col || 'col-sm-6'}>
      <label className="form-label small fw-semibold">{etiqueta}</label>
      <input className="form-control form-control-sm" value={f[nombre]} maxLength={extra.max || 150} inputMode={extra.num ? 'numeric' : undefined}
        placeholder={extra.ph} onChange={e => setF({ ...f, [nombre]: e.target.value })} />
    </div>
  )
  const guardar = async () => {
    const r = await onGuardar(f)
    if (r) setEditando(false)
  }

  return (
    <div className="panel-card mb-4" style={{ height: 'auto' }} data-formulario>
      <div className="panel-card-header d-flex align-items-center justify-content-between gap-2">
        <h5 className="mb-0">Cuenta del consorcio</h5>
        {editable && !editando && !enVotacion && (
          <button type="button" className="btn btn-outline-primary btn-sm" disabled={ocupado} onClick={abrir}>
            <i className={'bi ' + (cuenta ? 'bi-pencil' : 'bi-plus-lg') + ' me-1'} />{cuenta ? 'Pedir cambio' : 'Cargar cuenta'}
          </button>
        )}
      </div>
      <p className="small text-secondary mb-2">Los propietarios pagan la expensa a esta cuenta, por transferencia desde su banco o desde Mercado Pago, y adjuntan el comprobante. La plata no pasa por CONSORA.</p>
      {editando ? (
        <>
          <div className="row g-2">
            {campo('banco', 'Banco o billetera', { max: 100, ph: 'Banco Nación, Mercado Pago...' })}
            {campo('titular', 'Titular', { ph: 'Consorcio de Propietarios ...' })}
            {campo('cuit', 'CUIT del consorcio', { col: 'col-sm-4', max: 13, num: true })}
            {campo('cbu', 'CBU o CVU', { col: 'col-sm-4', max: 26, num: true, ph: '22 números' })}
            {campo('alias', 'Alias (opcional)', { col: 'col-sm-4', max: 20 })}
            {cuenta && campo('motivo', 'Motivo del cambio', { col: 'col-12', max: 255, ph: 'Ej.: el banco cerró la cuenta, pasamos a Mercado Pago' })}
          </div>
          {cuenta && (
            <div className="alert alert-warning small py-2 mt-3 mb-0">
              <i className="bi bi-shield-lock me-1" />Para evitar estafas, el cambio no es inmediato: se abre una votación y la cuenta se cambia solo si votan "Sí" todos los propietarios.
            </div>
          )}
          <div className="d-flex justify-content-end gap-2 mt-3">
            <button type="button" className="btn btn-outline-secondary btn-sm" disabled={ocupado} onClick={() => setEditando(false)}>Cancelar</button>
            <button type="button" className="btn btn-primary btn-sm px-3" disabled={ocupado} onClick={guardar}>{cuenta ? 'Enviar a votación' : 'Guardar cuenta'}</button>
          </div>
        </>
      ) : cuenta ? <DatosCuenta cuenta={cuenta} avisar={avisar} />
        : <p className="small text-danger mb-0"><i className="bi bi-exclamation-triangle me-1" />El edificio no tiene cuenta cargada: los propietarios no pueden pagar por transferencia.</p>}
      {cambio && !editando && (
        <div className={'alert small py-2 mt-3 mb-0 ' + (enVotacion ? 'alert-info' : cambio.estado === 'aprobado' ? 'alert-success' : 'alert-secondary')}>
          {enVotacion ? (
            <div className="d-flex flex-wrap align-items-center gap-2">
              <span className="flex-grow-1">
                <i className="bi bi-hourglass-split me-1" />Cambio en votación a <strong>{cambio.cuenta_nueva.banco} · {cambio.cuenta_nueva.alias || cambio.cuenta_nueva.cbu}</strong>.
                Van {cambio.votos_si} de {cambio.propietarios} votos "Sí"; cierra el {fecha(cambio.votacion.cierra.slice(0, 10))}.
              </span>
              <Link to={`/votaciones/${cambio.votacion.id}`} className="btn btn-outline-primary btn-sm">Ver votación</Link>
              {editable && <button type="button" className="btn btn-outline-danger btn-sm" disabled={ocupado} onClick={onCancelarCambio}>Cancelar pedido</button>}
            </div>
          ) : cambio.estado === 'aprobado'
            ? <><i className="bi bi-check-circle me-1" />Los {cambio.propietarios} propietarios aprobaron el cambio de cuenta.</>
            : <><i className="bi bi-x-circle me-1" />No se aprobó el cambio a {cambio.cuenta_nueva.banco} · {cambio.cuenta_nueva.alias || cambio.cuenta_nueva.cbu}: la cuenta sigue igual.</>}
        </div>
      )}
    </div>
  )
}

function GastosFijos({ datos, ocupado, onGuardar }) {
  const [concepto, setConcepto] = useState(datos.sueldo_concepto)
  const [importe, setImporte] = useState(datos.sueldo_importe ? String(datos.sueldo_importe) : '')
  const [plataforma, setPlataforma] = useState(datos.incluir_plataforma)
  const p = datos.plataforma
  const cambio = concepto !== datos.sueldo_concepto || Number(importe || 0) !== datos.sueldo_importe || plataforma !== datos.incluir_plataforma
  const editar = datos.puede_editar

  return (
    <div className="panel-card mb-4" style={{ height: 'auto' }}>
      <div className="panel-card-header d-flex align-items-center justify-content-between gap-2">
        <h5 className="mb-0">Gastos fijos del edificio</h5>
        <small className="text-secondary">Se suman solos en cada liquidación</small>
      </div>
      <div className="row g-4">
        <div className="col-md-6">
          <div className="d-flex align-items-start gap-3">
            <div className="invoice-icon"><i className="bi bi-laptop" /></div>
            <div className="flex-grow-1 min-w-0">
              <div className="d-flex justify-content-between gap-2">
                <span className="invoice-title">Uso de la plataforma CONSORA</span>
                <span className="fw-semibold text-nowrap">{p ? moneda(p.importe) : '—'}</span>
              </div>
              <div className="invoice-meta">
                {p ? `Cargo del edificio ${moneda(p.precio_edificio)} + parte del plan ${p.plan} (${moneda(p.precio_plan)} entre ${p.edificios} edificio${p.edificios === 1 ? '' : 's'}) + IVA, por mes.`
                  : 'La administración del edificio no tiene una suscripción activa.'}
              </div>
              <div className="form-check form-switch mt-2">
                <input className="form-check-input" type="checkbox" id="gf-plataforma" checked={plataforma} disabled={!editar || ocupado}
                  onChange={e => setPlataforma(e.target.checked)} />
                <label className="form-check-label small" htmlFor="gf-plataforma">Repartirlo entre los propietarios</label>
              </div>
            </div>
          </div>
        </div>
        <div className="col-md-6">
          <div className="d-flex align-items-start gap-3">
            <div className="invoice-icon"><i className="bi bi-briefcase" /></div>
            <div className="flex-grow-1 min-w-0">
              <div className="invoice-title mb-2">Sueldo fijo</div>
              {editar ? (
                <div className="row g-2">
                  <div className="col-sm-7"><input className="form-control form-control-sm" maxLength={120} value={concepto} onChange={e => setConcepto(e.target.value)} placeholder="Concepto" /></div>
                  <div className="col-sm-5">
                    <div className="input-group input-group-sm">
                      <span className="input-group-text">$</span>
                      <input className="form-control" inputMode="decimal" value={importe} onChange={e => setImporte(e.target.value.replace(/[^0-9.,]/g, ''))} placeholder="0" />
                    </div>
                  </div>
                </div>
              ) : (
                <div className="invoice-meta">{datos.sueldo_importe ? `${datos.sueldo_concepto}: ${moneda(datos.sueldo_importe)} por mes.` : 'Sin sueldo fijo.'}</div>
              )}
              <div className="invoice-meta mt-1">Se reparte según el coeficiente de cada unidad. Dejalo en 0 para no sumarlo.</div>
            </div>
          </div>
        </div>
      </div>
      {editar && (
        <div className="d-flex justify-content-end mt-3">
          <button type="button" className="btn btn-primary btn-sm px-3" disabled={ocupado || !cambio}
            onClick={() => onGuardar({ sueldo_concepto: concepto, sueldo_importe: importe || '0', incluir_plataforma: plataforma, liquidacion: undefined })}>
            Guardar gastos fijos
          </button>
        </div>
      )}
    </div>
  )
}

const MOVIMIENTO = {
  saldo_inicial: { icono: 'bi-flag', signo: '', clase: '' },
  aporte: { icono: 'bi-arrow-down-left', signo: '+ ', clase: 'text-success' },
  uso: { icono: 'bi-arrow-up-right', signo: '− ', clase: 'text-danger' },
}

function MovimientosFondo({ movimientos }) {
  return movimientos.map(m => {
    const t = MOVIMIENTO[m.tipo]
    return (
      <div className="invoice-row" key={m.id}>
        <div className={'invoice-icon' + (m.tipo === 'uso' ? ' pending' : '')}><i className={'bi ' + t.icono} /></div>
        <div className="flex-grow-1 min-w-0">
          <div className="invoice-title">{m.concepto}</div>
          <div className="invoice-meta">{m.tipo_texto} · {fecha(m.fecha)}
            {m.comprobante && <> · <a href={m.comprobante} target="_blank" rel="noreferrer">ver comprobante</a></>}</div>
        </div>
        <div className={'fw-semibold text-nowrap ' + t.clase}>{t.signo}{moneda(m.importe)}</div>
      </div>
    )
  })
}

/** Fondo de reserva del edificio: saldo, aporte mensual automático y usos (que se les avisan a los vecinos). */
function FondoReserva({ datos, ocupado, onEnviar }) {
  const [modo, setModo] = useState(datos.modo)
  const [valor, setValor] = useState(datos.valor ? String(datos.valor) : '')
  const [form, setForm] = useState(null)   // { tipo, concepto, importe, fecha, archivo }
  const [todos, setTodos] = useState(false)
  const editar = datos.puede_editar
  const cambio = modo !== datos.modo || Number(valor || 0) !== datos.valor
  const hayInicial = datos.movimientos.some(m => m.tipo === 'saldo_inicial' || m.tipo === 'uso')
  const lista = todos ? datos.movimientos : datos.movimientos.slice(0, 5)

  const guardar = () => {
    const f = new FormData()
    f.append('accion', 'fondo_config'); f.append('fondo_modo', modo); f.append('fondo_valor', modo === 'no' ? '0' : (valor || '0'))
    onEnviar(f)
  }
  const registrar = async () => {
    const f = new FormData()
    f.append('accion', 'fondo_movimiento'); f.append('tipo', form.tipo); f.append('concepto', form.concepto)
    f.append('importe', form.importe); f.append('fecha', form.fecha)
    if (form.archivo) f.append('comprobante', form.archivo)
    if (await onEnviar(f)) setForm(null)
  }

  return (
    <div className="panel-card mb-4" style={{ height: 'auto' }}>
      <div className="panel-card-header d-flex flex-wrap align-items-center justify-content-between gap-2">
        <h5 className="mb-0">Fondo de reserva</h5>
        {editar && (
          <div className="d-flex gap-2">
            {!hayInicial && <button type="button" className="btn btn-outline-secondary btn-sm" disabled={ocupado}
              onClick={() => setForm({ tipo: 'saldo_inicial', concepto: 'Saldo del fondo al empezar a usar CONSORA', importe: '', fecha: new Date().toLocaleDateString('en-CA'), archivo: null })}>
              Cargar saldo inicial</button>}
            <button type="button" className="btn btn-outline-primary btn-sm" disabled={ocupado || datos.saldo <= 0}
              onClick={() => setForm({ tipo: 'uso', concepto: '', importe: '', fecha: new Date().toLocaleDateString('en-CA'), archivo: null })}>
              <i className="bi bi-box-arrow-up-right me-1" />Registrar un uso</button>
          </div>
        )}
      </div>
      <div className="row g-3 mb-3">
        <div className="col-sm-4"><Metrica icono="bi-piggy-bank" fondo="#ecfdf5" color="#059669" valor={moneda(datos.saldo)} texto="saldo del fondo" /></div>
        <div className="col-sm-4"><Metrica icono="bi-arrow-down-left" fondo="#eff6ff" color="#2563eb" valor={moneda(datos.aportado_12m)} texto="aportado en los últimos 12 meses" /></div>
        <div className="col-sm-4"><Metrica icono="bi-arrow-up-right" fondo="#fef2f2" color="#dc2626" valor={moneda(datos.usado_12m)} texto="usado en los últimos 12 meses" /></div>
      </div>
      <div className="row g-4">
        <div className="col-lg-5" data-formulario>
          <div className="invoice-title mb-2">Aporte de cada mes</div>
          {editar ? (
            <>
              <select className="form-select form-select-sm mb-2" value={modo} onChange={e => setModo(e.target.value)}>
                <option value="no">Sin aporte automático</option>
                <option value="fijo">Importe fijo por mes</option>
                <option value="porcentaje">% de los gastos ordinarios del mes</option>
              </select>
              {modo !== 'no' && (
                <div className="input-group input-group-sm mb-2">
                  {modo === 'fijo' && <span className="input-group-text">$</span>}
                  <input className="form-control" inputMode="decimal" value={valor} onChange={e => setValor(e.target.value.replace(/[^0-9.,]/g, ''))} placeholder="0" />
                  {modo === 'porcentaje' && <span className="input-group-text">%</span>}
                </div>
              )}
              <div className="d-flex justify-content-end">
                <button type="button" className="btn btn-primary btn-sm px-3" disabled={ocupado || !cambio} onClick={guardar}>Guardar aporte</button>
              </div>
            </>
          ) : (
            <div className="invoice-meta">{datos.modo === 'fijo' ? `${moneda(datos.valor)} por mes.` : datos.modo === 'porcentaje' ? `${datos.valor.toLocaleString('es-AR')} % de los gastos ordinarios.` : 'Sin aporte automático.'}</div>
          )}
          <div className="nota-reparto mt-3"><i className="bi bi-info-circle" />
            <span>El aporte se suma solo en cada liquidación, en el rubro Fondo de reserva, y se reparte según el coeficiente.
              Al emitir la liquidación pasa al fondo.{datos.aporte_mes !== null && <> En la liquidación que estás viendo: <strong>{moneda(datos.aporte_mes)}</strong>.</>}</span></div>
        </div>
        <div className="col-lg-7">
          <div className="invoice-title mb-1">Movimientos</div>
          {datos.movimientos.length === 0
            ? <div className="invoice-meta">Todavía no hay movimientos. Si el edificio ya tenía un fondo, cargá el saldo inicial.</div>
            : <MovimientosFondo movimientos={lista} />}
          {datos.movimientos.length > 5 && (
            <button type="button" className="btn btn-link btn-sm px-0" onClick={() => setTodos(!todos)}>{todos ? 'Ver menos' : `Ver todos (${datos.movimientos.length})`}</button>
          )}
        </div>
      </div>

      <Modal titulo={form?.tipo === 'uso' ? 'Registrar un uso del fondo' : 'Saldo inicial del fondo'} abierto={!!form} onCerrar={() => setForm(null)}>
        {form && (
          <div>
            {form.tipo === 'uso' && <p className="small text-secondary">Saldo disponible: <strong>{moneda(datos.saldo)}</strong>. Les avisamos a los vecinos del edificio con el concepto y el importe.</p>}
            <label className="form-label small fw-semibold">{form.tipo === 'uso' ? '¿En qué se usa?' : 'Concepto'}</label>
            <input className="form-control mb-3" maxLength={255} value={form.concepto} placeholder="Ej.: reparación de la bomba de agua"
              onChange={e => setForm({ ...form, concepto: e.target.value })} />
            <div className="row g-3 mb-3">
              <div className="col-6">
                <label className="form-label small fw-semibold">Importe</label>
                <div className="input-group"><span className="input-group-text">$</span>
                  <input className="form-control" inputMode="decimal" value={form.importe} onChange={e => setForm({ ...form, importe: e.target.value.replace(/[^0-9.,]/g, '') })} /></div>
              </div>
              <div className="col-6">
                <label className="form-label small fw-semibold">Fecha</label>
                <input type="date" className="form-control" value={form.fecha} max={new Date().toLocaleDateString('en-CA')} onChange={e => setForm({ ...form, fecha: e.target.value })} />
              </div>
            </div>
            {form.tipo === 'uso' && (
              <>
                <label className="form-label small fw-semibold">Factura o comprobante (opcional)</label>
                <input type="file" className="form-control mb-3" accept=".pdf,.jpg,.jpeg,.png,.webp" onChange={e => setForm({ ...form, archivo: e.target.files[0] || null })} />
              </>
            )}
            <div className="d-flex justify-content-end gap-2">
              <button type="button" className="btn btn-light" onClick={() => setForm(null)}>Cancelar</button>
              <button type="button" className="btn btn-primary" disabled={ocupado || !form.concepto.trim() || !form.importe} onClick={registrar}>
                {form.tipo === 'uso' ? 'Registrar uso' : 'Cargar saldo'}</button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  )
}

function Rechazar({ pago, onCerrar, onRechazar }) {
  const [motivo, setMotivo] = useState('')
  useEffect(() => setMotivo(''), [pago])
  return (
    <Modal titulo="Rechazar transferencia" abierto={!!pago} onCerrar={onCerrar} pie={
      <>
        <button type="button" className="btn btn-outline-secondary btn-sm" onClick={onCerrar}>Cancelar</button>
        <button type="button" className="btn btn-danger btn-sm px-3" disabled={!motivo.trim()} onClick={() => onRechazar(motivo.trim())}>Rechazar</button>
      </>
    }>
      {pago && <p className="mb-3">Unidad {pago.unidad} · {pago.periodo_texto} · {moneda(pago.importe)}. La expensa vuelve a quedar pendiente.</p>}
      <label className="form-label small fw-semibold">Motivo (se le avisa al vecino)</label>
      <input className="form-control" maxLength={255} placeholder="Ej.: El importe no coincide con el comprobante" value={motivo} onChange={e => setMotivo(e.target.value)} />
    </Modal>
  )
}

function NuevoGasto({ abierto, rubros, onCerrar, onAgregar }) {
  const [g, setG] = useState({})
  useEffect(() => { if (abierto) setG({ rubro: rubros[0]?.codigo, descripcion: '', importe: '', prorrateo: 'coeficiente' }) }, [abierto, rubros])
  const set = (k, v) => setG(x => ({ ...x, [k]: v }))
  return (
    <Modal titulo="Agregar gasto" abierto={abierto} onCerrar={onCerrar} onSubmit={e => { e.preventDefault(); onAgregar(g) }} pie={
      <>
        <button type="button" className="btn btn-outline-secondary btn-sm" onClick={onCerrar}>Cancelar</button>
        <button type="submit" className="btn btn-primary btn-sm px-3" disabled={!g.importe}>Agregar</button>
      </>
    }>
      <label className="form-label small fw-semibold">Rubro</label>
      <select className="form-select mb-3" value={g.rubro || ''} onChange={e => set('rubro', e.target.value)}>
        {rubros.map(r => <option key={r.codigo} value={r.codigo}>{r.nombre} ({r.grupo})</option>)}
      </select>
      <label className="form-label small fw-semibold">Descripción</label>
      <input className="form-control mb-3" maxLength={255} value={g.descripcion || ''} onChange={e => set('descripcion', e.target.value)} />
      <label className="form-label small fw-semibold">Importe</label>
      <input className="form-control mb-3" type="number" min="0" step="0.01" value={g.importe || ''} onChange={e => set('importe', e.target.value)} />
      <label className="form-label small fw-semibold">Cómo se reparte</label>
      <select className="form-select" value={g.prorrateo} onChange={e => set('prorrateo', e.target.value)}>
        <option value="coeficiente">Según el coeficiente de cada unidad</option>
        <option value="partes_iguales">En partes iguales</option>
      </select>
    </Modal>
  )
}
