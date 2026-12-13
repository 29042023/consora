package com.example.consora_mobile.ui

import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.util.TypedValue
import android.view.Gravity
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import androidx.core.content.ContextCompat
import androidx.fragment.app.Fragment
import com.example.consora_mobile.R
import com.example.consora_mobile.data.EspacioComun
import com.google.android.material.card.MaterialCardView
import java.time.LocalDate
import java.time.format.TextStyle
import java.util.Locale

/** Ayudas de diseño compartidas por la pantalla de reservas (propietario) y la de espacios (administrador). */
abstract class ReservasBase : Fragment() {

    /** Ícono y colores de cada tipo de espacio. */
    data class Estilo(val icono: Int, val tono: Int, val tonoSuave: Int)

    protected fun estilo(tipo: String) = when (tipo) {
        "pileta" -> Estilo(R.drawable.ic_espacio_pileta, 0xFF0891B2.toInt(), 0xFFE0F7FA.toInt())
        "sum" -> Estilo(R.drawable.ic_espacio_sum, 0xFF7C3AED.toInt(), 0xFFF1ECFF.toInt())
        "parrilla" -> Estilo(R.drawable.ic_espacio_parrilla, 0xFFEA580C.toInt(), 0xFFFFF1E6.toInt())
        "gimnasio" -> Estilo(R.drawable.ic_espacio_gimnasio, 0xFF059669.toInt(), 0xFFE3F8EF.toInt())
        "laundry" -> Estilo(R.drawable.ic_espacio_laundry, 0xFF2563EB.toInt(), 0xFFE8F0FE.toInt())
        "cowork" -> Estilo(R.drawable.ic_espacio_cowork, 0xFF4F46E5.toInt(), 0xFFEEF2FF.toInt())
        "cancha" -> Estilo(R.drawable.ic_espacio_cancha, 0xFF16A34A.toInt(), 0xFFE8F8EE.toInt())
        else -> Estilo(R.drawable.ic_espacio_otro, 0xFF0F766E.toInt(), 0xFFE0F5F3.toInt())
    }

    protected val dp by lazy { resources.displayMetrics.density }

