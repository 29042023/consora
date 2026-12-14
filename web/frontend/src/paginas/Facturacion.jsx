import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api'
import { Cargando, ErrorCarga, Vacio } from '../componentes/Cargando'
import { useAvisos, useTitulo } from '../componentes/Layout'
import Modal from '../componentes/Modal'
import TabsConsorcio from '../componentes/TabsConsorcio'
import { diaMes, fecha, moneda } from '../formatos'
import { useSincronizar } from '../sincronizar'

/** Campos que se completan solos al leer el comprobante (nunca la deuda ni el proveedor). */
const ETIQUETAS_LEIDAS = {
  fecha: 'fecha', importe: 'importe', nro_comprobante: 'N° de operación', cbu_cvu: 'CBU/CVU', alias: 'alias',
  cuit: 'CUIT', titular: 'titular', banco: 'banco', medio_pago: 'medio de pago',
}

/**
 * Formulario para registrar el pago de una deuda pendiente.
 * Al elegir la deuda completa proveedor e importe; al subir el comprobante (PDF o imagen) se leen
 * sus datos (fecha, monto, N° de operación, CBU/CVU, alias, CUIT, titular, banco) y se completan solos.
 */
function CargarFactura({ id, pendientes, medios, hoy, abierto, onCerrar, onCargada }) {
  const avisar = useAvisos()
  const vacio = {
    id_deuda: '', proveedor: '', nro_comprobante: '', fecha: hoy, importe: '',
    medio_pago: '', cbu_cvu: '', alias: '', cuit: '', titular: '', banco: '', observaciones: '',
  }
  const [form, setForm] = useState(vacio)
  const [archivo, setArchivo] = useState(null)
  const [errores, setErrores] = useState([])
  const [enviando, setEnviando] = useState(false)
  const [lectura, setLectura] = useState(null) // { estado: 'leyendo' | 'ok' | 'error', texto, campos }

  useEffect(() => { if (abierto) { setForm(vacio); setArchivo(null); setErrores([]); setLectura(null) } }, [abierto]) // eslint-disable-line

  const elegirDeuda = idDeuda => {
    const d = pendientes.find(x => String(x.id) === idDeuda)
    setForm(f => ({ ...f, id_deuda: idDeuda, proveedor: f.proveedor || d?.proveedor || '', importe: f.importe || (d ? String(d.importe) : '') }))
  }

  /** Sube el comprobante, lo lee y completa el formulario con lo que encontró. */
  const leerComprobante = async archivoElegido => {
    setArchivo(archivoElegido)
    if (!archivoElegido) { setLectura(null); return }
    setLectura({ estado: 'leyendo' })
    const datos = new FormData()
    datos.append('archivo', archivoElegido)
    try {
      const r = await api.post('/comprobantes/leer/', datos)
      const encontrados = Object.fromEntries(Object.entries(r.datos).filter(([, v]) => v))
      setForm(f => ({ ...f, ...encontrados }))
      const campos = Object.keys(encontrados)
      setLectura(campos.length
        ? { estado: 'ok', campos, texto: 'Completamos ' + campos.map(c => ETIQUETAS_LEIDAS[c]).join(', ') + '. Revisalos antes de guardar.' }
        : { estado: 'error', texto: 'No encontramos datos en el comprobante. Completalos a mano; el archivo se adjunta igual.' })
    } catch (err) {
      setLectura({ estado: 'error', texto: err.message + ' El archivo se adjunta igual.' })
    }
  }

  const enviar = async e => {
    e.preventDefault()
    const datos = new FormData()
    Object.entries(form).forEach(([k, v]) => datos.append(k, v))
    if (archivo) datos.append('archivo', archivo)
    setEnviando(true)
    try {
      const r = await api.post(`/consorcios/${id}/facturacion/`, datos)
      avisar(r.mensaje)
      onCargada()
    } catch (err) {
      setErrores(err.errores)
    } finally {
      setEnviando(false)
    }
  }

  // Si el usuario corrige un dato leído, deja de marcarse como autocompletado
  const corregido = nombre => setLectura(l => l?.campos ? { ...l, campos: l.campos.filter(c => c !== nombre) } : l)
  const leido = nombre => lectura?.campos?.includes(nombre) ? ' is-autofilled' : ''
  const campo = (nombre, props = {}) => (
    <input className={'form-control' + leido(nombre)} value={form[nombre]}
      onChange={e => { setForm(f => ({ ...f, [nombre]: e.target.value })); corregido(nombre) }} {...props} />
  )
  const etiqueta = texto => <label className="form-label small fw-semibold">{texto}</label>

  return (
    <Modal titulo="Registrar pago" grande abierto={abierto} onCerrar={onCerrar} onSubmit={enviar} pie={
      <>
        <button type="button" className="btn btn-outline-secondary btn-sm" onClick={onCerrar}>Cancelar</button>
        <button type="submit" className="btn btn-primary btn-sm px-3" disabled={enviando || lectura?.estado === 'leyendo'}>
          {enviando ? 'Guardando…' : 'Guardar'}
        </button>
      </>
    }>
      {errores.length > 0 && <div className="alert alert-danger py-2 small">{errores.map(e => <div key={e}>{e}</div>)}</div>}

      {/* Comprobante: al subirlo se leen sus datos */}
      <label className={'receipt-drop' + (archivo ? ' has-file' : '')}>
        <input type="file" accept="application/pdf,image/*" onChange={e => leerComprobante(e.target.files[0] || null)} />
        <i className={'bi ' + (archivo ? 'bi-file-earmark-check' : 'bi-cloud-arrow-up')} />
        <span>
          <strong>{archivo ? archivo.name : 'Subir comprobante de pago'}</strong>
          <small>{archivo ? 'Tocá para cambiarlo' : 'PDF o captura de la transferencia: completamos los datos por vos'}</small>
        </span>
      </label>
      {lectura && (
        <div className={'receipt-status ' + lectura.estado}>
          {lectura.estado === 'leyendo'
            ? <><span className="spinner-border spinner-border-sm" /> Leyendo el comprobante…</>
            : <><i className={'bi ' + (lectura.estado === 'ok' ? 'bi-magic' : 'bi-info-circle')} /> {lectura.texto}</>}
        </div>
      )}

      <h6 className="form-section">Qué se paga</h6>
      {etiqueta('Deuda')}
      <select className="form-select mb-3" value={form.id_deuda} onChange={e => elegirDeuda(e.target.value)}>
        <option value="">Elegí la deuda a la que corresponde</option>
        {pendientes.map(d => <option key={d.id} value={d.id}>{d.tipo} · {d.descripcion} ({moneda(d.importe)})</option>)}
      </select>
      <div className="row g-3">
        <div className="col-sm-6">{etiqueta('Proveedor')}{campo('proveedor')}</div>
        <div className="col-sm-6">
          {etiqueta('Medio de pago')}
          <select className={'form-select' + leido('medio_pago')} value={form.medio_pago} onChange={e => { setForm(f => ({ ...f, medio_pago: e.target.value })); corregido('medio_pago') }}>
            <option value="">Sin especificar</option>
            {medios.map(m => <option key={m.valor} value={m.valor}>{m.texto}</option>)}
          </select>
        </div>
      </div>

      <h6 className="form-section">Datos del comprobante</h6>
      <div className="row g-3">
        <div className="col-sm-6">{etiqueta('N° de comprobante u operación')}{campo('nro_comprobante', { placeholder: '0001-00001234' })}</div>
        <div className="col-sm-3 col-6">{etiqueta('Fecha')}{campo('fecha', { type: 'date' })}</div>
        <div className="col-sm-3 col-6">{etiqueta('Importe')}{campo('importe', { type: 'number', step: '0.01', min: '0.01' })}</div>
      </div>

      <h6 className="form-section">Cuenta destino</h6>
      <div className="row g-3">
        <div className="col-sm-6">{etiqueta('Titular')}{campo('titular', { placeholder: 'A nombre de quién está la cuenta' })}</div>
        <div className="col-sm-6">{etiqueta('CUIT / CUIL')}{campo('cuit', { placeholder: '30-12345678-9', inputMode: 'numeric' })}</div>
        <div className="col-sm-6">{etiqueta('CBU / CVU')}{campo('cbu_cvu', { placeholder: '22 números', inputMode: 'numeric', maxLength: 26 })}</div>
        <div className="col-sm-6">{etiqueta('Alias (opcional)')}{campo('alias', { placeholder: 'NOMBRE.ALIAS.CUENTA' })}</div>
        <div className="col-sm-6">{etiqueta('Banco o billetera')}{campo('banco', { placeholder: 'Ej.: Banco Nación, Mercado Pago' })}</div>
        <div className="col-12">
          {etiqueta('Observaciones (opcional)')}
          <textarea className="form-control" rows="2" value={form.observaciones} onChange={e => setForm(f => ({ ...f, observaciones: e.target.value }))} />
        </div>
      </div>
    </Modal>
  )
}

