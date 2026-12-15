import React, { useEffect, useState } from 'react'
import ReactDOM from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import 'bootstrap/dist/css/bootstrap.min.css'
import 'bootstrap-icons/font/bootstrap-icons.css'
import App from './App'
import BaseCaida from './componentes/BaseCaida'
import { SesionProvider } from './sesion'
import './app.css'
import './tema-oscuro.css'
import './obligatorios.js'

/** Si la API avisa que la base de datos no responde, se reemplaza toda la app por la pantalla de mantenimiento. */
function Raiz() {
  const [caida, setCaida] = useState(null)
  useEffect(() => {
    const alCaer = e => setCaida(e.detail || '')
    window.addEventListener('consora:base-caida', alCaer)
    return () => window.removeEventListener('consora:base-caida', alCaer)
  }, [])
  if (caida !== null) return <BaseCaida mensaje={caida} />
  return (
    <BrowserRouter basename="/app">
      <SesionProvider>
        <App />
      </SesionProvider>
    </BrowserRouter>
  )
}

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <Raiz />
  </React.StrictMode>,
)
