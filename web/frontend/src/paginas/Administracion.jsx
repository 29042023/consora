import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import Avatar from '../componentes/Avatar'
import { Cargando, ErrorCarga, Vacio } from '../componentes/Cargando'
import { useAvisos, useTitulo } from '../componentes/Layout'
import Modal from '../componentes/Modal'
import { fecha, fechaHora, moneda } from '../formatos'
import { useSincronizar } from '../sincronizar'

/*
 * Contrato de administración de cada consorcio y su renovación.
 * A 2 meses del vencimiento el edificio se publica en el Marketplace y se ven las administraciones que se postulan;
 * a 2 semanas se abre la votación de renovación (cada propuesta con su PDF); gana la que sume más de la mitad de los propietarios o, al vencer, la más votada.
 */

const ETAPAS = [
  ['vigente', 'Contrato vigente', 'bi-file-earmark-check'],
  ['marketplace', 'Publicado en el Marketplace', 'bi-shop'],
  ['votacion', 'Votación de renovación', 'bi-check2-square'],
  ['finalizado', 'Nuevo contrato', 'bi-award'],
]

function nextDay(iso) {
  const d = new Date(iso + 'T12:00:00')
  d.setDate(d.getDate() + 1)
  return d.toISOString().slice(0, 10)
}

function Etapas({ contrato }) {
  const actual = ETAPAS.findIndex(([clave]) => clave === contrato.etapa)
  const fechas = [contrato.inicio, contrato.fecha_marketplace, contrato.fecha_votacion, contrato.fin]
  return (
    <div className="row row-cols-2 row-cols-md-4 g-2 my-2">
      {ETAPAS.map(([clave, texto, icono], i) => (
        <div key={clave} className="col"><div className="h-100 p-2 rounded-3 border" style={{
          background: i === actual ? 'var(--bs-primary)' : i < actual ? 'var(--bs-primary-bg-subtle)' : 'var(--bs-body-bg)',
          color: i === actual ? '#fff' : undefined,
        }}>
          <div className="small fw-semibold"><i className={'bi ' + icono} /> {texto}</div>
          <div className="small" style={{ opacity: 0.8 }}>{i === 3 ? 'Desde el ' + fecha(nextDay(fechas[i])) : 'Desde el ' + fecha(fechas[i])}</div>
        </div></div>
      ))}
    </div>
  )
}

function Postulacion({ p }) {
  return (
    <div className="invoice-row">
      <Avatar img={p.administracion.img} iniciales={p.administracion.iniciales} />
      <div className="flex-grow-1 min-w-0">
        <div className="invoice-title">
          {p.administracion.nombre} {p.es_actual && <span className="badge text-bg-primary ms-1">Administración actual</span>}
        </div>
        <div className="invoice-meta">
          Honorarios: <strong>{moneda(p.honorarios)}</strong> por mes · Administra {p.administracion.consorcios} edificio{p.administracion.consorcios === 1 ? '' : 's'}
        </div>
        {p.mensaje && <div className="small text-secondary mt-1">{p.mensaje}</div>}
      </div>
      <a className="btn btn-light btn-sm text-nowrap" href={p.pdf} target="_blank" rel="noreferrer"><i className="bi bi-file-earmark-pdf" /> Propuesta</a>
    </div>
  )
}

const INDICADORES = [
  ['abiertos', 'Reclamos abiertos'],
  ['demorados', 'Abiertos hace más de 7 días'],
  ['urgentes_abiertos', 'Urgentes sin resolver'],
  ['resueltos_90_dias', 'Resueltos en los últimos 90 días'],
]

export function Indicadores({ datos }) {
  return (
    <div className="row row-cols-2 row-cols-md-4 g-2 my-2">
      {INDICADORES.map(([clave, texto]) => (
        <div className="col" key={clave}>
          <div className="h-100 p-2 rounded-3 border text-center">
            <div className="fs-5 fw-bold">{datos?.[clave] ?? 0}</div>
            <div className="small text-secondary">{texto}</div>
          </div>
        </div>
      ))}
    </div>
  )
}

