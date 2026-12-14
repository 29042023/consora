package com.example.consora_mobile.ui

import android.graphics.Typeface
import android.net.Uri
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
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.content.ContextCompat
import androidx.fragment.app.Fragment
import androidx.lifecycle.lifecycleScope
import com.example.consora_mobile.MainActivity
import com.example.consora_mobile.R
import com.example.consora_mobile.data.ApiConsora
import com.example.consora_mobile.data.Archivos
import com.google.android.material.button.MaterialButton
import com.google.android.material.card.MaterialCardView
import androidx.appcompat.app.AlertDialog
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import com.google.android.material.progressindicator.LinearProgressIndicator
import kotlinx.coroutines.launch
import org.json.JSONArray
import org.json.JSONObject

/**
 * Contrato de administración de cada edificio (igual que /app/administracion en la web):
 * etapas de la renovación, propuestas recibidas, pedido de remoción con adhesiones y descargo,
 * y para las administraciones, los edificios del Marketplace donde postularse con su PDF.
 * Usa la API del servidor: sin conexión configurada muestra un aviso.
 */
class AdministracionFragment : Fragment(), Recargable {

    // Sincronización en vivo: MainActivity la llama cuando hay cambios en el servidor
    override fun recargar() { if (view != null) cargar() }

    private val main get() = requireActivity() as MainActivity
    private val dp get() = resources.displayMetrics.density
    private lateinit var content: LinearLayout

