package com.example.consora_mobile.ui

import android.content.Intent
import android.os.Bundle
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.EditText
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.widget.doAfterTextChanged
import androidx.fragment.app.Fragment
import androidx.lifecycle.lifecycleScope
import com.example.consora_mobile.FacturaFormActivity
import com.example.consora_mobile.MainActivity
import com.example.consora_mobile.R
import com.example.consora_mobile.data.Consorcio
import com.example.consora_mobile.data.ConsorcioRepository
import kotlinx.coroutines.launch

class ConsorciosFragment : Fragment(), Recargable {

    // Sincronización en vivo: MainActivity la llama cuando hay cambios en el servidor
    override fun recargar() { if (view != null) cargar() }

    /** Consorcio al que se le está cambiando la foto (mientras está abierta la galería). */
    private var consorcioFotoId: Long? = null

    private var consorcios: List<Consorcio> = emptyList()
    private lateinit var lista: LinearLayout
    private lateinit var etBuscar: EditText

    // Selector de fotos del sistema: no necesita pedir permisos de almacenamiento
    private val elegirFoto = registerForActivityResult(ActivityResultContracts.PickVisualMedia()) { uri ->
        val id = consorcioFotoId ?: return@registerForActivityResult
        consorcioFotoId = null
        if (uri == null) return@registerForActivityResult
        viewLifecycleOwner.lifecycleScope.launch {
            val ok = runCatching {
                val ruta = ConsorcioImagen.guardar(requireContext(), uri, id)
                ConsorcioRepository(requireContext()).actualizarImagen(id, ruta)
            }.isSuccess
            Toast.makeText(
                requireContext(),
                if (ok) R.string.consorcio_foto_actualizada else R.string.consorcio_foto_error,
                Toast.LENGTH_SHORT,
            ).show()
            cargar()
        }
    }

