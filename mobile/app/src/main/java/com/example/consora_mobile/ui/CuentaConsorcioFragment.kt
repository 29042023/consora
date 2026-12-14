package com.example.consora_mobile.ui

import android.graphics.Typeface
import android.os.Bundle
import android.text.InputType
import android.util.TypedValue
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.core.content.ContextCompat
import androidx.fragment.app.Fragment
import androidx.lifecycle.lifecycleScope
import com.example.consora_mobile.MainActivity
import com.example.consora_mobile.R
import com.example.consora_mobile.data.ApiConsora
import com.example.consora_mobile.data.IdsServidor
import com.google.android.material.button.MaterialButton
import com.google.android.material.card.MaterialCardView
import kotlinx.coroutines.launch
import org.json.JSONObject

/**
 * Cuenta del consorcio donde los propietarios pagan las expensas (igual que en Expensas de la web).
 * Si el edificio ya tiene cuenta, el cambio no es inmediato: se abre una votación y se aplica solo
 * si votan "Sí" todos los propietarios, para evitar que se cambie por una cuenta propia.
 */
class CuentaConsorcioFragment : Fragment(), Recargable {

    // Sincronización en vivo: MainActivity la llama cuando hay cambios en el servidor
    override fun recargar() { if (view != null) cargar() }

    private val main get() = requireActivity() as MainActivity
    private val dp get() = resources.displayMetrics.density
    private lateinit var content: LinearLayout
    private var idServidor = 0L

