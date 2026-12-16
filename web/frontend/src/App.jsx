import { useEffect } from 'react'
import { Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import { useSesion } from './sesion'
import Layout, { RUTAS_SISTEMA } from './componentes/Layout'
import Login from './paginas/Login'
import Inicio from './paginas/Inicio'
import Consorcios from './paginas/Consorcios'
import Facturacion from './paginas/Facturacion'
import Contratos from './paginas/Contratos'
import ContratoDetalle from './paginas/ContratoDetalle'
import Trabajos from './paginas/Trabajos'
import Votaciones from './paginas/Votaciones'
import VotacionDetalle from './paginas/VotacionDetalle'
import Reuniones from './paginas/Reuniones'
import ReunionDetalle from './paginas/ReunionDetalle'
import Agenda from './paginas/Agenda'
import Historial from './paginas/Historial'
import FacturasProcesadas from './paginas/FacturasProcesadas'
import Chat from './paginas/Chat'
import { Marketplace, MarketplaceAdministraciones, MarketplaceConsorcios } from './paginas/Marketplace'
import PerfilProveedor from './paginas/PerfilProveedor'
import Asistentes from './paginas/Asistentes'
import Cuenta from './paginas/Cuenta'
import Reservas from './paginas/Reservas'
import Resumen from './paginas/Resumen'
import Documentacion from './paginas/Documentacion'
import Reclamos from './paginas/Reclamos'
import Manual from './paginas/Manual'
import Expensas from './paginas/Expensas'
import Solicitudes from './paginas/Solicitudes'
import Planes from './paginas/Planes'
import TiposReclamo from './paginas/TiposReclamo'
import Auditoria from './paginas/Auditoria'
import Consultas from './paginas/Consultas'
import Cartelera from './paginas/Cartelera'
import EdificioMarketplace from './paginas/EdificioMarketplace'
import Administracion from './paginas/Administracion'

/** Si no hay sesión, manda al login (y vuelve a la página pedida después de ingresar). */
function Protegida({ children }) {
  const { usuario } = useSesion()
  const location = useLocation()
  if (usuario === undefined) return <div className="app-cargando"><div className="spinner-border text-primary" /></div>
  if (usuario === null) return <Navigate to="/login" replace state={{ desde: location.pathname + location.search }} />
  if (usuario.es_sistema && !RUTAS_SISTEMA.some(r => r === '/' ? location.pathname === '/' : location.pathname.startsWith(r)))
    return <Navigate to="/" replace />
  return <Layout>{children}</Layout>
}

/** Le pasa a Sora-bot (static/js/sorabot.js) quién está logueado, en qué pantalla está y cómo navegar. */
function PuenteSoraBot() {
  const { usuario } = useSesion()
  const { pathname } = useLocation()
  const navigate = useNavigate()
  useEffect(() => {
    if (usuario === undefined) return
    const datos = { usuario, ruta: pathname, ir: ruta => navigate(ruta) }
    window.__soraCtx = datos
    window.SoraBot?.contexto(datos)
  }, [usuario, pathname, navigate])
  return null
}

export default function App() {
  return (
    <>
    <PuenteSoraBot />
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/" element={<Protegida><Inicio /></Protegida>} />
      <Route path="/consorcios" element={<Protegida><Consorcios /></Protegida>} />
      <Route path="/consorcios/:id/facturacion" element={<Protegida><Facturacion /></Protegida>} />
      <Route path="/contratos" element={<Protegida><Contratos /></Protegida>} />
      <Route path="/contratos/:id" element={<Protegida><ContratoDetalle /></Protegida>} />
      <Route path="/trabajos" element={<Protegida><Trabajos /></Protegida>} />
      <Route path="/administracion" element={<Protegida><Administracion /></Protegida>} />
      <Route path="/votaciones" element={<Protegida><Votaciones /></Protegida>} />
      <Route path="/votaciones/:id" element={<Protegida><VotacionDetalle /></Protegida>} />
      <Route path="/reuniones" element={<Protegida><Reuniones /></Protegida>} />
      <Route path="/reuniones/:id" element={<Protegida><ReunionDetalle /></Protegida>} />
      <Route path="/agenda" element={<Protegida><Agenda /></Protegida>} />
      <Route path="/historial" element={<Protegida><Historial /></Protegida>} />
      <Route path="/facturas" element={<Protegida><FacturasProcesadas /></Protegida>} />
      <Route path="/chat" element={<Protegida><Chat /></Protegida>} />
      <Route path="/chat/:id" element={<Protegida><Chat /></Protegida>} />
      <Route path="/marketplace" element={<Protegida><Marketplace /></Protegida>} />
      <Route path="/marketplace/consorcios" element={<Protegida><MarketplaceConsorcios /></Protegida>} />
      <Route path="/marketplace/administraciones" element={<Protegida><MarketplaceAdministraciones /></Protegida>} />
      <Route path="/marketplace/consorcios/:id" element={<Protegida><EdificioMarketplace /></Protegida>} />
      <Route path="/marketplace/proveedor/:id" element={<Protegida><PerfilProveedor /></Protegida>} />
      <Route path="/asistentes" element={<Protegida><Asistentes /></Protegida>} />
      <Route path="/cuenta" element={<Protegida><Cuenta /></Protegida>} />
      <Route path="/reservas" element={<Protegida><Reservas /></Protegida>} />
      <Route path="/reclamos" element={<Protegida><Reclamos /></Protegida>} />
      <Route path="/notificaciones" element={<Protegida><Reclamos /></Protegida>} />
      <Route path="/resumen" element={<Protegida><Resumen /></Protegida>} />
      <Route path="/documentacion" element={<Protegida><Documentacion /></Protegida>} />
      <Route path="/cartelera" element={<Protegida><Cartelera /></Protegida>} />
      <Route path="/expensas" element={<Protegida><Expensas /></Protegida>} />
      <Route path="/solicitudes" element={<Protegida><Solicitudes /></Protegida>} />
      <Route path="/planes" element={<Protegida><Planes /></Protegida>} />
      <Route path="/tipos-reclamo" element={<Protegida><TiposReclamo /></Protegida>} />
      <Route path="/auditoria" element={<Protegida><Auditoria /></Protegida>} />
      <Route path="/consultas" element={<Protegida><Consultas /></Protegida>} />
      <Route path="/manual" element={<Protegida><Manual /></Protegida>} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
    </>
  )
}
