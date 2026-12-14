package com.example.consora_mobile.ui

import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.util.TypedValue
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.core.content.ContextCompat
import androidx.fragment.app.Fragment
import androidx.lifecycle.lifecycleScope
import com.example.consora_mobile.R
import com.example.consora_mobile.data.ApiConsora
import com.example.consora_mobile.data.Archivos
import com.google.android.material.chip.Chip
import com.google.android.material.chip.ChipGroup
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import com.google.android.material.textfield.TextInputEditText
import com.google.android.material.textfield.TextInputLayout
import kotlinx.coroutines.launch
import org.json.JSONArray
import org.json.JSONObject

/**
 * Solicitudes de alta para el administrador del sistema (igual que /app/solicitudes en la web):
 * administraciones que se registraron con su matrícula, proveedores y edificios que pidieron sus vecinos.
 * Se aprueban o rechazan con motivo; los correos los manda el servidor.
 */
class SolicitudesFragment : Fragment(), Recargable {

    // Sincronización en vivo: MainActivity la llama cuando hay cambios en el servidor
    override fun recargar() { if (view != null) cargar() }

    private val dp get() = resources.displayMetrics.density
    private lateinit var lista: LinearLayout
    private lateinit var chips: ChipGroup
    private var tipo = "administraciones"
    private var administraciones = listOf<JSONObject>()
    private var edificios = listOf<JSONObject>()
    private var proveedores = listOf<JSONObject>()
    private var adminsDisponibles = listOf<JSONObject>()

