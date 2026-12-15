package com.example.consora_mobile.ui

import android.content.Context
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.text.Html
import android.view.Gravity
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.view.inputmethod.EditorInfo
import android.widget.EditText
import android.widget.ImageButton
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.core.content.ContextCompat
import androidx.lifecycle.lifecycleScope
import com.example.consora_mobile.MainActivity
import com.example.consora_mobile.R
import com.example.consora_mobile.data.Usuario
import com.google.android.material.bottomsheet.BottomSheetBehavior
import com.google.android.material.bottomsheet.BottomSheetDialog
import com.google.android.material.bottomsheet.BottomSheetDialogFragment
import com.google.android.material.chip.Chip
import com.google.android.material.chip.ChipGroup
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import org.json.JSONArray
import org.json.JSONObject
import java.text.Normalizer

/**
 * Base de respuestas de Sora-bot. Es la misma de la web (assets/sorabot.json se genera desde
 * static/js/sorabot.js): temas con palabras clave y, por rol, sus mensajes (m), sus botones (a)
 * y el texto de la sugerencia (p). No usa inteligencia artificial: busca palabras clave.
 */
object SoraBotBase {

    class Accion(val texto: String, val ruta: String?, val href: String?, val ancla: String?)
    class Bloque(val sugerencia: String, val mensajes: List<String>, val acciones: List<Accion>)

    private var datos: JSONObject? = null

    private fun datos(context: Context): JSONObject = datos ?: JSONObject(
        context.assets.open("sorabot.json").bufferedReader(Charsets.UTF_8).use { it.readText() }
    ).also { datos = it }

    val NOMBRE_ROL = mapOf(
        "visitante" to "visitante", "propietario" to "propietario", "admin" to "administración",
        "asistente" to "asistente", "proveedor" to "proveedor", "sistema" to "administrador del sistema",
    )

    fun rolDe(u: Usuario?): String = when {
        u == null -> "visitante"
        u.rol == Usuario.ROL_ADMIN_SISTEMA -> "sistema"
        u.rol == Usuario.ROL_ADMIN -> "admin"
        u.esAsistente -> "asistente"
        u.esProveedor -> "proveedor"
        else -> "propietario"
    }

    private fun normalizar(t: String) = Normalizer.normalize(t.lowercase(), Normalizer.Form.NFD)
        .replace(Regex("\\p{Mn}+"), "").replace(Regex("[¿?¡!.,;:]"), " ")

    private fun lista(a: JSONArray?) = (0 until (a?.length() ?: 0)).map { a!!.getString(it) }

    /** Tema que mejor coincide con lo que escribió el usuario (o "saludo", "gracias", "noEntiendo"). */
    fun buscar(context: Context, texto: String): String {
        val d = datos(context)
        val t = " " + normalizar(texto) + " "
        val palabras = t.trim().split(Regex("\\s+")).size
        val sociales = d.getJSONArray("sociales")
        for (i in 0 until sociales.length()) {
            val s = sociales.getJSONObject(i)
            if (palabras <= 4 && lista(s.getJSONArray("claves")).any { t.contains(it) }) return s.getString("id")
        }
        var mejor: String? = null
        var puntos = 0
        val temas = d.getJSONObject("temas")
        for (id in temas.keys()) {
            var p = 0
            for (c in lista(temas.getJSONObject(id).getJSONArray("claves"))) {
                if (t.contains(c)) p += if (c.contains(' ')) 3 else if (c.length > 4) 2 else 1
            }
            if (p > puntos) { mejor = id; puntos = p }
        }
        return mejor ?: "noEntiendo"
    }

    /** Lo que responde un tema para un rol (null si el tema no aplica a ese rol). */
    fun bloque(context: Context, id: String, rol: String): Bloque? {
        val tema = datos(context).getJSONObject("temas").optJSONObject(id) ?: return null
        val por = tema.getJSONObject("por")
        for (roles in por.keys()) {
            if (rol !in roles.split(",")) continue
            val b = por.getJSONObject(roles)
            val acciones = b.optJSONArray("a")?.let { a ->
                (0 until a.length()).map { i ->
                    val o = a.getJSONObject(i)
                    Accion(o.getString("texto"), o.optString("ruta").ifEmpty { null },
                        o.optString("href").ifEmpty { null }, o.optString("ancla").ifEmpty { null })
                }
            } ?: emptyList()
            return Bloque(b.optString("p"), lista(b.optJSONArray("m")), acciones)
        }
        return null
    }

