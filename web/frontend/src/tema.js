import { useEffect, useState } from 'react'

/** Tema de la interfaz: «claro» (el de siempre) u «oscuro». Se guarda en el navegador y se aplica en <html>. */
const CLAVE = 'consora-tema'

export function temaGuardado() {
  try { return localStorage.getItem(CLAVE) === 'oscuro' ? 'oscuro' : 'claro' } catch { return 'claro' }
}

export function aplicarTema(tema) {
  const html = document.documentElement
  html.dataset.tema = tema
  html.setAttribute('data-bs-theme', tema === 'oscuro' ? 'dark' : 'light')
  try { localStorage.setItem(CLAVE, tema) } catch { /* sin almacenamiento: dura hasta recargar */ }
}

export function useTema() {
  const [tema, setTema] = useState(temaGuardado)
  useEffect(() => { aplicarTema(tema) }, [tema])
  return [tema, () => setTema(t => (t === 'oscuro' ? 'claro' : 'oscuro'))]
}
