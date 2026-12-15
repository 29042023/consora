package com.example.consora_mobile.ui

import android.graphics.Color
import android.graphics.Paint
import android.os.Bundle
import android.view.Gravity
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.FrameLayout
import android.widget.GridLayout
import android.widget.HorizontalScrollView
import android.widget.LinearLayout
import androidx.lifecycle.lifecycleScope
import com.example.consora_mobile.MainActivity
import com.example.consora_mobile.R
import com.example.consora_mobile.data.ConsorcioRepository
import com.example.consora_mobile.data.EspacioComun
import com.example.consora_mobile.data.ReservaEspacio
import com.example.consora_mobile.data.ReservaRepository
import com.example.consora_mobile.data.TurnoEspacio
import com.google.android.material.button.MaterialButton
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import com.google.android.material.snackbar.Snackbar
import kotlinx.coroutines.launch
import java.time.LocalDate
import java.time.format.TextStyle

/**
 * Reservas de los espacios comunes del edificio del propietario: elige un espacio, el día y un turno libre.
 * Los espacios los define el administrador; las reservas se guardan en la base (tablas espacio_comun y reserva).
 */
class ReservasFragment : ReservasBase() {

    private val repo by lazy { ReservaRepository(requireContext()) }
    private val main get() = requireActivity() as MainActivity

    private val hoy = LocalDate.now()
    private var idConsorcio = 0L
    private var espacios = emptyList<EspacioComun>()
    private var espacio: EspacioComun? = null
    private var dia = hoy
    private var turnos = emptyList<TurnoEspacio>()
    private var turno: TurnoEspacio? = null
    private var invitados = 0
    private var misReservas = emptyList<ReservaEspacio>()

    private lateinit var content: LinearLayout
    private lateinit var tarjetas: LinearLayout
    private lateinit var detalle: LinearLayout
    private lateinit var resumen: LinearLayout
    private lateinit var lista: LinearLayout

    override fun onCreateView(inflater: LayoutInflater, container: ViewGroup?, savedInstanceState: Bundle?): View {
        val view = inflateSection(inflater, container, getString(R.string.nav_reservas), "Espacios comunes de tu edificio")
        content = view.findViewById(R.id.sectionContent)

        tarjetas = LinearLayout(requireContext()).apply { orientation = LinearLayout.HORIZONTAL; setPadding(0, px(2), 0, px(10)) }
        content.addView(HorizontalScrollView(requireContext()).apply {
            isHorizontalScrollBarEnabled = false
            clipToPadding = false
            layoutParams = LinearLayout.LayoutParams(-1, -2).apply { marginStart = -px(20); marginEnd = -px(20) }
            setPadding(px(20), 0, px(20), 0)
            addView(tarjetas)
        })
        detalle = seccion()
        resumen = seccion()
        lista = seccion()
        cargarTodo()
        return view
    }

    private fun seccion() = LinearLayout(requireContext()).apply {
        orientation = LinearLayout.VERTICAL
        content.addView(this)
    }

    private fun cargarTodo() {
        val usuario = main.usuario ?: return
        viewLifecycleOwner.lifecycleScope.launch {
            val consorcio = ConsorcioRepository(requireContext()).listarVisibles(usuario).firstOrNull()
            if (consorcio == null) {
                content.addEmptyState(R.drawable.ic_nav_reservas, "Sin edificio", "Todavía no tenés una unidad asignada.")
                return@launch
            }
            idConsorcio = consorcio.id
            view?.findViewById<android.widget.TextView>(R.id.tvSectionSubtitle)?.text = "Espacios comunes de ${consorcio.nombre}"
            espacios = repo.espacios(idConsorcio, soloActivos = true)
            if (espacios.isEmpty()) {
                content.addEmptyState(R.drawable.ic_nav_reservas, "Sin espacios para reservar",
                    "El administrador todavía no cargó los espacios comunes de tu edificio.")
                return@launch
            }
            espacio = espacios.firstOrNull { it.id == espacio?.id } ?: espacios.first()
            refrescar()
        }
    }

    /** Vuelve a leer los turnos del día y mis reservas, y redibuja. */
    private fun refrescar() {
        val usuario = main.usuario ?: return
        val e = espacio ?: return
        viewLifecycleOwner.lifecycleScope.launch {
            turnos = repo.turnos(e, dia, usuario.id)
            misReservas = repo.proximas(idConsorcio, idUsuario = usuario.id)
            if (!isAdded) return@launch
            dibujarTarjetas(); dibujarDetalle(); dibujarResumen(); dibujarMisReservas()
        }
    }

    // ------------------------------------------------------------------ espacios

