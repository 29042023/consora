import { useEffect, useState } from 'react'
import { Navigate, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { api, DJANGO } from '../api'
import { useSesion } from '../sesion'

// Errores del inicio de sesión con Google (Django vuelve a /app/login?error=codigo)
const ERRORES_GOOGLE = {
  google_no_configurado: 'El inicio de sesión con Google todavía no está habilitado en el servidor.',
  google_cancelado: 'Cancelaste el inicio de sesión con Google.',
  google_fallo: 'No se pudo iniciar sesión con Google. Probá de nuevo.',
  google_caido: 'Google no está respondiendo en este momento. Ingresá con tu email y contraseña.',
  google_sin_cuenta: 'Ese mail de Google no está vinculado a ninguna cuenta de CONSORA. Creá tu cuenta para empezar.',
  cuenta_inactiva: 'Tu cuenta no está activa. Contactá al soporte.',
}

export default function Login() {
  const { usuario, ingresar } = useSesion()
  const navigate = useNavigate()

  // La pantalla de ingreso se ve siempre en modo claro, igual que la de la página de presentación
  useEffect(() => {
    const html = document.documentElement
    const tema = html.dataset.tema, bs = html.getAttribute('data-bs-theme')
    delete html.dataset.tema; html.removeAttribute('data-bs-theme')
    return () => {
      if (tema) html.dataset.tema = tema
      if (bs) html.setAttribute('data-bs-theme', bs)
    }
  }, [])
  const location = useLocation()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [verClave, setVerClave] = useState(false)
  const [params] = useSearchParams()
  const [error, setError] = useState(ERRORES_GOOGLE[params.get('error')] || '')
  const [enviando, setEnviando] = useState(false)
  const [recordar, setRecordar] = useState(false)
  const [conGoogle, setConGoogle] = useState(false)
  const [googleCaido, setGoogleCaido] = useState(false)

  // Si Google no responde, se puede entrar igual con email y contraseña
  useEffect(() => { api.get('/estado/').then(r => setGoogleCaido(r.google_caido)).catch(() => {}) }, [])

  const entrarConGoogle = () => {
    setConGoogle(true)
    window.location.href = `${DJANGO}/google/login/?volver=app&recordar=${recordar ? 1 : 0}`
  }

  if (usuario) return <Navigate to={location.state?.desde || '/'} replace />

  const enviar = async e => {
    e.preventDefault()
    if (!email.trim() || !password) { setError('Completá el email y la contraseña.'); return }
    setEnviando(true)
    setError('')
    try {
      await ingresar(email.trim(), password, recordar)
      navigate(location.state?.desde || '/', { replace: true })
    } catch (err) {
      setError(err.message)
    } finally {
      setEnviando(false)
    }
  }

  return (
    <main className="login-page">
      <section className="login-brand">
        <div className="brand-overlay" />
        <div className="brand-content">
          <span className="brand-logo"><img src="/static/img/logo.png" alt="Consora" /></span>
          <span className="brand-badge"><i className="bi bi-stars" /> Gestión inteligente de consorcios</span>
          <h1>Todo tu edificio. <span>En un solo lugar.</span></h1>
          <p>Gestioná reclamos, documentación, proveedores, presupuestos y comunicación desde una única plataforma.</p>
          <div className="brand-features">
            <div><i className="bi bi-check-circle-fill" /><span>Información centralizada</span></div>
            <div><i className="bi bi-check-circle-fill" /><span>Seguimiento de cada reclamo</span></div>
            <div><i className="bi bi-check-circle-fill" /><span>Comunicación simple y transparente</span></div>
          </div>
        </div>
        <div className="brand-watermark">CONSORA</div>
      </section>

      <section className="login-panel">
        <div className="login-card">
          <div className="mobile-logo"><img src="/static/img/logo.png" alt="Consora" /></div>
          <div className="login-heading">
            <span className="section-label">BIENVENIDO</span>
            <h2>Iniciar sesión</h2>
            <p>Accedé a tu cuenta para continuar con la gestión de tu consorcio.</p>
          </div>

          {error && <div className="alert alert-danger py-2 small">{error}</div>}

          {googleCaido && (
            <div className="google-caido-login">
              <i className="bi bi-exclamation-triangle-fill" />
              <span>El ingreso con Google no está disponible en este momento. <strong>Ingresá con tu email y contraseña.</strong></span>
            </div>
          )}
          <button type="button" className="google-btn" onClick={entrarConGoogle} disabled={conGoogle || googleCaido}>
            {conGoogle
              ? <><span className="spinner-border spinner-border-sm" /><span>Conectando con Google…</span></>
              : <><span className="google-icon">G</span><span>Continuar con Google</span></>}
          </button>

          <div className="divider"><span>o continuar con email</span></div>

          <form onSubmit={enviar} noValidate>
            <div className="form-group">
              <label htmlFor="email">Email</label>
              <div className="input-wrapper">
                <i className="bi bi-person" />
                <input id="email" type="email" className="form-control custom-input" placeholder="tu@email.com"
                  autoComplete="username" value={email} onChange={e => setEmail(e.target.value)} />
              </div>
            </div>
            <div className="form-group">
              <label htmlFor="password">Contraseña</label>
              <div className="input-wrapper">
                <i className="bi bi-lock" />
                <input id="password" type={verClave ? 'text' : 'password'} className="form-control custom-input"
                  placeholder="••••••••" autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)} />
                <button type="button" className="password-toggle" aria-label="Mostrar contraseña" onClick={() => setVerClave(v => !v)}>
                  <i className={'bi ' + (verClave ? 'bi-eye-slash' : 'bi-eye')} />
                </button>
              </div>
            </div>
            <div className="login-options">
              <label className="remember">
                <input type="checkbox" checked={recordar} onChange={e => setRecordar(e.target.checked)} />
                <span className="checkmark" />
                Recordarme
              </label>
              <a className="secure-login" href={`${DJANGO}/login/?olvide=1`}>¿Olvidaste tu contraseña?</a>
            </div>
            <button type="submit" className="login-btn" disabled={enviando}>
              {enviando ? 'Ingresando…' : <>Ingresar <i className="bi bi-arrow-right" /></>}
            </button>
          </form>

          <p className="login-salidas">
            ¿No tenés cuenta? <a href={`${DJANGO}/login/?registro=1`}>Registrarme</a>
          </p>
          <p className="login-salidas">
            <a href={`${DJANGO}/`}><i className="bi bi-arrow-left" /> Volver al inicio</a>
          </p>
        </div>
      </section>
    </main>
  )
}
