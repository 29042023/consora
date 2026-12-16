// Sincronización en vivo: la app consulta /api/cambios/ cada pocos segundos y, si algo cambió en la base
// (un reclamo nuevo, una solicitud de alta, un pago...), avisa a la pantalla abierta para que vuelva a cargar.
import { useEffect, useRef, useState } from 'react'
import { api } from './api'

const CADA = 5000          // cada 5 segundos, como los mensajes del chat
const EVENTO = 'consora:cambios'

/** Hay algo a medio cargar: un campo con el foco o un cuadro de diálogo abierto. No se recarga para no perderlo. */
function ocupado() {
  const a = document.activeElement
  const escribiendo = a && (['INPUT', 'TEXTAREA', 'SELECT'].includes(a.tagName) || a.isContentEditable) && a.type !== 'search'
  // Los paneles cerrados (como el de Sora-bot, que siempre está en la página) no cuentan
  return escribiendo || !!document.querySelector('.modal.show, .modal-backdrop, [role="dialog"]:not([aria-hidden="true"])')
}

/** Lo monta el Layout una sola vez: compara la versión y dispara el evento. */
export function useSondeoCambios(activo) {
  useEffect(() => {
    if (!activo) return
    let version = null
    let pendiente = false
    const revisar = () => {
      if (document.hidden) return
      if (pendiente && !ocupado()) { pendiente = false; window.dispatchEvent(new Event(EVENTO)) }
      api.get('/cambios/').then(r => {
        if (version !== null && r.version !== version) {
          window.dispatchEvent(new Event('consora:notificaciones'))
          if (ocupado()) pendiente = true
          else window.dispatchEvent(new Event(EVENTO))
        }
        version = r.version
      }).catch(() => {})
    }
    revisar()
    const t = setInterval(revisar, CADA)
    document.addEventListener('visibilitychange', revisar)
    return () => { clearInterval(t); document.removeEventListener('visibilitychange', revisar) }
  }, [activo])
}

/** Cada página con datos: vuelve a llamar a su función de carga cuando hay cambios. */
export function useSincronizar(cargar) {
  const ref = useRef(cargar)
  ref.current = cargar
  useEffect(() => {
    const f = () => ref.current && ref.current()
    window.addEventListener(EVENTO, f)
    return () => window.removeEventListener(EVENTO, f)
  }, [])
}

/** Para las pantallas que cargan dentro de un efecto: un contador que sube con cada cambio, para sumarlo a sus dependencias. */
export function useCambios() {
  const [n, setN] = useState(0)
  useEffect(() => {
    const f = () => setN(x => x + 1)
    window.addEventListener(EVENTO, f)
    return () => window.removeEventListener(EVENTO, f)
  }, [])
  return n
}