export default function Facturacion() {
  const { id } = useParams()
  const [datos, setDatos] = useState(null)
  const [error, setError] = useState('')
  const [modal, setModal] = useState(false)

  const cargar = useCallback(() => {
    api.get(`/consorcios/${id}/facturacion/`).then(setDatos).catch(e => setError(e.message))
  }, [id])
  useEffect(cargar, [cargar])
  useSincronizar(cargar)

  useTitulo(datos?.consorcio.nombre || 'Facturación', datos?.consorcio.direccion || '')

  if (error) return <ErrorCarga error={error} />
  if (!datos) return <Cargando />

  return (
    <>
      <TabsConsorcio id={id} activa="facturas" />
      <div className="page-header-row d-flex flex-wrap align-items-center justify-content-between gap-3">
        <h2 className="mb-0">Facturación</h2>
        {datos.puede_cargar && (
          <button type="button" className="btn btn-primary btn-sm px-3" disabled={!datos.pendientes.length} onClick={() => setModal(true)}>
            <i className="bi bi-plus-lg me-1" /> Registrar pago
          </button>
        )}
      </div>

      <div className="row g-4">
        <div className="col-lg-7">
          <div className="panel-card">
            <div className="panel-card-header"><h5 className="mb-0">Facturas</h5></div>
            {datos.facturas.map(f => (
              <div className="invoice-row" key={f.id}>
                <div className="invoice-icon"><i className="bi bi-receipt" /></div>
                <div className="flex-grow-1 min-w-0">
                  <div className="invoice-title">{f.descripcion}</div>
                  <div className="invoice-meta">
                    <span className="chip-soft">{f.tipo}</span> {f.proveedor} · N° {f.nro_comprobante} · {fecha(f.fecha)}
                    {f.medio_pago_texto && <> · {f.medio_pago_texto}</>}
                    {f.contrato_id && <> · <Link to={`/contratos/${f.contrato_id}`}>contrato</Link></>}
                  </div>
                </div>
                <div className="text-end">
                  <div className="invoice-amount">{moneda(f.importe)}</div>
                  {f.archivo && <a href={f.archivo} target="_blank" rel="noreferrer" className="small"><i className="bi bi-paperclip" /> Ver archivo</a>}
                </div>
              </div>
            ))}
            {!datos.facturas.length && <Vacio chico icono="bi-receipt" texto="Todavía no se cargaron facturas de este consorcio." />}
          </div>
        </div>

        <div className="col-lg-5">
          <div className="panel-card">
            <div className="panel-card-header"><h5 className="mb-0">Deudas pendientes</h5></div>
            {datos.pendientes.map(d => (
              <div className="invoice-row" key={d.id}>
                <div className="invoice-icon pending"><i className="bi bi-hourglass-split" /></div>
                <div className="flex-grow-1 min-w-0">
                  <div className="invoice-title">{d.descripcion}</div>
                  <div className="invoice-meta">
                    <span className="chip-soft">{d.tipo}</span> {d.proveedor && `${d.proveedor} · `}
                    {d.contrato_id && <><Link to={`/contratos/${d.contrato_id}`}>contrato</Link> · </>}
                    {d.vencimiento && <span className={d.vencimiento < datos.hoy ? 'text-danger' : ''}>vence {diaMes(d.vencimiento)}</span>}
                  </div>
                </div>
                <div className="invoice-amount">{moneda(d.importe)}</div>
              </div>
            ))}
            {!datos.pendientes.length && <Vacio chico icono="bi-check2-circle" texto="No hay deudas pendientes." />}
          </div>
        </div>
      </div>

      <CargarFactura id={id} pendientes={datos.pendientes} medios={datos.medios_pago} hoy={datos.hoy} abierto={modal}
        onCerrar={() => setModal(false)} onCargada={() => { setModal(false); cargar() }} />
    </>
  )
}
