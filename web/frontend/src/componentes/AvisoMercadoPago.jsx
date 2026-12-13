import { useEffect, useState } from 'react'
import { api } from '../api'

/** ¿Mercado Pago está caído? Lo consulta al servidor (que lo revisa como mucho cada 2 minutos). */
export function useMercadoPagoCaido() {
  const [caido, setCaido] = useState(false)
  useEffect(() => { api.get('/estado/').then(r => setCaido(!!r.mercadopago_caido)).catch(() => {}) }, [])
  return caido
}

/** Cartel para cuando Mercado Pago no responde: pagar por transferencia o esperar a que vuelva. */
export default function AvisoMercadoPago({ conTransferencia = true }) {
  return (
    <div className="aviso-google mb-3" role="status">
      <i className="bi bi-exclamation-triangle-fill" />
      <div className="flex-grow-1">
        <strong>Mercado Pago no está disponible en este momento</strong>
        <span>{conTransferencia
          ? 'Podés pagar por transferencia bancaria adjuntando el comprobante, o esperar a que Mercado Pago vuelva a funcionar para pagar con ese medio.'
          : 'Esperá unos minutos y volvé a intentar el pago con Mercado Pago.'}</span>
      </div>
    </div>
  )
}
