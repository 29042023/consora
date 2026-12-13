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

class ConsorciosFragment : Fragment() {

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
        }
        val iconos = mapOf(
            R.string.expensas_boton to R.drawable.ic_receipt,
            R.string.cartelera_boton to R.drawable.ic_cartelera,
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
                    layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
                        .apply { if (i < destacados.size - 1) marginEnd = (8 * resources.displayMetrics.density).toInt() }
                    setOnClickListener { (requireActivity() as MainActivity).showOverlay(pantalla()) }
                })
            }
        })
        val buscador = layoutInflater.inflate(R.layout.view_buscador, content, false)
        content.addView(buscador)
        // Acceso a las votaciones, reuniones, contratos e historial de todos los consorcios (grilla de 3)
        val dp = resources.displayMetrics.density
        listOf(
            R.string.votaciones_boton to { VotacionesFragment.newInstance() as Fragment },
            R.string.reuniones_ver_todas to { ReunionesFragment.newInstance() as Fragment },
            R.string.contratos_boton to { ContratosFragment.newInstance() as Fragment },
            R.string.historial_boton to { HistorialFragment.newInstance() as Fragment },
            R.string.trabajos_boton to { TrabajosFragment() as Fragment },
            R.string.facturas_procesadas_boton to { FacturasProcesadasFragment() as Fragment },
        ).chunked(3).forEach { fila -> content.addView(LinearLayout(requireContext()).apply {
            orientation = LinearLayout.HORIZONTAL
            layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT)
                .apply { topMargin = (10 * dp).toInt() }
            fila.forEachIndexed { i, (texto, pantalla) ->
                addView(LinearLayout(requireContext()).apply {
                    orientation = LinearLayout.VERTICAL
                    gravity = android.view.Gravity.CENTER_HORIZONTAL
                    setBackgroundResource(R.drawable.bg_tile)
                    foreground = androidx.core.content.ContextCompat.getDrawable(requireContext(),
                        android.util.TypedValue().also { requireContext().theme.resolveAttribute(android.R.attr.selectableItemBackground, it, true) }.resourceId)
                    setPadding(0, (14 * dp).toInt(), 0, (14 * dp).toInt())
                    layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
                        .apply { if (i < fila.size - 1) marginEnd = (10 * dp).toInt() }
                    addView(android.widget.FrameLayout(requireContext()).apply {
                        setBackgroundResource(R.drawable.bg_tile_icono)
                        layoutParams = LinearLayout.LayoutParams((42 * dp).toInt(), (42 * dp).toInt())
                        addView(android.widget.ImageView(requireContext()).apply {
                            setImageResource(iconos.getValue(texto))
                            imageTintList = androidx.core.content.ContextCompat.getColorStateList(requireContext(), R.color.consora_teal_dark)
                            layoutParams = android.widget.FrameLayout.LayoutParams((22 * dp).toInt(), (22 * dp).toInt(), android.view.Gravity.CENTER)
                        })
                    })
                    addView(TextView(requireContext()).apply {
                        setText(texto)
                        setTextColor(androidx.core.content.ContextCompat.getColor(requireContext(), R.color.consora_navy))
                        textSize = 13f
                        typeface = android.graphics.Typeface.create("sans-serif-medium", android.graphics.Typeface.NORMAL)
                        maxLines = 1
                        ellipsize = android.text.TextUtils.TruncateAt.END
                        gravity = android.view.Gravity.CENTER_HORIZONTAL
                        setPadding((4 * dp).toInt(), (8 * dp).toInt(), (4 * dp).toInt(), 0)
                    })
                    setOnClickListener { (requireActivity() as MainActivity).showOverlay(pantalla()) }
                })
            }
        }) }
        content.addView(View(requireContext()).apply { layoutParams = LinearLayout.LayoutParams(1, (12 * dp).toInt()) })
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
        // Solo el administrador cambia la foto del consorcio
        item.findViewById<View>(R.id.btnFoto).visibility = if (main.usuario?.esAdmin == true) View.VISIBLE else View.GONE
        item.findViewById<View>(R.id.btnFoto).setOnClickListener {
            consorcioFotoId = c.id
            elegirFoto.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly))
        }
        return item
    }
}
