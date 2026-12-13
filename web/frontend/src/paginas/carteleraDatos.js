// Utilidades de la cartelera del edificio (los avisos y las categorías vienen de /api/cartelera/).

export const MOTIVOS = ['No respeta el reglamento del edificio', 'Ya no está vigente', 'Está repetido', 'Contenido ofensivo o inapropiado', 'Otro motivo']

/** Categoría por código, con un estilo neutro si no está en la lista. */
export function categoriaDe(categorias, codigo) {
  return categorias.find(c => c.codigo === codigo) || { codigo, nombre: codigo, icono: 'bi-pin-angle', color: '#475569', fondo: '#f1f5f9' }
}

/** "Ana Fernández" -> "AF" */
export function formatearIniciales(nombre) {
  return (nombre || '').split(' ').filter(Boolean).slice(0, 2).map(p => p[0].toUpperCase()).join('')
}