    /** Tarjeta horizontal de un espacio (portada de color con ícono y costo, nombre y horario). */
    protected fun tarjetaEspacio(e: EspacioComun, activa: Boolean, extra: (LinearLayout.() -> Unit)? = null): MaterialCardView {
        val est = estilo(e.tipo)
        val cuerpo = LinearLayout(requireContext()).apply { orientation = LinearLayout.VERTICAL }
        cuerpo.addView(FrameLayout(requireContext()).apply {
            background = GradientDrawable(GradientDrawable.Orientation.TL_BR, intArrayOf(if (e.activo) est.tonoSuave else 0xFFF3F4F6.toInt(), Color.WHITE))
            layoutParams = LinearLayout.LayoutParams(-1, px(78))
            addView(icono(est.icono, if (e.activo) est.tono else 0xFF9CA3AF.toInt(), 30).apply {
                layoutParams = FrameLayout.LayoutParams(px(34), px(34), Gravity.CENTER_VERTICAL or Gravity.START).apply { marginStart = px(14) }
            })
            val badge = when {
                !e.activo -> pastilla("Pausado", 0xFFF3F4F6.toInt(), 0xFF6B7280.toInt())
                e.costo != null -> pastilla(moneda(e.costo), est.tono, Color.WHITE)
                else -> pastilla("Sin cargo", Color.WHITE, est.tono, borde = est.tono)
            }
            addView(badge.apply {
                layoutParams = FrameLayout.LayoutParams(-2, -2, Gravity.BOTTOM or Gravity.END).apply { setMargins(0, 0, px(10), px(10)) }
            })
        })
        cuerpo.addView(LinearLayout(requireContext()).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(px(14), px(10), px(14), px(12))
            addView(texto(e.nombre, R.color.consora_navy, 16f, negrita = true).apply { maxLines = 1 })
            addView(texto("🕒 ${hora(e.desde)} a ${hora(e.hasta)}", R.color.consora_gray, 12f).apply { setPadding(0, px(4), 0, 0) })
            addView(texto("👥 Hasta ${e.capacidad}", R.color.consora_gray, 12f).apply { setPadding(0, px(2), 0, 0) })
            extra?.invoke(this)
        })
        return MaterialCardView(requireContext()).apply {
            radius = 20 * dp
            cardElevation = if (activa) 6 * dp else 2 * dp
            strokeWidth = if (activa) px(2) else 0
            strokeColor = est.tono
            alpha = if (e.activo) 1f else .75f
            layoutParams = LinearLayout.LayoutParams(px(156), -2).apply { marginEnd = px(12); topMargin = px(4); bottomMargin = px(6) }
            addView(cuerpo)
        }
    }

    /** Cuadradito con el día y el mes de una reserva. */
    protected fun fechaChica(fecha: LocalDate, est: Estilo) = LinearLayout(requireContext()).apply {
        orientation = LinearLayout.VERTICAL
        gravity = Gravity.CENTER
        background = redondeado(est.tonoSuave, 14)
        layoutParams = LinearLayout.LayoutParams(px(50), px(54))
        addView(texto(fecha.dayOfMonth.toString(), 0, 18f, negrita = true, colorDirecto = est.tono))
        addView(texto(fecha.month.getDisplayName(TextStyle.SHORT, ES).uppercase().trimEnd('.'), 0, 10f, colorDirecto = est.tono))
    }

    protected fun tarjeta(padre: LinearLayout): LinearLayout {
        val cuerpo = LinearLayout(requireContext()).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(px(16), px(16), px(16), px(16))
        }
        padre.addView(MaterialCardView(requireContext()).apply {
            radius = 20 * dp
            layoutParams = LinearLayout.LayoutParams(-1, -2).apply { topMargin = px(14) }
            addView(cuerpo)
        })
        return cuerpo
    }

    protected fun titulo(t: String) = TextView(requireContext(), null, 0, R.style.ConsoraCardTitle).apply { text = t }

    protected fun fila(padre: LinearLayout, etiqueta: String, valor: String, destacado: Boolean = false) {
        padre.addView(LinearLayout(requireContext()).apply {
            setPadding(0, px(7), 0, px(7))
            addView(texto(etiqueta, R.color.consora_gray, 14f).apply { layoutParams = LinearLayout.LayoutParams(0, -2, 1f) })
            addView(texto(valor, if (destacado) R.color.consora_teal_dark else R.color.consora_navy, if (destacado) 16f else 14f, negrita = true))
        })
    }

    protected fun texto(t: String, colorRes: Int, sp: Float, negrita: Boolean = false, colorDirecto: Int? = null) = TextView(requireContext()).apply {
        text = t
        // Dentro de días, turnos y fechas (que usan colorDirecto) el texto va centrado
        if (colorDirecto != null) gravity = Gravity.CENTER
        setTextSize(TypedValue.COMPLEX_UNIT_SP, sp)
        setTextColor(colorDirecto ?: color(colorRes))
        if (negrita) setTypeface(typeface, Typeface.BOLD)
    }

    protected fun icono(res: Int, tono: Int, tamDp: Int) = ImageView(requireContext()).apply {
        setImageResource(res)
        imageTintList = ColorStateList.valueOf(tono)
        layoutParams = LinearLayout.LayoutParams(px(tamDp), px(tamDp))
    }

    protected fun pastilla(t: String, fondo: Int, colorTexto: Int, borde: Int? = null) = TextView(requireContext()).apply {
        text = t
        setTextSize(TypedValue.COMPLEX_UNIT_SP, 11f)
        setTypeface(typeface, Typeface.BOLD)
        setTextColor(colorTexto)
        setPadding(px(10), px(4), px(10), px(4))
        background = redondeado(fondo, 50, borde)
    }

    protected fun redondeado(fondo: Int, radioDp: Int, borde: Int? = null) = GradientDrawable().apply {
        setColor(fondo)
        cornerRadius = radioDp * dp
        if (borde != null) setStroke(px(1), borde)
    }

    protected fun color(res: Int) = ContextCompat.getColor(requireContext(), res)
    protected fun px(v: Int) = (v * dp).toInt()
    protected fun hora(h: Int) = "%02d:00".format(h % 24)
    protected fun moneda(n: Double) = "$ " + "%,d".format(ES, n.toLong())
    protected fun diaCorto(d: LocalDate) =
        "${d.dayOfWeek.getDisplayName(TextStyle.SHORT, ES).trimEnd('.').replaceFirstChar { it.uppercase() }} ${d.dayOfMonth}/${d.monthValue}"

    companion object {
        val ES: Locale = Locale("es", "AR")
    }
}
