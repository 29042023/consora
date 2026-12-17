package com.example.consora_mobile

import android.content.Intent
import android.os.Bundle
import android.util.Patterns
import android.view.LayoutInflater
import android.view.View
import android.view.inputmethod.EditorInfo
import android.widget.Button
import android.widget.Toast
import androidx.activity.enableEdgeToEdge
import androidx.appcompat.app.AppCompatActivity
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.lifecycle.lifecycleScope
import com.example.consora_mobile.data.ApiConsora
import com.example.consora_mobile.data.EstadoServicios
import com.example.consora_mobile.data.GoogleLogin
import com.example.consora_mobile.data.LoginException
import com.example.consora_mobile.data.SessionManager
import com.example.consora_mobile.data.UsuarioRepository
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import com.google.android.material.textfield.TextInputEditText
import com.google.android.material.textfield.TextInputLayout
import kotlinx.coroutines.launch

class LoginActivity : AppCompatActivity() {

    private lateinit var tilEmail: TextInputLayout
    private lateinit var tilPassword: TextInputLayout
    private lateinit var etEmail: TextInputEditText
    private lateinit var etPassword: TextInputEditText
    private lateinit var btnLogin: Button
    private lateinit var session: SessionManager

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        session = SessionManager(this)

        // Si ya hay una sesión guardada, se entra directo a la cuenta
        if (session.isLoggedIn) {
            openHome()
            return
        }

        enableEdgeToEdge()
        setContentView(R.layout.activity_login)
        ViewCompat.setOnApplyWindowInsetsListener(findViewById(R.id.main)) { v, insets ->
            val systemBars = insets.getInsets(WindowInsetsCompat.Type.systemBars())
            v.setPadding(systemBars.left, systemBars.top, systemBars.right, systemBars.bottom)
            insets
        }

        tilEmail = findViewById(R.id.tilEmail)
        tilPassword = findViewById(R.id.tilPassword)
        etEmail = findViewById(R.id.etEmail)
        etPassword = findViewById(R.id.etPassword)

        btnLogin = findViewById(R.id.btnLogin)
        btnLogin.setOnClickListener { attemptLogin() }
        etPassword.setOnEditorActionListener { _, actionId, _ ->
            if (actionId == EditorInfo.IME_ACTION_DONE) {
                attemptLogin()
                true
            } else false
        }

        findViewById<Button>(R.id.btnForgotPassword).setOnClickListener { showForgotPasswordDialog() }

        // Iniciar sesión con Google (solo cuentas que ya existen en CONSORA)
        findViewById<Button>(R.id.btnGoogle).setOnClickListener { loginConGoogle() }

        // Si Google no responde, se avisa y se entra con email y contraseña
        revisarGoogle()

        // Modo demostración: manteniendo apretado el logo se pueden simular las fallas
        findViewById<View>(R.id.imgLogo).setOnLongClickListener { mostrarModoDemo(); true }

