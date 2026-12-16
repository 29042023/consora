import { useState } from 'react'
import { useTitulo } from '../componentes/Layout'
import { useSesion } from '../sesion'

// El manual es una página estática que sirve Django (static/manual/), igual que el PDF para descargar.
const MANUAL = '/static/manual/index.html'
const PDF = '/static/manual/CONSORA_Manual_de_usuario.pdf'

const SECCIONES = [
  { id: 'general', texto: 'Generalidades', icono: 'bi-info-circle' },
  { id: 'asistente', texto: 'Asistente', icono: 'bi-person-badge' },
  { id: 'propietario', texto: 'Propietario', icono: 'bi-house' },
  { id: 'proveedor', texto: 'Proveedor', icono: 'bi-tools' },
  { id: 'administracion', texto: 'Administración', icono: 'bi-buildings' },
  { id: 'administracion-administrador-del-sistema', texto: 'Administrador del sistema', icono: 'bi-shield-lock' },
  { id: 'preguntas', texto: 'Preguntas frecuentes', icono: 'bi-question-circle' },
]

/** Sección del manual que corresponde al rol del usuario: se abre ahí directamente. */
function seccionDelRol(u) {
  if (u?.es_sistema) return 'administracion-administrador-del-sistema'
  if (u?.es_admin) return 'administracion'
  if (u?.es_asistente) return 'asistente'
  if (u?.es_propietario) return 'propietario'
  if (u?.es_proveedor) return 'proveedor'
  return 'general'
}

export default function Manual() {
  const { usuario } = useSesion()
  const [seccion, setSeccion] = useState(() => seccionDelRol(usuario))
  useTitulo('Manual de usuario', 'Guía paso a paso de la web y de la aplicación mobile')

  return (
    <>
      <div className="page-header-row d-flex flex-wrap align-items-center justify-content-between gap-3">
        <div>
          <h2>Manual de usuario</h2>
          <p>Primero lo general y después una guía para cada rol. Se abre en la parte que te corresponde.</p>
        </div>
        <div className="d-flex gap-2">
          <a className="btn btn-outline-primary btn-sm px-3" href={`${MANUAL}#${seccion}`} target="_blank" rel="noreferrer">
            <i className="bi bi-box-arrow-up-right me-1" /> Abrir en otra pestaña
          </a>
          <a className="btn btn-primary btn-sm px-3" href={PDF} download>
            <i className="bi bi-file-earmark-pdf me-1" /> Descargar PDF
          </a>
        </div>
      </div>

      <div className="vote-chips mb-3">
        {SECCIONES.map(s => (
          <button key={s.id} type="button" className={'vote-chip' + (seccion === s.id ? ' active' : '')} onClick={() => setSeccion(s.id)}>
            <i className={'bi ' + s.icono + ' me-1'} /> {s.texto}
          </button>
        ))}
      </div>

      {/* La key fuerza a recargar el manual en la sección elegida */}
      <iframe key={seccion} title="Manual de usuario de CONSORA" src={`${MANUAL}#${seccion}`} className="manual-frame" />
    </>
  )
}
