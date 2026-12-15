package com.example.consora_mobile.ui

import android.graphics.Color
import android.os.Bundle
import android.text.InputType
import android.view.Gravity
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.LinearLayout
import androidx.lifecycle.lifecycleScope
import com.example.consora_mobile.MainActivity
import com.example.consora_mobile.R
import com.example.consora_mobile.data.ConsorcioRepository
import com.example.consora_mobile.data.Reclamo
import com.example.consora_mobile.data.ReclamoRepository
import com.example.consora_mobile.data.ResumenReclamos
import com.example.consora_mobile.data.TipoReclamo
import com.google.android.material.button.MaterialButton
import com.google.android.material.card.MaterialCardView
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import com.google.android.material.snackbar.Snackbar
import com.google.android.material.textfield.TextInputEditText
import com.google.android.material.textfield.TextInputLayout
import kotlinx.coroutines.launch
import java.time.Duration
import java.time.LocalDateTime

/** Colores de cada prioridad: rojo (alta), naranja (media) y amarillo (baja). */
data class EstiloPrioridad(val nombre: String, val tono: Int, val suave: Int, val borde: Int, val pastilla: Int, val textoPastilla: Int) {
    companion object {
        private val ALTA get() = EstiloPrioridad("Alta", Tema.c(0xFFDC2626), Tema.c(0xFFFEF2F2), Tema.c(0xFFFECACA), Tema.c(0xFFDC2626), Color.WHITE)
        private val MEDIA get() = EstiloPrioridad("Media", Tema.c(0xFFEA580C), Tema.c(0xFFFFF7ED), Tema.c(0xFFFED7AA), Tema.c(0xFFEA580C), Color.WHITE)
        private val BAJA get() = EstiloPrioridad("Baja", Tema.c(0xFFCA8A04), Tema.c(0xFFFEFCE8), Tema.c(0xFFFDE68A), Tema.c(0xFFFACC15), Tema.c(0xFF422006))
        fun de(prioridad: String) = when (prioridad) { Reclamo.ALTA -> ALTA; Reclamo.MEDIA -> MEDIA; else -> BAJA }
    }
}

/** Ayudas comunes a la pantalla del propietario y a la bandeja del administrador. */
abstract class ReclamosBase : ReservasBase() {

    protected val main get() = requireActivity() as MainActivity
    protected val repo by lazy { ReclamoRepository(requireContext()) }

    protected fun iconoTipo(codigo: String) = when (codigo) {
        "gas", "incendio" -> R.drawable.ic_espacio_parrilla
        "electricidad" -> R.drawable.ic_rec_electricidad
        "luz_comun" -> R.drawable.ic_rec_luz
        "inundacion", "filtracion" -> R.drawable.ic_rec_agua
        "atrapado", "ascensor" -> R.drawable.ic_rec_ascensor
        "acceso" -> R.drawable.ic_rec_acceso
        "pasillo" -> R.drawable.ic_pin
        "ruidos" -> R.drawable.ic_rec_ruidos
        "limpieza" -> R.drawable.ic_espacio_otro
        "mantenimiento" -> R.drawable.ic_rec_mantenimiento
        "servicio" -> R.drawable.ic_rec_servicio
        else -> R.drawable.ic_rec_otro
    }

    protected fun haceCuanto(t: LocalDateTime): String {
        val min = Duration.between(t, LocalDateTime.now()).toMinutes().coerceAtLeast(0)
        return when {
            min < 1 -> "recién"
            min < 60 -> "hace $min min"
            min < 60 * 24 -> "hace ${(min + 30) / 60} h"
            min < 60 * 48 -> "ayer"
            else -> "hace ${min / (60 * 24)} días"
        }
    }

    protected fun pastillaEstado(r: Reclamo) = when (r.estado) {
        Reclamo.RESUELTO -> pastilla("Resuelto", Tema.c(0xFFDCFCE7), Tema.c(0xFF166534))
        Reclamo.EN_CURSO -> pastilla("En curso", Tema.c(0xFFDBEAFE), Tema.c(0xFF1D4ED8))
        else -> pastilla("Pendiente", Tema.c(0xFFF3F4F6), Tema.c(0xFF4B5563))
    }