function Remocion({ c, recargar }) {
  const avisar = useAvisos()
  const r = c.remocion
  const p = r.pedido
  const [modal, setModal] = useState('')
  const [texto, setTexto] = useState('')
  const [archivo, setArchivo] = useState(null)
  const [errores, setErrores] = useState([])
  const [ocupado, setOcupado] = useState(false)
  const abrir = tipo => { setModal(tipo); setTexto(tipo === 'descargo' ? (p?.descargo || '') : ''); setArchivo(null); setErrores([]) }

  const enviar = async (url, datos) => {
    setOcupado(true)
    try {
      const res = await api.post(url, datos)
      setModal('')
      avisar(res.mensaje)
      recargar()
    } catch (err) {
      setErrores(err.errores || [err.message])
    } finally {
      setOcupado(false)
    }
  }
  const enviarForm = ev => {
    ev.preventDefault()
    const datos = new FormData()
    if (modal === 'pedir') {
      datos.append('motivo', texto)
      if (archivo) datos.append('prueba', archivo)
      enviar(`/administracion/${c.id}/remocion/`, datos)
    } else {
      datos.append('descargo', texto)
      if (archivo) datos.append('pdf', archivo)
      enviar(`/remocion/${p.id}/descargo/`, datos)
    }
  }

  const activo = p && (p.estado === 'adhesiones' || p.estado === 'votacion')
  if (!activo && !r.puedo_pedir && !p && !r.bloqueo_hasta) return null
  const reglas = r.reglas
  return (
    <div className="mt-3 p-3 rounded-3 border" style={{ background: activo ? 'var(--bs-danger-bg-subtle)' : 'var(--bs-tertiary-bg)' }}>
      <div className="d-flex flex-wrap align-items-center gap-2">
        <h6 className="mb-0"><i className="bi bi-person-x" /> Remoción de la administración</h6>
        {p && <span className={'badge ' + (p.estado === 'aprobado' ? 'text-bg-danger' : activo ? 'text-bg-warning' : 'text-bg-secondary')}>{p.estado_texto}</span>}
        {r.puedo_pedir && <button className="btn btn-outline-danger btn-sm ms-auto" onClick={() => abrir('pedir')}>Pedir remoción</button>}
      </div>

      {activo && (
        <>
          <p className="small mt-2 mb-1"><strong>{p.solicitante}</strong> pidió la remoción el {fecha(p.creado_en.slice(0, 10))}: {p.motivo}</p>
          {p.prueba && <a className="small fw-semibold" href={p.prueba} target="_blank" rel="noreferrer"><i className="bi bi-paperclip" /> Ver prueba adjunta</a>}
          <Indicadores datos={p.indicadores} />
          {p.estado === 'adhesiones' && (
            <>
              <div className="small mb-1">Adhesiones: <strong>{p.adhesiones} de {p.adhesiones_necesarias}</strong> necesarias (hasta el {fechaHora(p.vence_adhesiones)})</div>
              <div className="progress mb-2" style={{ height: 8 }}><div className="progress-bar bg-danger" style={{ width: Math.min(100, p.adhesiones * 100 / p.adhesiones_necesarias) + '%' }} /></div>
              {r.soy_propietario && (p.ya_adheri
                ? <span className="small text-secondary"><i className="bi bi-check2" /> Ya adheriste.</span>
                : <button className="btn btn-danger btn-sm" disabled={ocupado} onClick={() => enviar(`/remocion/${p.id}/adherir/`, {})}>Adherir al pedido</button>)}
            </>
          )}
          {p.estado === 'votacion' && p.votacion && (
            <div className="d-flex flex-wrap align-items-center gap-2">
              <span className="small">En votación hasta el {fechaHora(p.votacion.cierra)}. Se aprueba con {p.votos_necesarios} votos "Sí" de {p.propietarios} propietarios (van {p.votos_si}).</span>
              <Link to={`/votaciones/${p.votacion.id}`} className="btn btn-danger btn-sm ms-auto">{r.soy_propietario ? 'Ir a votar' : 'Ver votación'}</Link>
            </div>
          )}
          {p.descargo_en
            ? <div className="small mt-2"><i className="bi bi-chat-quote" /> La administración subió su descargo el {fechaHora(p.descargo_en)}.</div>
            : <div className="small mt-2 text-secondary">La administración todavía no subió su descargo.</div>}
          {r.soy_administracion && (
            <button className="btn btn-outline-dark btn-sm mt-2" onClick={() => abrir('descargo')}>
              <i className="bi bi-upload" /> {p.descargo_en ? 'Actualizar mi descargo' : 'Subir mi descargo'}
            </button>
          )}
        </>
      )}
      {!activo && p && (
        <p className="small text-secondary mt-2 mb-0">
          Último pedido ({fecha(p.creado_en.slice(0, 10))}): {p.estado_texto.toLowerCase()}.
          {p.estado === 'aprobado' && ` La administración sigue hasta que asuma la nueva (como máximo ${reglas.dias_transicion} días).`}
          {r.bloqueo_hasta && ` Se puede volver a pedir desde el ${fecha(r.bloqueo_hasta.slice(0, 10))}.`}
        </p>
      )}
      {!p && r.puedo_pedir && (
        <p className="small text-secondary mt-2 mb-0">
          Si la administración no cumple, cualquier propietario puede pedir su remoción. Pasa a votación si adhiere el {reglas.porcentaje} % de
          los propietarios en {reglas.dias_adhesion} días, y se aprueba con más de la mitad de todos los propietarios.
        </p>
      )}

      <Modal titulo={modal === 'pedir' ? 'Pedir la remoción de la administración' : 'Mi descargo'} abierto={Boolean(modal)} onCerrar={() => setModal('')} onSubmit={enviarForm}
        pie={<button type="submit" className={'btn ' + (modal === 'pedir' ? 'btn-danger' : 'btn-primary')} disabled={ocupado}>{ocupado ? 'Enviando...' : 'Enviar'}</button>}>
        {errores.length > 0 && <div className="alert alert-danger small">{errores.map(x => <div key={x}>{x}</div>)}</div>}
        <label className="form-label small fw-semibold">{modal === 'pedir' ? 'Motivo' : 'Tu respuesta a los propietarios'}</label>
        <textarea className="form-control mb-3" rows="4" value={texto} onChange={ev => setTexto(ev.target.value)}
          placeholder={modal === 'pedir' ? 'Por ejemplo: los reclamos urgentes tardan semanas en resolverse y no responde los mensajes.' : ''} />
        <label className="form-label small fw-semibold">{modal === 'pedir' ? 'Prueba (PDF o foto, opcional)' : 'Descargo en PDF (opcional)'}</label>
        <input type="file" className="form-control" accept={modal === 'pedir' ? 'application/pdf,image/*' : 'application/pdf'} onChange={ev => setArchivo(ev.target.files[0] || null)} />
        {modal === 'pedir' && <div className="form-text">Junto al pedido se guardan los indicadores de reclamos del edificio.</div>}
      </Modal>
    </div>
  )
}

