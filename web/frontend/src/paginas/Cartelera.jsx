import { useCallback, useEffect, useMemo, useState } from 'react'
import { api } from '../api'
import { Cargando, ErrorCarga, Vacio } from '../componentes/Cargando'
import { useAvisos, useTitulo } from '../componentes/Layout'
import Modal from '../componentes/Modal'
import { MOTIVOS, categoriaDe, formatearIniciales } from './carteleraDatos'
import { haceCuanto } from './Reclamos'
import SelectorEdificio from '../componentes/SelectorEdificio'
import { useSincronizar } from '../sincronizar'

/*
 * Cartelera del edificio: los vecinos publican avisos (comunicados, ventas, objetos perdidos, eventos)
 * y la administración los modera (fija, oculta, aprueba o elimina). Datos de /api/cartelera/
 * (tablas publicacion_cartelera, reaccion_cartelera y cartelera_consorcio).
 */

export default function Cartelera() {
  const avisar = useAvisos()
  const [d, setD] = useState(null)
  const [error, setError] = useState('')
  const [consorcio, setConsorcio] = useState('')
  const [filtro, setFiltro] = useState('todas')
  const [q, setQ] = useState('')
  const [publicando, setPublicando] = useState(false)
  const [borrando, setBorrando] = useState(null)

  const modera = !!d?.modera
  useTitulo('Cartelera', modera ? 'Avisos de los vecinos y comunicados de la administración' : 'Avisos y comunicados de tu edificio')

  const cargar = useCallback(() => {
    api.get('/cartelera/' + (consorcio ? `?consorcio=${consorcio}` : '')).then(setD).catch(e => setError(e.message))
  }, [consorcio])
  useEffect(cargar, [cargar])
  useSincronizar(cargar)

  const notas = d?.notas || []
  const categorias = d?.categorias || []
  const visibles = useMemo(() => {
    const t = q.trim().toLowerCase()
    return notas
      .filter(n => filtro === 'todas' || (filtro === 'ocultas' ? n.oculta : filtro === 'pendientes' ? n.pendiente : n.categoria === filtro))
      .filter(n => !t || (n.titulo + ' ' + n.texto + ' ' + n.autor).toLowerCase().includes(t))
  }, [notas, filtro, q])

  if (error) return <ErrorCarga error={error} />
  if (!d) return <Cargando />
  if (!d.consorcio) return <Vacio icono="bi-pin-angle" titulo="No tenés edificios" texto="La cartelera es de cada edificio: cuando tengas uno vas a verla acá." />

  const edificio = d.consorcio.nombre
  const habilitada = d.config.habilitada

  const cambiar = (id, cambios) => setD(x => ({ ...x, notas: x.notas.map(n => n.id === id ? { ...n, ...cambios } : n) }))
  const pedir = async (nota, accion, extra = {}) => {
    try {
      return await api.post(`/cartelera/${nota.id}/`, { accion, ...extra })
    } catch (e) { avisar(e.errores?.[0] || e.message, 'error'); return null }
  }

  const publicar = async (form, foto) => {
    const datos = new FormData()
    datos.append('consorcio', d.consorcio.id)
    Object.entries(form).forEach(([k, v]) => v !== null && v !== undefined && datos.append(k, v))
    if (foto) datos.append('img', foto)
    try {
      const r = await api.post('/cartelera/', datos)
      setPublicando(false)
      avisar(r.mensaje)
      cargar()
      return true
    } catch (e) { return e.errores || [e.message] }
  }

  const eliminar = async (nota, motivo) => {
    const r = await pedir(nota, 'eliminar', { motivo })
    if (!r) return
    setBorrando(null)
    setD(x => ({ ...x, notas: x.notas.filter(n => n.id !== nota.id) }))
    avisar(r.mensaje)
  }

  const fijar = async nota => {
    const r = await pedir(nota, 'fijar')
    if (r) { avisar(r.mensaje, 'info'); cargar() }
  }

  const ocultar = async nota => {
    const r = await pedir(nota, nota.oculta ? 'mostrar' : 'ocultar')
    if (r) { cambiar(nota.id, { oculta: !nota.oculta, fijada: nota.oculta ? nota.fijada : false }); avisar(r.mensaje, 'info') }
  }

  const aprobar = async nota => {
    const r = await pedir(nota, 'aprobar')
    if (r) { cambiar(nota.id, { pendiente: false }); avisar(r.mensaje) }
  }

  const meGusta = async nota => {
    const r = await pedir(nota, 'megusta')
    if (r) cambiar(nota.id, { megusta: r.megusta, megustaYo: r.megustaYo })
  }

  const cambiarConfig = async (campo, valor) => {
    try {
      const r = await api.post('/cartelera/config/', { consorcio: d.consorcio.id, [campo]: valor })
      setD(x => ({ ...x, config: r.config }))
      avisar(campo === 'habilitada' ? r.mensaje : 'Guardamos la configuración de la cartelera.', valor ? 'success' : 'info')
    } catch (e) { avisar(e.errores?.[0] || e.message, 'error') }
  }

  const cantidad = c => c === 'todas' ? notas.length : notas.filter(n => c === 'ocultas' ? n.oculta : c === 'pendientes' ? n.pendiente : n.categoria === c).length
  const filtros = [['todas', { nombre: 'Todos', icono: 'bi-grid' }], ...categorias.map(c => [c.codigo, c])]
  if (modera) filtros.push(['ocultas', { nombre: 'Ocultas', icono: 'bi-eye-slash' }])
  if (modera && notas.some(n => n.pendiente)) filtros.push(['pendientes', { nombre: 'Para aprobar', icono: 'bi-hourglass-split' }])

  // Si la administración apagó la cartelera, los vecinos ven solo el aviso
  if (!modera && !habilitada) {
    return (
      <div className="cartelera">
        <Vacio icono="bi-pin-angle" titulo="La cartelera está deshabilitada" texto={`La administración deshabilitó la cartelera de ${edificio}. Por ahora no se pueden ver ni publicar avisos.`} />
      </div>
    )
  }

  return (
    <div className="cartelera">
      <div className="page-header-row d-flex flex-wrap align-items-end justify-content-between gap-3">
        <div>
          <h2>Cartelera del edificio</h2>
          <p>{edificio} · {modera ? 'podés fijar, ocultar o eliminar cualquier aviso.' : 'publicá un aviso para todos los vecinos.'}</p>
        </div>
        <div className="d-flex flex-wrap gap-2">
          {d.consorcios.length > 1 && (
            <SelectorEdificio consorcios={d.consorcios} valor={d.consorcio.id} onCambiar={v => { setConsorcio(v); setFiltro('todas') }} flotante />
          )}
          <button type="button" className="btn btn-primary" onClick={() => setPublicando(true)}>
            <i className="bi bi-plus-lg me-1" /> {modera ? 'Nuevo comunicado' : 'Publicar aviso'}
          </button>
        </div>
      </div>

      {d.puede_configurar && (
        <div className={'cartelera-control' + (habilitada ? '' : ' apagada')}>
          <i className={'bi ' + (habilitada ? 'bi-megaphone' : 'bi-slash-circle')} />
          <div className="flex-grow-1">
            <strong>{habilitada ? 'Cartelera habilitada' : 'Cartelera deshabilitada'}</strong>
            <span>{habilitada
              ? `Los vecinos de ${edificio} pueden ver y publicar avisos.`
              : `Los vecinos de ${edificio} no ven la cartelera ni pueden publicar. Vos seguís viendo todo.`}</span>
            <div className="d-flex flex-wrap gap-3 mt-1">
              <div className="form-check m-0">
                <input className="form-check-input" type="checkbox" id="cartelera-aprobacion" checked={d.config.requiere_aprobacion} onChange={e => cambiarConfig('requiere_aprobacion', e.target.checked)} />
                <label className="form-check-label small" htmlFor="cartelera-aprobacion">Aprobar los avisos antes de publicarlos</label>
              </div>
              <div className="form-check m-0">
                <input className="form-check-input" type="checkbox" id="cartelera-ventas" checked={d.config.permite_ventas} onChange={e => cambiarConfig('permite_ventas', e.target.checked)} />
                <label className="form-check-label small" htmlFor="cartelera-ventas">Permitir compra y venta</label>
              </div>
            </div>
          </div>
          <div className="form-check form-switch m-0">
            <input className="form-check-input" type="checkbox" role="switch" id="cartelera-habilitada" checked={habilitada} onChange={() => cambiarConfig('habilitada', !habilitada)} />
            <label className="form-check-label small" htmlFor="cartelera-habilitada">{habilitada ? 'Habilitada' : 'Deshabilitada'}</label>
          </div>
        </div>
      )}

      <div className="d-flex flex-wrap align-items-center gap-2 mb-4">
        {filtros.map(([k, c]) => (
          <button key={k} type="button" className={'cartelera-filtro' + (filtro === k ? ' activo' : '')} onClick={() => setFiltro(k)}>
            <i className={'bi ' + c.icono} /> {c.corto || c.nombre} <span>{cantidad(k)}</span>
          </button>
        ))}
        <div className="input-group ms-auto" style={{ maxWidth: 280 }}>
          <span className="input-group-text bg-white"><i className="bi bi-search" /></span>
          <input type="search" className="form-control" placeholder="Buscar en la cartelera" value={q} onChange={e => setQ(e.target.value)} />
        </div>
      </div>

      {visibles.length === 0 ? (
        <Vacio icono="bi-pin-angle" titulo={filtro === 'ocultas' ? 'No hay notas ocultas' : 'No hay avisos'} texto={filtro === 'ocultas' ? 'Las notas que ocultes se ven acá y podés volver a mostrarlas.' : q || filtro !== 'todas' ? 'Probá con otro filtro o búsqueda.' : 'Sé el primero en publicar algo para tus vecinos.'} />
      ) : (
        <div className="cartelera-grilla">
          {visibles.map(n => (
            <Nota key={n.id} n={n} c={categoriaDe(categorias, n.categoria)} modera={modera} puedeBorrar={modera || n.mia}
              onBorrar={() => setBorrando(n)} onFijar={() => fijar(n)} onOcultar={() => ocultar(n)} onAprobar={() => aprobar(n)} onMeGusta={() => meGusta(n)} />
          ))}
        </div>
      )}

      <Publicar abierto={publicando} onCerrar={() => setPublicando(false)} onPublicar={publicar} modera={modera}
        categorias={categorias.filter(c => (modera || !c.solo_administracion) && (modera || c.codigo !== 'venta' || d.config.permite_ventas))}
        aprobacion={!modera && d.config.requiere_aprobacion} />
      <Eliminar nota={borrando} propia={borrando?.mia} onCerrar={() => setBorrando(null)} onEliminar={eliminar} />
    </div>
  )
}

