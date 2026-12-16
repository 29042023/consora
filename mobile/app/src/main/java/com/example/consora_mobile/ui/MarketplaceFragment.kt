package com.example.consora_mobile.ui

import android.content.res.ColorStateList
import android.graphics.Typeface
import android.os.Bundle
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.EditText
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import androidx.core.content.ContextCompat
import androidx.core.widget.doAfterTextChanged
import androidx.fragment.app.Fragment
import androidx.lifecycle.lifecycleScope
import com.example.consora_mobile.MainActivity
import com.example.consora_mobile.R
import com.example.consora_mobile.data.ApiConsora
import com.example.consora_mobile.data.EdificioBusqueda
import com.example.consora_mobile.data.EdificioBusquedaRepository
import com.example.consora_mobile.data.Proveedor
import com.example.consora_mobile.data.ProveedorRepository
import com.google.android.material.button.MaterialButton
import com.google.android.material.button.MaterialButtonToggleGroup
import com.google.android.material.card.MaterialCardView
import kotlinx.coroutines.launch
import java.util.Locale

/**
 * Pestaña Marketplace: buscador de proveedores por nombre o tipo de servicio. La administración también ve
 * los edificios que buscan administración y se postula a ellos (como en la web).
 */
class MarketplaceFragment : Fragment() {

    private var proveedores: List<Proveedor> = emptyList()
    private var edificios: List<EdificioBusqueda>? = null
    private var errorEdificios: String? = null
    private var verEdificios = false
    private lateinit var lista: LinearLayout
    private lateinit var etBuscar: EditText

    override fun onCreateView(inflater: LayoutInflater, container: ViewGroup?, savedInstanceState: Bundle?): View =
        inflateSection(inflater, container, getString(R.string.nav_marketplace), getString(R.string.marketplace_subtitulo))

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        val content = view.findViewById<LinearLayout>(R.id.sectionContent)
        val esAdmin = (requireActivity() as MainActivity).usuario?.esAdmin == true
        if (esAdmin) content.addView(pestanas())
        val buscador = layoutInflater.inflate(R.layout.view_buscador, content, false)
        content.addView(buscador)
        lista = LinearLayout(requireContext()).apply { orientation = LinearLayout.VERTICAL }
        content.addView(lista)

        etBuscar = buscador.findViewById(R.id.etBuscar)
        etBuscar.setHint(R.string.marketplace_buscar)
        etBuscar.doAfterTextChanged { mostrar(it?.toString().orEmpty()) }
        // TODO: filtros
        buscador.findViewById<View>(R.id.btnFiltros).setOnClickListener { }