    /** Cuadradito redondeado con el ícono del tipo. */
    protected fun iconoCuadrado(codigo: String, tono: Int, fondo: Int, tam: Int = 42) = android.widget.FrameLayout(requireContext()).apply {
        background = redondeado(fondo, 12)
        layoutParams = LinearLayout.LayoutParams(px(tam), px(tam))
        addView(icono(iconoTipo(codigo), tono, 22).apply {
            layoutParams = android.widget.FrameLayout.LayoutParams(px(22), px(22), Gravity.CENTER)
        })
    }

    protected fun cajaRespuesta(texto: String, autor: String? = null) = LinearLayout(requireContext()).apply {
        orientation = LinearLayout.VERTICAL
        background = redondeado(Tema.c(0xFFF0FDF4), 10, Tema.c(0xFFBBF7D0))
        setPadding(px(12), px(8), px(12), px(8))
        layoutParams = LinearLayout.LayoutParams(-1, -2).apply { topMargin = px(8) }
        addView(texto("↩ $texto", 0, 13f, colorDirecto = Tema.c(0xFF14532D)).apply { gravity = Gravity.START })
        if (autor != null) addView(texto(autor, R.color.consora_gray, 11f).apply { setPadding(0, px(2), 0, 0) })
    }

    protected fun avisar(t: String) { view?.let { Snackbar.make(it, t, Snackbar.LENGTH_LONG).show() } }
}

/**
 * Propietario: cuenta qué está pasando eligiendo el tipo. No elige la prioridad: sale de la tabla tipo_reclamo.
 */
class ReclamosFragment : ReclamosBase(), Recargable {

    // Sincronización en vivo: MainActivity la llama cuando hay cambios en el servidor
    override fun recargar() { if (view != null) cargar() }

    private var idConsorcio = 0L
    private var tipos = emptyList<TipoReclamo>()
    private var elegido: TipoReclamo? = null
    private lateinit var content: LinearLayout
    private lateinit var formulario: LinearLayout
    private lateinit var lista: LinearLayout

    override fun onCreateView(inflater: LayoutInflater, container: ViewGroup?, savedInstanceState: Bundle?): View {
        val view = inflateSection(inflater, container, "Reclamos", "Avisale al administrador lo que pasa")
        content = view.findViewById(R.id.sectionContent)
        formulario = LinearLayout(requireContext()).apply { orientation = LinearLayout.VERTICAL }
        content.addView(formulario)
        lista = LinearLayout(requireContext()).apply { orientation = LinearLayout.VERTICAL }
        content.addView(lista)
        cargar()
        return view
    }

    private fun cargar() {
        val u = main.usuario ?: return
        viewLifecycleOwner.lifecycleScope.launch {
            val consorcio = ConsorcioRepository(requireContext()).listarVisibles(u).firstOrNull()
            if (consorcio == null) {
                content.addEmptyState(R.drawable.ic_nav_consorcios, "Sin edificio", "Todavía no tenés una unidad asignada.")
                return@launch
            }
            idConsorcio = consorcio.id
            tipos = repo.tipos()
            armarFormulario()
            armarLista(repo.mios(u.id))
        }
    }