    override fun onCreateView(inflater: LayoutInflater, container: ViewGroup?, savedInstanceState: Bundle?): View =
        inflateSection(inflater, container, "Cuenta del consorcio", requireArguments().getString(ARG_NOMBRE).orEmpty())

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        content = view.findViewById(R.id.sectionContent)
        cargar()
    }

    private fun cargar() {
        content.removeAllViews()
        if (!ApiConsora.conSesion(requireContext())) {
            tarjeta().addView(texto("Esta sección necesita la conexión con el servidor de CONSORA. Iniciá sesión con la app conectada.", R.color.consora_gray))
            return
        }
        tarjeta().addView(texto("Cargando…", R.color.consora_gray))
        viewLifecycleOwner.lifecycleScope.launch {
            try {
                idServidor = IdsServidor.consorcioServidor(requireContext(), requireArguments().getLong(ARG_ID))
                val d = ApiConsora.get(requireContext(), "/api/expensas/administracion/?consorcio=$idServidor")
                if (!isAdded) return@launch
                mostrar(d)
            } catch (e: ApiConsora.ApiException) {
                if (!isAdded) return@launch
                content.removeAllViews()
                tarjeta().addView(texto(e.message ?: "No se pudo cargar la cuenta.", R.color.consora_gray))
            }
        }
    }

    private fun mostrar(d: JSONObject) {
        content.removeAllViews()
        val cuenta = d.optJSONObject("cuenta")
        val editable = d.optBoolean("cuenta_editable")
        val cambio = d.optJSONObject("cambio_cuenta")
        val enVotacion = cambio?.optString("estado") == "votacion"

        tarjeta("Cuenta actual").apply {
            addView(texto("Los propietarios pagan la expensa a esta cuenta, por transferencia desde su banco o desde Mercado Pago. " +
                "La plata no pasa por CONSORA.", R.color.consora_gray, sp = 13f).margen(4))
            if (cuenta == null) addView(texto("El edificio no tiene cuenta cargada: los propietarios no pueden pagar por transferencia.",
                R.color.consora_error, bold = true, sp = 13f).margen(8))
            else datosCuenta(this, cuenta)
        }

        cambio?.let { c ->
            tarjeta(if (enVotacion) "Cambio en votación" else "Último pedido de cambio").apply {
                val nueva = c.getJSONObject("cuenta_nueva")
                addView(texto("Cuenta nueva", R.color.consora_navy, bold = true, sp = 13f).margen(4))
                datosCuenta(this, nueva)
                val total = c.optInt("propietarios")
                if (enVotacion) {
                    val cierra = c.optJSONObject("votacion")?.optString("cierra").orEmpty().take(10)
                    addView(texto("Van ${c.optInt("votos_si")} de $total votos «Sí». Cierra el ${Formatos.fecha(cierra)}. " +
                        "Se cambia solo si votan «Sí» todos los propietarios.", R.color.consora_navy, sp = 13f).margen(8))
                    c.optJSONObject("votacion")?.optLong("id")?.let { idVotacion ->
                        addView(boton("Ver la votación", outlined = true) {
                            main.showOverlay(VotacionDetalleFragment.newInstance(-idVotacion))
                        })
                    }
                    if (editable) addView(boton("Cancelar pedido", outlined = true) { enviar(JSONObject().put("accion", "cancelar_cambio_cuenta")) })
                } else {
                    addView(texto(if (c.optString("estado") == "aprobado") "Los $total propietarios aprobaron el cambio."
                        else "No se aprobó el cambio: la cuenta sigue igual.", R.color.consora_navy, bold = true, sp = 13f).margen(8))
                }
            }
        }

        if (editable && !enVotacion) formulario(cuenta)
    }

    private fun formulario(cuenta: JSONObject?) {
        tarjeta(if (cuenta == null) "Cargar la cuenta" else "Pedir cambio de cuenta").apply {
            val banco = campo("Banco o billetera")
            val titular = campo("Titular de la cuenta")
            val cuit = campo("CUIT del consorcio", numero = true)
            val cbu = campo("CBU o CVU (22 números)", numero = true)
            val alias = campo("Alias (opcional)")
            val motivo = campo("Motivo del cambio")
            listOf(banco, titular, cuit, cbu, alias).forEach { addView(it) }
            if (cuenta != null) {
                addView(motivo)
                addView(texto("Para evitar estafas, el cambio no es inmediato: se abre una votación y la cuenta se cambia solo si " +
                    "votan «Sí» todos los propietarios.", R.color.consora_pendiente, bold = true, sp = 13f).margen(8))
            }
            addView(boton(if (cuenta == null) "Guardar cuenta" else "Enviar a votación") {
                if (!Obligatorios.completos(this)) return@boton
                enviar(JSONObject().put("accion", "cuenta").put("banco", banco.text.toString()).put("titular", titular.text.toString())
                    .put("cuit", cuit.text.toString()).put("cbu", cbu.text.toString()).put("alias", alias.text.toString())
                    .put("motivo", motivo.text.toString()))
            })
        }
    }

    private fun enviar(datos: JSONObject) {
        viewLifecycleOwner.lifecycleScope.launch {
            try {
                val r = ApiConsora.post(requireContext(), "/api/expensas/administracion/", datos.put("consorcio", idServidor))
                if (!isAdded) return@launch
                Toast.makeText(requireContext(), r.optString("mensaje", "Listo."), Toast.LENGTH_LONG).show()
                cargar()
            } catch (e: ApiConsora.ApiException) {
                if (isAdded) Toast.makeText(requireContext(), e.message ?: "No se pudo guardar.", Toast.LENGTH_LONG).show()
            }
        }
    }

    // ---------- Vistas ----------

    private fun datosCuenta(contenedor: LinearLayout, c: JSONObject) {
        contenedor.addView(fila("Banco", c.optString("banco")))
        contenedor.addView(fila("Titular", c.optString("titular")))
        contenedor.addView(fila("CUIT", c.optString("cuit")))
        contenedor.addView(fila("CBU/CVU", c.optString("cbu")))
        if (!c.isNull("alias") && c.optString("alias").isNotBlank()) contenedor.addView(fila("Alias", c.optString("alias")))
    }

    private fun fila(etiqueta: String, valor: String) = LinearLayout(requireContext()).apply {
        orientation = LinearLayout.HORIZONTAL
        setPadding(0, (5 * dp).toInt(), 0, (5 * dp).toInt())
        addView(texto(etiqueta, R.color.consora_gray, sp = 13f).apply {
            layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 0.35f)
        })
        addView(texto(valor, R.color.consora_navy, bold = true, sp = 13f).apply {
            layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 0.65f)
            textAlignment = View.TEXT_ALIGNMENT_VIEW_END
        })
    }

    private fun campo(pista: String, numero: Boolean = false) = EditText(requireContext()).apply {
        hint = pista
        inputType = if (numero) InputType.TYPE_CLASS_NUMBER else InputType.TYPE_CLASS_TEXT
        layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT)
            .apply { topMargin = (4 * dp).toInt() }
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

    private fun boton(texto: String, outlined: Boolean = false, accion: () -> Unit) =
        MaterialButton(requireContext(), null,
            if (outlined) com.google.android.material.R.attr.materialButtonOutlinedStyle else com.google.android.material.R.attr.materialButtonStyle,
        ).apply {
            text = texto
            layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT)
                .apply { topMargin = (6 * dp).toInt() }
            setOnClickListener { accion() }
        }

    companion object {
        private const val ARG_ID = "consorcio_id"
        private const val ARG_NOMBRE = "consorcio_nombre"

        fun newInstance(consorcioId: Long, nombre: String) = CuentaConsorcioFragment().apply {
            arguments = Bundle().apply {
                putLong(ARG_ID, consorcioId)
                putString(ARG_NOMBRE, nombre)
            }
        }
    }
}