    private fun dibujarTarjetas() {
        tarjetas.removeAllViews()
        espacios.forEach { e ->
            tarjetas.addView(tarjetaEspacio(e, e.id == espacio?.id).apply {
                setOnClickListener { espacio = e; turno = null; invitados = 0; refrescar() }
            })
        }
    }

    // ------------------------------------------------------------------ días y horarios

    private fun dibujarDetalle() {
        detalle.removeAllViews()
        val e = espacio ?: return
        val est = estilo(e.tipo)
        val libres = turnos.count { it.estado == TurnoEspacio.Estado.LIBRE }
        val cuerpo = tarjeta(detalle)

        cuerpo.addView(LinearLayout(requireContext()).apply {
            gravity = Gravity.CENTER_VERTICAL
            addView(FrameLayout(requireContext()).apply {
                background = redondeado(est.tonoSuave, 16)
                layoutParams = LinearLayout.LayoutParams(px(50), px(50))
                addView(icono(est.icono, est.tono, 26).apply { layoutParams = FrameLayout.LayoutParams(px(26), px(26), Gravity.CENTER) })
            })
            addView(LinearLayout(requireContext()).apply {
                orientation = LinearLayout.VERTICAL
                layoutParams = LinearLayout.LayoutParams(0, -2, 1f).apply { marginStart = px(12) }
                addView(texto(e.nombre, R.color.consora_navy, 18f, negrita = true))
                addView(texto("Turnos de ${e.duracion} ${if (e.duracion == 1) "hora" else "horas"} · hasta ${e.maxReservas} activas",
                    R.color.consora_gray, 12f))
            })
            addView(pastilla("$libres ${if (libres == 1) "libre" else "libres"}", Tema.c(0xFFE3F8EF), Tema.c(0xFF047857)))
        })
        e.descripcion?.takeIf { it.isNotBlank() }?.let { cuerpo.addView(texto(it, R.color.consora_gray, 13f).apply { setPadding(0, px(10), 0, 0) }) }

        // Días
        val dias = LinearLayout(requireContext()).apply { orientation = LinearLayout.HORIZONTAL }
        (0L until ReservaRepository.DIAS_RESERVABLES).map { hoy.plusDays(it) }.forEach { d ->
            val activo = d == dia
            dias.addView(LinearLayout(requireContext()).apply {
                orientation = LinearLayout.VERTICAL
                gravity = Gravity.CENTER
                setPadding(0, px(8), 0, px(8))
                background = redondeado(if (activo) color(R.color.consora_activo) else Tema.c(0xFFFFFFFF), 14,
                    if (activo) null else color(R.color.consora_divider))
                if (activo) elevation = 4 * dp
                layoutParams = LinearLayout.LayoutParams(px(54), -2).apply { marginEnd = px(8); bottomMargin = px(4) }
                val claro = if (activo) Color.WHITE else color(R.color.consora_gray)
                addView(texto(if (d == hoy) "HOY" else d.dayOfWeek.getDisplayName(TextStyle.SHORT, ES).uppercase().trimEnd('.'), 0, 10f, colorDirecto = claro))
                addView(texto(d.dayOfMonth.toString(), 0, 19f, negrita = true, colorDirecto = if (activo) Color.WHITE else color(R.color.consora_navy)))
                addView(texto(d.month.getDisplayName(TextStyle.SHORT, ES).trimEnd('.'), 0, 10f, colorDirecto = claro))
                setOnClickListener { dia = d; turno = null; refrescar() }
            })
        }
        val scrollDias = HorizontalScrollView(requireContext()).apply {
            isHorizontalScrollBarEnabled = false
            layoutParams = LinearLayout.LayoutParams(-1, -2).apply { topMargin = px(16) }
            addView(dias)
        }
        cuerpo.addView(scrollDias)
        val indice = java.time.temporal.ChronoUnit.DAYS.between(hoy, dia).toInt()
        scrollDias.post { scrollDias.scrollTo(((indice - 1).coerceAtLeast(0)) * px(62), 0) }

        // Horarios en una grilla de 3 columnas
        val grilla = GridLayout(requireContext()).apply {
            columnCount = 3
            layoutParams = LinearLayout.LayoutParams(-1, -2).apply { topMargin = px(14) }
        }
        turnos.forEach { t ->
            val elegido = turno?.desde == t.desde
            val (fondo, borde, colorTexto) = when {
                elegido -> Triple(color(R.color.consora_teal), color(R.color.consora_teal), Color.WHITE)
                t.estado == TurnoEspacio.Estado.LIBRE -> Triple(Tema.c(0xFFF0FDF4), Tema.c(0xFFBBF7D0), Tema.c(0xFF065F46))
                t.estado == TurnoEspacio.Estado.MIA -> Triple(Tema.c(0xFFFEF3C7), Tema.c(0xFFFCD34D), Tema.c(0xFF92400E))
                t.estado == TurnoEspacio.Estado.OCUPADO -> Triple(Tema.c(0xFFF3F4F6), Tema.c(0xFFE5E7EB), Tema.c(0xFF9CA3AF))
                else -> Triple(Tema.c(0xFFFFFFFF), Tema.c(0xFFE5E7EB), Tema.c(0xFFD1D5DB))
            }
            grilla.addView(LinearLayout(requireContext()).apply {
                orientation = LinearLayout.VERTICAL
                gravity = Gravity.CENTER
                setPadding(0, px(10), 0, px(10))
                background = redondeado(fondo, 14, borde)
                if (elegido) elevation = 4 * dp
                layoutParams = GridLayout.LayoutParams(GridLayout.spec(GridLayout.UNDEFINED), GridLayout.spec(GridLayout.UNDEFINED, 1f)).apply {
                    width = 0; setMargins(px(4), px(4), px(4), px(4))
                }
                addView(texto(hora(t.desde), 0, 15f, negrita = true, colorDirecto = colorTexto).apply {
                    if (t.estado == TurnoEspacio.Estado.OCUPADO) paintFlags = paintFlags or Paint.STRIKE_THRU_TEXT_FLAG
                })
                addView(texto(when (t.estado) {
                    TurnoEspacio.Estado.MIA -> "Tu reserva"
                    TurnoEspacio.Estado.OCUPADO -> "Ocupado"
                    TurnoEspacio.Estado.PASADO -> "—"
                    TurnoEspacio.Estado.LIBRE -> "a ${hora(t.hasta)}"
                }, 0, 11f, colorDirecto = colorTexto))
                if (t.estado == TurnoEspacio.Estado.LIBRE) setOnClickListener { turno = t; invitados = 0; dibujarDetalle(); dibujarResumen() }
            })
        }
        cuerpo.addView(grilla)

        cuerpo.addView(LinearLayout(requireContext()).apply {
            setPadding(0, px(10), 0, 0)
            listOf("Libre" to Tema.c(0xFFA7F3D0), "Elegido" to color(R.color.consora_teal), "Tuya" to Tema.c(0xFFFCD34D), "Ocupado" to Tema.c(0xFFD1D5DB))
                .forEach { (t, c) ->
                    addView(View(requireContext()).apply {
                        background = redondeado(c, 3)
                        layoutParams = LinearLayout.LayoutParams(px(10), px(10)).apply { gravity = Gravity.CENTER_VERTICAL; marginEnd = px(4) }
                    })
                    addView(texto(t, R.color.consora_gray, 12f).apply { setPadding(0, 0, px(12), 0) })
                }
        })

        if (e.normas.isNotEmpty()) {
            cuerpo.addView(LinearLayout(requireContext()).apply {
                orientation = LinearLayout.VERTICAL
                background = redondeado(color(R.color.consora_bg), 14)
                setPadding(px(14), px(12), px(14), px(12))
                layoutParams = LinearLayout.LayoutParams(-1, -2).apply { topMargin = px(16) }
                addView(texto("📋  Normas del espacio", R.color.consora_navy, 14f, negrita = true))
                e.normas.forEach { addView(texto("•  $it", R.color.consora_gray, 13f).apply { setPadding(0, px(4), 0, 0) }) }
            })
        }
    }