function Consorcio({ c, soyAdmin, recargar }) {
  const k = c.contrato
  if (!k) {
    return (
      <div className="panel-card mb-4" style={{ height: 'auto' }}>
        <h5>{c.nombre}</h5>
        <p className="text-secondary mb-0">Este edificio no tiene un contrato de administración cargado.</p>
      </div>
    )
  }
  const publicado = k.etapa === 'marketplace' || k.etapa === 'votacion'
  return (
    <div className="panel-card mb-4" style={{ height: 'auto' }}>
      <div className="d-flex flex-wrap align-items-start gap-3">
        <div className="flex-grow-1">
          <h5 className="mb-1">{c.nombre}</h5>
          <div className="text-secondary small">{c.direccion}</div>
        </div>
        <span className={'badge ' + (k.dias_restantes <= 14 ? 'text-bg-danger' : k.dias_restantes <= 60 ? 'text-bg-warning' : 'text-bg-success')}>
          {k.dias_restantes >= 0 ? `Vence en ${k.dias_restantes} día${k.dias_restantes === 1 ? '' : 's'}` : 'Vencido'}
        </span>
      </div>

      <div className="d-flex flex-wrap align-items-center gap-3 mt-3">
        <Avatar img={k.administracion.img} iniciales={k.administracion.iniciales} />
        <div>
          <div className="fw-semibold">{k.administracion.nombre}</div>
          <div className="small text-secondary">
            Del {fecha(k.inicio)} al {fecha(k.fin)}{k.honorarios && <> · {moneda(k.honorarios)} por mes</>}
            {k.prorrogas > 0 && <> · prorrogado {k.prorrogas} vez{k.prorrogas === 1 ? '' : 'es'}</>}
          </div>
        </div>
        {k.pdf && <a className="btn btn-light btn-sm ms-auto" href={k.pdf} target="_blank" rel="noreferrer"><i className="bi bi-file-earmark-pdf" /> Contrato</a>}
      </div>

      <Etapas contrato={k} />

      {c.votacion && (
        <div className="vote-winner d-flex flex-wrap align-items-center gap-2 mb-3">
          <span><i className="bi bi-check2-square" /> {c.votacion.abierta
            ? <>Votación de renovación abierta hasta el {fechaHora(c.votacion.cierra)}. Gana la opción más votada.</>
            : 'La votación de renovación cerró.'}</span>
          <Link to={`/votaciones/${c.votacion.id}`} className="btn btn-primary btn-sm ms-auto">{soyAdmin ? 'Ver votación' : 'Ir a votar'}</Link>
        </div>
      )}

      {publicado ? (
        <>
          <div className="d-flex flex-wrap align-items-center gap-2 mt-2 mb-1">
            <h6 className="mb-0">Propuestas recibidas</h6>
            {soyAdmin && c.busqueda_id && (
              <Link to={`/marketplace/consorcios/${c.busqueda_id}`} className="btn btn-outline-primary btn-sm ms-auto">
                <i className="bi bi-upload" /> {c.postulaciones.some(p => p.es_actual) ? 'Actualizar mi propuesta de renovación' : 'Subir mi propuesta de renovación'}
              </Link>
            )}
          </div>
          {c.postulaciones.map(p => <Postulacion key={p.id} p={p} />)}
          {!c.postulaciones.length && <p className="text-secondary small">Todavía no hay propuestas. Cada una llega con su PDF.</p>}
        </>
      ) : (
        <p className="text-secondary small mb-0">
          El {fecha(k.fecha_marketplace)} el edificio se publica en el Marketplace para que otras administraciones se postulen,
          y el {fecha(k.fecha_votacion)} se abre la votación de renovación.
        </p>
      )}

      <Remocion c={c} recargar={recargar} />

      {c.anteriores.length > 0 && (
        <details className="mt-3">
          <summary className="small fw-semibold">Contratos anteriores</summary>
          {c.anteriores.map(a => (
            <div key={a.id} className="small text-secondary mt-1">
              {a.administracion.nombre}: del {fecha(a.inicio)} al {fecha(a.fin)}
              {a.pdf && <> · <a href={a.pdf} target="_blank" rel="noreferrer">PDF</a></>}
            </div>
          ))}
        </details>
      )}
    </div>
  )
}

