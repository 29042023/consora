import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api'
import { Cargando, ErrorCarga } from '../componentes/Cargando'
import { useAvisos, useTitulo } from '../componentes/Layout'
import Modal from '../componentes/Modal'
import { fecha, moneda } from '../formatos'
import { useSincronizar } from '../sincronizar'

/** Ficha de un edificio que busca administración, con su ubicación en Google Maps. */
export default function EdificioMarketplace() {
  const { id } = useParams()
  const avisar = useAvisos()
  const [e, setE] = useState(null)
  const [error, setError] = useState('')
  const [abierto, setAbierto] = useState(false)
  const [form, setForm] = useState({ honorarios: '', mensaje: '' })
  const [pdf, setPdf] = useState(null)
  const [errores, setErrores] = useState([])
  const [enviando, setEnviando] = useState(false)

  const cargar = () => api.get(`/marketplace/consorcios/${id}/`).then(r => setE(r.edificio)).catch(err => setError(err.message))
  useEffect(() => { cargar() }, [id])
  useSincronizar(cargar)

  useTitulo(e?.nombre || 'Edificio', 'Marketplace de consorcios')

  if (error) return <ErrorCarga error={error} />
  if (!e) return <Cargando />

  const direccion = encodeURIComponent(e.direccion)
  const postulado = Boolean(e.mi_postulacion)
  const abrir = () => {
    setForm({ honorarios: e.mi_postulacion?.honorarios ? String(Math.round(e.mi_postulacion.honorarios)) : '', mensaje: e.mi_postulacion?.mensaje || '' })
    setPdf(null); setErrores([]); setAbierto(true)
  }
  const postular = async ev => {
    ev.preventDefault()
    const datos = new FormData()
    datos.append('honorarios', form.honorarios)
    datos.append('mensaje', form.mensaje)
    if (pdf) datos.append('pdf', pdf)
    setEnviando(true)
    try {
      const r = await api.post(`/marketplace/consorcios/${id}/postular/`, datos)
      setAbierto(false)
      avisar(r.mensaje + ' Los propietarios del edificio la ven con su PDF.')
      cargar()
    } catch (err) {
      setErrores(err.errores || [err.message])
    } finally {
      setEnviando(false)
    }
  }
  const textoBoton = e.soy_actual ? (postulado ? 'Actualizar renovación' : 'Subir propuesta de renovación') : (postulado ? 'Actualizar propuesta' : 'Postularme')

  const datos = [
    ['bi-door-closed', 'Unidades', e.unidades],
    ['bi-layers', 'Pisos', e.pisos ?? '—'],
    ['bi-calendar3', 'Antigüedad', e.antiguedad != null ? `${e.antiguedad} ${e.antiguedad === 1 ? 'año' : 'años'}` : '—'],
    ['bi-person-check', 'Postulaciones', e.postulaciones],
  ]

  return (
    <>
      <Link to="/marketplace/consorcios" className="edificio-volver"><i className="bi bi-arrow-left" /> Volver a los edificios</Link>

      <div className={'edificio-cabecera tema-' + e.tema}>
        <i className={'bi ' + e.icono + ' edificio-cabecera-icono'} />
        <div className="edificio-cabecera-texto">
          <span className="edificio-zona"><i className="bi bi-geo-alt-fill" /> {e.zona}</span>
          <h2>{e.nombre}</h2>
          <p>{e.texto}</p>
        </div>
        {e.puedo_postularme && (
          <button className={'btn ' + (postulado ? 'btn-light' : 'btn-primary')} onClick={abrir}>
            <i className={'bi ' + (postulado ? 'bi-pencil' : 'bi-send')} /> {textoBoton}
          </button>
        )}
      </div>

      {e.es_renovacion && (
        <div className="alert alert-warning d-flex flex-wrap gap-2 align-items-center">
          <i className="bi bi-arrow-repeat" />
          <span>
            Edificio en renovación de administración (fin del contrato: <strong>{fecha(e.vence)}</strong>).
            {e.votacion_abierta ? ' Los propietarios ya están votando entre las propuestas.' : ' Dos semanas antes, los propietarios votan entre las propuestas.'}
            {e.soy_actual && ' Sos la administración actual: subí tu propuesta de renovación en PDF para que entre en la votación.'}
          </span>
        </div>
      )}
      {postulado && (
        <div className="alert alert-success d-flex flex-wrap gap-2 align-items-center">
          <i className="bi bi-check2-circle" />
          <span>Tu propuesta: <strong>{moneda(e.mi_postulacion.honorarios)}</strong> por mes.</span>
          <a href={e.mi_postulacion.pdf} target="_blank" rel="noreferrer" className="ms-auto small fw-semibold"><i className="bi bi-file-earmark-pdf" /> Ver PDF</a>
        </div>
      )}

      <Modal titulo={textoBoton} abierto={abierto} onCerrar={() => setAbierto(false)} onSubmit={postular}
        pie={<button type="submit" className="btn btn-primary" disabled={enviando}>{enviando ? 'Enviando...' : 'Enviar propuesta'}</button>}>
        {errores.length > 0 && <div className="alert alert-danger small">{errores.map(x => <div key={x}>{x}</div>)}</div>}
        <label className="form-label small fw-semibold">Honorarios mensuales ($)</label>
        <input type="number" min="1" className="form-control mb-3" value={form.honorarios} onChange={ev => setForm({ ...form, honorarios: ev.target.value })} />
        <label className="form-label small fw-semibold">Mensaje para los propietarios</label>
        <textarea className="form-control mb-3" rows="3" value={form.mensaje} onChange={ev => setForm({ ...form, mensaje: ev.target.value })} />
        <label className="form-label small fw-semibold">Propuesta en PDF (obligatoria)</label>
        <input type="file" accept="application/pdf" className="form-control" onChange={ev => setPdf(ev.target.files[0] || null)} />
        {postulado && <div className="form-text">Para actualizarla, volvé a subir el PDF: reemplaza la propuesta anterior.</div>}
      </Modal>

      <div className="edificio-datos">
        {datos.map(([icono, nombre, valor]) => (
          <div key={nombre} className="edificio-dato">
            <i className={'bi ' + icono} />
            <div><strong>{valor}</strong><span>{nombre}</span></div>
          </div>
        ))}
      </div>

      <div className="edificio-cuerpo">
        <section className="card edificio-mapa-card">
          <div className="edificio-mapa-titulo">
            <div>
              <h3><i className="bi bi-geo-alt" /> Ubicación</h3>
              <p>{e.direccion}</p>
            </div>
            <a className="btn btn-light" href={`https://www.google.com/maps/search/?api=1&query=${direccion}`} target="_blank" rel="noreferrer">
              <i className="bi bi-box-arrow-up-right" /> Abrir en Google Maps
            </a>
          </div>
          <iframe
            className="edificio-mapa"
            title={`Mapa de ${e.nombre}`}
            src={`https://www.google.com/maps?q=${direccion}&output=embed`}
            loading="lazy"
            referrerPolicy="no-referrer-when-downgrade"
          />
        </section>

        <aside className="card edificio-info">
          <h3>Sobre el edificio</h3>
          <p>{e.descripcion}</p>
          {e.amenities.length > 0 && (
            <>
              <h4>Amenities y espacios</h4>
              <div className="edificio-chips">{e.amenities.map(a => <span key={a}>{a}</span>)}</div>
            </>
          )}
          {e.contacto && (
            <div className="edificio-contacto"><i className="bi bi-people" /><div><span>Publica</span><strong>{e.contacto}</strong></div></div>
          )}
        </aside>
      </div>
    </>
  )
}