    /** El selector de archivos devuelve el Uri a la acción que lo pidió. */
    private var alElegir: ((Uri) -> Unit)? = null
    private val selector = registerForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) alElegir?.invoke(uri)
    }

    override fun onCreateView(inflater: LayoutInflater, container: ViewGroup?, savedInstanceState: Bundle?): View =
        inflateSection(inflater, container, "Administración", "Contrato, renovación y remoción")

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
                val d = ApiConsora.get(requireContext(), "/api/administracion/")
                val soyAdmin = d.optBoolean("soy_admin")
                val edificios = if (soyAdmin && main.usuario?.esAsistente != true)
                    runCatching { ApiConsora.get(requireContext(), "/api/marketplace/consorcios/").getJSONArray("edificios") }.getOrNull()
                else null
                if (!isAdded) return@launch
                mostrar(d, soyAdmin, edificios)
            } catch (e: ApiConsora.ApiException) {
                if (!isAdded) return@launch
                content.removeAllViews()
                tarjeta().addView(texto(e.message ?: "No se pudo cargar.", R.color.consora_pendiente))
            }
        }
    }

    private fun mostrar(d: JSONObject, soyAdmin: Boolean, edificios: JSONArray?) {
        content.removeAllViews()
        val r = d.getJSONObject("reglas")
        tarjeta().addView(texto("El contrato dura un año. Faltando ${r.optInt("marketplace")} días el edificio se publica en el " +
            "Marketplace y llegan propuestas (cada una con su PDF). Faltando ${r.optInt("votacion")} días los propietarios votan: " +
            "gana la opción más votada. Si hay empate o nadie vota, se prorroga ${r.optInt("prorroga")} días.", R.color.consora_gray, sp = 13f))

        val consorcios = objetos(d.getJSONArray("consorcios"))
        if (consorcios.isEmpty()) tarjeta().addView(texto("No tenés edificios.", R.color.consora_gray))
        consorcios.forEach { consorcio(it, soyAdmin) }

        if (edificios != null && edificios.length() > 0) {
            val t = tarjeta("Edificios que buscan administración")
            objetos(edificios).forEach { e ->
                t.addView(texto("🏢  ${e.getString("nombre")}", R.color.consora_navy, bold = true).margen(10))
                val vence = e.optString("vence").takeUnless { e.isNull("vence") || it.isBlank() }
                t.addView(texto((if (vence != null) "Renovación · fin del contrato ${Formatos.fecha(vence)} · " else "") +
                    "${e.optInt("unidades")} unidades · ${e.optInt("postulaciones")} postulaciones", R.color.consora_gray, sp = 13f))
                t.addView(boton("Postularme / actualizar propuesta", outlined = true) { postular(e.getInt("id"), e.getString("nombre")) })
            }
        }
    }

    private fun consorcio(c: JSONObject, soyAdmin: Boolean) {
        val t = tarjeta()
        t.addView(texto(c.getString("nombre"), R.color.consora_navy, bold = true, sp = 17f))
        t.addView(texto(c.optString("direccion"), R.color.consora_gray, sp = 13f))
        val k = c.optJSONObject("contrato")
        if (k == null) {
            t.addView(texto("Sin contrato de administración cargado.", R.color.consora_gray).margen(8))
            return
        }
        val dias = k.optInt("dias_restantes")
        val adm = k.getJSONObject("administracion").getString("nombre")
        t.addView(texto("👤  $adm", R.color.consora_navy, bold = true).margen(10))
        t.addView(texto("Del ${Formatos.fecha(k.getString("inicio"))} al ${Formatos.fecha(k.getString("fin"))}" +
            (k.optString("honorarios").takeUnless { k.isNull("honorarios") }?.let { " · ${Formatos.moneda(it.toDouble())} por mes" } ?: ""),
            R.color.consora_gray, sp = 13f))
        t.addView(texto(if (dias >= 0) "Vence en $dias día${if (dias == 1) "" else "s"}" else "Vencido",
            when { dias <= 14 -> R.color.consora_pendiente; dias <= 60 -> R.color.consora_teal_dark; else -> R.color.consora_teal }, bold = true).margen(6))
        if (k.optBoolean("rescindido")) t.addView(texto("Los propietarios votaron la remoción: sigue hasta que asuma la nueva administración.",
            R.color.consora_pendiente, sp = 13f).margen(4))

        // Etapas
        val etapa = k.optString("etapa")
        listOf(
            Triple("vigente", "Contrato vigente", k.getString("inicio")),
            Triple("marketplace", "Publicado en el Marketplace", k.getString("fecha_marketplace")),
            Triple("votacion", "Votación de renovación", k.getString("fecha_votacion")),
        ).forEach { (clave, texto, fecha) ->
            val actual = clave == etapa
            t.addView(texto((if (actual) "▶  " else "•  ") + "$texto · desde el ${Formatos.fecha(fecha)}",
                if (actual) R.color.consora_teal_dark else R.color.consora_gray, bold = actual, sp = 13f).margen(4))
        }

        c.optJSONObject("votacion")?.let { v ->
            t.addView(boton(if (soyAdmin) "Ver votación de renovación" else "Ir a votar la renovación") {
                main.showOverlay(VotacionDetalleFragment.newInstance(-v.getLong("id")))
            })
        }

        // Propuestas
        val postulaciones = objetos(c.getJSONArray("postulaciones"))
        if (etapa == "marketplace" || etapa == "votacion") {
            t.addView(texto("Propuestas recibidas", R.color.consora_navy, bold = true).margen(12))
            if (postulaciones.isEmpty()) t.addView(texto("Todavía no hay propuestas.", R.color.consora_gray, sp = 13f))
            postulaciones.forEach { p -> filaPropuesta(t, p) }
            val busqueda = c.optInt("busqueda_id", 0)
            if (soyAdmin && busqueda > 0 && !k.optBoolean("rescindido"))
                t.addView(boton("Subir mi propuesta de renovación", outlined = true) { postular(busqueda, c.getString("nombre")) })
        } else {
            t.addView(texto("El ${Formatos.fecha(k.getString("fecha_marketplace"))} se publica en el Marketplace y el " +
                "${Formatos.fecha(k.getString("fecha_votacion"))} se abre la votación.", R.color.consora_gray, sp = 13f).margen(8))
        }

        remocion(t, c)
    }

    private fun filaPropuesta(t: LinearLayout, p: JSONObject) {
        val a = p.getJSONObject("administracion")
        t.addView(texto("${a.getString("nombre")}${if (p.optBoolean("es_actual")) "  (actual)" else ""}  ·  " +
            "${Formatos.moneda(p.getString("honorarios").toDouble())} por mes", R.color.consora_navy, bold = true, sp = 13f).margen(6))
        p.optString("mensaje").takeIf { it.isNotBlank() }?.let { t.addView(texto(it, R.color.consora_gray, sp = 13f)) }
        t.addView(texto("📄  Ver propuesta en PDF", R.color.consora_teal, bold = true, sp = 13f).apply {
            setOnClickListener { abrir(p.getString("pdf")) }
        })
    }

    private fun remocion(t: LinearLayout, c: JSONObject) {
        val r = c.optJSONObject("remocion") ?: return
        val p = r.optJSONObject("pedido")
        val activo = p != null && p.optString("estado") in listOf("adhesiones", "votacion")
        if (!activo && !r.optBoolean("puedo_pedir") && p == null) return
        val reglas = r.getJSONObject("reglas")
        t.addView(texto("Remoción de la administración", R.color.consora_navy, bold = true).margen(14))

        if (activo && p != null) {
            t.addView(texto("${p.getString("solicitante")} la pidió: ${p.getString("motivo")}", R.color.consora_gray, sp = 13f).margen(4))
            p.optString("prueba").takeUnless { p.isNull("prueba") || it.isBlank() }?.let { url ->
                t.addView(texto("📎  Ver prueba adjunta", R.color.consora_teal, bold = true, sp = 13f).apply { setOnClickListener { abrir(url) } })
            }
            val ind = p.optJSONObject("indicadores")
            if (ind != null) t.addView(texto("Reclamos al pedirla: ${ind.optInt("abiertos")} abiertos, ${ind.optInt("demorados")} con más de 7 días, " +
                "${ind.optInt("urgentes_abiertos")} urgentes sin resolver.", R.color.consora_gray, sp = 13f).margen(4))
            if (p.optString("estado") == "adhesiones") {
                val n = p.optInt("adhesiones"); val falta = p.optInt("adhesiones_necesarias")
                t.addView(texto("Adhesiones: $n de $falta (hasta el ${Formatos.fechaHora(p.getString("vence_adhesiones").take(16).replace('T', ' '))})",
                    R.color.consora_navy, sp = 13f).margen(6))
                t.addView(LinearProgressIndicator(requireContext()).apply {
                    max = 100; progress = if (falta > 0) minOf(100, n * 100 / falta) else 0
                    setIndicatorColor(ContextCompat.getColor(context, R.color.consora_pendiente))
                })
                if (r.optBoolean("soy_propietario")) {
                    if (p.optBoolean("ya_adheri")) t.addView(texto("✔  Ya adheriste.", R.color.consora_gray, sp = 13f))
                    else t.addView(boton("Adherir al pedido") { enviar { ApiConsora.post(requireContext(), "/api/remocion/${p.getInt("id")}/adherir/", JSONObject()) } })
                }
            }
            p.optJSONObject("votacion")?.let { v ->
                t.addView(texto("En votación: se aprueba con ${p.optInt("votos_necesarios")} votos «Sí» de ${p.optInt("propietarios")} propietarios " +
                    "(van ${p.optInt("votos_si")}).", R.color.consora_navy, sp = 13f).margen(6))
                t.addView(boton(if (r.optBoolean("soy_propietario")) "Ir a votar la remoción" else "Ver votación de remoción") {
                    main.showOverlay(VotacionDetalleFragment.newInstance(-v.getLong("id")))
                })
            }
            t.addView(texto(if (p.isNull("descargo_en")) "La administración todavía no subió su descargo." else "La administración subió su descargo.",
                R.color.consora_gray, sp = 13f).margen(6))
            if (r.optBoolean("soy_administracion")) t.addView(boton("Subir o actualizar mi descargo", outlined = true) { descargo(p) })
        } else if (p != null) {
            t.addView(texto("Último pedido: ${p.getString("estado_texto").lowercase()}." +
                (r.optString("bloqueo_hasta").takeUnless { r.isNull("bloqueo_hasta") || it.isBlank() }
                    ?.let { " Se puede volver a pedir desde el ${Formatos.fecha(it.take(10))}." } ?: ""), R.color.consora_gray, sp = 13f).margen(4))
        }
        if (r.optBoolean("puedo_pedir")) {
            if (p == null) t.addView(texto("Si la administración no cumple, podés pedir su remoción. Pasa a votación si adhiere el " +
                "${reglas.optInt("porcentaje")} % de los propietarios en ${reglas.optInt("dias_adhesion")} días.", R.color.consora_gray, sp = 13f).margen(4))
            t.addView(boton("Pedir remoción", outlined = true) { pedirRemocion(c) })
        }
    }

    // ---------- Acciones ----------

    private fun postular(idBusqueda: Int, nombre: String) {
        val honorarios = campo("Honorarios mensuales ($)", numero = true)
        val mensaje = campo("Mensaje para los propietarios")
        var pdf: Uri? = null
        val elegido = texto("Ningún PDF elegido", R.color.consora_gray, sp = 13f)
        val form = formulario(honorarios, mensaje, boton("Elegir propuesta en PDF", outlined = true) {
            elegir("application/pdf") { pdf = it; elegido.text = "PDF elegido ✔" }
        }, elegido)
        val dialogo = MaterialAlertDialogBuilder(requireContext()).setTitle("Propuesta para $nombre").setView(form)
            .setPositiveButton("Enviar", null)
            .setNegativeButton(R.string.cancel, null).create()
        dialogo.setOnShowListener {
            dialogo.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener {
                if (!Obligatorios.completos(form)) return@setOnClickListener
                val archivo = pdf
                if (archivo == null) { aviso("Adjuntá la propuesta en PDF."); return@setOnClickListener }
                dialogo.dismiss()
                enviar {
                    ApiConsora.postMultipart(requireContext(), "/api/marketplace/consorcios/$idBusqueda/postular/",
                        mapOf("honorarios" to honorarios.text.toString(), "mensaje" to mensaje.text.toString()),
                        Triple("pdf", "propuesta.pdf", archivo))
                }
            }
        }
        dialogo.show()
    }

    private fun pedirRemocion(c: JSONObject) {
        val motivo = campo("Motivo (al menos 20 caracteres)", lineas = 4)
        var prueba: Uri? = null
        val elegido = texto("Sin prueba adjunta (opcional)", R.color.consora_gray, sp = 13f)
        val form = formulario(motivo, boton("Adjuntar prueba (PDF o foto)", outlined = true) {
            elegir("application/pdf", "image/*") { prueba = it; elegido.text = "Prueba elegida ✔" }
        }, elegido)
        MaterialAlertDialogBuilder(requireContext()).setTitle("Pedir la remoción").setView(form)
            .setNegativeButton(R.string.cancel, null)
            .mostrarValidando("Enviar", form) {
                val archivo = prueba
                val tipo = archivo?.let { requireContext().contentResolver.getType(it) }
                val nombre = if (tipo?.startsWith("image/") == true) "prueba." + tipo.substringAfter('/') else "prueba.pdf"
                enviar {
                    ApiConsora.postMultipart(requireContext(), "/api/administracion/${c.getInt("id")}/remocion/",
                        mapOf("motivo" to motivo.text.toString()), archivo?.let { Triple("prueba", nombre, it) })
                }
            }
    }

    private fun descargo(p: JSONObject) {
        val texto = campo("Tu respuesta a los propietarios", lineas = 4).apply { setText(p.optString("descargo")) }
        var pdf: Uri? = null
        val elegido = texto("Sin PDF (opcional)", R.color.consora_gray, sp = 13f)
        val form = formulario(texto, boton("Adjuntar descargo en PDF", outlined = true) {
            elegir("application/pdf") { pdf = it; elegido.text = "PDF elegido ✔" }
        }, elegido)
        MaterialAlertDialogBuilder(requireContext()).setTitle("Mi descargo").setView(form)
            .setNegativeButton(R.string.cancel, null)
            .mostrarValidando("Enviar", form) {
                enviar {
                    ApiConsora.postMultipart(requireContext(), "/api/remocion/${p.getInt("id")}/descargo/",
                        mapOf("descargo" to texto.text.toString()), pdf?.let { Triple("pdf", "descargo.pdf", it) })
                }
            }
    }

    private fun enviar(accion: suspend () -> JSONObject) {
        viewLifecycleOwner.lifecycleScope.launch {
            try {
                val r = accion()
                aviso(r.optString("mensaje").ifBlank { "Listo." })
                cargar()
            } catch (e: ApiConsora.ApiException) {
                aviso(e.message ?: "No se pudo enviar.")
            }
        }
    }

    private fun abrir(url: String) {
        viewLifecycleOwner.lifecycleScope.launch { Archivos.abrir(requireContext(), url) }
    }

    private fun elegir(vararg tipos: String, alElegir: (Uri) -> Unit) {
        this.alElegir = alElegir
        selector.launch(arrayOf(*tipos))
    }

    private fun aviso(m: String) = Toast.makeText(requireContext(), m, Toast.LENGTH_LONG).show()

    // ---------- Vistas ----------

    private fun campo(pista: String, numero: Boolean = false, lineas: Int = 1) = EditText(requireContext()).apply {
        hint = pista
        if (numero) inputType = InputType.TYPE_CLASS_NUMBER
        if (lineas > 1) { minLines = lineas; inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE }
    }

    private fun formulario(vararg vistas: View) = LinearLayout(requireContext()).apply {
        orientation = LinearLayout.VERTICAL
        setPadding((20 * dp).toInt(), (8 * dp).toInt(), (20 * dp).toInt(), 0)
        vistas.forEach { addView(it) }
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

    private fun objetos(a: JSONArray): List<JSONObject> = (0 until a.length()).map { a.getJSONObject(it) }
}
