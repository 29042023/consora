package com.example.consora_mobile.ui

import android.graphics.Color
import android.os.Bundle
import android.text.InputType
import android.view.Gravity
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.FrameLayout
import android.widget.GridLayout
import android.widget.HorizontalScrollView
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.core.os.bundleOf
import androidx.lifecycle.lifecycleScope
import com.example.consora_mobile.MainActivity
import com.example.consora_mobile.R
import com.example.consora_mobile.data.EspacioComun
import com.example.consora_mobile.data.ReservaEspacio
import com.example.consora_mobile.data.ReservaRepository
import com.google.android.material.bottomsheet.BottomSheetBehavior
import com.google.android.material.bottomsheet.BottomSheetDialog
import com.google.android.material.button.MaterialButton
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import com.google.android.material.materialswitch.MaterialSwitch
import com.google.android.material.snackbar.Snackbar
import com.google.android.material.textfield.MaterialAutoCompleteTextView
import com.google.android.material.textfield.TextInputEditText
import com.google.android.material.textfield.TextInputLayout
import kotlinx.coroutines.launch
import java.time.LocalDate

/**
 * Espacios comunes de un consorcio, para el administrador (o su asistente): define qué se puede reservar
 * (pileta, SUM, gimnasio...), con qué horarios y reglas, y ve quién reservó cada turno.
 */
class EspaciosFragment : ReservasBase(), Recargable {

    // Sincronización en vivo: MainActivity la llama cuando hay cambios en el servidor
    override fun recargar() { if (view != null) cargar() }

    private val repo by lazy { ReservaRepository(requireContext()) }
    private val main get() = requireActivity() as MainActivity
    private val idConsorcio get() = requireArguments().getLong(ARG_ID)
    private val nombreConsorcio get() = requireArguments().getString(ARG_NOMBRE).orEmpty()

    private var espacios = emptyList<EspacioComun>()
    private var reservas = emptyList<ReservaEspacio>()
    private var filtro: Long? = null

    private lateinit var content: LinearLayout

    override fun onCreateView(inflater: LayoutInflater, container: ViewGroup?, savedInstanceState: Bundle?): View {
        val view = inflateSection(inflater, container, "Reservas", "Espacios comunes de $nombreConsorcio")
        content = view.findViewById(R.id.sectionContent)
        view.showFab(R.string.espacios_nuevo) { abrirFormulario(null) }
        cargar()
        return view
    }

    private fun cargar() {
        viewLifecycleOwner.lifecycleScope.launch {
            espacios = repo.espacios(idConsorcio, soloActivos = false)
            reservas = repo.proximas(idConsorcio)
            if (isAdded) dibujar()
        }
    }