    // ------------------------------------------------------------------ resumen

    private fun dibujarResumen() {
        resumen.removeAllViews()
        val t = turno ?: return
        val e = espacio ?: return
        val cuerpo = tarjeta(resumen)
        cuerpo.addView(titulo("Tu reserva"))
        fila(cuerpo, "Espacio", e.nombre)
        fila(cuerpo, "Día", "${dia.dayOfWeek.getDisplayName(TextStyle.FULL, ES)} ${dia.dayOfMonth} de ${dia.month.getDisplayName(TextStyle.FULL, ES)}")
        fila(cuerpo, "Horario", "${hora(t.desde)} a ${hora(t.hasta)}")
        if (e.maxInvitados > 0) {
            val valor = texto(invitados.toString(), R.color.consora_navy, 16f, negrita = true).apply {
                gravity = Gravity.CENTER; minWidth = px(28)
            }
            fun boton(simbolo: String, cambio: Int) = MaterialButton(requireContext(), null, com.google.android.material.R.attr.materialButtonOutlinedStyle).apply {
                text = simbolo
                insetTop = 0; insetBottom = 0; minWidth = 0; minimumWidth = 0; minHeight = 0; minimumHeight = 0
                setPadding(0, 0, 0, 0)
                layoutParams = LinearLayout.LayoutParams(px(38), px(38))
                setOnClickListener {
                    invitados = (invitados + cambio).coerceIn(0, e.maxInvitados)
                    valor.text = invitados.toString()
                }
            }
            cuerpo.addView(LinearLayout(requireContext()).apply {
                gravity = Gravity.CENTER_VERTICAL
                setPadding(0, px(6), 0, px(6))
                addView(texto("Invitados (máx. ${e.maxInvitados})", R.color.consora_gray, 14f).apply {
                    layoutParams = LinearLayout.LayoutParams(0, -2, 1f)
                })
                addView(boton("−", -1)); addView(valor); addView(boton("+", 1))
            })
        }
        fila(cuerpo, "Costo", e.costo?.let(::moneda) ?: "Sin cargo", destacado = true)
        if (e.costo != null) cuerpo.addView(texto("Se suma a las expensas del próximo mes.", R.color.consora_gray, 12f))
        cuerpo.addView(MaterialButton(requireContext()).apply {
            text = "Confirmar reserva"
            layoutParams = LinearLayout.LayoutParams(-1, -2).apply { topMargin = px(12) }
            setOnClickListener { boton ->
                val usuario = main.usuario ?: return@setOnClickListener
                isEnabled = false
                viewLifecycleOwner.lifecycleScope.launch {
                    val error = repo.reservar(e, usuario.id, dia, t.desde, invitados)
                    Snackbar.make(boton, error ?: "Reservaste ${e.nombre} el ${dia.dayOfMonth}/${dia.monthValue} de ${hora(t.desde)} a ${hora(t.hasta)}.",
                        Snackbar.LENGTH_LONG).show()
                    turno = null; invitados = 0
                    refrescar()
                }
            }
        })
    }

