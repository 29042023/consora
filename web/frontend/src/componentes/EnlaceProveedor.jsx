import { Link } from 'react-router-dom'
import { useSesion } from '../sesion'

// Los propietarios ven el nombre del proveedor sin acceso a su perfil del Marketplace
export default function EnlaceProveedor({ id, className, title, children }) {
  const { usuario } = useSesion()
  if (usuario?.es_propietario) return <span className={className}>{children}</span>
  return <Link to={`/marketplace/proveedor/${id}`} className={className} title={title}>{children}</Link>
}