        // TODO: navegar a la pantalla de registro
        findViewById<Button>(R.id.btnRegister).setOnClickListener { registrarse() }
    }

    override fun onResume() {
        super.onResume()
        // Vuelta del ingreso con Google hecho en el navegador
        GoogleLogin.tomarVuelta()?.let { procesarVueltaGoogle(it) }
    }

    private fun procesarVueltaGoogle(v: GoogleLogin.Vuelta) {
        when {
            v.codigo != null -> {
                setLoading(true)
                lifecycleScope.launch {
                    try {
                        com.example.consora_mobile.data.GoogleVinculo.sugerencia = null
                        val usuario = UsuarioRepository(this@LoginActivity).loginConCodigoGoogle(v.codigo)
                        session.save(usuario.id)
                        val sugerencia = com.example.consora_mobile.data.GoogleVinculo.sugerencia
                        if (sugerencia != null) sugerirMeet(sugerencia) else openHome()
                    } catch (e: LoginException) {
                        setLoading(false)
                        Toast.makeText(this@LoginActivity, e.message, Toast.LENGTH_LONG).show()
                    }
                }
            }
            v.error == "sin_cuenta" -> MaterialAlertDialogBuilder(this)
                .setTitle(R.string.google_sin_cuenta_titulo)
                .setMessage(getString(R.string.error_google_sin_cuenta, v.mail.orEmpty()))
                .setPositiveButton(R.string.google_sin_cuenta_crear) { _, _ -> registrarse() }
                .setNegativeButton(R.string.cancel, null)
                .show()
            v.error == "cancelado" -> Unit
            v.error == "inactiva" -> Toast.makeText(this, R.string.error_login_inactive, Toast.LENGTH_LONG).show()
            v.error == "caido" -> revisarGoogle()
            else -> Toast.makeText(this, R.string.google_fallo, Toast.LENGTH_LONG).show()
        }
    }

    private fun loginConGoogle() {
        // Con servidor, el ingreso con Google se hace en el navegador (como en la web) y vuelve a la app
        if (com.example.consora_mobile.data.ApiConsora.configurado) {
            if (!GoogleLogin.abrirEnNavegador(this)) Toast.makeText(this, R.string.registro_sin_web, Toast.LENGTH_LONG).show()
            return
        }
        if (!GoogleLogin.configurado) {
            MaterialAlertDialogBuilder(this)
                .setTitle(R.string.google_no_configurado_titulo)
                .setMessage(R.string.google_no_configurado)
                .setPositiveButton(R.string.google_caido_entendido, null)
                .show()
            return
        }
        setLoading(true)
        lifecycleScope.launch {
            try {
                val cuenta = GoogleLogin.elegirCuenta(this@LoginActivity)
                com.example.consora_mobile.data.GoogleVinculo.sugerencia = null
                val usuario = UsuarioRepository(this@LoginActivity).loginConGoogle(cuenta)
                session.save(usuario.id)
                val sugerencia = com.example.consora_mobile.data.GoogleVinculo.sugerencia
                if (sugerencia != null) sugerirMeet(sugerencia) else openHome()
            } catch (e: GoogleLogin.Cancelado) {
                setLoading(false)
            } catch (e: GoogleLogin.Error) {
                setLoading(false)
                Toast.makeText(this@LoginActivity, e.message, Toast.LENGTH_LONG).show()
            } catch (e: LoginException) {
                setLoading(false)
                if (e.sinCuenta) {
                    // Igual que en la web: avisa que no está vinculado y ofrece crear la cuenta
                    MaterialAlertDialogBuilder(this@LoginActivity)
                        .setTitle(R.string.google_sin_cuenta_titulo)
                        .setMessage(e.message)
                        .setPositiveButton(R.string.google_sin_cuenta_crear) { _, _ -> registrarse() }
                        .setNegativeButton(R.string.cancel, null)
                        .show()
                } else Toast.makeText(this@LoginActivity, e.message, Toast.LENGTH_LONG).show()
            }
        }
    }

    /** Administración que entró con Google y no tiene Meet vinculado: ofrecer usar esa misma cuenta. */
    private fun sugerirMeet(cuenta: String) {
        com.example.consora_mobile.data.GoogleVinculo.sugerencia = null
        MaterialAlertDialogBuilder(this)
            .setIcon(R.drawable.ic_google_meet)
            .setTitle(R.string.meet_sugerir_titulo)
            .setMessage(getString(R.string.meet_sugerir_mensaje, cuenta))
            .setCancelable(false)
            .setPositiveButton(R.string.meet_sugerir_vincular) { _, _ ->
                lifecycleScope.launch {
                    com.example.consora_mobile.data.GoogleVinculo.vincular(this@LoginActivity, cuenta)?.let {
                        Toast.makeText(this@LoginActivity, it, Toast.LENGTH_LONG).show()
                    }
                    openHome()
                }
            }
            .setNegativeButton(R.string.meet_sugerir_ahora_no) { _, _ -> openHome() }
            .show()
    }

    private fun revisarGoogle() {
        lifecycleScope.launch {
            val caido = EstadoServicios.googleCaido(this@LoginActivity)
            findViewById<View>(R.id.tvGoogleCaido).visibility = if (caido) View.VISIBLE else View.GONE
            findViewById<Button>(R.id.btnGoogle).apply {
                isEnabled = !caido
                alpha = if (caido) 0.5f else 1f
            }
        }
    }

    private fun mostrarModoDemo() {
        val opciones = arrayOf(getString(R.string.demo_base), getString(R.string.demo_google), getString(R.string.demo_mp))
        val marcadas = booleanArrayOf(EstadoServicios.simulaBaseCaida(this), EstadoServicios.simulaGoogleCaido(this),
            EstadoServicios.simulaMpCaido(this))
        MaterialAlertDialogBuilder(this)
            .setTitle(R.string.demo_titulo)
            .setMultiChoiceItems(opciones, marcadas) { _, i, valor -> marcadas[i] = valor }
            .setPositiveButton(R.string.demo_aplicar) { _, _ ->
                EstadoServicios.simular(this, marcadas[0], marcadas[1], marcadas[2])
                if (marcadas[0]) {
                    BaseCaidaActivity.abrir(this)
                    finish()
                } else revisarGoogle()
            }
            .setNegativeButton(R.string.cancel, null)
            .show()
    }

    private fun attemptLogin() {
        tilEmail.error = null
        tilPassword.error = null

        val email = etEmail.text?.toString()?.trim().orEmpty()
        val password = etPassword.text?.toString().orEmpty()

        val emailError = validateEmail(email)
        if (emailError != null) {
            tilEmail.error = getString(emailError)
            etEmail.requestFocus()
            return
        }
        if (password.isEmpty()) {
            tilPassword.error = getString(R.string.error_password_required)
            etPassword.requestFocus()
            return
        }

        setLoading(true)
        lifecycleScope.launch {
            try {
                val usuario = UsuarioRepository(this@LoginActivity).login(email, password)
                session.save(usuario.id)
                openHome()
            } catch (e: LoginException) {
                setLoading(false)
                if (e.credencialesInvalidas) {
                    tilPassword.error = e.message
                } else {
                    Toast.makeText(this@LoginActivity, e.message, Toast.LENGTH_LONG).show()
                }
            }
        }
    }

    private fun setLoading(loading: Boolean) {
        btnLogin.isEnabled = !loading
        btnLogin.setText(if (loading) R.string.login_loading else R.string.login_button)
        etEmail.isEnabled = !loading
        etPassword.isEnabled = !loading
    }

    private fun openHome() {
        startActivity(Intent(this, MainActivity::class.java))
        finish()
    }

    private fun showForgotPasswordDialog() {
        val view = LayoutInflater.from(this).inflate(R.layout.dialog_forgot_password, null)
        val til = view.findViewById<TextInputLayout>(R.id.tilForgotEmail)
        val et = view.findViewById<TextInputEditText>(R.id.etForgotEmail)
        et.setText(etEmail.text)

        val dialog = MaterialAlertDialogBuilder(this)
            .setTitle(R.string.forgot_title)
            .setView(view)
            .setPositiveButton(R.string.forgot_send, null)
            .setNegativeButton(R.string.cancel, null)
            .create()

        // Se reemplaza el listener para que el diálogo no se cierre si el correo es inválido
        dialog.setOnShowListener {
            dialog.getButton(android.app.AlertDialog.BUTTON_POSITIVE).setOnClickListener {
                val error = validateEmail(et.text?.toString()?.trim().orEmpty())
                if (error != null) {
                    til.error = getString(error)
                } else if (!ApiConsora.configurado) {
                    // Versión de demostración sin servidor: no hay a dónde mandar el mail
                    Toast.makeText(this, R.string.forgot_sin_servidor, Toast.LENGTH_LONG).show()
                    dialog.dismiss()
                } else {
                    val boton = dialog.getButton(android.app.AlertDialog.BUTTON_POSITIVE)
                    boton.isEnabled = false
                    lifecycleScope.launch {
                        try {
                            val mensaje = ApiConsora.recuperar(this@LoginActivity, et.text.toString().trim())
                            MaterialAlertDialogBuilder(this@LoginActivity)
                                .setTitle(R.string.forgot_title)
                                .setMessage(mensaje.ifBlank { getString(R.string.forgot_sent) })
                                .setPositiveButton(R.string.forgot_entendido, null)
                                .show()
                            dialog.dismiss()
                        } catch (e: Exception) {
                            Toast.makeText(this@LoginActivity, R.string.forgot_error, Toast.LENGTH_LONG).show()
                            boton.isEnabled = true
                        }
                    }
                }
            }
        }
        dialog.show()
    }

    private fun validateEmail(email: String): Int? = when {
        email.isEmpty() -> R.string.error_email_required
        !Patterns.EMAIL_ADDRESS.matcher(email).matches() -> R.string.error_email_invalid
        else -> null
    }

    /**
     * Las cuentas se crean en la web: las administraciones se registran con su matrícula (las verifica el equipo
     * de CONSORA) y, si el edificio todavía no está en CONSORA, un vecino pide su alta con el mail de cada propietario.
     */
    private fun registrarse() {
        val web = BuildConfig.CONSORA_WEB_URL.ifBlank { BuildConfig.CONSORA_API_URL }.trimEnd('/')
        val abrir = { ruta: String ->
            if (web.isBlank()) Toast.makeText(this, R.string.registro_sin_web, Toast.LENGTH_LONG).show()
            else try {
                startActivity(android.content.Intent(android.content.Intent.ACTION_VIEW, android.net.Uri.parse(web + ruta)))
            } catch (e: android.content.ActivityNotFoundException) {
                Toast.makeText(this, R.string.archivo_sin_app, Toast.LENGTH_SHORT).show()
            }
        }
        MaterialAlertDialogBuilder(this)
            .setTitle(R.string.registro_titulo)
            .setMessage(R.string.registro_mensaje)
            .setPositiveButton(R.string.registro_edificio) { _, _ -> abrir("/registro/edificio/") }
            .setNeutralButton(R.string.registro_administracion) { _, _ -> abrir("/login/?registro=1") }
            .setNegativeButton(R.string.registro_proveedor) { _, _ -> abrir("/login/?registro=proveedor") }
            .show()
    }
}
