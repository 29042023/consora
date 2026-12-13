import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api'
import { Cargando, ErrorCarga } from '../componentes/Cargando'
import { useAvisos, useTitulo } from '../componentes/Layout'

/** Ficha de un edificio que busca administración, con su ubicación en Google Maps. */
export default function EdificioMarketplace() {
  const { id } = useParams()
  const avisar = useAvisos()
  const [e, setE] = useState(null)
  const [error, setError] = useState('')
  const [postulado, setPostulado] = useState(false)

  useEffect(() => {
    api.get(`/marketplace/consorcios/${id}/`).then(r => setE(r.edificio)).catch(err => setError(err.message))
  }, [id])

  useTitulo(e?.nombre || 'Edificio', 'Marketplace de consorcios')

  if (error) return <ErrorCarga error={error} />
  if (!e) return <Cargando />

  const direccion = encodeURIComponent(e.direccion)
  const postular = () => {
    setPostulado(true)
    avisar('Te postulaste. El edificio va a ver tu perfil del Marketplace.')
  }

  const datos = [
    ['bi-door-closed', 'Unidades', e.unidades],
    ['bi-layers', 'Pisos', e.pisos ?? '—'],
    ['bi-calendar3', 'Antigüedad', e.antiguedad != null ? `${e.antiguedad} ${e.antiguedad === 1 ? 'año' : 'años'}` : '—'],
    ['bi-person-check', 'Postulaciones', e.postulaciones + (postulado ? 1 : 0)],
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
        <button className={'btn ' + (postulado ? 'btn-light' : 'btn-primary')} onClick={postular} disabled={postulado}>
          <i className={'bi ' + (postulado ? 'bi-check2-circle' : 'bi-send')} /> {postulado ? 'Postulado' : 'Postularme'}
        </button>
      </div>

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