    /** Texto para cuando el tema existe pero no es para este rol. */
    fun otro(context: Context, id: String): String? =
        datos(context).getJSONObject("temas").optJSONObject(id)?.optString("otro")?.ifEmpty { null }

    fun inicio(context: Context, rol: String): List<String> =
        lista(datos(context).getJSONObject("inicio").optJSONArray(rol))
}

/** Chat de Sora-bot: se abre desde el botón flotante de la pantalla principal. */
class SoraBotSheet : BottomSheetDialogFragment() {

    private lateinit var mensajes: LinearLayout
    private lateinit var scroll: ScrollView
    private var opciones: View? = null
    private var ocupado = false

    private val main get() = requireActivity() as MainActivity
    private val rol get() = SoraBotBase.rolDe(main.usuario)
    private val dp get() = resources.displayMetrics.density
    private fun px(v: Int) = (v * dp).toInt()
    private fun color(id: Int) = ContextCompat.getColor(requireContext(), id)

    override fun onCreateView(inflater: LayoutInflater, container: ViewGroup?, savedInstanceState: Bundle?): View {
        val ctx = requireContext()
        val raiz = LinearLayout(ctx).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(color(R.color.consora_bg))
        }

        // Encabezado: avatar, nombre, reiniciar y cerrar
        raiz.addView(LinearLayout(ctx).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(px(14), px(12), px(8), px(12))
            background = GradientDrawable(GradientDrawable.Orientation.LEFT_RIGHT,
                intArrayOf(Color.parseColor("#1D4ED8"), Color.parseColor("#2563EB")))
            addView(ImageView(ctx).apply {
                setImageResource(R.drawable.ic_sorabot)
                background = GradientDrawable().apply { shape = GradientDrawable.OVAL; setColor(Color.WHITE) }
                setPadding(px(3), px(3), px(3), px(3))
                layoutParams = LinearLayout.LayoutParams(px(42), px(42)).apply { marginEnd = px(10) }
            })
            addView(LinearLayout(ctx).apply {
                orientation = LinearLayout.VERTICAL
                layoutParams = LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f)
                addView(TextView(ctx).apply {
                    text = getString(R.string.sorabot_nombre); setTextColor(Color.WHITE)
                    textSize = 16f; setTypeface(typeface, Typeface.BOLD)
                })
                addView(TextView(ctx).apply {
                    text = getString(R.string.sorabot_subtitulo); setTextColor(Color.parseColor("#DBEAFE")); textSize = 12f
                })
            })
            addView(botonIcono(R.drawable.ic_sorabot_reiniciar, R.string.sorabot_reiniciar) { reiniciar() })
            addView(botonIcono(R.drawable.ic_sorabot_cerrar, R.string.sorabot_cerrar) { dismiss() })
        })

        // Conversación
        mensajes = LinearLayout(ctx).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(px(12), px(12), px(12), px(12))
        }
        scroll = ScrollView(ctx).apply {
            layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f)
            addView(mensajes)
        }
        raiz.addView(scroll)

        // Campo para escribir
        val campo = EditText(ctx).apply {
            hint = getString(R.string.sorabot_escribi)
            textSize = 15f
            maxLines = 3
            imeOptions = EditorInfo.IME_ACTION_SEND
            inputType = android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_FLAG_CAP_SENTENCES
            setTextColor(color(R.color.consora_navy))
            setHintTextColor(color(R.color.consora_gray))
            background = GradientDrawable().apply {
                cornerRadius = px(22).toFloat(); setColor(color(R.color.consora_input_bg))
            }
            setPadding(px(16), px(10), px(16), px(10))
            layoutParams = LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f).apply { marginEnd = px(8) }
        }
        val enviar = {
            val texto = campo.text.toString().trim()
            if (texto.isNotEmpty() && !ocupado) {
                campo.setText("")
                burbujaUsuario(texto)
                responder(SoraBotBase.buscar(ctx, texto))
            }
        }
        campo.setOnEditorActionListener { _, accion, _ -> if (accion == EditorInfo.IME_ACTION_SEND) { enviar(); true } else false }
        raiz.addView(LinearLayout(ctx).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(px(12), px(8), px(12), px(4))
            setBackgroundColor(color(R.color.consora_superficie))
            addView(campo)
            addView(ImageButton(ctx).apply {
                setImageResource(R.drawable.ic_sorabot_enviar)
                contentDescription = getString(R.string.sorabot_enviar)
                background = GradientDrawable().apply { shape = GradientDrawable.OVAL; setColor(Color.parseColor("#2563EB")) }
                layoutParams = LinearLayout.LayoutParams(px(44), px(44))
                setOnClickListener { enviar() }
            })
        })
        raiz.addView(TextView(ctx).apply {
            text = getString(R.string.sorabot_pie)
            textSize = 11f
            gravity = Gravity.CENTER
            setTextColor(color(R.color.consora_gray))
            setBackgroundColor(color(R.color.consora_superficie))
            setPadding(px(12), px(2), px(12), px(10))
        })
        return raiz
    }

    override fun onStart() {
        super.onStart()
        // Ocupa casi toda la pantalla y se abre entero (con el teclado, el campo queda a la vista)
        val alto = (resources.displayMetrics.heightPixels * 0.82).toInt()
        (dialog as? BottomSheetDialog)?.let { d ->
            d.window?.setSoftInputMode(android.view.WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE)
            d.findViewById<View>(com.google.android.material.R.id.design_bottom_sheet)?.let { hoja ->
                hoja.layoutParams.height = alto
                hoja.setBackgroundColor(Color.TRANSPARENT)
                BottomSheetBehavior.from(hoja).apply { state = BottomSheetBehavior.STATE_EXPANDED; skipCollapsed = true }
            }
        }
    }

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        super.onViewCreated(view, savedInstanceState)
        // Esquinas redondeadas arriba
        view.background = GradientDrawable().apply {
            setColor(color(R.color.consora_bg))
            cornerRadii = floatArrayOf(px(22).toFloat(), px(22).toFloat(), px(22).toFloat(), px(22).toFloat(), 0f, 0f, 0f, 0f)
        }
        view.clipToOutline = true
        saludo()
    }

    private fun botonIcono(icono: Int, descripcion: Int, accion: () -> Unit) = ImageButton(requireContext()).apply {
        setImageResource(icono)
        contentDescription = getString(descripcion)
        background = GradientDrawable().apply { shape = GradientDrawable.OVAL; setColor(Color.parseColor("#33FFFFFF")) }
        layoutParams = LinearLayout.LayoutParams(px(38), px(38)).apply { marginStart = px(6) }
        setOnClickListener { accion() }
    }

    // ---------- Mensajes ----------

    private fun abajo() = scroll.post { scroll.fullScroll(View.FOCUS_DOWN) }

    private fun fila(alDerecha: Boolean) = LinearLayout(requireContext()).apply {
        orientation = LinearLayout.HORIZONTAL
        gravity = if (alDerecha) Gravity.END else Gravity.START or Gravity.BOTTOM
        layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT)
            .apply { bottomMargin = px(8) }
    }

    private fun burbuja(alDerecha: Boolean) = TextView(requireContext()).apply {
        textSize = 14.5f
        setLineSpacing(0f, 1.15f)
        setPadding(px(13), px(9), px(13), px(9))
        maxWidth = (resources.displayMetrics.widthPixels * 0.74).toInt()
        background = GradientDrawable().apply {
            cornerRadius = px(16).toFloat()
            if (alDerecha) setColor(Color.parseColor("#2563EB"))
            else { setColor(color(R.color.consora_superficie)); setStroke(px(1), color(R.color.consora_hairline)) }
        }
        setTextColor(if (alDerecha) Color.WHITE else color(R.color.consora_navy))
    }

    private fun burbujaBot(html: String) {
        mensajes.addView(fila(false).apply {
            addView(ImageView(context).apply {
                setImageResource(R.drawable.ic_sorabot)
                layoutParams = LinearLayout.LayoutParams(px(28), px(28)).apply { marginEnd = px(6) }
            })
            addView(burbuja(false).apply { text = Html.fromHtml(html, Html.FROM_HTML_MODE_COMPACT) })
        })
        abajo()
    }

    private fun burbujaUsuario(texto: String) {
        mensajes.addView(fila(true).apply { addView(burbuja(true).apply { text = texto }) })
        abajo()
    }

    /** Muestra los mensajes de a uno, con «escribiendo…» entre medio. */
    private suspend fun decir(lista: List<String>) {
        for (html in lista) {
            val escribiendo = fila(false).apply {
                addView(ImageView(context).apply {
                    setImageResource(R.drawable.ic_sorabot)
                    layoutParams = LinearLayout.LayoutParams(px(28), px(28)).apply { marginEnd = px(6) }
                })
                addView(burbuja(false).apply { text = "•••"; setTextColor(color(R.color.consora_gray)) })
            }
            mensajes.addView(escribiendo); abajo()
            delay(450L + minOf(html.length * 6L, 650L))
            mensajes.removeView(escribiendo)
            burbujaBot(html)
        }
    }

    // ---------- Opciones (botones que llevan a una pantalla y sugerencias) ----------

    private fun opciones(acciones: List<SoraBotBase.Accion>, temas: List<String>) {
        val ctx = requireContext()
        val grupo = ChipGroup(ctx).apply {
            setPadding(px(34), 0, 0, px(8))
            chipSpacingVertical = px(2)
            chipSpacingHorizontal = px(6)
            layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT)
        }
        val azul = Color.parseColor("#2563EB")
        acciones.forEach { acc ->
            grupo.addView(Chip(ctx).apply {
                text = acc.texto + "  →"
                setEnsureMinTouchTargetSize(false)
                setTextColor(Color.WHITE)
                chipBackgroundColor = ColorStateList.valueOf(azul)
                chipStrokeWidth = 0f
                setOnClickListener { dismiss(); main.irDesdeSoraBot(acc.ruta, acc.href, acc.ancla) }
            })
        }
        temas.distinct().forEach { id ->
            val texto = if (id == "inicio") getString(R.string.sorabot_volver_inicio)
                else SoraBotBase.bloque(ctx, id, rol)?.sugerencia?.ifEmpty { null } ?: return@forEach
            grupo.addView(Chip(ctx).apply {
                text = texto
                setEnsureMinTouchTargetSize(false)
                setTextColor(azul)
                chipBackgroundColor = ColorStateList.valueOf(color(R.color.consora_superficie))
                chipStrokeColor = ColorStateList.valueOf(azul)
                chipStrokeWidth = dp
                setOnClickListener { if (!ocupado) { burbujaUsuario(texto); responder(id) } }
            })
        }
        if (grupo.childCount > 0) { mensajes.addView(grupo); opciones = grupo; abajo() }
    }

    private fun limpiarOpciones() { opciones?.let { mensajes.removeView(it) }; opciones = null }

    // ---------- Conversación ----------

    private fun saludo() = viewLifecycleOwner.lifecycleScope.launch {
        ocupado = true
        try { decirSaludo() } finally { ocupado = false }
    }

    private suspend fun decirSaludo() {
        val nombre = main.usuario?.nameSurname?.split(" ")?.firstOrNull().orEmpty()
        decir(listOf(
            if (nombre.isNotEmpty()) "¡Hola, ${Html.escapeHtml(nombre)}! 👋 Soy <b>Sora-bot</b>, el asistente virtual de CONSORA."
            else "¡Hola! 👋 Soy <b>Sora-bot</b>, el asistente virtual de CONSORA.",
            "Te ayudo con lo que puede hacer tu cuenta de <b>${SoraBotBase.NOMBRE_ROL[rol]}</b>: preguntame o tocá una opción.",
        ))
        opciones(emptyList(), SoraBotBase.inicio(requireContext(), rol).take(6))
    }

    private fun reiniciar() {
        if (ocupado) return
        mensajes.removeAllViews(); opciones = null
        saludo()
    }

    private fun relacionados(id: String) =
        SoraBotBase.inicio(requireContext(), rol).filter { it != id }.take(3) + "inicio"

    private fun responder(id: String) {
        if (ocupado) return
        ocupado = true
        limpiarOpciones()
        val ctx = requireContext()
        viewLifecycleOwner.lifecycleScope.launch {
            try {
                when (id) {
                    "inicio" -> {
                        decir(listOf("¿En qué más te puedo ayudar?"))
                        opciones(emptyList(), SoraBotBase.inicio(ctx, rol).take(6))
                    }
                    "saludo" -> decirSaludo()
                    "gracias" -> {
                        decir(listOf("¡De nada! 😊 Cualquier cosa, acá estoy."))
                        opciones(emptyList(), SoraBotBase.inicio(ctx, rol).take(3))
                    }
                    "noEntiendo" -> {
                        decir(listOf("Mmm, no estoy seguro de haberte entendido 🤔", "Probá con otras palabras o elegí una de estas opciones:"))
                        opciones(emptyList(), SoraBotBase.inicio(ctx, rol) + "manual")
                    }
                    else -> {
                        val bl = SoraBotBase.bloque(ctx, id, rol)
                        if (bl != null) {
                            decir(bl.mensajes)
                            opciones(bl.acciones, relacionados(id))
                        } else {
                            decir(listOf(SoraBotBase.otro(ctx, id)
                                ?: "Eso no está disponible para tu cuenta de <b>${SoraBotBase.NOMBRE_ROL[rol]}</b>."))
                            opciones(emptyList(), SoraBotBase.inicio(ctx, rol).take(3) + "inicio")
                        }
                    }
                }
            } finally {
                ocupado = false
            }
        }
    }
}