export default function Administracion() {
  const [datos, setDatos] = useState(null)
  const [error, setError] = useState('')
  const [q, setQ] = useState('')
  useTitulo('Contrato de administración', 'Vencimiento, propuestas y renovación')
  const cargar = () => api.get('/administracion/').then(setDatos).catch(e => setError(e.message))
  useEffect(() => { cargar() }, [])
  useSincronizar(cargar)

  if (error) return <ErrorCarga error={error} />
  if (!datos) return <Cargando />
  const t = q.trim().toLowerCase()
  const admins = datos.administraciones.filter(a => !t || a.nombre.toLowerCase().includes(t))
  // Solo los propietarios ven las otras administraciones (la administración no ve a la competencia)
  const verAdmins = datos.administraciones.length > 0
  const r = datos.reglas
  return (
    <div className="row g-4">
      <div className={verAdmins ? 'col-lg-8' : 'col-12'}>
        <div className="alert alert-light border small">
          <i className="bi bi-info-circle" /> El contrato de administración dura un año. Faltando {r.marketplace} días, el edificio se
          publica en el Marketplace y llegan propuestas de otras administraciones (cada una con su PDF). Faltando {r.votacion} días,
          los propietarios votan: si una administración suma el voto de más de la mitad, gana en ese momento; si no, al cierre gana la opción más votada. Si hay empate o nadie vota, el contrato se prorroga {r.prorroga} días.
          Si la administración no cumple, los propietarios pueden pedir su remoción en cualquier momento.
        </div>
        {datos.consorcios.map(c => <Consorcio key={c.id} c={c} soyAdmin={datos.soy_admin} recargar={cargar} />)}
        {!datos.consorcios.length && <Vacio icono="bi-buildings" titulo="No tenés edificios" />}
      </div>
      {verAdmins && <div className="col-lg-4">
        <div className="panel-card" style={{ height: 'auto' }}>
          <div className="panel-card-header"><h5 className="mb-0">Administraciones en CONSORA</h5></div>
          <input type="search" className="form-control form-control-sm mb-2" placeholder="Buscar administración" value={q} onChange={e => setQ(e.target.value)} />
          {admins.map(a => (
            <div className="invoice-row" key={a.id}>
              <Avatar img={a.img} iniciales={a.iniciales} />
              <div className="flex-grow-1 min-w-0">
                <div className="invoice-title">{a.nombre}</div>
                <div className="invoice-meta">
                  {a.consorcios} edificio{a.consorcios === 1 ? '' : 's'}{a.matricula && <> · Matrícula {a.matricula}</>}
                </div>
              </div>
              <a className="btn btn-light btn-sm" href={`mailto:${a.mail}`} title="Escribirle"><i className="bi bi-envelope" /></a>
            </div>
          ))}
        </div>
      </div>}
    </div>
  )
}
