import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import { Cargando, ErrorCarga, Vacio } from '../componentes/Cargando'
import { useAvisos, useTitulo } from '../componentes/Layout'
import { fechaHora } from '../formatos'
import { useSesion } from '../sesion'
import { useSincronizar } from '../sincronizar'

/*
 * Consultas al equipo de CONSORA. Cualquier usuario escribe y ve las suyas con la respuesta;
 * el administrador del sistema ve todas (también las del formulario de contacto del sitio) y las responde.
 */

function Respuesta({ c }) {
  return (
    <div className="border-start border-3 border-success ps-3 mt-3">
      <small className="text-success fw-semibold d-block">
        <i className="bi bi-reply-fill me-1" />Respuesta del equipo de CONSORA · {fechaHora(c.respondida_en)}
      </small>
      <p className="mb-0" style={{ whiteSpace: 'pre-line' }}>{c.respuesta}</p>
    </div>
  )
}

function TarjetaConsulta({ c, sistema, onResponder, ocupado }) {
  const [texto, setTexto] = useState('')
  return (
    <div className="panel-card mb-3" style={{ height: 'auto' }}>
      <div className="d-flex justify-content-between align-items-start gap-2 flex-wrap">
        <div className="min-w-0">
          <h6 className="mb-1">{c.asunto}</h6>
          {sistema && (
            <small className="text-secondary d-block">
              {c.nombre} · {c.rol} · <a href={`mailto:${c.mail}`}>{c.mail}</a>
            </small>
          )}
          <small className="text-secondary">{fechaHora(c.creada_en)}</small>
        </div>
        <span className={'badge ' + (c.respuesta ? 'bg-success-subtle text-success' : 'bg-warning-subtle text-warning-emphasis')}>
          {c.respuesta ? 'Respondida' : 'Sin responder'}
        </span>
      </div>
      <p className="mt-3 mb-0" style={{ whiteSpace: 'pre-line' }}>{c.mensaje}</p>
      {c.respuesta ? <Respuesta c={c} /> : sistema && (
        <form className="mt-3" onSubmit={async e => { e.preventDefault(); if (await onResponder(c.id, texto)) setTexto('') }}>
          <label className="form-label small fw-semibold" htmlFor={`resp-${c.id}`}>Respuesta</label>
          <textarea id={`resp-${c.id}`} className="form-control" rows={3} required maxLength={3000} value={texto}
            onChange={e => setTexto(e.target.value)}
            placeholder={c.con_cuenta ? 'Le llega por la plataforma y por mail' : 'Le llega por mail'} />
          <div className="text-end mt-2">
            <button type="submit" className="btn btn-primary btn-sm" disabled={ocupado}>
              <i className="bi bi-send me-1" />Responder
            </button>
          </div>
        </form>
      )}
    </div>
  )
}

