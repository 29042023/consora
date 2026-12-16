package com.example.consora_mobile

import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.view.View
import androidx.activity.enableEdgeToEdge
import androidx.appcompat.app.AppCompatActivity
import androidx.core.view.ViewCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.fragment.app.Fragment
import androidx.fragment.app.FragmentManager
import android.widget.EditText
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import com.example.consora_mobile.data.ApiConsora
import com.example.consora_mobile.ui.Recargable
import kotlinx.coroutines.delay
import com.example.consora_mobile.data.EstadoServicios
import com.example.consora_mobile.data.SessionManager
import com.example.consora_mobile.data.Usuario
import com.example.consora_mobile.data.UsuarioRepository
import com.example.consora_mobile.ui.AgendaFragment
import com.example.consora_mobile.ui.AsistentePerfilFragment
import com.example.consora_mobile.ui.AsistentesFragment
import com.example.consora_mobile.ui.ChatsFragment
import com.example.consora_mobile.ui.ConsorciosFragment
import com.example.consora_mobile.ui.CuentaFragment
import com.example.consora_mobile.ui.MarketplaceFragment
import com.example.consora_mobile.ui.ProveedorPerfilFragment
import com.google.android.material.bottomnavigation.BottomNavigationView
import kotlinx.coroutines.launch

/** Pantalla principal (con sesión iniciada): menú inferior + pestaña seleccionada. */
class MainActivity : AppCompatActivity() {

    /** Usuario logueado; las pestañas lo leen desde acá. */
    var usuario: Usuario? = null
        private set

    private lateinit var bottomNav: BottomNavigationView

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContentView(R.layout.activity_main)
        val root = findViewById<View>(R.id.main)
        // Íconos de la barra de estado en blanco sobre el fondo azul
        WindowCompat.getInsetsController(window, root).isAppearanceLightStatusBars = false
        ViewCompat.setOnApplyWindowInsetsListener(root) { v, insets ->
            val systemBars = insets.getInsets(WindowInsetsCompat.Type.systemBars())
            v.setPadding(systemBars.left, systemBars.top, systemBars.right, 0)
            // La barra inferior flotante queda por encima de la barra de navegación del sistema
            findViewById<View>(R.id.navWrapper).setPadding(0, 0, 0, systemBars.bottom)
            insets
        }

        bottomNav = findViewById(R.id.bottomNav)
        // Va dentro de una tarjeta flotante: no debe sumar el alto de la barra del sistema
        ViewCompat.setOnApplyWindowInsetsListener(bottomNav) { _, insets -> insets }
        bottomNav.setOnItemSelectedListener { item ->
            showTab(item.itemId)
            true
        }
        // Volver a tocar la pestaña actual no hace nada
        bottomNav.setOnItemReselectedListener { }

        // Sora-bot: el botón flotante abre el chat; si la pantalla tiene su propio botón «+», se corre arriba
        val soraBot = findViewById<View>(R.id.soraBot)
        soraBot.setOnClickListener {
            if (usuario != null && supportFragmentManager.findFragmentByTag(SORABOT) == null)
                com.example.consora_mobile.ui.SoraBotSheet().show(supportFragmentManager, SORABOT)
        }
        val contenedor = findViewById<View>(R.id.fragmentContainer)
        contenedor.viewTreeObserver.addOnGlobalLayoutListener {
            val fab = contenedor.findViewById<View>(R.id.fab)
            soraBot.translationY = if (fab != null && fab.isShown) -(fab.height + 12 * resources.displayMetrics.density) else 0f
        }

        val usuarioId = SessionManager(this).usuarioId
        if (usuarioId == null) {
            logout()
            return
        }
        sincronizarEnVivo()