    // ------------------------------------------------------------------ mis reservas

    private fun dibujarMisReservas() {
        lista.removeAllViews()
        val cuerpo = tarjeta(lista)
        cuerpo.addView(titulo("Mis próximas reservas"))
        if (misReservas.isEmpty()) {
            cuerpo.addView(texto("No tenés reservas próximas.", R.color.consora_gray, 14f))
            return
        }
        misReservas.forEach { r ->
            val est = estilo(r.tipo)
            cuerpo.addView(LinearLayout(requireContext()).apply {
                gravity = Gravity.CENTER_VERTICAL
                setPadding(0, px(8), 0, px(8))
                addView(fechaChica(r.fecha, est))
                addView(LinearLayout(requireContext()).apply {
                    orientation = LinearLayout.VERTICAL
                    layoutParams = LinearLayout.LayoutParams(0, -2, 1f).apply { marginStart = px(12) }
                    addView(LinearLayout(requireContext()).apply {
                        gravity = Gravity.CENTER_VERTICAL
                        addView(icono(est.icono, est.tono, 16).apply { layoutParams = LinearLayout.LayoutParams(px(16), px(16)).apply { marginEnd = px(6) } })
                        addView(texto(r.espacio, R.color.consora_navy, 15f, negrita = true))
                    })
                    addView(texto(listOfNotNull(
                        r.fecha.dayOfWeek.getDisplayName(TextStyle.FULL, ES).replaceFirstChar { it.uppercase() },
                        "${hora(r.desde)} a ${hora(r.hasta)}",
                        when (r.invitados) { 0 -> null; 1 -> "1 invitado"; else -> "${r.invitados} invitados" },
                    ).joinToString(" · "), R.color.consora_gray, 12f))
                })
                addView(texto("Cancelar", R.color.consora_error, 13f, negrita = true).apply {
                    setPadding(px(10), px(8), 0, px(8))
                    setOnClickListener { cancelar(r, it) }
                })
            })
        }
    }

    private fun cancelar(r: ReservaEspacio, ancla: View) {
        MaterialAlertDialogBuilder(requireContext())
            .setTitle("Cancelar reserva")
            .setMessage("¿Cancelar la reserva de ${r.espacio} del ${diaCorto(r.fecha)} a las ${hora(r.desde)}?")
            .setNegativeButton("Volver", null)
            .setPositiveButton("Cancelar reserva") { _, _ ->
                val usuario = main.usuario ?: return@setPositiveButton
                viewLifecycleOwner.lifecycleScope.launch {
                    repo.cancelar(r.id, usuario.id)
                    Snackbar.make(ancla, "Cancelaste la reserva de ${r.espacio}.", Snackbar.LENGTH_SHORT).show()
                    refrescar()
                }
            }
            .show()
    }
}