    private fun armarFormulario() {
        formulario.removeAllViews()
        val card = tarjeta(formulario)
        card.addView(titulo("¿Qué está pasando?"))
        card.addView(texto("Elegí lo que más se parezca. El administrador recibe el aviso al instante.", R.color.consora_gray, 13f)
            .apply { setPadding(0, px(4), 0, px(6)) })
        tipos.groupBy { it.categoria }.forEach { (categoria, lista) ->
            card.addView(texto(categoria.uppercase(), R.color.consora_gray, 11f, negrita = true).apply {
                letterSpacing = .06f
                setPadding(0, px(12), 0, px(6))
            })
            lista.chunked(2).forEach { par ->
                card.addView(LinearLayout(requireContext()).apply {
                    layoutParams = LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = px(8) }
                    par.forEachIndexed { i, t -> addView(botonTipo(t).apply {
                        layoutParams = LinearLayout.LayoutParams(0, if (par.size == 2) -1 else -2, 1f).apply { if (i > 0) marginStart = px(8) }
                    }) }
                    if (par.size == 1) addView(View(requireContext()).apply { layoutParams = LinearLayout.LayoutParams(0, 0, 1f).apply { marginStart = px(8) } })
                })
            }
        }
        elegido?.let { card.addView(detalleFormulario(it)) }
    }

    private fun botonTipo(t: TipoReclamo): View {
        val activo = t.id == elegido?.id
        val teal = color(R.color.consora_teal)
        return LinearLayout(requireContext()).apply {
            gravity = Gravity.CENTER_VERTICAL
            setPadding(px(10), px(10), px(10), px(10))
            background = redondeado(if (activo) Tema.c(0xFFF0FDFA) else Tema.c(0xFFFFFFFF), 12, if (activo) teal else Tema.c(0xFFE5E7EB))
                .apply { setStroke(px(if (activo) 2 else 1), if (activo) teal else Tema.c(0xFFE5E7EB)) }
            addView(icono(iconoTipo(t.codigo), teal, 20))
            addView(texto(t.nombre, R.color.consora_navy, 13f, negrita = activo).apply {
                layoutParams = LinearLayout.LayoutParams(0, -2, 1f).apply { marginStart = px(8) }
            })
            isClickable = true
            setOnClickListener { elegido = t; armarFormulario() }
        }
    }

    private fun detalleFormulario(t: TipoReclamo): View {
        val caja = LinearLayout(requireContext()).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(0, px(12), 0, 0)
        }
        caja.addView(texto("ℹ ${t.descripcion}", R.color.consora_gray, 13f).apply { setPadding(0, 0, 0, px(10)) })
        val inflador = LayoutInflater.from(requireContext())
        fun campo(hint: String, lineas: Int): TextInputEditText {
            val til = inflador.inflate(R.layout.campo_texto, caja, false) as TextInputLayout
            til.hint = hint
            til.layoutParams = LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = px(10) }
            caja.addView(til)
            return til.findViewById<TextInputEditText>(R.id.campo).apply {
                inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES or
                    (if (lineas > 1) InputType.TYPE_TEXT_FLAG_MULTI_LINE else 0)
                if (lineas > 1) { minLines = lineas; gravity = Gravity.TOP }
            }
        }
        val etDonde = campo("¿Dónde? (opcional, ej.: palier del 3° piso)", 1)
        val etQue = campo("Contá qué pasa", 4)
        val tvError = texto("", 0, 13f, colorDirecto = Tema.c(0xFFDC2626)).apply { visibility = View.GONE; gravity = Gravity.START }
        caja.addView(tvError)
        caja.addView(MaterialButton(requireContext()).apply {
            text = "Enviar aviso al administrador"
            layoutParams = LinearLayout.LayoutParams(-1, -2).apply { topMargin = px(6) }
            setOnClickListener {
                if (!Obligatorios.completos(caja)) return@setOnClickListener
                val descripcion = etQue.text?.toString()?.trim().orEmpty()
                if (descripcion.length < 5) {
                    tvError.text = "Contá en pocas palabras qué pasa."; tvError.visibility = View.VISIBLE
                    return@setOnClickListener
                }
                val u = main.usuario ?: return@setOnClickListener
                isEnabled = false
                viewLifecycleOwner.lifecycleScope.launch {
                    val prioridad = repo.crear(u, idConsorcio, t, etDonde.text?.toString().orEmpty(), descripcion.take(2000))
                    if (prioridad == null) { isEnabled = true; return@launch } // el servidor lo rechazó (ya se mostró el motivo)
                    avisar("Le avisamos al administrador." + if (prioridad == Reclamo.ALTA) " Si hay riesgo, llamá también a emergencias." else "")
                    elegido = null
                    armarFormulario()
                    armarLista(repo.mios(u.id))
                }
            }
        })
        return caja
    }

    private fun armarLista(reclamos: List<Reclamo>) {
        lista.removeAllViews()
        val card = tarjeta(lista)
        card.addView(titulo("Mis reclamos"))
        if (reclamos.isEmpty()) {
            card.addView(texto("No hiciste reclamos todavía.", R.color.consora_gray, 14f).apply { setPadding(0, px(10), 0, 0) })
            return
        }
        reclamos.forEachIndexed { i, r ->
            card.addView(LinearLayout(requireContext()).apply {
                setPadding(0, px(14), 0, px(4))
                addView(iconoCuadrado(r.codigoTipo, color(R.color.consora_teal), Tema.c(0xFFF0FDFA), 38))
                addView(LinearLayout(requireContext()).apply {
                    orientation = LinearLayout.VERTICAL
                    layoutParams = LinearLayout.LayoutParams(0, -2, 1f).apply { marginStart = px(12) }
                    addView(LinearLayout(requireContext()).apply {
                        gravity = Gravity.CENTER_VERTICAL
                        addView(texto(r.tipo, R.color.consora_navy, 14f, negrita = true).apply { layoutParams = LinearLayout.LayoutParams(0, -2, 1f) })
                        addView(pastillaEstado(r))
                    })
                    addView(texto(haceCuanto(r.creadoEn) + (r.ubicacion?.let { " · $it" } ?: ""), R.color.consora_gray, 12f).apply { setPadding(0, px(2), 0, 0) })
                    addView(texto(r.descripcion, R.color.consora_navy, 13f).apply { setPadding(0, px(4), 0, 0) })
                    r.respuesta?.let { addView(cajaRespuesta(it)) }
                })
            })
            if (i < reclamos.lastIndex) card.addView(View(requireContext()).apply {
                setBackgroundColor(Tema.c(0xFFF1F5F9))
                layoutParams = LinearLayout.LayoutParams(-1, px(1)).apply { topMargin = px(10) }
            })
        }
    }
}