export default function Consultas() {
  const { usuario } = useSesion()
  const sistema = usuario.es_sistema
  const avisar = useAvisos()
  const [d, setD] = useState(null)
  const [error, setError] = useState('')
  const [filtro, setFiltro] = useState('pendientes')
  const [nueva, setNueva] = useState({ asunto: '', mensaje: '' })
  const [ocupado, setOcupado] = useState(false)
  const [enviada, setEnviada] = useState(false)
  useTitulo('Consultas', sistema ? 'Consultas de los usuarios y de los visitantes del sitio' : 'Escribile al equipo de CONSORA')

  const cargar = useCallback(() => { api.get('/consultas/').then(setD).catch(e => setError(e.message)) }, [])
  useEffect(cargar, [cargar])
  useSincronizar(cargar)

  // El aviso de consulta enviada se cierra solo a los 5 segundos
  useEffect(() => {
    if (!enviada) return undefined
    const t = setTimeout(() => setEnviada(false), 5000)
    return () => clearTimeout(t)
  }, [enviada])

  const enviar = async (url, datos, { ventana = false } = {}) => {
    setOcupado(true)
    try {
      const r = await api.post(url, datos)
      if (ventana) setEnviada(true)
      else avisar(r.mensaje)
      cargar()
      return true
    } catch (e) {
      avisar(e.errores?.[0] || e.message, 'error')
      return false
    } finally { setOcupado(false) }
  }

  if (error) return <ErrorCarga error={error} />
  if (!d) return <Cargando />

  const lista = d.consultas.filter(c => !sistema || filtro === 'todas' || (filtro === 'pendientes' ? !c.respuesta : c.respuesta))

  return (
    <div className="row g-4">
      {enviada && <ConsultaEnviada onCerrar={() => setEnviada(false)} />}
      {!sistema && (
        <div className="col-lg-5">
          <form className="panel-card" style={{ height: 'auto' }}
            onSubmit={async e => { e.preventDefault(); if (await enviar('/consultas/', nueva, { ventana: true })) setNueva({ asunto: '', mensaje: '' }) }}>
            <h5 className="mb-1">Nueva consulta</h5>
            <p className="text-secondary small">Dudas sobre la plataforma, tu cuenta, tu plan o un problema técnico. Te respondemos por acá y por mail.</p>
            <label className="form-label small fw-semibold" htmlFor="consulta-asunto">Asunto</label>
            <input id="consulta-asunto" className="form-control mb-3" required maxLength={150} value={nueva.asunto}
              onChange={e => setNueva({ ...nueva, asunto: e.target.value })} />
            <label className="form-label small fw-semibold" htmlFor="consulta-mensaje">Consulta</label>
            <textarea id="consulta-mensaje" className="form-control mb-3" rows={6} required maxLength={3000} value={nueva.mensaje}
              onChange={e => setNueva({ ...nueva, mensaje: e.target.value })} />
            <button type="submit" className="btn btn-primary w-100" disabled={ocupado}><i className="bi bi-send me-1" />Enviar consulta</button>
          </form>
        </div>
      )}
      <div className={sistema ? 'col-12' : 'col-lg-7'}>
        {sistema ? (
          <div className="d-flex gap-2 mb-3 flex-wrap">
            {[['pendientes', `Sin responder (${d.sin_responder})`], ['respondidas', 'Respondidas'], ['todas', 'Todas']].map(([k, t]) => (
              <button key={k} type="button" className={'btn btn-sm ' + (filtro === k ? 'btn-primary' : 'btn-outline-secondary')}
                onClick={() => setFiltro(k)}>{t}</button>
            ))}
          </div>
        ) : <h5 className="mb-3">Mis consultas</h5>}
        {lista.length ? lista.map(c => (
          <TarjetaConsulta key={c.id} c={c} sistema={sistema} ocupado={ocupado}
            onResponder={(id, respuesta) => enviar(`/consultas/${id}/`, { respuesta })} />
        )) : <Vacio icono="bi-chat-square-text" texto={sistema ? 'No hay consultas en esta lista.' : 'Todavía no hiciste consultas.'} />}
      </div>
    </div>
  )
}

/** Aviso de consulta enviada: igual al de la portada, con una barra que marca los 5 segundos. */
function ConsultaEnviada({ onCerrar }) {
  return (
    <>
      <div className="modal d-block" tabIndex="-1" role="dialog" aria-modal="true" aria-labelledby="consulta-enviada-titulo"
        onMouseDown={e => e.target === e.currentTarget && onCerrar()}>
        <div className="modal-dialog modal-dialog-centered modal-sm">
          <div className="modal-content consulta-enviada">
            <div className="consulta-enviada-icono"><i className="bi bi-check-lg" /></div>
            <h5 id="consulta-enviada-titulo">¡Consulta enviada!</h5>
            <p>Recibimos tu consulta. El equipo de CONSORA te va a responder pronto; la respuesta te llega por mail y la ves acá.</p>
            <button type="button" className="btn btn-primary btn-sm px-4" onClick={onCerrar} autoFocus>Entendido</button>
            <div className="consulta-enviada-barra"><span /></div>
          </div>
        </div>
      </div>
      <div className="modal-backdrop show" />
    </>
  )
}
