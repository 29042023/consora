package com.example.consora_mobile.ui

import android.content.Intent
import android.graphics.Typeface
import android.net.Uri
import android.os.Bundle
import android.text.InputType
import android.util.TypedValue
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.content.ContextCompat
import androidx.fragment.app.Fragment
import androidx.lifecycle.lifecycleScope
import com.example.consora_mobile.MainActivity
import com.example.consora_mobile.R
import com.example.consora_mobile.data.ApiConsora
import com.example.consora_mobile.data.Archivos
import com.example.consora_mobile.data.EdificioBusqueda
import com.example.consora_mobile.data.EdificioBusquedaRepository
import com.google.android.material.button.MaterialButton
import com.google.android.material.card.MaterialCardView
import com.google.android.material.textfield.TextInputEditText
import com.google.android.material.textfield.TextInputLayout
import kotlinx.coroutines.launch

/** Ficha de un edificio que busca administración, con el formulario para postularse (honorarios y propuesta en PDF). */
class EdificioBusquedaFragment : Fragment() {

    private val dp get() = resources.displayMetrics.density
    private val usuario get() = (requireActivity() as MainActivity).usuario
    private lateinit var content: LinearLayout
    private var pdf: Pair<String, Uri>? = null
    private var tvPdf: TextView? = null