        lifecycleScope.launch {
            // Si la base no responde, pantalla de mantenimiento
            if (!EstadoServicios.baseDisponible(this@MainActivity)) {
                BaseCaidaActivity.abrir(this@MainActivity)
                finish()
                return@launch
            }
            val u = UsuarioRepository(this@MainActivity).getById(usuarioId)
            // Si la cuenta se borró o la suspendieron, se cierra la sesión
            if (u == null || (u.estadoCuenta != null && u.estadoCuenta != "Activa")) {
                logout()
                return@launch
            }
            usuario = u
            armarMenu(u)
            avisarSiGoogleCaido()
            // Asignar la pestaña inicial no dispara el listener: hay que cargarla a mano
            if (savedInstanceState == null) bottomNav.selectedItemId = bottomNav.menu.getItem(0).itemId
            // Al recrear la actividad, se vuelve a cargar la pestaña con el usuario ya disponible
            showTab(bottomNav.selectedItemId)
        }
    }

    /**
     * Pestañas según el rol (máximo 5, el límite del menú inferior):
     * administrador: Consorcios, Marketplace, Agenda, Chats, Asistentes;
     * asistente: Inicio, Edificios, Agenda, Chats, Marketplace;
     * propietario: Inicio, Mi edificio, Reservas, Agenda, Chats (sin acceso a los proveedores);
     * proveedor: Inicio, Reuniones, Chats, Marketplace;
     * administrador del sistema: Altas, Auditoría, Marketplace, Chats.
     */
    // ---------- Sincronización en vivo ----------
    // Cada 5 segundos (con la app a la vista) consulta la versión de cambios del servidor; si cambió,
    // vuelve a cargar la pantalla abierta: un reclamo nuevo o una solicitud de alta aparecen sin tocar nada.
    private var versionCambios: Long? = null
    private var recargaPendiente = false

    private fun sincronizarEnVivo() {
        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.STARTED) {
                while (true) {
                    revisarCambios()
                    delay(5000)
                }
            }
        }
    }

    private suspend fun revisarCambios() {
        if (!ApiConsora.conSesion(this)) return
        if (recargaPendiente && !ocupado()) recargarPantalla()
        val v = try { ApiConsora.get(this, "/api/cambios/").optLong("version") } catch (e: Exception) { return }
        val anterior = versionCambios
        versionCambios = v
        if (anterior == null || anterior == v) return
        if (ocupado()) recargaPendiente = true else recargarPantalla()
    }

    /** Hay un cuadro de diálogo abierto o un campo con el foco: se espera para no perder lo que se está cargando. */
    private fun ocupado() = !hasWindowFocus() || currentFocus is EditText

    private fun recargarPantalla() {
        recargaPendiente = false
        val f = supportFragmentManager.findFragmentById(R.id.fragmentContainer) ?: return
        if (!f.isResumed) return
        when (f) {
            is Recargable -> f.recargar()
            is CuentaFragment -> Unit
            // Las demás pantallas cargan sus datos al mostrarse: se vuelven a armar
            else -> {
                supportFragmentManager.beginTransaction().detach(f).commitNow()
                supportFragmentManager.beginTransaction().attach(f).commitNow()
            }
        }
    }

    private fun armarMenu(u: Usuario) {
        data class Tab(val id: Int, val titulo: Int, val icono: Int)
        val inicio = Tab(R.id.nav_inicio, R.string.nav_inicio, R.drawable.ic_nav_inicio)
        val consorcios = Tab(R.id.nav_consorcios, when {
            u.esAsistente -> R.string.nav_edificios
            u.esPropietario -> R.string.nav_mi_edificio
            else -> R.string.nav_consorcios
        }, R.drawable.ic_nav_consorcios)
        val marketplace = Tab(R.id.nav_marketplace, R.string.nav_marketplace, R.drawable.ic_nav_marketplace)
        val agenda = Tab(R.id.nav_agenda, R.string.nav_agenda, R.drawable.ic_nav_agenda)
        val chats = Tab(R.id.nav_chats, R.string.nav_chats, R.drawable.ic_nav_chats)
        val asistentes = Tab(R.id.nav_asistentes, R.string.nav_asistentes, R.drawable.ic_nav_asistentes)
        val reuniones = Tab(R.id.nav_reuniones, R.string.nav_reuniones, R.drawable.ic_nav_agenda)
        val reservas = Tab(R.id.nav_reservas, R.string.nav_reservas, R.drawable.ic_nav_reservas)
        val solicitudes = Tab(R.id.nav_solicitudes, R.string.nav_solicitudes, R.drawable.ic_nav_asistentes)
        val auditoria = Tab(R.id.nav_auditoria, R.string.nav_auditoria, R.drawable.ic_nav_auditoria)

        val tabs = when {
            u.esProveedor -> listOf(inicio, reuniones, chats, marketplace)
            u.esPropietario -> listOf(inicio, consorcios, reservas, agenda, chats)
            u.esAsistente -> listOf(inicio, consorcios, agenda, chats, marketplace)
            u.rol == Usuario.ROL_ADMIN_SISTEMA -> listOf(solicitudes, auditoria, marketplace, chats)  // no gestiona edificios
            else -> listOf(consorcios, marketplace, agenda, chats, asistentes)
        }
        bottomNav.menu.clear()
        tabs.forEachIndexed { i, t -> bottomNav.menu.add(0, t.id, i, t.titulo).setIcon(t.icono) }
    }

    private fun showTab(itemId: Int) {
        val fragment: Fragment = when (itemId) {
            R.id.nav_inicio -> com.example.consora_mobile.ui.InicioFragment()
            R.id.nav_marketplace -> MarketplaceFragment()
            R.id.nav_agenda -> AgendaFragment()
            R.id.nav_chats -> ChatsFragment()
            R.id.nav_asistentes -> AsistentesFragment()
            R.id.nav_reuniones -> com.example.consora_mobile.ui.ReunionesFragment()
            R.id.nav_reservas -> com.example.consora_mobile.ui.ReservasFragment()
            R.id.nav_solicitudes -> com.example.consora_mobile.ui.SolicitudesFragment()
            R.id.nav_auditoria -> com.example.consora_mobile.ui.AuditoriaFragment()
            else -> ConsorciosFragment()
        }
        // Al cambiar de pestaña se cierran las pantallas abiertas encima (Cuenta, facturas...)
        supportFragmentManager.popBackStack(null, FragmentManager.POP_BACK_STACK_INCLUSIVE)
        supportFragmentManager.beginTransaction()
            .replace(R.id.fragmentContainer, fragment)
            .commit()
    }

    /** Si Google no responde, un cartel avisa que Meet y Calendar pueden fallar (una vez por sesión). */
    private fun avisarSiGoogleCaido() {
        if (EstadoServicios.avisoGoogleMostrado) return
        lifecycleScope.launch {
            if (!EstadoServicios.googleCaido(this@MainActivity) || isFinishing) return@launch
            EstadoServicios.avisoGoogleMostrado = true
            com.google.android.material.dialog.MaterialAlertDialogBuilder(this@MainActivity)
                .setIcon(R.drawable.ic_aviso_google)
                .setTitle(R.string.google_caido_titulo)
                .setMessage(R.string.google_caido_texto)
                .setPositiveButton(R.string.google_caido_entendido, null)
                .show()
        }
    }

    /** Vuelve a leer el usuario logueado (después de editar el perfil). */
    suspend fun refrescarUsuario(): Usuario? {
        val id = usuario?.id ?: return null
        usuario = UsuarioRepository(this).getById(id)
        return usuario
    }

    /** Abre "Cuenta" encima de la pestaña actual; con Atrás se vuelve. */
    fun showCuenta() {
        if (supportFragmentManager.findFragmentById(R.id.fragmentContainer) is CuentaFragment) return
        showOverlay(CuentaFragment())
    }

    /** Abre una pantalla encima de la pestaña actual (Cuenta, facturas de un consorcio...). */
    /** El propietario no tiene acceso a los proveedores (Marketplace ni perfiles). */
    val puedeVerProveedores get() = usuario?.esPropietario != true

    fun showOverlay(fragment: Fragment) {
        if (fragment is ProveedorPerfilFragment && !puedeVerProveedores) return
        supportFragmentManager.beginTransaction()
            .replace(R.id.fragmentContainer, fragment)
            .addToBackStack(null)
            .commit()
    }

    /**
     * Botón de una respuesta de Sora-bot: abre la pantalla de la app equivalente a la de la web.
     * Lo que la app no tiene (planes, consultas, manual, secciones de la página de inicio) se abre en la web.
     */
    fun irDesdeSoraBot(ruta: String?, href: String?, ancla: String?) {
        val u = usuario
        fun tab(id: Int): Boolean {
            if (bottomNav.menu.findItem(id) == null) return false
            if (bottomNav.selectedItemId == id) showTab(id) else bottomNav.selectedItemId = id
            return true
        }
        fun encima(f: Fragment): Boolean { showOverlay(f); return true }
        val enApp = ruta != null && u != null && when {
            ruta == "/" -> tab(bottomNav.menu.getItem(0).itemId)
            ruta == "/consorcios" -> tab(R.id.nav_consorcios)
            ruta == "/chat" -> tab(R.id.nav_chats)
            ruta == "/agenda" -> tab(R.id.nav_agenda)
            ruta == "/marketplace" -> puedeVerProveedores && tab(R.id.nav_marketplace)
            ruta == "/asistentes" -> tab(R.id.nav_asistentes)
            ruta == "/solicitudes" -> tab(R.id.nav_solicitudes)
            ruta == "/auditoria" -> tab(R.id.nav_auditoria)
            ruta == "/reservas" -> tab(R.id.nav_reservas) || tab(R.id.nav_consorcios)
            ruta == "/reuniones" -> tab(R.id.nav_reuniones) || encima(com.example.consora_mobile.ui.ReunionesFragment.newInstance())
            ruta == "/cuenta" -> { showCuenta(); true }
            ruta == "/expensas" && u.esPropietario -> encima(com.example.consora_mobile.ui.ExpensasFragment())
            ruta == "/reclamos" && u.esPropietario -> encima(com.example.consora_mobile.ui.ReclamosFragment())
            ruta == "/notificaciones" && !u.esPropietario -> encima(com.example.consora_mobile.ui.NotificacionesFragment())
            ruta == "/votaciones" -> encima(com.example.consora_mobile.ui.VotacionesFragment.newInstance())
            ruta == "/cartelera" && !u.esProveedor -> encima(com.example.consora_mobile.ui.CarteleraFragment())
            ruta == "/administracion" && !u.esProveedor && !u.esAsistente -> encima(com.example.consora_mobile.ui.AdministracionFragment())
            ruta == "/contratos" -> encima(com.example.consora_mobile.ui.ContratosFragment.newInstance())
            ruta == "/trabajos" -> encima(com.example.consora_mobile.ui.TrabajosFragment())
            ruta == "/historial" -> encima(com.example.consora_mobile.ui.HistorialFragment.newInstance())
            ruta == "/facturas" && !u.esPropietario -> encima(com.example.consora_mobile.ui.FacturasProcesadasFragment())
            ruta.startsWith("/marketplace/proveedor/") && u.esProveedor -> encima(ProveedorPerfilFragment.newInstance(u.id, u.nameSurname, u.img))
            else -> false
        }
        if (enApp) return
        val destino = when {
            ancla != null -> "/#$ancla"
            href != null -> href
            ruta != null -> "/app" + (if (ruta == "/") "/" else ruta.replace("{id}", u?.id?.toString().orEmpty()))
            else -> return
        }
        val web = BuildConfig.CONSORA_WEB_URL.ifBlank { BuildConfig.CONSORA_API_URL }.trimEnd('/')
        if (web.isBlank()) return
        try {
            startActivity(Intent(Intent.ACTION_VIEW, android.net.Uri.parse(web + destino)))
        } catch (e: android.content.ActivityNotFoundException) {
            android.widget.Toast.makeText(this, R.string.archivo_sin_app, android.widget.Toast.LENGTH_SHORT).show()
        }
    }

    fun logout() {
        SessionManager(this).clear()
        startActivity(Intent(this, LoginActivity::class.java))
        finish()
    }

    // Pedido de abrir un perfil desde otra pantalla (por ejemplo, tocando el nombre en un chat)
    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        val perfil = intent.getStringExtra(EXTRA_PERFIL)?.let(Perfil::valueOf) ?: return
        val id = intent.getLongExtra(EXTRA_ID, -1L)
        val nombre = intent.getStringExtra(EXTRA_NOMBRE).orEmpty()
        val img = intent.getStringExtra(EXTRA_IMG)
        showOverlay(
            when (perfil) {
                Perfil.PROVEEDOR -> ProveedorPerfilFragment.newInstance(id, nombre, img)
                Perfil.ASISTENTE -> AsistentePerfilFragment.newInstance(id, nombre, intent.getStringExtra(EXTRA_MAIL).orEmpty(), img)
            }
        )
    }

    enum class Perfil { PROVEEDOR, ASISTENTE }

    companion object {
        private const val SORABOT = "sorabot"
        private const val EXTRA_PERFIL = "perfil"
        private const val EXTRA_ID = "perfil_id"
        private const val EXTRA_NOMBRE = "perfil_nombre"
        private const val EXTRA_MAIL = "perfil_mail"
        private const val EXTRA_IMG = "perfil_img"

        /** Vuelve a la pantalla principal (cerrando las de encima, como un chat) y abre el perfil. */
        fun abrirPerfil(context: Context, perfil: Perfil, id: Long, nombre: String, mail: String, img: String?) =
            Intent(context, MainActivity::class.java)
                .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP)
                .putExtra(EXTRA_PERFIL, perfil.name)
                .putExtra(EXTRA_ID, id)
                .putExtra(EXTRA_NOMBRE, nombre)
                .putExtra(EXTRA_MAIL, mail)
                .putExtra(EXTRA_IMG, img)
    }
}