    private fun dibujar() {
        content.removeAllViews()

        // Números rápidos
        val hoy = LocalDate.now()
        content.addView(LinearLayout(requireContext()).apply {
            listOf(
                Triple("${espacios.count { it.activo }}", "espacios\nactivos", Tema.c(0xFF2563EB)),
                Triple("${reservas.size}", "reservas\npróximas", Tema.c(0xFF059669)),
                Triple("${reservas.count { it.fecha == hoy }}", "reservas\npara hoy", Tema.c(0xFFEA580C)),
            ).forEachIndexed { i, (valor, etiqueta, tono) ->
                addView(LinearLayout(requireContext()).apply {
                    orientation = LinearLayout.VERTICAL
                    setPadding(px(14), px(12), px(14), px(12))
                    background = redondeado(Tema.c(0xFFFFFFFF), 18, color(R.color.consora_divider))
                    layoutParams = LinearLayout.LayoutParams(0, -2, 1f).apply { if (i > 0) marginStart = px(10) }
                    addView(texto(valor, 0, 22f, negrita = true, colorDirecto = tono).apply { gravity = Gravity.START })
                    addView(texto(etiqueta, R.color.consora_gray, 12f))
                })
            }
        })

        // Espacios
        content.addView(texto("Espacios y actividades", R.color.consora_navy, 17f, negrita = true).apply { setPadding(0, px(20), 0, px(4)) })
        content.addView(texto("Tocá uno para ver sus reservas.", R.color.consora_gray, 13f))
        if (espacios.isEmpty()) {
            content.addEmptyState(R.drawable.ic_nav_reservas, "Sin espacios",
                "Cargá la pileta, el SUM, el gimnasio o lo que tenga el edificio para que los vecinos puedan reservar.")
        } else {
            val fila = LinearLayout(requireContext()).apply { orientation = LinearLayout.HORIZONTAL; setPadding(0, px(8), 0, px(4)) }
            espacios.forEach { e ->
                fila.addView(tarjetaEspacio(e, e.id == filtro) {
                    addView(texto("📅 ${e.proximas} ${if (e.proximas == 1) "reserva próxima" else "reservas próximas"}", R.color.consora_teal_dark, 12f, negrita = true).apply {
                        setPadding(0, px(2), 0, 0)
                    })
                    addView(LinearLayout(requireContext()).apply {
                        gravity = Gravity.END or Gravity.CENTER_VERTICAL
                        setPadding(0, px(6), 0, 0)
                        addView(botonIcono(R.drawable.ic_edit_espacio, color(R.color.consora_navy)) { abrirFormulario(e) })
                        addView(botonIcono(if (e.activo) R.drawable.ic_pausa_espacio else R.drawable.ic_play_espacio, color(R.color.consora_navy)) { pausar(e) })
                        addView(botonIcono(R.drawable.ic_borrar_espacio, color(R.color.consora_error)) { eliminar(e) })
                    })
                }.apply {
                    setOnClickListener { filtro = if (filtro == e.id) null else e.id; dibujar() }
                })
            }
            content.addView(HorizontalScrollView(requireContext()).apply {
                isHorizontalScrollBarEnabled = false
                clipToPadding = false
                layoutParams = LinearLayout.LayoutParams(-1, -2).apply { marginStart = -px(20); marginEnd = -px(20) }
                setPadding(px(20), 0, px(20), 0)
                addView(fila)
            })
        }

        // Próximas reservas
        val cuerpo = tarjeta(content)
        val visibles = reservas.filter { filtro == null || it.idEspacio == filtro }
        cuerpo.addView(LinearLayout(requireContext()).apply {
            gravity = Gravity.CENTER_VERTICAL
            addView(titulo("Próximas reservas").apply { layoutParams = LinearLayout.LayoutParams(0, -2, 1f) })
            espacios.firstOrNull { it.id == filtro }?.let { e ->
                addView(pastilla("${e.nombre}  ✕", estilo(e.tipo).tonoSuave, estilo(e.tipo).tono).apply {
                    setOnClickListener { filtro = null; dibujar() }
                })
            }
        })
        if (visibles.isEmpty()) {
            cuerpo.addView(texto("No hay reservas próximas.", R.color.consora_gray, 14f).apply { setPadding(0, px(6), 0, 0) })
        }
        visibles.forEachIndexed { i, r -> cuerpo.addView(filaReserva(r, i > 0)) }
        // Espacio para que el botón flotante no tape la última reserva
        content.addView(View(requireContext()).apply { layoutParams = LinearLayout.LayoutParams(-1, px(80)) })
    }

    private fun filaReserva(r: ReservaEspacio, separador: Boolean) = LinearLayout(requireContext()).apply {
        orientation = LinearLayout.VERTICAL
        if (separador) addView(View(requireContext()).apply {
            setBackgroundColor(color(R.color.consora_divider))
            layoutParams = LinearLayout.LayoutParams(-1, 1)
        })
        val est = estilo(r.tipo)
        addView(LinearLayout(requireContext()).apply {
            gravity = Gravity.CENTER_VERTICAL
            setPadding(0, px(10), 0, px(10))
            addView(fechaChica(r.fecha, est))
            addView(LinearLayout(requireContext()).apply {
                orientation = LinearLayout.VERTICAL
                layoutParams = LinearLayout.LayoutParams(0, -2, 1f).apply { marginStart = px(12) }
                addView(LinearLayout(requireContext()).apply {
                    gravity = Gravity.CENTER_VERTICAL
                    addView(icono(est.icono, est.tono, 15).apply { layoutParams = LinearLayout.LayoutParams(px(15), px(15)).apply { marginEnd = px(5) } })
                    addView(texto("${r.espacio} · ${hora(r.desde)} a ${hora(r.hasta)}", R.color.consora_navy, 14f, negrita = true))
                })
                addView(LinearLayout(requireContext()).apply {
                    gravity = Gravity.CENTER_VERTICAL
                    setPadding(0, px(6), 0, 0)
                    addView(avatar(r.usuario, r.imgUsuario))
                    addView(texto(listOfNotNull(r.usuario, r.unidad?.let { "Unidad $it" }).joinToString(" · "), R.color.consora_gray, 12f).apply {
                        setPadding(px(6), 0, 0, 0)
                    })
                })
                val extra = listOfNotNull(
                    when (r.invitados) { 0 -> null; 1 -> "1 invitado"; else -> "${r.invitados} invitados" },
                    r.costo?.let(::moneda),
                )
                if (extra.isNotEmpty()) addView(texto(extra.joinToString(" · "), R.color.consora_gray, 12f).apply { setPadding(0, px(2), 0, 0) })
            })
            addView(botonIcono(R.drawable.ic_borrar_espacio, color(R.color.consora_error)) { cancelarReserva(r) })
        })
    }

