import { useCallback, useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../api'
import { Cargando, ErrorCarga, Vacio } from '../componentes/Cargando'
import { useAvisos, useTitulo } from '../componentes/Layout'
import Modal from '../componentes/Modal'
import { fecha } from '../formatos'
import { useSincronizar } from '../sincronizar'

/*
 * Altas de administraciones (tabla solicitud_administrador), proveedores (solicitud_proveedor) y edificios. Solo el administrador del sistema.
 * Revisa la matrícula y el certificado: si aprueba, a la administración le llega un mail para completar
 * sus datos y crear la cuenta; si rechaza, le llega un mail con el motivo para que lo intente de nuevo.
 */

const ESTADO = {
  pendiente: { texto: 'Pendiente', clase: 'pendiente', icono: 'bi-hourglass-split' },
  aprobada: { texto: 'Aprobada, falta completar', clase: 'revision', icono: 'bi-envelope-check' },
  rechazada: { texto: 'Rechazada', clase: 'rechazada', icono: 'bi-x-circle' },
  completada: { texto: 'Cuenta creada', clase: 'pagada', icono: 'bi-check-circle-fill' },
}
const FILTROS = [['pendiente', 'Pendientes'], ['aprobada', 'Aprobadas'], ['completada', 'Cuentas creadas'], ['rechazada', 'Rechazadas'], ['', 'Todas']]

export default function Solicitudes() {
  const [params, setParams] = useSearchParams()
  const tipo = ['edificios', 'proveedores'].includes(params.get('tipo')) ? params.get('tipo') : 'administraciones'
  useTitulo('Solicitudes de alta', 'Administraciones, proveedores y edificios que piden sumarse a CONSORA')
  return (
    <div>
      <div className="page-header-row d-flex flex-wrap justify-content-between align-items-end gap-3">
        <div>
          <h2>Solicitudes de alta</h2>
          <p>Verificá los datos antes de crear las cuentas</p>
        </div>
        <div className="btn-group">
          <button type="button" className={'btn ' + (tipo === 'administraciones' ? 'btn-primary' : 'btn-outline-primary')} onClick={() => setParams({})}>
            <i className="bi bi-person-badge me-1" />Administraciones</button>
          <button type="button" className={'btn ' + (tipo === 'proveedores' ? 'btn-primary' : 'btn-outline-primary')} onClick={() => setParams({ tipo: 'proveedores' })}>
            <i className="bi bi-tools me-1" />Proveedores</button>
          <button type="button" className={'btn ' + (tipo === 'edificios' ? 'btn-primary' : 'btn-outline-primary')} onClick={() => setParams({ tipo: 'edificios' })}>
            <i className="bi bi-buildings me-1" />Edificios</button>
        </div>
      </div>
      {tipo === 'edificios' ? <SolicitudesEdificios /> : tipo === 'proveedores' ? <SolicitudesProveedores /> : <SolicitudesAdministraciones />}
    </div>
  )
}

function SolicitudesAdministraciones() {
  const avisar = useAvisos()
  const [d, setD] = useState(null)
  const [error, setError] = useState('')
  const [filtro, setFiltro] = useState('pendiente')
  const [ocupado, setOcupado] = useState(false)
  const [rechazando, setRechazando] = useState(null)
  const [motivo, setMotivo] = useState('')

  const cargar = useCallback(() => { api.get('/solicitudes/').then(setD).catch(e => setError(e.message)) }, [])
  useEffect(cargar, [cargar])
  useSincronizar(cargar)

  const accion = async (s, datos) => {
    setOcupado(true)
    try {
      const r = await api.post(`/solicitudes/${s.id}/`, datos)
      avisar(r.mensaje)
      cargar()
      return true
    } catch (e) {
      avisar(e.errores?.[0] || e.message, 'error')
      return false
    } finally { setOcupado(false) }
  }

  if (error) return <ErrorCarga error={error} />
  if (!d) return <Cargando />
  const lista = d.solicitudes.filter(s => !filtro || s.estado === filtro)

  return (
    <div>
      <p className="fw-semibold mb-2">{d.pendientes ? `${d.pendientes} solicitud${d.pendientes === 1 ? '' : 'es'} de administraciones para revisar` : 'No hay solicitudes de administraciones para revisar'}</p>
      <div className="nota-reparto mb-3"><i className="bi bi-info-circle" />
        <span>Revisá que el nombre, el DNI y la matrícula coincidan con el certificado. Al aprobar, le mandamos un mail con un enlace para
          completar sus datos (vale 7 días) y recién ahí se crea la cuenta. Al rechazar, le mandamos el motivo para que lo intente de nuevo.</span></div>
      <div className="d-flex flex-wrap gap-2 mb-3">
        {FILTROS.map(([id, texto]) => (
          <button key={id} type="button" className={'cartelera-filtro' + (filtro === id ? ' activo' : '')} onClick={() => setFiltro(id)}>
            {texto} {id && <span>{d.solicitudes.filter(s => s.estado === id).length}</span>}
          </button>
        ))}
      </div>

      {lista.length === 0 ? (
        <Vacio icono="bi-person-check" titulo="No hay solicitudes acá" texto="Cuando una administración se registre, su solicitud aparece en Pendientes." />
      ) : (
        <div className="row g-3">
          {lista.map(s => {
            const e = ESTADO[s.estado]
            return (
              <div className="col-12 col-xl-6" key={s.id}>
                <div className="panel-card solicitud-card" style={{ height: 'auto' }}>
                  <div className="d-flex justify-content-between align-items-start gap-2 mb-2">
                    <div className="min-w-0">
                      <h5 className="mb-0 text-truncate">{s.nombre}</h5>
                      <small className="text-secondary">Enviada el {fecha(s.creada_en.slice(0, 10))}</small>
                    </div>
                    <span className={'expensa-estado ' + e.clase}><i className={'bi ' + e.icono} /> {e.texto}</span>
                  </div>
                  <div className="data-row"><span>Email</span><span className="text-break">{s.mail}</span></div>
                  <div className="data-row"><span>DNI</span><span>{s.dni}</span></div>
                  {s.telefono && <div className="data-row"><span>Teléfono</span><span>{s.telefono}</span></div>}
                  <div className="data-row"><span>Matrícula</span><span>{s.matricula}</span></div>
                  <div className="data-row"><span>Otorgada por</span><span>{s.ente_otorgante}</span></div>
                  <div className="data-row"><span>Certificado</span><span><a href={s.certificado} target="_blank" rel="noreferrer"><i className="bi bi-file-earmark-text me-1" />Ver archivo</a></span></div>
                  {s.revisada_en && (
                    <div className="data-row"><span>Revisada</span><span>{fecha(s.revisada_en.slice(0, 10))}{s.revisada_por && ` · ${s.revisada_por}`}</span></div>
                  )}
                  {s.motivo_rechazo && <div className="data-row"><span>Motivo</span><span>{s.motivo_rechazo}</span></div>}
                  {s.estado === 'pendiente' && (
                    <div className="d-flex justify-content-end gap-2 mt-3">
                      <button type="button" className="btn btn-outline-danger btn-sm" disabled={ocupado} onClick={() => { setRechazando(s); setMotivo('') }}>Rechazar</button>
                      <button type="button" className="btn btn-success btn-sm px-3" disabled={ocupado} onClick={() => accion(s, { accion: 'aprobar' })}>
                        <i className="bi bi-check-lg me-1" />Aprobar</button>
                    </div>
                  )}
                  {s.estado === 'aprobada' && (
                    <div className="d-flex justify-content-between align-items-center gap-2 mt-3">
                      <small className={s.enlace_vencido ? 'text-danger' : 'text-secondary'}>{s.enlace_vencido ? 'El enlace venció sin que complete los datos.' : 'Esperando que complete sus datos.'}</small>
                      <button type="button" className="btn btn-outline-primary btn-sm" disabled={ocupado} onClick={() => accion(s, { accion: 'reenviar' })}>Reenviar enlace</button>
                    </div>
                  )}
                </div>
              </div>
            )
          })}
        </div>
      )}

      <Modal titulo="Rechazar la solicitud" abierto={!!rechazando} onCerrar={() => setRechazando(null)}>
        {rechazando && (
          <div>
            <p className="small text-secondary">Le mandamos un mail a <strong>{rechazando.mail}</strong> con este motivo, para que corrija los datos y envíe una nueva solicitud.</p>
            <textarea className="form-control mb-3" rows={3} maxLength={255} value={motivo} onChange={e => setMotivo(e.target.value)}
              placeholder="Ej.: el número de matrícula no coincide con el del certificado." />
            <div className="d-flex justify-content-end gap-2">
              <button type="button" className="btn btn-light" onClick={() => setRechazando(null)}>Cancelar</button>
              <button type="button" className="btn btn-danger" disabled={ocupado || !motivo.trim()}
                onClick={async () => { if (await accion(rechazando, { accion: 'rechazar', motivo })) setRechazando(null) }}>Rechazar y avisar</button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  )
}

const ESTADO_PROVEEDOR = {
  pendiente: ESTADO.pendiente,
  aprobada: { texto: 'Aprobada, cuenta creada', clase: 'pagada', icono: 'bi-check-circle-fill' },
  rechazada: ESTADO.rechazada,
}

/** Proveedores que piden sumarse: al aprobar se crean su cuenta y su perfil del Marketplace y le llega un mail para ingresar. */
function SolicitudesProveedores() {
  const avisar = useAvisos()
  const [d, setD] = useState(null)
  const [error, setError] = useState('')
  const [filtro, setFiltro] = useState('pendiente')
  const [ocupado, setOcupado] = useState(false)
  const [rechazando, setRechazando] = useState(null)
  const [motivo, setMotivo] = useState('')

  const cargar = useCallback(() => { api.get('/solicitudes/proveedores/').then(setD).catch(e => setError(e.message)) }, [])
  useEffect(cargar, [cargar])
  useSincronizar(cargar)

  const accion = async (s, datos) => {
    setOcupado(true)
    try {
      const r = await api.post(`/solicitudes/proveedores/${s.id}/`, datos)
      avisar(r.mensaje)
      cargar()
      return true
    } catch (e) {
      avisar(e.errores?.[0] || e.message, 'error')
      return false
    } finally { setOcupado(false) }
  }

  if (error) return <ErrorCarga error={error} />
  if (!d) return <Cargando />
  const lista = d.solicitudes.filter(s => !filtro || s.estado === filtro)
  return (
    <>
      <p className="fw-semibold mb-2">{d.pendientes ? `${d.pendientes} solicitud${d.pendientes === 1 ? '' : 'es'} de proveedores para revisar` : 'No hay solicitudes de proveedores para revisar'}</p>
      <div className="nota-reparto mb-3"><i className="bi bi-info-circle" />
        <span>Revisá que el servicio, la zona y los datos de contacto sean reales. Al aprobar se crean la cuenta y su perfil del Marketplace
          y le mandamos un mail para que ingrese. Al rechazar, le mandamos el motivo para que lo intente de nuevo.</span></div>
      <div className="d-flex flex-wrap gap-2 mb-3">
        {[['pendiente', 'Pendientes'], ['aprobada', 'Aprobadas'], ['rechazada', 'Rechazadas'], ['', 'Todas']].map(([id, texto]) => (
          <button key={id} type="button" className={'cartelera-filtro' + (filtro === id ? ' activo' : '')} onClick={() => setFiltro(id)}>
            {texto} {id && <span>{d.solicitudes.filter(s => s.estado === id).length}</span>}
          </button>
        ))}
      </div>
      {lista.length === 0 ? (
        <Vacio icono="bi-tools" titulo="No hay solicitudes acá" texto="Cuando un proveedor se registre, su solicitud aparece en Pendientes." />
      ) : (
        <div className="row g-3">
          {lista.map(s => {
            const e = ESTADO_PROVEEDOR[s.estado]
            return (
              <div className="col-12 col-xl-6" key={s.id}>
                <div className="panel-card solicitud-card" style={{ height: 'auto' }}>
                  <div className="d-flex justify-content-between align-items-start gap-2 mb-2">
                    <div className="min-w-0">
                      <h5 className="mb-0 text-truncate">{s.nombre}</h5>
                      <small className="text-secondary">{s.servicio} · enviada el {fecha(s.creada_en.slice(0, 10))}</small>
                    </div>
                    <span className={'expensa-estado ' + e.clase}><i className={'bi ' + e.icono} /> {e.texto}</span>
                  </div>
                  <div className="data-row"><span>Email</span><span className="text-break">{s.mail}</span></div>
                  <div className="data-row"><span>DNI o CUIT</span><span>{s.dni}</span></div>
                  <div className="data-row"><span>Teléfono</span><span>{s.telefono}</span></div>
                  <div className="data-row"><span>Servicio</span><span>{s.servicio}</span></div>
                  <div className="data-row"><span>Zona</span><span>{s.zona}</span></div>
                  <div className="data-row"><span>Trabajos</span><span className="text-end">{s.descripcion}</span></div>
                  {s.link && <div className="data-row"><span>Web</span><span><a href={s.link} target="_blank" rel="noreferrer">{s.link}</a></span></div>}
                  {s.revisada_en && (
                    <div className="data-row"><span>Revisada</span><span>{fecha(s.revisada_en.slice(0, 10))}{s.revisada_por && ` · ${s.revisada_por}`}</span></div>
                  )}
                  {s.motivo_rechazo && <div className="data-row"><span>Motivo</span><span>{s.motivo_rechazo}</span></div>}
                  {s.estado === 'pendiente' && (
                    <div className="d-flex justify-content-end gap-2 mt-3">
                      <button type="button" className="btn btn-outline-danger btn-sm" disabled={ocupado} onClick={() => { setRechazando(s); setMotivo('') }}>Rechazar</button>
                      <button type="button" className="btn btn-success btn-sm px-3" disabled={ocupado} onClick={() => accion(s, { accion: 'aprobar' })}>
                        <i className="bi bi-check-lg me-1" />Aprobar</button>
                    </div>
                  )}
                  {s.estado === 'aprobada' && s.usuario && (
                    <div className="d-flex justify-content-end mt-3">
                      <Link to={`/marketplace/proveedor/${s.usuario}`} className="btn btn-outline-primary btn-sm"><i className="bi bi-shop me-1" />Ver su perfil</Link>
                    </div>
                  )}
                </div>
              </div>
            )
          })}
        </div>
      )}

      <Modal titulo="Rechazar la solicitud" abierto={!!rechazando} onCerrar={() => setRechazando(null)}>
        {rechazando && (
          <div>
            <p className="small text-secondary">Le mandamos un mail a <strong>{rechazando.mail}</strong> con este motivo, para que corrija los datos y envíe una nueva solicitud.</p>
            <textarea className="form-control mb-3" rows={3} maxLength={255} value={motivo} onChange={e => setMotivo(e.target.value)}
              placeholder="Ej.: no pudimos comunicarnos con el teléfono que dejaste." />
            <div className="d-flex justify-content-end gap-2">
              <button type="button" className="btn btn-light" onClick={() => setRechazando(null)}>Cancelar</button>
              <button type="button" className="btn btn-danger" disabled={ocupado || !motivo.trim()}
                onClick={async () => { if (await accion(rechazando, { accion: 'rechazar', motivo })) setRechazando(null) }}>Rechazar y avisar</button>
            </div>
          </div>
        )}
      </Modal>
    </>
  )
}

const ESTADO_EDIFICIO = {
  pendiente: ESTADO.pendiente,
  aprobada: { texto: 'Aprobada, edificio creado', clase: 'pagada', icono: 'bi-check-circle-fill' },
  rechazada: ESTADO.rechazada,
}

/** Edificios que piden sumarse: al aprobar se crean el consorcio y sus unidades y se invita a cada propietario. */
function SolicitudesEdificios() {
  const avisar = useAvisos()
  const [d, setD] = useState(null)
  const [error, setError] = useState('')
  const [filtro, setFiltro] = useState('pendiente')
  const [ocupado, setOcupado] = useState(false)
  const [abierta, setAbierta] = useState(null)
  const [aprobando, setAprobando] = useState(null)
  const [admin, setAdmin] = useState('')
  const [rechazando, setRechazando] = useState(null)
  const [motivo, setMotivo] = useState('')

  const cargar = useCallback(() => { api.get('/solicitudes/edificios/').then(setD).catch(e => setError(e.message)) }, [])
  useEffect(cargar, [cargar])
  useSincronizar(cargar)

  const accion = async (s, datos) => {
    setOcupado(true)
    try {
      const r = await api.post(`/solicitudes/edificios/${s.id}/`, datos)
      avisar(r.mensaje)
      cargar()
      return true
    } catch (e) {
      avisar(e.errores?.[0] || e.message, 'error')
      return false
    } finally { setOcupado(false) }
  }

  if (error) return <ErrorCarga error={error} />
  if (!d) return <Cargando />
  const lista = d.solicitudes.filter(s => !filtro || s.estado === filtro)
  const abrirAprobar = s => {
    const sugerida = d.administraciones.find(a => a.mail === s.mail_administracion)
    setAdmin(sugerida ? String(sugerida.id) : ''); setAprobando(s)
  }

  return (
    <>
      <p className="fw-semibold mb-2">{d.pendientes ? `${d.pendientes} edificio${d.pendientes === 1 ? '' : 's'} para revisar` : 'No hay edificios para revisar'}</p>
      <div className="nota-reparto mb-3"><i className="bi bi-info-circle" />
        <span>Revisá que la dirección exista y que la lista de unidades sea razonable. Al aprobar se crean el edificio y sus unidades con
          coeficientes iguales (la administración los ajusta después) y a cada mail le llega un enlace para crear su cuenta.</span></div>
      <div className="d-flex flex-wrap gap-2 mb-3">
        {[['pendiente', 'Pendientes'], ['aprobada', 'Aprobadas'], ['rechazada', 'Rechazadas'], ['', 'Todas']].map(([id, texto]) => (
          <button key={id} type="button" className={'cartelera-filtro' + (filtro === id ? ' activo' : '')} onClick={() => setFiltro(id)}>
            {texto} {id && <span>{d.solicitudes.filter(s => s.estado === id).length}</span>}
          </button>
        ))}
      </div>
      {lista.length === 0 ? (
        <Vacio icono="bi-buildings" titulo="No hay solicitudes acá" texto="Cuando un vecino pida el alta de su edificio, aparece en Pendientes." />
      ) : (
        <div className="row g-3">
          {lista.map(s => {
            const e = ESTADO_EDIFICIO[s.estado]
            return (
              <div className="col-12 col-xl-6" key={s.id}>
                <div className="panel-card solicitud-card" style={{ height: 'auto' }}>
                  <div className="d-flex justify-content-between align-items-start gap-2 mb-2">
                    <div className="min-w-0">
                      <h5 className="mb-0 text-truncate">{s.nombre}</h5>
                      <small className="text-secondary">{s.direccion}, {s.localidad} · enviada el {fecha(s.creada_en.slice(0, 10))}</small>
                    </div>
                    <span className={'expensa-estado ' + e.clase}><i className={'bi ' + e.icono} /> {e.texto}</span>
                  </div>
                  <div className="data-row"><span>Unidades</span><span>{s.unidades.length}{s.pisos ? ` · ${s.pisos} pisos` : ''}</span></div>
                  <div className="data-row"><span>Personas</span><span>{s.personas} aprox.</span></div>
                  {s.antiguedad != null && <div className="data-row"><span>Antigüedad</span><span>{s.antiguedad} años</span></div>}
                  {s.cuit && <div className="data-row"><span>CUIT</span><span>{s.cuit}</span></div>}
                  {s.cuenta && <div className="data-row"><span>Cuenta para expensas</span><span className="text-end">{s.cuenta.banco} · {s.cuenta.titular}<br /><small className="text-secondary">CBU/CVU {s.cuenta.cbu}{s.cuenta.alias ? ` · alias ${s.cuenta.alias}` : ''}</small></span></div>}
                  <div className="data-row"><span>Pidió el alta</span><span className="text-end">{s.solicitante.nombre} · {s.solicitante.unidad}<br /><small className="text-secondary">{s.solicitante.mail} · {s.solicitante.telefono}</small></span></div>
                  <div className="data-row"><span>Administración</span><span>{s.administracion || s.mail_administracion || 'No tiene en CONSORA'}</span></div>
                  {s.comentarios && <div className="data-row"><span>Comentarios</span><span className="text-end">{s.comentarios}</span></div>}
                  {s.estado === 'aprobada' && <div className="data-row"><span>Cuentas creadas</span><span>{s.cuentas_creadas} de {s.invitaciones} invitaciones</span></div>}
                  {s.motivo_rechazo && <div className="data-row"><span>Motivo</span><span>{s.motivo_rechazo}</span></div>}
                  <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mt-3">
                    <button type="button" className="btn btn-link btn-sm px-0" onClick={() => setAbierta(s)}><i className="bi bi-list-ul me-1" />Ver las {s.unidades.length} unidades</button>
                    {s.estado === 'pendiente' && (
                      <div className="d-flex gap-2">
                        <button type="button" className="btn btn-outline-danger btn-sm" disabled={ocupado} onClick={() => { setRechazando(s); setMotivo('') }}>Rechazar</button>
                        <button type="button" className="btn btn-success btn-sm px-3" disabled={ocupado} onClick={() => abrirAprobar(s)}><i className="bi bi-check-lg me-1" />Aprobar</button>
                      </div>
                    )}
                  </div>
                </div>
              </div>
            )
          })}
        </div>
      )}

      <Modal titulo={abierta ? `Unidades de ${abierta.nombre}` : ''} abierto={!!abierta} onCerrar={() => setAbierta(null)}>
        {abierta && (
          <div className="table-responsive" style={{ maxHeight: '60vh' }}>
            <table className="table table-sm align-middle mb-0">
              <thead><tr><th>Unidad</th><th>Tipo</th><th>Mail del propietario</th></tr></thead>
              <tbody>{abierta.unidades.map(u => <tr key={u.nombre}><td className="fw-semibold">{u.nombre}</td><td>{u.tipo}</td><td className="text-break">{u.mail}</td></tr>)}</tbody>
            </table>
          </div>
        )}
      </Modal>

      <Modal titulo="Aprobar el edificio" abierto={!!aprobando} onCerrar={() => setAprobando(null)}>
        {aprobando && (
          <div>
            <p className="small text-secondary">Se crea <strong>{aprobando.nombre}</strong> con {aprobando.unidades.length} unidades y se manda un enlace a cada propietario.</p>
            <label className="form-label small fw-semibold">Administración del edificio</label>
            <select className="form-select mb-2" value={admin} onChange={e => setAdmin(e.target.value)}>
              <option value="">Todavía no tiene: publicarlo en el Marketplace de edificios</option>
              {d.administraciones.map(a => <option key={a.id} value={a.id}>{a.nombre}{a.matricula ? ` · matrícula ${a.matricula}` : ''}</option>)}
            </select>
            {aprobando.mail_administracion && <p className="small text-secondary mb-3">Los vecinos indicaron: {aprobando.mail_administracion}{!d.administraciones.some(a => a.mail === aprobando.mail_administracion) && ' (no es una administración de CONSORA)'}.</p>}
            <div className="d-flex justify-content-end gap-2 mt-3">
              <button type="button" className="btn btn-light" onClick={() => setAprobando(null)}>Cancelar</button>
              <button type="button" className="btn btn-success" disabled={ocupado}
                onClick={async () => { if (await accion(aprobando, { accion: 'aprobar', administracion: admin || undefined })) setAprobando(null) }}>Aprobar y crear el edificio</button>
            </div>
          </div>
        )}
      </Modal>

      <Modal titulo="Rechazar la solicitud" abierto={!!rechazando} onCerrar={() => setRechazando(null)}>
        {rechazando && (
          <div>
            <p className="small text-secondary">Le mandamos un mail a <strong>{rechazando.solicitante.mail}</strong> con este motivo, para que corrija los datos y la envíe de nuevo.</p>
            <textarea className="form-control mb-3" rows={3} maxLength={255} value={motivo} onChange={e => setMotivo(e.target.value)}
              placeholder="Ej.: la dirección no corresponde a un edificio de departamentos." />
            <div className="d-flex justify-content-end gap-2">
              <button type="button" className="btn btn-light" onClick={() => setRechazando(null)}>Cancelar</button>
              <button type="button" className="btn btn-danger" disabled={ocupado || !motivo.trim()}
                onClick={async () => { if (await accion(rechazando, { accion: 'rechazar', motivo })) setRechazando(null) }}>Rechazar y avisar</button>
            </div>
          </div>
        )}
      </Modal>
    </>
  )
}
