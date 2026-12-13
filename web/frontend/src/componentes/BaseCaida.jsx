import { useEffect } from 'react'

/** Pantalla cuando la base de datos no responde: edificio en refacción y reintento automático. */
export default function BaseCaida({ mensaje }) {
  useEffect(() => {
    const t = setTimeout(() => window.location.reload(), 60000)
    return () => clearTimeout(t)
  }, [])
  return (
    <div className="caida-fondo">
      <main className="caida">
        <img src="/static/img/logo.png" alt="Consora" className="caida-logo" />
        <img src="/static/img/base_caida.svg" alt="Edificio en refacción" className="caida-dibujo" />
        <div className="caida-etiqueta"><span /> Base de datos fuera de servicio</div>
        <h1>Estamos en refacción</h1>
        <p>{mensaje || 'No pudimos conectarnos con la base de datos. Estamos trabajando para solucionarlo; probá de nuevo en unos minutos.'}</p>
        <p className="caida-detalle">Tus datos están a salvo: solo no podemos leerlos en este momento. Intentaremos de nuevo más tarde.</p>
        <button type="button" className="caida-boton" onClick={() => window.location.reload()}>
          <i className="bi bi-arrow-clockwise" /> Reintentar ahora
        </button>
        <div className="caida-pie">La página se vuelve a intentar sola cada minuto.</div>
      </main>
    </div>
  )
}
