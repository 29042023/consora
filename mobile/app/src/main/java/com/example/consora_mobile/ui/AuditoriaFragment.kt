package com.example.consora_mobile.ui

import android.os.Bundle
import android.util.TypedValue
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.HorizontalScrollView
import android.widget.LinearLayout
import android.widget.TextView
import androidx.fragment.app.Fragment
import androidx.lifecycle.lifecycleScope
import com.example.consora_mobile.R
import com.example.consora_mobile.data.ApiConsora
import com.google.android.material.chip.Chip
import com.google.android.material.chip.ChipGroup
import kotlinx.coroutines.launch
import org.json.JSONObject
import java.time.LocalDateTime
import java.time.OffsetDateTime
import java.time.format.DateTimeFormatter

/**
 * Registro de auditoría (RF-34), solo para el administrador del sistema: el historial de todos los edificios,
 * las cuentas nuevas y las bajas de los últimos 30 días. Los datos salen del servidor (GET /api/auditoria/),
 * que vuelve a controlar el rol: con otra cuenta responde 403.
 */
class AuditoriaFragment : Fragment(), Recargable {

    override fun recargar() { if (view != null) cargar(1) }

    private val dp get() = resources.displayMetrics.density
    private var tipo: String? = null
    private var pagina = 1
    private lateinit var resumen: TextView
    private lateinit var lista: LinearLayout
    private lateinit var t: Tarjetas

    override fun onCreateView(inflater: LayoutInflater, container: ViewGroup?, savedInstanceState: Bundle?): View =
        inflateSection(inflater, container, getString(R.string.auditoria_titulo), getString(R.string.auditoria_subtitulo))

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        val content = view.findViewById<LinearLayout>(R.id.sectionContent)
        val chips = ChipGroup(requireContext()).apply { isSingleSelection = true; isSelectionRequired = true; isSingleLine = true }
        listOf(null to R.string.historial_todo, "historial" to R.string.auditoria_tipo_historial,
            "alta" to R.string.auditoria_tipo_alta, "baja" to R.string.auditoria_tipo_baja).forEach { (valor, texto) ->
            chips.addView(Chip(requireContext(), null, com.google.android.material.R.attr.chipStyle).apply {
                setText(texto)
                isCheckable = true
                isChecked = valor == tipo
                setOnClickListener { tipo = valor; cargar(1) }
            })
        }
        content.addView(HorizontalScrollView(requireContext()).apply { isHorizontalScrollBarEnabled = false; addView(chips) })
        resumen = TextView(requireContext()).apply {
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f)
            setTextColor(androidx.core.content.ContextCompat.getColor(context, R.color.consora_gray))
            setPadding((4 * dp).toInt(), (6 * dp).toInt(), 0, (6 * dp).toInt())
        }
        content.addView(resumen)
        lista = LinearLayout(requireContext()).apply { orientation = LinearLayout.VERTICAL }
        content.addView(lista)
        t = Tarjetas(requireContext(), lista)
        cargar(1)
    }

    /** Página 1 arma la lista de nuevo; las siguientes se agregan con «Ver más». */
    private fun cargar(nueva: Int) {
        if (!ApiConsora.conSesion(requireContext())) {
            lista.removeAllViews()
            lista.addEmptyState(R.drawable.ic_nav_auditoria, getString(R.string.auditoria_sin_servidor_titulo), getString(R.string.auditoria_sin_servidor))
            return
        }
        viewLifecycleOwner.lifecycleScope.launch {
            val d = try {
                ApiConsora.get(requireContext(), "/api/auditoria/?pagina=$nueva" + (tipo?.let { "&tipo=$it" } ?: ""))
            } catch (e: ApiConsora.ApiException) {
                lista.removeAllViews()
                lista.addEmptyState(R.drawable.ic_nav_auditoria, getString(R.string.auditoria_error_titulo), e.message.orEmpty())
                return@launch
            }
            if (view == null) return@launch
            pagina = d.optInt("pagina", 1)
            val r = d.optJSONObject("resumen") ?: JSONObject()
            resumen.text = getString(R.string.auditoria_resumen, r.optInt("historial"), r.optInt("alta"), r.optInt("baja"))
            if (nueva == 1) lista.removeAllViews() else lista.removeViewAt(lista.childCount - 1)
            val eventos = d.optJSONArray("eventos")
            if (nueva == 1 && (eventos == null || eventos.length() == 0)) {
                lista.addEmptyState(R.drawable.ic_nav_auditoria, getString(R.string.historial_vacio_titulo), getString(R.string.auditoria_vacio))
                return@launch
            }
            t.tarjeta().apply {
                for (i in 0 until (eventos?.length() ?: 0)) addView(fila(eventos!!.getJSONObject(i), i > 0))
            }
            // «Ver más» si hay más páginas (siempre es el último elemento de la lista)
            lista.addView(if (pagina < d.optInt("paginas", 1)) t.boton(R.string.auditoria_ver_mas, outlined = true) { cargar(pagina + 1) }
                else View(requireContext()))
        }
    }

    private fun fila(e: JSONObject, separador: Boolean) = LinearLayout(requireContext()).apply {
        orientation = LinearLayout.HORIZONTAL
        setPadding(0, ((if (separador) 10 else 0) * dp).toInt(), 0, (4 * dp).toInt())
        addView(TextView(requireContext()).apply {
            text = when (e.optString("tipo")) { "alta" -> "👤"; "baja" -> "🗄️"; else -> "🕘" }
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 20f)
            setPadding(0, 0, (12 * dp).toInt(), 0)
        })
        addView(LinearLayout(requireContext()).apply {
            orientation = LinearLayout.VERTICAL
            layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
            addView(t.texto(e.optString("titulo"), R.color.consora_navy, bold = true))
            addView(t.texto(listOfNotNull(
                e.optString("tipo_texto"),
                momento(e.optString("momento")),
                e.optString("edificio").ifBlank { null },
                e.optString("detalle").ifBlank { null },
                e.optString("usuario").takeIf { it.isNotBlank() && e.optString("tipo") == "historial" },
            ).joinToString(" · "), R.color.consora_gray, sp = 12f))
        })
    }

    /** «2026-12-14T15:48-03:00» → «14/12/2026 15:48». */
    private fun momento(iso: String): String = try {
        OffsetDateTime.parse(iso).format(FORMATO)
    } catch (e: Exception) {
        try { LocalDateTime.parse(iso).format(FORMATO) } catch (e2: Exception) { iso }
    }

    companion object {
        private val FORMATO = DateTimeFormatter.ofPattern("dd/MM/yyyy HH:mm")
    }
}