    private val elegirPdf = registerForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri == null) return@registerForActivityResult
        Archivos.validar(requireContext(), uri, soloPdf = true)?.let {
            Toast.makeText(requireContext(), it, Toast.LENGTH_LONG).show()
            return@registerForActivityResult
        }
        pdf = Archivos.nombre(requireContext(), uri) to uri
        tvPdf?.text = "📄  ${pdf!!.first}"
    }

    override fun onCreateView(inflater: LayoutInflater, container: ViewGroup?, savedInstanceState: Bundle?): View =
        inflateSection(inflater, container, "Edificio que busca administración", "Marketplace")

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        content = view.findViewById(R.id.sectionContent)
        cargar()
    }

    private fun cargar() {
        val u = usuario ?: return
        content.removeAllViews()
        tarjeta().addView(texto("Cargando…", R.color.consora_gray))
        viewLifecycleOwner.lifecycleScope.launch {
            try {
                val e = EdificioBusquedaRepository(requireContext()).detalle(requireArguments().getLong(ARG_ID), u.id)
                if (isAdded) mostrar(e)
            } catch (ex: ApiConsora.ApiException) {
                if (!isAdded) return@launch
                content.removeAllViews()
                tarjeta().addView(texto(ex.message ?: "No se pudo cargar el edificio.", R.color.consora_gray))
            }
        }
    }

    private fun mostrar(e: EdificioBusqueda) {
        content.removeAllViews()
        tarjeta(e.nombre).apply {
            addView(texto("📍 ${e.direccion}", R.color.consora_gray, sp = 13f).margen(2))
            addView(texto(e.resumen, R.color.consora_navy, bold = true).margen(10))
            if (e.descripcion.isNotBlank()) addView(texto(e.descripcion, R.color.consora_navy, sp = 13f).margen(6))
            val datos = listOfNotNull(
                "${e.unidades} unidades",
                e.pisos?.let { "$it pisos" },
                e.antiguedad?.let { if (it <= 1) "a estrenar" else "$it años" },
            ).joinToString(" · ")
            addView(texto(datos, R.color.consora_gray, sp = 13f).margen(10))
            if (e.amenities.isNotEmpty()) addView(texto("Amenities: ${e.amenities.joinToString(", ")}", R.color.consora_gray, sp = 13f).margen(4))
            if (e.contacto.isNotBlank()) addView(texto("Publica: ${e.contacto}", R.color.consora_gray, sp = 13f).margen(4))
            addView(texto(if (e.postulaciones == 1) "1 administración se postuló" else "${e.postulaciones} administraciones se postularon",
                R.color.consora_gray, sp = 13f).margen(4))
            e.vence?.let {
                addView(texto("Renovación: el contrato actual vence el ${Formatos.fecha(it)}.", R.color.consora_pendiente, bold = true, sp = 13f).margen(8))
            }
            addView(boton("Ver en el mapa", outlined = true) {
                val mapa = Uri.parse("geo:0,0?q=" + Uri.encode(e.direccion))
                try {
                    startActivity(Intent(Intent.ACTION_VIEW, mapa))
                } catch (ex: android.content.ActivityNotFoundException) {
                    startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("https://www.google.com/maps/search/?api=1&query=" + Uri.encode(e.direccion))))
                }
            })
        }

        if (e.aviso != null) {
            tarjeta().addView(texto(e.aviso, R.color.consora_error, bold = true, sp = 13f))
            return
        }
        if (!e.puedoPostularme || usuario?.esAdmin != true) return
        formulario(e)
    }

    private fun formulario(e: EdificioBusqueda) {
        val yaPostulado = e.misHonorarios != null
        tarjeta(if (yaPostulado) "Tu propuesta" else "Postularme").apply {
            addView(texto(
                if (yaPostulado) "Ya mandaste tu propuesta. Podés actualizarla: la nueva reemplaza a la anterior."
                else "Los propietarios van a ver tus honorarios y tu propuesta, y votan a qué administración eligen.",
                if (yaPostulado) R.color.consora_teal_dark else R.color.consora_gray, bold = yaPostulado, sp = 13f,
            ).margen(4))
            val honorarios = campo("Honorarios mensuales ($)", InputType.TYPE_CLASS_NUMBER, e.misHonorarios?.substringBefore('.'))
            val mensaje = campo("Mensaje para los propietarios (opcional)", InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE, e.miMensaje)
                .apply { editText?.minLines = 3 }
            addView(honorarios)
            addView(mensaje)
            tvPdf = texto(pdf?.let { "📄  ${it.first}" } ?: "Ningún PDF elegido", R.color.consora_gray, sp = 13f).margen(10)
            addView(tvPdf)
            addView(boton(if (yaPostulado) "Elegir el PDF nuevo" else "Elegir la propuesta (PDF)", outlined = true) {
                elegirPdf.launch(arrayOf("application/pdf"))
            })
            addView(boton(if (yaPostulado) "Actualizar propuesta" else "Enviar propuesta") {
                val u = usuario ?: return@boton
                it.isEnabled = false
                viewLifecycleOwner.lifecycleScope.launch {
                    try {
                        val r = EdificioBusquedaRepository(requireContext()).postular(
                            e.id, u.id, honorarios.editText?.text.toString(), mensaje.editText?.text.toString(), pdf,
                        )
                        if (!isAdded) return@launch
                        Toast.makeText(requireContext(), r, Toast.LENGTH_LONG).show()
                        pdf = null
                        cargar()
                    } catch (ex: ApiConsora.ApiException) {
                        if (!isAdded) return@launch
                        it.isEnabled = true
                        Toast.makeText(requireContext(), ex.message ?: "No se pudo enviar la propuesta.", Toast.LENGTH_LONG).show()
                    }
                }
            })
        }
    }

    // ---------- Vistas ----------

    private fun campo(pista: String, tipo: Int, inicial: String?) = TextInputLayout(requireContext()).apply {
        hint = pista
        layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT)
            .apply { topMargin = (10 * dp).toInt() }
        addView(TextInputEditText(context).apply {
            inputType = tipo
            setText(inicial.orEmpty())
        })
    }

    private fun tarjeta(titulo: String? = null): LinearLayout {
        val cuerpo = LinearLayout(requireContext()).apply {
            orientation = LinearLayout.VERTICAL
            setPadding((16 * dp).toInt(), (14 * dp).toInt(), (16 * dp).toInt(), (14 * dp).toInt())
            if (titulo != null) addView(TextView(context, null, 0, R.style.ConsoraCardTitle).apply { text = titulo })
        }
        content.addView(MaterialCardView(requireContext(), null, com.google.android.material.R.attr.materialCardViewOutlinedStyle).apply {
            radius = 20 * dp
            strokeColor = ContextCompat.getColor(context, R.color.consora_divider)
            layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT)
                .apply { bottomMargin = (12 * dp).toInt() }
            addView(cuerpo)
        })
        return cuerpo
    }

    private fun texto(t: String, color: Int, bold: Boolean = false, sp: Float = 14f) = TextView(requireContext()).apply {
        text = t
        setTextSize(TypedValue.COMPLEX_UNIT_SP, sp)
        setTextColor(ContextCompat.getColor(context, color))
        if (bold) setTypeface(typeface, Typeface.BOLD)
    }

    private fun TextView.margen(top: Int) = apply {
        layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT)
            .apply { topMargin = (top * dp).toInt() }
    }

    private fun boton(texto: String, outlined: Boolean = false, accion: (View) -> Unit) =
        MaterialButton(requireContext(), null,
            if (outlined) com.google.android.material.R.attr.materialButtonOutlinedStyle else com.google.android.material.R.attr.materialButtonStyle,
        ).apply {
            text = texto
            layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT)
                .apply { topMargin = (8 * dp).toInt() }
            setOnClickListener { accion(it) }
        }

    companion object {
        private const val ARG_ID = "id_busqueda"

        fun newInstance(id: Long) = EdificioBusquedaFragment().apply {
            arguments = Bundle().apply { putLong(ARG_ID, id) }
        }
    }
}