    private fun avatar(nombre: String, img: String?) = FrameLayout(requireContext()).apply {
        layoutParams = LinearLayout.LayoutParams(px(22), px(22))
        val tv = TextView(requireContext()).apply {
            gravity = Gravity.CENTER
            textSize = 9f
            setTextColor(Color.WHITE)
            setTypeface(typeface, android.graphics.Typeface.BOLD)
            background = redondeado(color(R.color.consora_teal), 50)
        }
        val iv = ImageView(requireContext()).apply {
            scaleType = ImageView.ScaleType.CENTER_CROP
            clipToOutline = true
            background = redondeado(Tema.c(0xFFFFFFFF), 50)
        }
        addView(tv, FrameLayout.LayoutParams(-1, -1))
        addView(iv, FrameLayout.LayoutParams(-1, -1))
        mostrarAvatar(viewLifecycleOwner.lifecycleScope, tv, iv, nombre, img)
    }

    private fun botonIcono(icono: Int, tono: Int, accion: () -> Unit) = FrameLayout(requireContext()).apply {
        layoutParams = LinearLayout.LayoutParams(px(34), px(34)).apply { marginStart = px(2) }
        foreground = requireContext().obtainStyledAttributes(intArrayOf(android.R.attr.selectableItemBackgroundBorderless)).use { it.getDrawable(0) }
        addView(icono(icono, tono, 18).apply { layoutParams = FrameLayout.LayoutParams(px(18), px(18), Gravity.CENTER) })
        setOnClickListener { accion() }
    }

    // ------------------------------------------------------------------ acciones

    private fun avisar(texto: String) = view?.let { Snackbar.make(it, texto, Snackbar.LENGTH_LONG).show() }

    private fun pausar(e: EspacioComun) {
        viewLifecycleOwner.lifecycleScope.launch {
            repo.cambiarActivo(e.id, !e.activo)?.let { avisar(it); return@launch }
            avisar(if (e.activo) "${e.nombre} quedó pausado: nadie puede reservarlo." else "${e.nombre} vuelve a estar disponible.")
            cargar()
        }
    }

    private fun eliminar(e: EspacioComun) {
        MaterialAlertDialogBuilder(requireContext())
            .setTitle("Eliminar ${e.nombre}")
            .setMessage("Se borra el espacio y su historial de reservas.")
            .setNegativeButton("Volver", null)
            .setPositiveButton("Eliminar") { _, _ ->
                viewLifecycleOwner.lifecycleScope.launch {
                    avisar(repo.eliminar(e) ?: "Se eliminó ${e.nombre}.")
                    if (filtro == e.id) filtro = null
                    cargar()
                }
            }
            .show()
    }

    private fun cancelarReserva(r: ReservaEspacio) {
        MaterialAlertDialogBuilder(requireContext())
            .setTitle("Cancelar reserva")
            .setMessage("¿Cancelar la reserva de ${r.usuario} (${r.espacio}, ${diaCorto(r.fecha)} a las ${hora(r.desde)})? Se libera el turno.")
            .setNegativeButton("Volver", null)
            .setPositiveButton("Cancelar reserva") { _, _ ->
                val usuario = main.usuario ?: return@setPositiveButton
                viewLifecycleOwner.lifecycleScope.launch {
                    repo.cancelar(r.id, usuario.id)
                    avisar("Se canceló la reserva de ${r.usuario}.")
                    cargar()
                }
            }
            .show()
    }

    // ------------------------------------------------------------------ formulario

    private fun abrirFormulario(inicial: EspacioComun?) {
        val ctx = requireContext()
        val dialogo = BottomSheetDialog(ctx)
        var tipo = inicial?.tipo ?: "pileta"
        val form = LinearLayout(ctx).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(px(20), px(8), px(20), px(56))
        }
        form.addView(texto(if (inicial == null) "Nuevo espacio o actividad" else "Editar ${inicial.nombre}", R.color.consora_navy, 20f, negrita = true))

