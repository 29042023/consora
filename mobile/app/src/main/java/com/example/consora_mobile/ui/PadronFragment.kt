package com.example.consora_mobile.ui

import android.graphics.Typeface
import android.os.Bundle
import android.text.InputType
import android.util.TypedValue
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AlertDialog
import androidx.core.content.ContextCompat
import androidx.fragment.app.Fragment
import androidx.lifecycle.lifecycleScope
import com.example.consora_mobile.R
import com.example.consora_mobile.data.ApiConsora
import com.example.consora_mobile.data.ConsoraDatabase
import com.example.consora_mobile.data.IdsServidor
import com.google.android.material.button.MaterialButton
import com.google.android.material.card.MaterialCardView
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import com.google.android.material.textfield.TextInputEditText
import com.google.android.material.textfield.TextInputLayout
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject

/**
 * Propietarios y residentes de un edificio (el padrón de la web): cada unidad con su coeficiente y quién vive.
 * La administración del edificio invita al propietario de una unidad libre o pide el cambio de propietario,
 * que primero confirma por mail el propietario actual.
 */
class PadronFragment : Fragment(), Recargable {

    override fun recargar() { if (view != null) cargar() }

    private val dp get() = resources.displayMetrics.density
    private lateinit var content: LinearLayout
    private var idServidor = 0L

