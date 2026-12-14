import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import { Cargando, ErrorCarga } from '../componentes/Cargando'
import { useAvisos, useTitulo } from '../componentes/Layout'
import { fecha, moneda } from '../formatos'
import { useSincronizar } from '../sincronizar'

/*
 * Planes y precios de CONSORA (tabla plan_suscripcion). Solo el administrador del sistema.
 * El precio nuevo se programa desde el 1.º del mes siguiente: la factura del mes en curso no cambia y a las
 * cuentas con ese plan les llega el aviso por la plataforma y por mail.
 */

const IVA = 0.21

export default function Planes() {
  const avisar = useAvisos()
  const [d, setD] = useState(null)
  const [error, setError] = useState('')
  const [ocupado, setOcupado] = useState(false)
  useTitulo('Planes y precios', 'Lo que CONSORA cobra a las administraciones y a los proveedores')

  const cargar = useCallback(() => { api.get('/planes/').then(setD).catch(e => setError(e.message)) }, [])
  useEffect(cargar, [cargar])
  useSincronizar(cargar)

  const enviar = async (id, datos) => {
    setOcupado(true)
    try {
      const r = await api.post(`/planes/${id}/`, datos)
      avisar(r.mensaje)
      cargar()
      return true
    } catch (e) {
      avisar(e.errores?.[0] || e.message, 'error')
      return false
    } finally { setOcupado(false) }
  }

  if (error) return <ErrorCarga error={error} />
  if (!d) return <Cargando />
  const grupos = [['administrador', 'Administraciones', 'bi-building'], ['proveedor', 'Proveedores', 'bi-person-workspace']]

  return (
    <div>
      <div className="page-header-row">
        <h2>Planes y precios</h2>
        <p>Los precios nuevos rigen desde el {fecha(d.proximo_mes)}. La factura de este mes no cambia y a cada cuenta le avisamos por la plataforma y por mail.</p>
      </div>
      {grupos.map(([dest, titulo, icono]) => (
        <div key={dest} className="mb-4">
          <div className="d-flex align-items-center gap-2 mb-3"><i className={'bi ' + icono + ' text-primary fs-5'} /><h5 className="mb-0">{titulo}</h5></div>
          <div className="row g-4">
            {d.planes.filter(p => p.destinatario === dest).map(p => (
              <div className="col-lg-6" key={p.id}><Plan plan={p} ocupado={ocupado} desde={d.proximo_mes} onEnviar={datos => enviar(p.id, datos)} /></div>
            ))}
          </div>
        </div>
      ))}
    </div>
  )
}

function Plan({ plan, ocupado, desde, onEnviar }) {
  const base = plan.programado || plan
  const [f, setF] = useState({ precio_mensual: String(base.precio_mensual), precio_edificio: String(base.precio_edificio), precio_asistente: String(base.precio_asistente) })
  const num = v => Number(String(v).replace(',', '.')) || 0
  const cambio = num(f.precio_mensual) !== plan.precio_mensual || num(f.precio_edificio) !== plan.precio_edificio || num(f.precio_asistente) !== plan.precio_asistente
  const igualProgramado = plan.programado && num(f.precio_mensual) === plan.programado.precio_mensual
    && num(f.precio_edificio) === plan.programado.precio_edificio && num(f.precio_asistente) === plan.programado.precio_asistente
  // Ejemplo: una administración con 3 edificios y 1 asistente
  const ejemplo = (m, e, a) => (m + e * 3 + a) * (1 + IVA)
  const campo = (clave, texto, sufijo) => (
    <div className="col-12 d-flex align-items-center gap-2">
      <label className="small mb-0 flex-grow-1" htmlFor={`p${plan.id}-${clave}`}>{texto} <span className="text-secondary">· {sufijo}</span></label>
      <div className="input-group input-group-sm" style={{ maxWidth: 170 }}>
        <span className="input-group-text">$</span>
        <input id={`p${plan.id}-${clave}`} type="number" min="0" step="100" className="form-control" value={f[clave]} onChange={e => setF({ ...f, [clave]: e.target.value })} />
      </div>
    </div>
  )

  return (
    <div className="panel-card h-100" style={{ height: 'auto' }}>
      <div className="panel-card-header d-flex flex-wrap align-items-center justify-content-between gap-2">
        <h5 className="mb-0">Plan {plan.nombre}</h5>
        <span className="chip-soft">{plan.cuentas} cuenta{plan.cuentas !== 1 ? 's' : ''} activa{plan.cuentas !== 1 ? 's' : ''}</span>
      </div>
      <div className="d-flex flex-wrap gap-4 mb-3">
        <div><small className="text-secondary d-block">Precio mensual</small><b>{moneda(plan.precio_mensual)}</b></div>
        {plan.es_administracion && <>
          <div><small className="text-secondary d-block">Por edificio</small><b>{moneda(plan.precio_edificio)}</b></div>
          <div><small className="text-secondary d-block">Por asistente</small><b>{moneda(plan.precio_asistente)}</b></div>
        </>}
        <div className="ms-auto text-end"><small className="text-secondary d-block">Vigente</small><small>sin IVA</small></div>
      </div>

      {plan.programado && (
        <div className="alert alert-info py-2 small d-flex flex-wrap align-items-center justify-content-between gap-2">
          <span><i className="bi bi-calendar-event me-1" />Desde el {fecha(plan.programado.desde)}: {moneda(plan.programado.precio_mensual)} por mes
            {plan.es_administracion && <>, {moneda(plan.programado.precio_edificio)} por edificio y {moneda(plan.programado.precio_asistente)} por asistente</>}.</span>
          <button type="button" className="btn btn-outline-secondary btn-sm" disabled={ocupado}
            onClick={() => window.confirm(`¿Cancelar el cambio de precios del plan ${plan.nombre}? Les avisamos a las cuentas.`) && onEnviar({ accion: 'cancelar' })}>Cancelar cambio</button>
        </div>
      )}

      <div className="row g-2 mb-2">
        {campo('precio_mensual', 'Precio del plan', 'por mes')}
        {plan.es_administracion && campo('precio_edificio', 'Precio por edificio', 'cada edificio administrado')}
        {plan.es_administracion && campo('precio_asistente', 'Precio por asistente', 'cada asistente')}
      </div>
      {plan.es_administracion && (
        <p className="small text-secondary mb-2">Ejemplo, una administración con 3 edificios y 1 asistente: hoy paga {moneda(ejemplo(plan.precio_mensual, plan.precio_edificio, plan.precio_asistente))} con IVA;
          con estos precios pagaría {moneda(ejemplo(num(f.precio_mensual), num(f.precio_edificio), num(f.precio_asistente)))}.</p>
      )}
      <div className="d-flex justify-content-end">
        <button type="button" className="btn btn-primary btn-sm px-3" disabled={ocupado || !cambio || igualProgramado}
          onClick={() => window.confirm(`¿Programar los precios nuevos del plan ${plan.nombre} desde el ${fecha(desde)}? A las ${plan.cuentas} cuentas con este plan les llega el aviso por mail.`)
            && onEnviar({ accion: 'programar', ...f })}>
          <i className="bi bi-calendar-check me-1" />Programar desde el {fecha(desde)}</button>
      </div>
    </div>
  )
}