        fun seccion(t: String) = form.addView(texto(t.uppercase(), R.color.consora_teal_dark, 12f, negrita = true).apply {
            letterSpacing = .06f
            setPadding(0, px(18), 0, px(8))
        })

        val inflador = LayoutInflater.from(ctx)

        /** Campo de texto con borde; devuelve la caja y el campo. */
        fun campo(hint: String, valor: String?, tipoInput: Int = InputType.TYPE_CLASS_TEXT, lineas: Int = 1, peso: Float? = null): Pair<TextInputLayout, TextInputEditText> {
            val til = inflador.inflate(R.layout.campo_texto, form, false) as TextInputLayout
            val edit = til.findViewById<TextInputEditText>(R.id.campo).apply {
                setText(valor.orEmpty())
                inputType = tipoInput
                if (lineas > 1) { minLines = lineas; gravity = Gravity.TOP }
            }
            til.hint = hint
            til.layoutParams = if (peso != null) LinearLayout.LayoutParams(0, -2, peso) else LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = px(10) }
            return til to edit
        }

        fun desplegable(hint: String, opciones: List<String>, elegida: String, peso: Float): Pair<TextInputLayout, MaterialAutoCompleteTextView> {
            val til = inflador.inflate(R.layout.campo_desplegable, form, false) as TextInputLayout
            val auto = til.findViewById<MaterialAutoCompleteTextView>(R.id.campo).apply {
                setSimpleItems(opciones.toTypedArray())
                setText(elegida, false)
            }
            til.hint = hint
            til.layoutParams = LinearLayout.LayoutParams(0, -2, peso)
            return til to auto
        }

        fun filaDe(vararg vistas: View) = LinearLayout(ctx).apply {
            layoutParams = LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = px(10) }
            vistas.forEachIndexed { i, v ->
                if (i > 0) (v.layoutParams as LinearLayout.LayoutParams).marginStart = px(10)
                addView(v)
            }
        }

        // Qué se reserva: grilla de tipos
        seccion("Qué se reserva")
        val grilla = GridLayout(ctx).apply { columnCount = 4 }
        val opcionesTipo = mutableListOf<Pair<String, LinearLayout>>()
        fun pintarTipos() = opcionesTipo.forEach { (valor, v) ->
            val est = estilo(valor)
            v.background = redondeado(if (valor == tipo) est.tonoSuave else Tema.c(0xFFFFFFFF), 14, if (valor == tipo) est.tono else color(R.color.consora_divider))
        }
        EspacioComun.TIPOS.forEach { (valor, nombre) ->
            val est = estilo(valor)
            val v = LinearLayout(ctx).apply {
                orientation = LinearLayout.VERTICAL
                gravity = Gravity.CENTER
                setPadding(0, px(10), 0, px(8))
                layoutParams = GridLayout.LayoutParams(GridLayout.spec(GridLayout.UNDEFINED), GridLayout.spec(GridLayout.UNDEFINED, 1f)).apply {
                    width = 0; setMargins(px(3), px(3), px(3), px(3))
                }
                addView(icono(est.icono, est.tono, 22))
                addView(texto(nombre, 0, 11f, colorDirecto = color(R.color.consora_navy)).apply { setPadding(0, px(4), 0, 0) })
                setOnClickListener { tipo = valor; pintarTipos() }
            }
            opcionesTipo += valor to v
            grilla.addView(v)
        }
        pintarTipos()
        form.addView(grilla)

        val (tilNombre, etNombre) = campo("Nombre (ej.: Pileta, SUM, Cancha de pádel)", inicial?.nombre)
        val (tilDescripcion, etDescripcion) = campo("Descripción (opcional)", inicial?.descripcion)
        form.addView(tilNombre.apply { (layoutParams as LinearLayout.LayoutParams).topMargin = px(12) })
        form.addView(tilDescripcion)

        // Horarios
        seccion("Horarios y turnos")
        val horas = (0..24).map { "%02d:00".format(it) }
        val (tilDesde, acDesde) = desplegable("Abre", horas.dropLast(1), hora(inicial?.desde ?: 8), 1f)
        val (tilHasta, acHasta) = desplegable("Cierra", horas.drop(1), "%02d:00".format(inicial?.hasta ?: 22), 1f)
        val duraciones = (1..6).map { "$it ${if (it == 1) "hora" else "horas"}" }
        val (tilDuracion, acDuracion) = desplegable("Turno", duraciones, duraciones[(inicial?.duracion ?: 1) - 1], 1f)
        form.addView(filaDe(tilDesde, tilHasta, tilDuracion))

        // Capacidad y costo
        seccion("Capacidad y costo")
        val numero = InputType.TYPE_CLASS_NUMBER
        val (tilCapacidad, etCapacidad) = campo("Capacidad", (inicial?.capacidad ?: 10).toString(), numero, peso = 1f)
        val (tilInvitados, etInvitados) = campo("Invitados por reserva", (inicial?.maxInvitados ?: 0).toString(), numero, peso = 1f)
        form.addView(filaDe(tilCapacidad, tilInvitados))
        val (tilReservas, etReservas) = campo("Reservas por vecino", (inicial?.maxReservas ?: 2).toString(), numero, peso = 1f)
        val (tilCosto, etCosto) = campo("Costo por turno ($, opcional)", inicial?.costo?.toLong()?.toString(), numero, peso = 1f)
        form.addView(filaDe(tilReservas, tilCosto))

        seccion("Normas")
        val (tilNormas, etNormas) = campo("Normas, una por renglón (opcional)", inicial?.normas?.joinToString("\n"),
            InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE, 3)
        form.addView(tilNormas)

        val swActivo = MaterialSwitch(ctx).apply {
            text = "Disponible para reservar"
            isChecked = inicial?.activo ?: true
        }
        form.addView(swActivo)

        val tvError = texto("", R.color.consora_error, 13f).apply { visibility = View.GONE; setPadding(0, px(8), 0, 0) }
        form.addView(tvError)

        form.addView(MaterialButton(ctx).apply {
            text = if (inicial == null) "Crear espacio" else "Guardar cambios"
            layoutParams = LinearLayout.LayoutParams(-1, -2).apply { topMargin = px(14) }
            setOnClickListener {
                if (!Obligatorios.completos(form)) return@setOnClickListener
                val desde = horas.indexOf(acDesde.text.toString())
                val hasta = horas.indexOf(acHasta.text.toString())
                val duracion = duraciones.indexOf(acDuracion.text.toString()) + 1
                val errores = buildList {
                    if (etNombre.text.isNullOrBlank()) add("Poné el nombre del espacio o actividad.")
                    if (desde + duracion > hasta) add("Con ese horario no entra ningún turno: revisá apertura, cierre y duración.")
                }
                if (errores.isNotEmpty()) {
                    tvError.text = errores.joinToString("\n"); tvError.visibility = View.VISIBLE
                    return@setOnClickListener
                }
                val espacio = EspacioComun(
                    id = inicial?.id ?: 0, idConsorcio = idConsorcio, nombre = etNombre.text.toString().trim().take(60), tipo = tipo,
                    descripcion = etDescripcion.text?.toString()?.trim()?.ifBlank { null },
                    capacidad = etCapacidad.text.toString().toIntOrNull()?.coerceIn(1, 500) ?: 10,
                    maxInvitados = etInvitados.text.toString().toIntOrNull()?.coerceIn(0, 200) ?: 0,
                    duracion = duracion, desde = desde, hasta = hasta,
                    costo = etCosto.text.toString().toDoubleOrNull()?.takeIf { it > 0 },
                    normas = etNormas.text.toString().lines().map { it.trim() }.filter { it.isNotEmpty() },
                    maxReservas = etReservas.text.toString().toIntOrNull()?.coerceIn(1, 20) ?: 2,
                    activo = swActivo.isChecked,
                )
                viewLifecycleOwner.lifecycleScope.launch {
                    repo.guardar(espacio) ?: return@launch // el servidor lo rechazó (ya se mostró el motivo)
                    dialogo.dismiss()
                    avisar(if (inicial == null) "${espacio.nombre} ya se puede reservar." else "Se guardaron los cambios de ${espacio.nombre}.")
                    cargar()
                }
            }
        })

        dialogo.setContentView(ScrollView(ctx).apply { addView(form) })
        dialogo.behavior.state = BottomSheetBehavior.STATE_EXPANDED
        dialogo.behavior.skipCollapsed = true
        dialogo.show()
    }

    companion object {
        private const val ARG_ID = "id_consorcio"
        private const val ARG_NOMBRE = "nombre"

        fun newInstance(idConsorcio: Long, nombre: String) = EspaciosFragment().apply {
            arguments = bundleOf(ARG_ID to idConsorcio, ARG_NOMBRE to nombre)
        }
    }
}