        viewLifecycleOwner.lifecycleScope.launch {
            proveedores = ProveedorRepository(requireContext()).listar()
            mostrar(etBuscar.text.toString())
        }
    }

    /** Proveedores | Edificios que buscan administración. */
    private fun pestanas(): View {
        val dp = resources.displayMetrics.density
        val grupo = MaterialButtonToggleGroup(requireContext()).apply {
            isSingleSelection = true
            isSelectionRequired = true
            layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT)
                .apply { bottomMargin = (10 * dp).toInt() }
        }
        listOf("Proveedores", "Edificios").forEachIndexed { i, t ->
            grupo.addView(MaterialButton(requireContext(), null, com.google.android.material.R.attr.materialButtonOutlinedStyle).apply {
                id = View.generateViewId()
                text = t
                textSize = 12f
                isAllCaps = false
                tag = i
                layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
            })
        }
        // La pestaña elegida va pintada (el estilo del tema no la diferencia lo suficiente)
        fun pintar() {
            for (i in 0 until grupo.childCount) {
                val b = grupo.getChildAt(i) as MaterialButton
                val elegido = b.id == grupo.checkedButtonId
                b.backgroundTintList = ColorStateList.valueOf(
                    ContextCompat.getColor(requireContext(), if (elegido) R.color.consora_teal_dark else android.R.color.transparent))
                b.setTextColor(ContextCompat.getColor(requireContext(), if (elegido) android.R.color.white else R.color.consora_navy))
            }
        }
        grupo.check(grupo.getChildAt(0).id)
        pintar()
        grupo.addOnButtonCheckedListener { g, idBoton, marcado ->
            if (!marcado) return@addOnButtonCheckedListener
            pintar()
            verEdificios = g.findViewById<View>(idBoton).tag == 1
            etBuscar.hint = if (verEdificios) "Buscar por nombre, barrio o ciudad" else getString(R.string.marketplace_buscar)
            if (verEdificios && edificios == null) cargarEdificios() else mostrar(etBuscar.text.toString())
        }
        return grupo
    }

    private fun cargarEdificios() {
        val usuario = (requireActivity() as MainActivity).usuario ?: return
        lista.removeAllViews()
        viewLifecycleOwner.lifecycleScope.launch {
            try {
                edificios = EdificioBusquedaRepository(requireContext()).listar(usuario.id)
                errorEdificios = null
            } catch (e: ApiConsora.ApiException) {
                errorEdificios = e.message
            }
            if (view != null) mostrar(etBuscar.text.toString())
        }
    }

    override fun onResume() {
        super.onResume()
        // Al volver de la ficha se actualiza (por ejemplo, después de postularse)
        if (verEdificios && edificios != null) cargarEdificios()
    }

    private fun mostrarEdificios(q: String) {
        lista.removeAllViews()
        val todos = edificios ?: return
        val filtrados = todos.filter {
            q.isEmpty() || it.nombre.contains(q, true) || it.zona.contains(q, true) || it.direccion.contains(q, true) || it.resumen.contains(q, true)
        }
        if (filtrados.isEmpty()) {
            lista.addEmptyState(R.drawable.ic_nav_marketplace,
                if (errorEdificios != null) "No se pudieron cargar los edificios" else "No hay edificios",
                errorEdificios ?: if (q.isEmpty()) "Por ahora ningún edificio está buscando administración." else "Ningún edificio coincide con la búsqueda.")
            return
        }
        filtrados.forEach { lista.addView(tarjetaEdificio(it)) }
    }

    private fun tarjetaEdificio(e: EdificioBusqueda): View {
        val ctx = requireContext()
        val dp = resources.displayMetrics.density
        fun texto(t: String, color: Int, sp: Float, bold: Boolean = false) = TextView(ctx).apply {
            text = t
            textSize = sp
            setTextColor(ContextCompat.getColor(ctx, color))
            if (bold) setTypeface(typeface, Typeface.BOLD)
            setPadding(0, (3 * dp).toInt(), 0, 0)
        }
        val cuerpo = LinearLayout(ctx).apply {
            orientation = LinearLayout.VERTICAL
            setPadding((16 * dp).toInt(), (14 * dp).toInt(), (16 * dp).toInt(), (14 * dp).toInt())
            addView(texto(e.nombre, R.color.consora_navy, 16f, bold = true))
            addView(texto("📍 ${e.zona} · ${e.unidades} unidades", R.color.consora_gray, 13f))
            addView(texto(e.resumen, R.color.consora_navy, 14f))
            val pie = buildString {
                append(if (e.postulaciones == 1) "1 postulación" else "${e.postulaciones} postulaciones")
                e.vence?.let { append(" · renovación, el contrato vence el ${Formatos.fecha(it)}") }
            }
            addView(texto(pie, R.color.consora_gray, 12f))
            if (e.misHonorarios != null) addView(texto("✓ Ya te postulaste", R.color.consora_teal_dark, 13f, bold = true))
        }
        return MaterialCardView(ctx, null, com.google.android.material.R.attr.materialCardViewOutlinedStyle).apply {
            radius = 20 * dp
            strokeColor = ContextCompat.getColor(ctx, R.color.consora_divider)
            layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT)
                .apply { bottomMargin = (12 * dp).toInt() }
            addView(cuerpo)
            setOnClickListener { (requireActivity() as MainActivity).showOverlay(EdificioBusquedaFragment.newInstance(e.id)) }
        }
    }

    private fun mostrar(busqueda: String) {
        val q = busqueda.trim()
        if (verEdificios) return mostrarEdificios(q)
        val filtrados = proveedores.filter {
            q.isEmpty() || it.nombre.contains(q, ignoreCase = true) || it.servicio?.contains(q, ignoreCase = true) == true
        }
        lista.removeAllViews()
        if (filtrados.isEmpty()) {
            lista.addEmptyState(
                R.drawable.ic_nav_marketplace,
                getString(R.string.marketplace_vacio_titulo),
                getString(if (q.isEmpty()) R.string.marketplace_vacio_mensaje else R.string.marketplace_sin_resultados),
            )
            return
        }
        filtrados.forEach { lista.addView(itemProveedor(lista, it)) }
    }

    private fun itemProveedor(parent: ViewGroup, p: Proveedor): View =
        layoutInflater.inflate(R.layout.item_proveedor, parent, false).apply {
            mostrarAvatar(viewLifecycleOwner.lifecycleScope, findViewById(R.id.tvAvatar), findViewById(R.id.ivAvatar), p.nombre, p.img)
            findViewById<TextView>(R.id.tvNombre).text = p.nombre
            setOnClickListener {
                (requireActivity() as MainActivity).showOverlay(ProveedorPerfilFragment.newInstance(p.id, p.nombre, p.img))
            }
            findViewById<TextView>(R.id.tvServicio).text = p.servicio ?: getString(R.string.marketplace_servicio_por_completar)
            // Sin calificaciones: estrella apagada y sin número
            findViewById<ImageView>(R.id.ivEstrella).imageTintList = ColorStateList.valueOf(
                requireContext().getColor(if (p.estrellas == null) R.color.consora_estrella_apagada else R.color.consora_estrella)
            )
            findViewById<TextView>(R.id.tvEstrellas).apply {
                text = p.estrellas?.let { String.format(Locale("es", "AR"), "%.1f", it) }
                visibility = if (p.estrellas == null) View.GONE else View.VISIBLE
            }
        }
}