    override fun onCreateView(inflater: LayoutInflater, container: ViewGroup?, savedInstanceState: Bundle?): View =
        inflateSection(inflater, container, "Solicitudes de alta", "Verificá los datos antes de crear las cuentas")

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        val content = view.findViewById<LinearLayout>(R.id.sectionContent)
        chips = ChipGroup(requireContext()).apply { isSingleSelection = true; isSelectionRequired = true }
        content.addView(chips)
        lista = LinearLayout(requireContext()).apply { orientation = LinearLayout.VERTICAL }
        content.addView(lista)
        if (!ApiConsora.conSesion(requireContext())) {
            lista.addEmptyState(R.drawable.ic_nav_consorcios, "Sin conexión con el servidor",
                "Las solicitudes de alta se revisan con la sesión iniciada en el servidor de CONSORA.")
            return
        }
        cargar()
    }

    private fun cargar() {
        viewLifecycleOwner.lifecycleScope.launch {
            try {
                val a = ApiConsora.get(requireContext(), "/api/solicitudes/")
                val e = ApiConsora.get(requireContext(), "/api/solicitudes/edificios/")
                val p = ApiConsora.get(requireContext(), "/api/solicitudes/proveedores/")
                proveedores = objetos(p.optJSONArray("solicitudes")).filter { it.optString("estado") == "pendiente" }
                administraciones = objetos(a.optJSONArray("solicitudes")).filter { it.optString("estado") == "pendiente" }
                edificios = objetos(e.optJSONArray("solicitudes")).filter { it.optString("estado") == "pendiente" }
                adminsDisponibles = objetos(e.optJSONArray("administraciones"))
                if (view != null) mostrar()
            } catch (err: ApiConsora.ApiException) {
                Toast.makeText(requireContext(), err.message, Toast.LENGTH_LONG).show()
            }
        }
    }

    private fun mostrar() {
        chips.removeAllViews()
        listOf("administraciones" to "Administraciones (${administraciones.size})", "proveedores" to "Proveedores (${proveedores.size})",
            "edificios" to "Edificios (${edificios.size})").forEach { (clave, texto) ->
            chips.addView(Chip(requireContext(), null, com.google.android.material.R.attr.chipStyle).apply {
                text = texto
                isCheckable = true
                isChecked = clave == tipo
                setOnClickListener { tipo = clave; mostrar() }
            })
        }
        lista.removeAllViews()
        val t = Tarjetas(requireContext(), lista)
        val pendientes = when (tipo) { "administraciones" -> administraciones; "proveedores" -> proveedores; else -> edificios }
        if (pendientes.isEmpty()) {
            lista.addEmptyState(R.drawable.ic_nav_consorcios, "No hay solicitudes para revisar", "Cuando llegue una nueva te avisamos.")
            return
        }
        pendientes.forEach { s ->
            when (tipo) { "administraciones" -> tarjetaAdministracion(t, s); "proveedores" -> tarjetaProveedor(t, s); else -> tarjetaEdificio(t, s) }
        }
    }

    private fun tarjetaAdministracion(t: Tarjetas, s: JSONObject) {
        t.tarjeta().apply {
            addView(t.texto(s.getString("nombre"), R.color.consora_navy, bold = true, sp = 17f))
            addView(t.texto("Enviada el ${Formatos.fecha(s.getString("creada_en").take(10))}", R.color.consora_gray, sp = 12f))
            addView(t.fila("Email", s.optString("mail")))
            addView(t.fila("DNI", s.optString("dni")))
            addView(t.fila("Teléfono", s.optString("telefono")))
            addView(t.fila("Matrícula", s.optString("matricula")))
            addView(t.texto("Otorgada por ${s.optString("ente_otorgante")}", R.color.consora_gray, sp = 13f))
            s.optString("certificado").takeIf { it.isNotBlank() && it != "null" }?.let { cert ->
                addView(t.texto("📎  Ver certificado", R.color.consora_teal, bold = true).apply {
                    setPadding(0, px(8), 0, px(4))
                    setOnClickListener { viewLifecycleOwner.lifecycleScope.launch { Archivos.abrir(requireContext(), cert, "Certificado") } }
                })
            }
            addView(botones(
                aprobar = { revisar("/api/solicitudes/${s.getInt("id")}/", JSONObject().put("accion", "aprobar")) },
                rechazar = { pedirMotivo(s.getString("nombre")) { m -> revisar("/api/solicitudes/${s.getInt("id")}/", JSONObject().put("accion", "rechazar").put("motivo", m)) } },
            ))
        }
    }

    /** Al aprobar un proveedor se crean su cuenta y su perfil del Marketplace. */
    private fun tarjetaProveedor(t: Tarjetas, s: JSONObject) {
        t.tarjeta().apply {
            addView(t.texto(s.getString("nombre"), R.color.consora_navy, bold = true, sp = 17f))
            addView(t.texto("${s.optString("servicio")} · enviada el ${Formatos.fecha(s.getString("creada_en").take(10))}", R.color.consora_gray, sp = 12f))
            addView(t.fila("Email", s.optString("mail")))
            addView(t.fila("DNI o CUIT", s.optString("dni")))
            addView(t.fila("Teléfono", s.optString("telefono")))
            addView(t.fila("Zona", s.optString("zona")))
            addView(t.texto(s.optString("descripcion"), R.color.consora_gray, sp = 13f))
            addView(botones(
                aprobar = { revisar("/api/solicitudes/proveedores/${s.getInt("id")}/", JSONObject().put("accion", "aprobar")) },
                rechazar = { pedirMotivo(s.getString("nombre")) { m -> revisar("/api/solicitudes/proveedores/${s.getInt("id")}/", JSONObject().put("accion", "rechazar").put("motivo", m)) } },
            ))
        }
    }

    private fun tarjetaEdificio(t: Tarjetas, s: JSONObject) {
        val unidades = objetos(s.optJSONArray("unidades"))
        val sol = s.getJSONObject("solicitante")
        t.tarjeta().apply {
            addView(t.texto(s.getString("nombre"), R.color.consora_navy, bold = true, sp = 17f))
            addView(t.texto("${s.getString("direccion")}, ${s.getString("localidad")}", R.color.consora_gray, sp = 13f))
            addView(t.fila("Unidades", "${unidades.size}" + (s.optInt("pisos").takeIf { it > 0 }?.let { " · $it pisos" } ?: "")))
            addView(t.fila("Personas", "${s.optInt("personas")} aprox."))
            addView(t.fila("Pidió el alta", "${sol.getString("nombre")} · ${sol.getString("unidad")}"))
            addView(t.texto("${sol.optString("mail")} · ${sol.optString("telefono")}", R.color.consora_gray, sp = 12f))
            addView(t.fila("Administración", s.optString("mail_administracion").takeIf { it.isNotBlank() && it != "null" } ?: "No tiene en CONSORA"))
            addView(t.texto("Ver las ${unidades.size} unidades", R.color.consora_teal, bold = true).apply {
                setPadding(0, px(8), 0, px(4))
                setOnClickListener {
                    MaterialAlertDialogBuilder(requireContext()).setTitle("Unidades de ${s.getString("nombre")}")
                        .setItems(unidades.map { "${it.getString("nombre")} · ${it.getString("mail")}" }.toTypedArray(), null)
                        .setPositiveButton("Cerrar", null).show()
                }
            })
            addView(botones(
                aprobar = { elegirAdministracion(s) },
                rechazar = { pedirMotivo(s.getString("nombre")) { m -> revisar("/api/solicitudes/edificios/${s.getInt("id")}/", JSONObject().put("accion", "rechazar").put("motivo", m)) } },
            ))
        }
    }

    /** Al aprobar un edificio se elige su administración, o se publica para que se postulen. */
    private fun elegirAdministracion(s: JSONObject) {
        val opciones = listOf("Todavía no tiene: publicarlo en el Marketplace") + adminsDisponibles.map { it.getString("nombre") }
        val sugerida = adminsDisponibles.indexOfFirst { it.optString("mail") == s.optString("mail_administracion") } + 1
        var elegida = sugerida.coerceAtLeast(0)
        MaterialAlertDialogBuilder(requireContext()).setTitle("Administración del edificio")
            .setSingleChoiceItems(opciones.toTypedArray(), elegida) { _, i -> elegida = i }
            .setPositiveButton("Aprobar y crear") { _, _ ->
                val datos = JSONObject().put("accion", "aprobar")
                if (elegida > 0) datos.put("administracion", adminsDisponibles[elegida - 1].getInt("id"))
                revisar("/api/solicitudes/edificios/${s.getInt("id")}/", datos)
            }
            .setNegativeButton("Cancelar", null).show()
    }

    private fun pedirMotivo(nombre: String, alAceptar: (String) -> Unit) {
        val campo = (layoutInflater.inflate(R.layout.campo_texto, null, false) as TextInputLayout).apply {
            hint = "Motivo (se manda por mail)"
            setPadding(px(20), px(8), px(20), 0)
        }
        MaterialAlertDialogBuilder(requireContext()).setTitle("Rechazar la solicitud de $nombre")
            .setView(campo)
            .setNegativeButton("Cancelar", null)
            .mostrarValidando("Rechazar y avisar", campo) {
                alAceptar((campo.editText as? TextInputEditText)?.text?.toString()?.trim().orEmpty())
            }
    }

    private fun revisar(ruta: String, datos: JSONObject) {
        viewLifecycleOwner.lifecycleScope.launch {
            try {
                val r = ApiConsora.post(requireContext(), ruta, datos)
                Toast.makeText(requireContext(), r.optString("mensaje"), Toast.LENGTH_LONG).show()
                cargar()
            } catch (err: ApiConsora.ApiException) {
                Toast.makeText(requireContext(), err.message, Toast.LENGTH_LONG).show()
            }
        }
    }

    private fun botones(aprobar: () -> Unit, rechazar: () -> Unit) = LinearLayout(requireContext()).apply {
        orientation = LinearLayout.HORIZONTAL
        setPadding(0, px(10), 0, 0)
        addView(boton("Rechazar", "#FEF2F2", "#DC2626", rechazar).apply {
            layoutParams = LinearLayout.LayoutParams(0, px(44), 1f).apply { marginEnd = px(6) }
        })
        addView(boton("Aprobar", "#047857", "#FFFFFF", aprobar).apply {
            layoutParams = LinearLayout.LayoutParams(0, px(44), 1f).apply { marginStart = px(6) }
        })
    }

    private fun boton(texto: String, fondo: String, color: String, alTocar: () -> Unit) = TextView(requireContext()).apply {
        text = texto
        gravity = android.view.Gravity.CENTER
        setTextSize(TypedValue.COMPLEX_UNIT_SP, 15f)
        setTypeface(typeface, Typeface.BOLD)
        setTextColor(Color.parseColor(color))
        background = GradientDrawable().apply { setColor(Color.parseColor(fondo)); cornerRadius = 12 * dp }
        isClickable = true
        setOnClickListener { alTocar() }
    }

    private fun objetos(a: JSONArray?) = if (a == null) emptyList() else (0 until a.length()).map { a.getJSONObject(it) }
    private fun px(v: Int) = (v * dp).toInt()
}