/**
 * Administrador o asistente: reclamos de sus edificios divididos por prioridad (rojo, naranja y amarillo).
 */
class NotificacionesFragment : ReclamosBase(), Recargable {

    // Sincronización en vivo: MainActivity la llama cuando hay cambios en el servidor
    override fun recargar() { if (view != null) cargar() }

    private var estado = "abiertos"
    private var prioridad: String? = null
    private lateinit var content: LinearLayout
    private lateinit var raiz: View

    override fun onCreateView(inflater: LayoutInflater, container: ViewGroup?, savedInstanceState: Bundle?): View {
        raiz = inflateSection(inflater, container, getString(R.string.notificaciones), "Reclamos de los vecinos por prioridad")
        content = raiz.findViewById(R.id.sectionContent)
        cargar()
        return raiz
    }

    private fun cargar() {
        val u = main.usuario ?: return
        viewLifecycleOwner.lifecycleScope.launch {
            val resumen = repo.resumen(u)
            val resueltos = repo.resueltos(u)
            val reclamos = repo.bandeja(u, estado, prioridad)
            dibujar(resumen, resueltos, reclamos)
            // Lo que se mostró queda visto; la campana se actualiza
            repo.marcarVistos(reclamos.filter { !it.visto }.map { it.id })
            actualizarCampana(this@NotificacionesFragment, raiz, u)
        }
    }