    override fun onCreateView(inflater: LayoutInflater, container: ViewGroup?, savedInstanceState: Bundle?): View =
        inflateSection(inflater, container, "Propietarios y residentes", requireArguments().getString(ARG_NOMBRE).orEmpty())

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        content = view.findViewById(R.id.sectionContent)
        cargar()
    }

    private fun cargar() {
        content.removeAllViews()
        tarjeta().addView(texto("Cargando…", R.color.consora_gray))
        viewLifecycleOwner.lifecycleScope.launch {
            if (!ApiConsora.conSesion(requireContext())) {
                val filas = padronLocal(requireArguments().getLong(ARG_ID))
                if (isAdded) mostrarLocal(filas)
                return@launch
            }
            try {
                idServidor = IdsServidor.consorcioServidor(requireContext(), requireArguments().getLong(ARG_ID))
                val d = ApiConsora.get(requireContext(), "/api/expensas/administracion/?consorcio=$idServidor")
                if (isAdded) mostrar(d.optJSONObject("padron") ?: JSONObject())
            } catch (e: ApiConsora.ApiException) {
                if (!isAdded) return@launch
                content.removeAllViews()
                tarjeta().addView(texto(e.message ?: "No se pudo cargar el padrón.", R.color.consora_gray))
            }
        }
    }

    // ---------- Con servidor ----------

    private fun mostrar(padron: JSONObject) {
        content.removeAllViews()
        val editable = padron.optBoolean("puede_editar")
        val unidades = padron.optJSONArray("unidades")
        if (unidades == null || unidades.length() == 0) {
            tarjeta().addView(texto("El edificio todavía no tiene unidades cargadas.", R.color.consora_gray))
            return
        }
        val ocupadas = (0 until unidades.length()).count { (unidades.getJSONObject(it).optJSONArray("ocupantes")?.length() ?: 0) > 0 }
        content.addView(texto("$ocupadas de ${unidades.length()} unidades con propietario registrado.", R.color.consora_gray, sp = 13f)
            .apply { setPadding(0, 0, 0, (10 * dp).toInt()) })
        for (i in 0 until unidades.length()) unidad(unidades.getJSONObject(i), editable)
    }

    private fun unidad(u: JSONObject, editable: Boolean) {
        val id = u.getLong("id")
        val nombre = u.optString("nombre")
        val ocupantes = u.optJSONArray("ocupantes")?.let { a -> (0 until a.length()).map { a.getString(it) } }.orEmpty()
        tarjeta("Unidad $nombre").apply {
            addView(texto("${u.optString("tipo")} · coeficiente ${u.optString("coeficiente")} %", R.color.consora_gray, sp = 13f).margen(2))
            if (ocupantes.isEmpty()) addView(texto("Sin propietario registrado", R.color.consora_pendiente, bold = true, sp = 13f).margen(8))
            else ocupantes.forEach { addView(texto("👤  $it", R.color.consora_navy, bold = true).margen(8)) }

            u.optJSONObject("invitacion")?.let { inv ->
                addView(texto(
                    if (inv.optBoolean("vencida")) "La invitación a ${inv.optString("mail")} venció el ${inv.optString("vence")}."
                    else "Invitación enviada a ${inv.optString("mail")} (vence el ${inv.optString("vence")}).",
                    if (inv.optBoolean("vencida")) R.color.consora_error else R.color.consora_pendiente, sp = 13f,
                ).margen(6))
            }
            val cambio = u.optJSONObject("cambio")
            cambio?.let { c ->
                addView(texto(when {
                    c.optString("estado") == "rechazado" ->
                        "El propietario rechazó el cambio a ${c.optString("mail")} (${c.optString("fecha")})."
                    c.optBoolean("vencido") -> "Venció el pedido de cambio a ${c.optString("mail")}."
                    else -> "Cambio de propietario a ${c.optString("mail")}: esperando que confirme el propietario actual (vence el ${c.optString("vence")})."
                }, if (c.optString("estado") == "rechazado" || c.optBoolean("vencido")) R.color.consora_error else R.color.consora_pendiente,
                    sp = 13f).margen(6))
            }

            if (!editable) return@apply
            if (ocupantes.isEmpty()) {
                val reenviar = u.optJSONObject("invitacion") != null
                addView(boton(if (reenviar) "Reenviar invitación" else "Invitar propietario", outlined = reenviar) {
                    pedirMail("Invitar propietario · Unidad $nombre",
                        "Le mandamos un enlace para que cree su cuenta en esta unidad.", "Mandar el enlace",
                        u.optJSONObject("invitacion")?.optString("mail")) { mail ->
                        enviar(JSONObject().put("accion", "invitar").put("unidad", id).put("mail", mail))
                    }
                })
            } else {
                val pendiente = cambio?.optString("estado") == "pendiente"
                addView(boton(if (pendiente) "Reenviar pedido de cambio" else "Cambiar propietario", outlined = true) {
                    pedirMail("Cambiar propietario · Unidad $nombre",
                        "Primero le mandamos un mail al propietario actual para que confirme el cambio. Si confirma, " +
                            "le llega la invitación al nuevo propietario.", "Pedir confirmación",
                        if (pendiente) cambio?.optString("mail") else null) { mail ->
                        enviar(JSONObject().put("accion", "cambiar_propietario").put("unidad", id).put("mail", mail))
                    }
                })
                if (pendiente) addView(boton("Cancelar pedido", outlined = true) {
                    enviar(JSONObject().put("accion", "cancelar_cambio_propietario").put("unidad", id))
                })
            }
        }
    }

    private fun pedirMail(titulo: String, explicacion: String, accion: String, inicial: String?, listo: (String) -> Unit) {
        val ctx = requireContext()
        val campo = TextInputLayout(ctx).apply {
            hint = "Email del propietario"
            addView(TextInputEditText(context).apply {
                inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_EMAIL_ADDRESS
                isSingleLine = true
                setText(inicial.orEmpty())
            })
        }
        val cuerpo = LinearLayout(ctx).apply {
            orientation = LinearLayout.VERTICAL
            setPadding((24 * dp).toInt(), (4 * dp).toInt(), (24 * dp).toInt(), 0)
            addView(texto(explicacion, R.color.consora_gray, sp = 13f).apply { setPadding(0, 0, 0, (10 * dp).toInt()) })
            addView(campo)
        }
        val dialogo = MaterialAlertDialogBuilder(ctx)
            .setTitle(titulo)
            .setView(cuerpo)
            .setNegativeButton("Cancelar", null)
            .setPositiveButton(accion, null)
            .show()
        dialogo.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener {
            val mail = campo.editText?.text.toString().trim().lowercase()
            if (!android.util.Patterns.EMAIL_ADDRESS.matcher(mail).matches()) {
                campo.error = "Escribí un email válido."
                return@setOnClickListener
            }
            dialogo.dismiss()
            listo(mail)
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

    // ---------- Sin conexión (base del teléfono) ----------

    private class FilaLocal(val unidad: String, val nombre: String, val mail: String)

    private suspend fun padronLocal(idConsorcio: Long): List<FilaLocal> = withContext(Dispatchers.IO) {
        if (idConsorcio <= 0) return@withContext emptyList()
        ConsoraDatabase.get(requireContext()).readableDatabase.rawQuery(
            """SELECT IFNULL(pc.unidad, ''), u.name_surname, u.mail FROM propietario_consorcio pc
               JOIN user u ON u.id_user = pc.id_user WHERE pc.id_consorcio = ? ORDER BY pc.unidad""",
            arrayOf(idConsorcio.toString()),
        ).use { c -> buildList { while (c.moveToNext()) add(FilaLocal(c.getString(0), c.getString(1), c.getString(2))) } }
    }

    private fun mostrarLocal(filas: List<FilaLocal>) {
        content.removeAllViews()
        if (filas.isEmpty()) {
            tarjeta().addView(texto("Todavía no hay propietarios ni residentes registrados en este edificio.", R.color.consora_gray))
        }
        filas.forEach { f ->
            tarjeta(if (f.unidad.isBlank()) "Unidad sin indicar" else "Unidad ${f.unidad}").apply {
                addView(texto("👤  ${f.nombre}", R.color.consora_navy, bold = true).margen(6))
                addView(texto(f.mail, R.color.consora_gray, sp = 13f).margen(2))
            }
        }
        content.addView(texto("Para invitar propietarios o pedir un cambio de propietario, conectá la app con el servidor de CONSORA.",
            R.color.consora_gray, sp = 13f).apply { setPadding(0, (4 * dp).toInt(), 0, 0) })
    }

    // ---------- Vistas ----------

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
                .apply { topMargin = (8 * dp).toInt() }
            setOnClickListener { accion() }
        }

    companion object {
        private const val ARG_ID = "consorcio_id"
        private const val ARG_NOMBRE = "consorcio_nombre"

        fun newInstance(consorcioId: Long, nombre: String) = PadronFragment().apply {
            arguments = Bundle().apply {
                putLong(ARG_ID, consorcioId)
                putString(ARG_NOMBRE, nombre)
            }
        }
    }
}
