import { useMemo } from 'react'
import SelectorRico from './SelectorRico'

/**
 * Selector de edificio con foto y dirección.
 * consorcios: [{ id, nombre, direccion, img }]
 * vacio: texto de la opción sin edificio ("Todos los edificios", "Sin consorcio"); si no se pasa, no se ofrece.
 * flotante: el panel se abre encima del contenido (barras de filtros); sin él, empuja el contenido (modales).
 */
export default function SelectorEdificio({ consorcios, valor, onCambiar, vacio, flotante, compacto, clase = '', invalido }) {
  const opciones = useMemo(() => {
    const lista = (consorcios || []).map(c => ({
      id: c.id, titulo: c.nombre, sub: c.direccion, img: c.img, iniciales: (c.nombre || '').slice(0, 2).toUpperCase(),
    }))
    if (vacio) {
      const sin = vacio.startsWith('Sin')
      const sub = sin ? '' : lista.length + (lista.length === 1 ? ' edificio' : ' edificios')
      lista.unshift({ id: '', titulo: vacio, sub, iniciales: <i className={'bi ' + (sin ? 'bi-dash-lg' : 'bi-buildings')} /> })
    }
    return lista
  }, [consorcios, vacio])

  return (
    <SelectorRico
      opciones={opciones} valor={valor ?? ''} onCambiar={onCambiar} invalido={invalido}
      placeholder="Elegí el edificio" buscar={opciones.length > 6 ? 'Buscar edificio o dirección' : undefined}
      clase={['selector-edificio', flotante && 'flotante', compacto && 'compacto', clase].filter(Boolean).join(' ')}
    />
  )
}