    private fun dibujar(resumen: ResumenReclamos, resueltos: Int, reclamos: List<Reclamo>) {
        content.removeAllViews()
        content.addView(LinearLayout(requireContext()).apply {
            Reclamo.PRIORIDADES.forEachIndexed { i, p ->
                val e = EstiloPrioridad.de(p)
                val activa = prioridad == p
                addView(LinearLayout(requireContext()).apply {
                    orientation = LinearLayout.VERTICAL
                    setPadding(px(14), px(12), px(10), px(12))
                    background = redondeado(e.suave, 16).apply { setStroke(px(if (activa) 3 else 1), if (activa) e.tono else e.borde) }
                    layoutParams = LinearLayout.LayoutParams(0, -2, 1f).apply { if (i > 0) marginStart = px(8) }
                    addView(icono(R.drawable.ic_rec_alerta, e.tono, 20))
                    addView(texto(resumen.de(p).toString(), 0, 26f, negrita = true, colorDirecto = e.tono).apply { gravity = Gravity.START; setPadding(0, px(4), 0, 0) })
                    addView(texto("Prioridad ${e.nombre.lowercase()}", 0, 12f, negrita = true, colorDirecto = e.tono).apply { gravity = Gravity.START })
                    isClickable = true
                    setOnClickListener { prioridad = if (activa) null else p; estado = "abiertos"; cargar() }
                })
            }
        })

        content.addView(LinearLayout(requireContext()).apply {
            gravity = Gravity.CENTER_VERTICAL
            setPadding(0, px(16), 0, px(4))
            listOf("abiertos" to "Abiertos", "resueltos" to "Resueltos ($resueltos)", "todos" to "Todos").forEach { (v, t) ->
                val activo = estado == v
                addView(pastilla(t, if (activo) color(R.color.consora_activo) else Tema.c(0xFFFFFFFF), if (activo) Color.WHITE else color(R.color.consora_navy),
                    borde = if (activo) null else Tema.c(0xFFE5E7EB)).apply {
                    textSize = 13f
                    setPadding(px(14), px(7), px(14), px(7))
                    layoutParams = LinearLayout.LayoutParams(-2, -2).apply { marginEnd = px(8) }
                    setOnClickListener { estado = v; cargar() }
                })
            }
        })
        if (resumen.nuevos > 0) content.addView(texto("${resumen.nuevos} sin leer", R.color.consora_gray, 12f).apply { setPadding(px(2), px(6), 0, 0) })

        if (reclamos.isEmpty()) {
            content.addEmptyState(R.drawable.ic_campana, "Sin reclamos",
                if (estado == "abiertos") "No hay reclamos abiertos con este filtro." else "No hay reclamos para mostrar.")
            return
        }
        reclamos.forEach { content.addView(tarjetaReclamo(it)) }
    }

    private fun tarjetaReclamo(r: Reclamo): View {
        val e = EstiloPrioridad.de(r.prioridad)
        val franja = if (r.resuelto) Tema.c(0xFFD1D5DB) else e.tono
        val cuerpo = LinearLayout(requireContext()).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(px(14), px(14), px(14), px(12))
            layoutParams = LinearLayout.LayoutParams(0, -2, 1f)
        }
        cuerpo.addView(LinearLayout(requireContext()).apply {
            gravity = Gravity.CENTER_VERTICAL
            addView(pastilla(e.nombre.uppercase(), e.pastilla, e.textoPastilla))
            if (!r.visto) addView(pastilla("Nuevo", Tema.c(0xFFDC2626), Color.WHITE).apply {
                layoutParams = LinearLayout.LayoutParams(-2, -2).apply { marginStart = px(6) }
            })
            addView(View(requireContext()).apply { layoutParams = LinearLayout.LayoutParams(0, 0, 1f) })
            addView(pastillaEstado(r))
        })
        cuerpo.addView(LinearLayout(requireContext()).apply {
            gravity = Gravity.CENTER_VERTICAL
            setPadding(0, px(10), 0, 0)
            addView(iconoCuadrado(r.codigoTipo, e.tono, e.suave, 36))
            addView(texto(r.tipo, R.color.consora_navy, 15f, negrita = true).apply {
                layoutParams = LinearLayout.LayoutParams(0, -2, 1f).apply { marginStart = px(10) }
            })
        })
        cuerpo.addView(LinearLayout(requireContext()).apply {
            gravity = Gravity.CENTER_VERTICAL
            setPadding(0, px(10), 0, 0)
            addView(texto(r.vecino.split(" ").filter { it.isNotBlank() }.take(2).joinToString("") { it.take(1) }.uppercase(),
                0, 11f, negrita = true, colorDirecto = Color.WHITE).apply {
                background = redondeado(color(R.color.consora_teal), 50)
                layoutParams = LinearLayout.LayoutParams(px(28), px(28))
            })
            addView(texto("${r.vecino} · ${r.consorcio}${r.unidad?.let { ", $it" } ?: ""}", R.color.consora_gray, 12f).apply {
                layoutParams = LinearLayout.LayoutParams(0, -2, 1f).apply { marginStart = px(8) }
            })
        })
        cuerpo.addView(texto(listOfNotNull(r.ubicacion?.let { "📍 $it" }, haceCuanto(r.creadoEn)).joinToString(" · "), R.color.consora_gray, 12f)
            .apply { setPadding(0, px(6), 0, 0) })
        cuerpo.addView(texto(r.descripcion, R.color.consora_navy, 14f).apply { setPadding(0, px(8), 0, 0) })
        r.respuesta?.let { cuerpo.addView(cajaRespuesta(it, r.atendidoPor)) }