    override fun onCreateView(inflater: LayoutInflater, container: ViewGroup?, savedInstanceState: Bundle?): View =
        (requireActivity() as MainActivity).usuario.let { u ->
            when {
                u?.esAsistente == true -> inflateSection(inflater, container, getString(R.string.nav_edificios), getString(R.string.consorcios_subtitulo_asistente))
                u?.esPropietario == true -> inflateSection(inflater, container, getString(R.string.nav_mi_edificio), getString(R.string.consorcios_subtitulo_propietario))
                else -> inflateSection(inflater, container, getString(R.string.nav_consorcios), getString(R.string.consorcios_subtitulo))
            }
        }

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        val content = view.findViewById<LinearLayout>(R.id.sectionContent)
        // Accesos destacados: expensas (propietario) y cartelera del edificio (todos menos el proveedor)
        val usuarioActual = (requireActivity() as MainActivity).usuario
        val destacados = buildList {
            if (usuarioActual?.esPropietario == true) add(R.string.expensas_boton to { ExpensasFragment() as Fragment })
            if (usuarioActual?.esProveedor != true) add(R.string.cartelera_boton to { CarteleraFragment() as Fragment })
            // Contrato de administración: renovación y remoción (propietarios y administraciones)
            if (usuarioActual?.esProveedor != true && usuarioActual?.esAsistente != true)
                add(R.string.administracion_boton to { AdministracionFragment() as Fragment })
        }
        val iconos = mapOf(
            R.string.expensas_boton to R.drawable.ic_receipt,
            R.string.cartelera_boton to R.drawable.ic_cartelera,
            R.string.administracion_boton to R.drawable.ic_tile_contratos,
            R.string.votaciones_boton to R.drawable.ic_tile_votaciones,
            R.string.reuniones_ver_todas to R.drawable.ic_tile_reuniones,
            R.string.contratos_boton to R.drawable.ic_tile_contratos,
            R.string.historial_boton to R.drawable.ic_tile_historial,
            R.string.trabajos_boton to R.drawable.ic_rec_mantenimiento,
            R.string.facturas_procesadas_boton to R.drawable.ic_tile_facturas,
        )
        fun com.google.android.material.button.MaterialButton.conIcono(texto: Int, tinte: Int) {
            icon = iconos[texto]?.let { androidx.core.content.ContextCompat.getDrawable(requireContext(), it) } ?: return
            iconSize = (20 * resources.displayMetrics.density).toInt()
            iconPadding = (8 * resources.displayMetrics.density).toInt()
            iconGravity = com.google.android.material.button.MaterialButton.ICON_GRAVITY_TEXT_START
            iconTint = androidx.core.content.ContextCompat.getColorStateList(requireContext(), tinte)
        }
        if (destacados.isNotEmpty()) content.addView(LinearLayout(requireContext()).apply {
            orientation = LinearLayout.HORIZONTAL
            layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT)
                .apply { bottomMargin = (8 * resources.displayMetrics.density).toInt() }
            destacados.forEachIndexed { i, (texto, pantalla) ->
                addView(com.google.android.material.button.MaterialButton(requireContext()).apply {
                    setText(texto)
                    conIcono(texto, R.color.white)
                    // Ícono arriba y texto en una sola línea: los tres botones quedan del mismo tamaño
                    val dp = resources.displayMetrics.density
                    iconGravity = com.google.android.material.button.MaterialButton.ICON_GRAVITY_TOP
                    iconSize = (22 * dp).toInt()
                    iconPadding = (4 * dp).toInt()
                    maxLines = 1
                    textSize = 13f
                    insetTop = 0; insetBottom = 0
                    minHeight = (64 * dp).toInt()
                    setPadding((4 * dp).toInt(), (10 * dp).toInt(), (4 * dp).toInt(), (10 * dp).toInt())
                    cornerRadius = (18 * dp).toInt()
                    layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
                        .apply { if (i < destacados.size - 1) marginEnd = (8 * resources.displayMetrics.density).toInt() }
                    setOnClickListener { (requireActivity() as MainActivity).showOverlay(pantalla()) }
                })
            }
        })
        val buscador = layoutInflater.inflate(R.layout.view_buscador, content, false)
        content.addView(buscador)
        // Acceso a las votaciones, reuniones, contratos e historial de todos los consorcios
        listOf(
            listOf(
                R.string.votaciones_boton to { VotacionesFragment.newInstance() as Fragment },
                R.string.reuniones_ver_todas to { ReunionesFragment.newInstance() as Fragment },
            ),
            listOf(
                R.string.contratos_boton to { ContratosFragment.newInstance() as Fragment },
                R.string.historial_boton to { HistorialFragment.newInstance() as Fragment },
            ),
            listOf(
                R.string.trabajos_boton to { TrabajosFragment() as Fragment },
                R.string.facturas_procesadas_boton to { FacturasProcesadasFragment() as Fragment },
            ),
        ).forEach { fila -> content.addView(LinearLayout(requireContext()).apply {
            orientation = LinearLayout.HORIZONTAL
            fila.forEachIndexed { i, (texto, pantalla) ->
                addView(com.google.android.material.button.MaterialButton(
                    requireContext(), null, com.google.android.material.R.attr.materialButtonOutlinedStyle,
                ).apply {
                    setText(texto)
                    conIcono(texto, R.color.consora_teal_dark)
                    layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
                        .apply { if (i == 0) marginEnd = (8 * resources.displayMetrics.density).toInt() }
                    setOnClickListener { (requireActivity() as MainActivity).showOverlay(pantalla()) }
                })
            }
        }) }
        lista = LinearLayout(requireContext()).apply { orientation = LinearLayout.VERTICAL }
        content.addView(lista)

        etBuscar = buscador.findViewById(R.id.etBuscar)
        etBuscar.setHint(R.string.consorcios_buscar)
        etBuscar.doAfterTextChanged { mostrar(it?.toString().orEmpty()) }
        // En Consorcios no hay filtros, solo la búsqueda
        buscador.findViewById<View>(R.id.btnFiltros).visibility = View.GONE

        // Cargan facturas el administrador y el asistente; el propietario solo mira
        if ((requireActivity() as MainActivity).usuario?.esPropietario != true) view.showFab(R.string.factura_titulo) {
            startActivity(Intent(requireContext(), FacturaFormActivity::class.java))
        }
    }

    // Se recarga en onResume para mostrar las facturas recién cargadas
    override fun onResume() {
        super.onResume()
        cargar()
    }

    private fun cargar() {
        val usuario = (requireActivity() as MainActivity).usuario ?: return

        viewLifecycleOwner.lifecycleScope.launch {
            consorcios = ConsorcioRepository(requireContext()).listarVisibles(usuario)
            mostrar(etBuscar.text.toString())
        }
    }

    private fun mostrar(busqueda: String) {
        val main = requireActivity() as MainActivity
        val q = busqueda.trim()
        val filtrados = consorcios.filter {
            q.isEmpty() || it.nombre.contains(q, ignoreCase = true) || it.direccion.contains(q, ignoreCase = true)
        }
        lista.removeAllViews()
        if (filtrados.isEmpty()) {
            lista.addEmptyState(
                R.drawable.ic_nav_consorcios,
                getString(R.string.consorcios_vacio_titulo),
                getString(if (q.isEmpty()) R.string.consorcios_vacio_mensaje else R.string.consorcios_sin_resultados),
            )
            return
        }
        for (c in filtrados) {
            val item = itemConsorcio(lista, c)
            item.setOnClickListener { main.showOverlay(FacturasFragment.newInstance(c.id, c.nombre)) }
            if (c.id < 0) soloEnServidor(item)
            lista.addView(item)
        }
    }

    /**
     * Consorcio que está en el servidor pero todavía no en la base local: se muestra, pero su detalle
     * (facturas, votaciones, etc.) todavía se lee de la base local, así que por ahora se avisa.
     */
    private fun soloEnServidor(item: View) {
        val avisar = View.OnClickListener {
            android.widget.Toast.makeText(requireContext(), R.string.consorcio_solo_servidor, android.widget.Toast.LENGTH_LONG).show()
        }
        item.setOnClickListener(avisar)
        listOf(R.id.tvFacturas, R.id.tvVotaciones, R.id.tvReuniones, R.id.tvContratos, R.id.tvHistorial)
            .forEach { item.findViewById<View>(it).setOnClickListener(avisar) }
        item.findViewById<View>(R.id.rowReservas).visibility = View.GONE
        item.findViewById<View>(R.id.btnFoto).visibility = View.GONE
    }

    private fun itemConsorcio(parent: ViewGroup, c: Consorcio): View {
        val item = layoutInflater.inflate(R.layout.item_consorcio, parent, false)
        item.findViewById<TextView>(R.id.tvNombre).text = c.nombre
        item.findViewById<TextView>(R.id.tvDireccion).text = c.direccion
        item.findViewById<TextView>(R.id.tvDescripcion).apply {
            text = c.descripcion
            visibility = if (c.descripcion.isNullOrBlank()) View.GONE else View.VISIBLE
        }
        // Actividades del consorcio: Facturación (también tocando la tarjeta) y Votaciones
        val main = requireActivity() as MainActivity
        item.findViewById<TextView>(R.id.tvFacturas).apply {
            text = resources.getQuantityString(R.plurals.facturas_cantidad, c.cantidadFacturas, c.cantidadFacturas)
            setOnClickListener { main.showOverlay(FacturasFragment.newInstance(c.id, c.nombre)) }
        }
        item.findViewById<TextView>(R.id.tvVotaciones).setOnClickListener {
            main.showOverlay(VotacionesFragment.newInstance(c.id, c.nombre))
        }
        item.findViewById<TextView>(R.id.tvReuniones).setOnClickListener {
            main.showOverlay(ReunionesFragment.newInstance(c.id, c.nombre))
        }
        item.findViewById<TextView>(R.id.tvContratos).setOnClickListener {
            main.showOverlay(ContratosFragment.newInstance(c.id, c.nombre))
        }
        item.findViewById<TextView>(R.id.tvHistorial).setOnClickListener {
            main.showOverlay(HistorialFragment.newInstance(c.id, c.nombre))
        }
        // Espacios comunes y reservas: los gestiona el administrador (o su asistente)
        if (main.usuario?.esPropietario == false && main.usuario?.esProveedor == false) {
            item.findViewById<View>(R.id.rowReservas).apply {
                visibility = View.VISIBLE
                setOnClickListener { main.showOverlay(EspaciosFragment.newInstance(c.id, c.nombre)) }
            }
            viewLifecycleOwner.lifecycleScope.launch {
                val repo = com.example.consora_mobile.data.ReservaRepository(requireContext())
                val espacios = repo.espacios(c.id, soloActivos = false)
                val proximas = espacios.sumOf { it.proximas }
                item.findViewById<TextView>(R.id.tvReservasInfo).text = if (espacios.isEmpty()) "Cargá la pileta, el SUM y más"
                    else "${espacios.size} ${if (espacios.size == 1) "espacio" else "espacios"} · $proximas ${if (proximas == 1) "reserva próxima" else "reservas próximas"}"
            }
        }

        // Imagen: degradado + ilustración, y encima la foto si el usuario eligió una
        item.findViewById<View>(R.id.imgContainer).background = ConsorcioImagen.fondo(c.id)
        val ivFoto = item.findViewById<ImageView>(R.id.ivFoto)
        val ivIlustracion = item.findViewById<View>(R.id.ivIlustracion)
        c.img?.let { ruta ->
            viewLifecycleOwner.lifecycleScope.launch {
                val bitmap = ConsorcioImagen.cargar(requireContext(), ruta, resources.displayMetrics.widthPixels) ?: return@launch
                ivFoto.setImageBitmap(bitmap)
                ivFoto.visibility = View.VISIBLE
                ivIlustracion.visibility = View.GONE
            }
        }
        // Cuenta del consorcio donde se pagan las expensas: la ve y pide cambiarla el administrador
        if (main.usuario?.esAdmin == true) {
            // Debajo de la fila de accesos (Facturas, Votaciones...), que es horizontal
            val fila = item.findViewById<View>(R.id.tvHistorial).parent as ViewGroup
            val tarjeta = fila.parent as ViewGroup
            fun enlace(texto: String, abajo: Int, abrir: () -> Unit) = TextView(requireContext()).apply {
                text = texto
                setTextColor(androidx.core.content.ContextCompat.getColor(context, R.color.consora_teal_dark))
                setTypeface(typeface, android.graphics.Typeface.BOLD)
                textSize = 13f
                val d = resources.displayMetrics.density
                setPadding((16 * d).toInt(), 0, (16 * d).toInt(), (abajo * d).toInt())
                setOnClickListener { abrir() }
            }
            // Propietarios y residentes (padrón de unidades), como en el menú de la web
            tarjeta.addView(enlace("👥  Propietarios y residentes", 10) {
                main.showOverlay(PadronFragment.newInstance(c.id, c.nombre))
            }, tarjeta.indexOfChild(fila) + 1)
            tarjeta.addView(enlace("🏦  Cuenta del consorcio", 14) {
                main.showOverlay(CuentaConsorcioFragment.newInstance(c.id, c.nombre))
            }, tarjeta.indexOfChild(fila) + 2)
        }
        // Solo el administrador cambia la foto del consorcio
        item.findViewById<View>(R.id.btnFoto).visibility = if (main.usuario?.esAdmin == true) View.VISIBLE else View.GONE
        item.findViewById<View>(R.id.btnFoto).setOnClickListener {
            consorcioFotoId = c.id
            elegirFoto.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly))
        }
        return item
    }
}