function Nota({ n, c, modera, puedeBorrar, onBorrar, onFijar, onOcultar, onAprobar, onMeGusta }) {
  const mia = n.mia
  return (
    <article className={'cartelera-nota' + (n.fijada ? ' fijada' : '') + (n.oculta || n.pendiente ? ' oculta' : '')} style={{ '--nota-color': c.color, '--nota-fondo': c.fondo }}>
      {n.oculta && <div className="cartelera-oculta"><i className="bi bi-eye-slash" /> Oculta para los vecinos</div>}
      {n.pendiente && <div className="cartelera-oculta"><i className="bi bi-hourglass-split" /> {modera ? 'Espera tu aprobación' : 'Pendiente de aprobación'}</div>}
      {n.fijada && <div className="cartelera-fijada"><i className="bi bi-pin-angle-fill" /> Fijado por la administración</div>}
      <div className="d-flex align-items-center gap-2 mb-2">
        <div className={'cartelera-avatar' + (n.admin ? ' admin' : '')}>{n.admin ? <i className="bi bi-building" /> : formatearIniciales(n.autor)}</div>
        <div className="min-w-0 flex-grow-1">
          <div className="fw-semibold text-truncate">{n.admin ? 'Administración' : n.autor}{mia && <span className="chip-soft ms-1">Vos</span>}</div>
          <small className="text-secondary">{n.admin ? n.autor : `Unidad ${n.unidad}`} · {haceCuanto(n.fecha)}</small>
        </div>
        <span className="cartelera-categoria"><i className={'bi ' + c.icono} /> {c.corto || c.nombre}</span>
      </div>
      <h6 className="fw-bold mb-1">{n.titulo}</h6>
      <p className="cartelera-texto">{n.texto}</p>
      {n.img && <img src={n.img} alt="" className="cartelera-img" />}
      {n.precio && <div className="cartelera-precio"><i className="bi bi-tag" /> {n.precio}</div>}
      <div className="cartelera-pie">
        <button type="button" className={'cartelera-accion' + (n.megustaYo ? ' activo' : '')} onClick={onMeGusta}>
          <i className={'bi ' + (n.megustaYo ? 'bi-hand-thumbs-up-fill' : 'bi-hand-thumbs-up')} /> {n.megusta || ''} Me sirve
        </button>
        <div className="ms-auto d-flex gap-1">
          {modera && n.pendiente && (
            <button type="button" className="btn-icon-soft" title="Aprobar y publicar" onClick={onAprobar}><i className="bi bi-check2-circle text-success" /></button>
          )}
          {modera && !n.oculta && !n.pendiente && (
            <button type="button" className="btn-icon-soft" title={n.fijada ? 'Desfijar' : 'Fijar arriba'} onClick={onFijar}>
              <i className={'bi ' + (n.fijada ? 'bi-pin-angle-fill text-primary' : 'bi-pin-angle')} />
            </button>
          )}
          {modera && !n.pendiente && (
            <button type="button" className="btn-icon-soft" title={n.oculta ? 'Volver a mostrar' : 'Ocultar a los vecinos'} onClick={onOcultar}>
              <i className={'bi ' + (n.oculta ? 'bi-eye' : 'bi-eye-slash')} />
            </button>
          )}
          {puedeBorrar && (
            <button type="button" className="btn-icon-soft cartelera-borrar" title="Eliminar" onClick={onBorrar}><i className="bi bi-trash" /></button>
          )}
        </div>
      </div>
    </article>
  )
}