        cuerpo.addView(LinearLayout(requireContext()).apply {
            setPadding(0, px(8), 0, 0)
            fun boton(t: String, relleno: Boolean, accion: () -> Unit) = addView(MaterialButton(requireContext(),
                null, if (relleno) com.google.android.material.R.attr.materialButtonStyle else com.google.android.material.R.attr.materialButtonOutlinedStyle).apply {
                text = t
                textSize = 13f
                insetTop = 0; insetBottom = 0
                minHeight = px(40)
                layoutParams = LinearLayout.LayoutParams(-2, -2).apply { marginEnd = px(8) }
                setOnClickListener { accion() }
            })
            if (r.estado == Reclamo.PENDIENTE) boton("Tomar", false) { cambiar(r, Reclamo.EN_CURSO, null, "El reclamo de ${r.vecino} quedó en curso.") }
            if (!r.resuelto) boton("Resolver", true) { pedirRespuesta(r) }
            else boton("Reabrir", false) { cambiar(r, Reclamo.PENDIENTE, null, "El reclamo volvió a pendientes.") }
        })

        return MaterialCardView(requireContext()).apply {
            radius = 16 * dp
            cardElevation = 2 * dp
            alpha = if (r.resuelto) .75f else 1f
            layoutParams = LinearLayout.LayoutParams(-1, -2).apply { topMargin = px(12) }
            addView(LinearLayout(requireContext()).apply {
                addView(View(requireContext()).apply {
                    setBackgroundColor(franja)
                    layoutParams = LinearLayout.LayoutParams(px(6), -1)
                })
                addView(cuerpo)
            })
        }
    }

    private fun pedirRespuesta(r: Reclamo) {
        val til = LayoutInflater.from(requireContext()).inflate(R.layout.campo_texto, null, false) as TextInputLayout
        til.hint = "Respuesta para el vecino (opcional)"
        val et = til.findViewById<TextInputEditText>(R.id.campo).apply {
            setText(r.respuesta.orEmpty())
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES or InputType.TYPE_TEXT_FLAG_MULTI_LINE
            minLines = 3
            gravity = Gravity.TOP
        }
        MaterialAlertDialogBuilder(requireContext())
            .setTitle("Resolver reclamo")
            .setMessage("${r.tipo} · ${r.vecino}")
            .setView(android.widget.FrameLayout(requireContext()).apply {
                setPadding(px(20), px(8), px(20), 0)
                addView(til)
            })
            .setNegativeButton("Volver", null)
            .setPositiveButton("Marcar como resuelto") { _, _ ->
                cambiar(r, Reclamo.RESUELTO, et.text?.toString(), "Se marcó como resuelto el reclamo de ${r.vecino}.")
            }
            .show()
    }

    private fun cambiar(r: Reclamo, nuevo: String, respuesta: String?, mensaje: String) {
        val u = main.usuario ?: return
        viewLifecycleOwner.lifecycleScope.launch {
            repo.cambiarEstado(r.id, nuevo, respuesta, u.id)
            avisar(mensaje)
            cargar()
        }
    }
}
