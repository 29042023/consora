package com.example.consora_mobile.ui

import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.ImageView
import android.widget.TextView
import androidx.annotation.DrawableRes
import androidx.annotation.StringRes
import androidx.fragment.app.Fragment
import androidx.lifecycle.lifecycleScope
import com.example.consora_mobile.MainActivity
import com.example.consora_mobile.R
import com.example.consora_mobile.data.ReclamoRepository
import com.example.consora_mobile.data.Usuario
import kotlinx.coroutines.launch
import com.google.android.material.floatingactionbutton.ExtendedFloatingActionButton

/**
 * Infla fragment_section.xml (encabezado azul + hoja blanca) con el título indicado.
 * El avatar del encabezado muestra las iniciales del usuario y abre "Cuenta".
 */
fun Fragment.inflateSection(
    inflater: LayoutInflater,
    container: ViewGroup?,
    title: CharSequence,
    subtitle: CharSequence,
): View = inflater.inflate(R.layout.fragment_section, container, false).apply {
    findViewById<TextView>(R.id.tvSectionTitle).text = title
    findViewById<TextView>(R.id.tvSectionSubtitle).text = subtitle

    val main = requireActivity() as MainActivity
    val tvAvatar = findViewById<TextView>(R.id.tvHeaderAvatar)
    tvAvatar.setOnClickListener { main.showCuenta() }
    main.usuario?.let { u ->
        findViewById<TextView>(R.id.tvSaludo).apply {
            text = "Hola, ${u.nameSurname.trim().substringBefore(' ')} 👋"
            // En Inicio el título ya saluda
            visibility = if (title.startsWith("Hola")) View.GONE else View.VISIBLE
        }
        mostrarAvatar(lifecycleScope, tvAvatar, findViewById(R.id.ivHeaderAvatar), u.nameSurname, u.img)
        armarCampana(this@inflateSection, this, u)
    }
}

/**
 * Campana del encabezado. Administrador y asistente ven cuántos reclamos abiertos hay, con el color
 * de la prioridad más alta (rojo, naranja o amarillo) y abren la bandeja; el propietario abre sus reclamos.
 */
private fun armarCampana(fragment: Fragment, vista: View, u: Usuario) {
    if (u.esProveedor) return
    val main = fragment.requireActivity() as MainActivity
    vista.findViewById<View>(R.id.btnCampana).apply {
        visibility = View.VISIBLE
        setOnClickListener {
            if (fragment is NotificacionesFragment || fragment is ReclamosFragment) return@setOnClickListener
            main.showOverlay(if (u.esPropietario) ReclamosFragment() else NotificacionesFragment())
        }
    }
    if (u.esPropietario) return
    actualizarCampana(fragment, vista, u)
}

fun actualizarCampana(fragment: Fragment, vista: View, u: Usuario) {
    val badge = vista.findViewById<TextView>(R.id.tvCampanaBadge) ?: return
    fragment.lifecycleScope.launch {
        val resumen = ReclamoRepository(fragment.requireContext()).resumen(u)
        if (resumen.total == 0) { badge.visibility = View.GONE; return@launch }
        val estilo = EstiloPrioridad.de(resumen.nivel!!)
        badge.text = if (resumen.total > 99) "99+" else resumen.total.toString()
        badge.setTextColor(estilo.textoPastilla)
        badge.background = GradientDrawable().apply {
            setColor(estilo.pastilla)
            cornerRadius = 50f * fragment.resources.displayMetrics.density
            setStroke((2 * fragment.resources.displayMetrics.density).toInt(), Color.WHITE)
        }
        badge.visibility = View.VISIBLE
    }
}

/** Muestra el botón flotante de la sección con el texto indicado. */
fun View.showFab(@StringRes text: Int, onClick: () -> Unit) {
    findViewById<ExtendedFloatingActionButton>(R.id.fab).apply {
        setText(text)
        visibility = View.VISIBLE
        setOnClickListener { onClick() }
    }
}

/** Agrega al contenedor un estado vacío con ícono, título y mensaje. */
fun ViewGroup.addEmptyState(@DrawableRes icon: Int, title: CharSequence, message: CharSequence) {
    val view = LayoutInflater.from(context).inflate(R.layout.view_empty, this, false)
    view.findViewById<ImageView>(R.id.ivEmptyIcon).setImageResource(icon)
    view.findViewById<TextView>(R.id.tvEmptyTitle).text = title
    view.findViewById<TextView>(R.id.tvEmptyMessage).text = message
    addView(view)
}