function Publicar({ abierto, onCerrar, onPublicar, modera, categorias, aprobacion }) {
  const [form, setForm] = useState({})
  const [foto, setFoto] = useState(null)
  const [error, setError] = useState('')
  const [enviando, setEnviando] = useState(false)
  useEffect(() => {
    if (abierto) {
      const inicial = categorias.find(c => c.codigo === (modera ? 'comunicado' : 'aviso')) || categorias[0]
      setForm({ categoria: inicial?.codigo, titulo: '', texto: '', precio: '', fijada: modera }); setFoto(null); setError('')
    }
  }, [abierto, modera]) // eslint-disable-line react-hooks/exhaustive-deps
  const set = (k, v) => setForm(f => ({ ...f, [k]: v }))
  const conPrecio = categorias.find(c => c.codigo === form.categoria)?.permite_precio
  const vistaFoto = useMemo(() => foto && URL.createObjectURL(foto), [foto])

  const enviar = async e => {
    e.preventDefault()
    if (!form.titulo.trim() || !form.texto.trim()) { setError('Completá el título y el texto del aviso.'); return }
    setEnviando(true)
    const r = await onPublicar({ ...form, titulo: form.titulo.trim(), texto: form.texto.trim(), precio: conPrecio && form.precio.trim() ? form.precio.trim() : null, fijada: modera && form.fijada ? '1' : null }, foto)
    setEnviando(false)
    if (r !== true) setError(r.join(' '))
  }

  return (
    <Modal titulo={modera ? 'Nuevo comunicado' : 'Publicar en la cartelera'} abierto={abierto} onCerrar={onCerrar} onSubmit={enviar} pie={
      <>
        <button type="button" className="btn btn-outline-secondary btn-sm" onClick={onCerrar}>Cancelar</button>
        <button type="submit" className="btn btn-primary btn-sm px-3" disabled={enviando}>Publicar</button>
      </>
    }>
      <label className="form-label small fw-semibold">Tipo de aviso</label>
      <div className="d-flex flex-wrap gap-2 mb-3">
        {categorias.map(c => (
          <button key={c.codigo} type="button" className={'cartelera-filtro' + (form.categoria === c.codigo ? ' activo' : '')} onClick={() => set('categoria', c.codigo)}>
            <i className={'bi ' + c.icono} /> {c.nombre}
          </button>
        ))}
      </div>
      <label className="form-label small fw-semibold">Título</label>
      <input className="form-control mb-3" maxLength={80} placeholder="Ej.: Se encontraron unas llaves en el palier" value={form.titulo || ''} onChange={e => set('titulo', e.target.value)} />
      <label className="form-label small fw-semibold">Texto</label>
      <textarea className="form-control mb-1" rows="4" maxLength={500} placeholder="Contales a tus vecinos lo que necesites." value={form.texto || ''} onChange={e => set('texto', e.target.value)} />
      <div className="small text-secondary text-end mb-3">{(form.texto || '').length}/500</div>
      {conPrecio && (
        <>
          <label className="form-label small fw-semibold">Precio (opcional)</label>
          <input className="form-control mb-3" placeholder="Ej.: $ 120.000" value={form.precio || ''} onChange={e => set('precio', e.target.value)} />
        </>
      )}
      <label className="form-label small fw-semibold">Foto (opcional)</label>
      <label className="cartelera-foto mb-3">
        {vistaFoto ? <img src={vistaFoto} alt="" /> : <><i className="bi bi-image" /><span>Agregar una foto</span></>}
        <input type="file" accept="image/*" hidden onChange={e => e.target.files[0] && setFoto(e.target.files[0])} />
      </label>
      {modera && (
        <div className="form-check mb-2">
          <input className="form-check-input" type="checkbox" id="fijar" checked={!!form.fijada} onChange={e => set('fijada', e.target.checked)} />
          <label className="form-check-label small" htmlFor="fijar">Fijar arriba de todo</label>
        </div>
      )}
      {aprobacion && <p className="small text-secondary mb-2"><i className="bi bi-hourglass-split" /> En este edificio la administración aprueba los avisos antes de publicarlos.</p>}
      {!modera && <p className="small text-secondary mb-0"><i className="bi bi-shield-check" /> La administración puede eliminar los avisos que no respeten el reglamento del edificio.</p>}
      {error && <div className="alert alert-danger py-2 small mt-3 mb-0">{error}</div>}
    </Modal>
  )
}

function Eliminar({ nota, propia, onCerrar, onEliminar }) {
  const [motivo, setMotivo] = useState(MOTIVOS[0])
  useEffect(() => { setMotivo(MOTIVOS[0]) }, [nota])
  return (
    <Modal titulo="Eliminar aviso" abierto={!!nota} onCerrar={onCerrar} pie={
      <>
        <button type="button" className="btn btn-outline-secondary btn-sm" onClick={onCerrar}>Cancelar</button>
        <button type="button" className="btn btn-danger btn-sm px-3" onClick={() => onEliminar(nota, propia ? null : motivo)}>Eliminar</button>
      </>
    }>
      {nota && (
        <>
          <p className="mb-3">¿Eliminar <strong>"{nota.titulo}"</strong>{propia ? '' : <> de {nota.autor}</>}? Deja de verse en la cartelera.</p>
          {!propia && (
            <>
              <label className="form-label small fw-semibold">Motivo (se le avisa al vecino)</label>
              <select className="form-select" value={motivo} onChange={e => setMotivo(e.target.value)}>
                {MOTIVOS.map(m => <option key={m}>{m}</option>)}
              </select>
            </>
          )}
        </>
      )}
    </Modal>
  )
}
