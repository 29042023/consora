package com.example.consora_mobile.ui

import android.graphics.Typeface
import android.os.Bundle
import android.text.InputType
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.CheckBox
import android.widget.EditText
import android.widget.ScrollView
import android.widget.Toast
import androidx.appcompat.app.AlertDialog
import androidx.core.content.ContextCompat
import android.widget.LinearLayout
import android.widget.TextView
import androidx.core.widget.doAfterTextChanged
import androidx.fragment.app.Fragment
import androidx.lifecycle.lifecycleScope
import com.example.consora_mobile.MainActivity
import com.example.consora_mobile.R
import com.example.consora_mobile.data.Asistente
import com.example.consora_mobile.data.ApiConsora
import com.example.consora_mobile.data.AsistenteRepository
import com.example.consora_mobile.data.ConsorcioRepository
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import com.google.android.material.textfield.TextInputEditText
import com.google.android.material.textfield.TextInputLayout
import kotlinx.coroutines.launch

/** Pestaña Asistentes: buscador y lista del equipo de trabajo del administrador. */
class AsistentesFragment : Fragment() {

    private var asistentes: List<Asistente> = emptyList()
    private lateinit var lista: LinearLayout

    override fun onCreateView(inflater: LayoutInflater, container: ViewGroup?, savedInstanceState: Bundle?): View =
        inflateSection(inflater, container, getString(R.string.nav_asistentes), getString(R.string.asistentes_subtitulo))

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        val content = view.findViewById<LinearLayout>(R.id.sectionContent)
        val buscador = layoutInflater.inflate(R.layout.view_buscador, content, false)
        content.addView(buscador)
        lista = LinearLayout(requireContext()).apply { orientation = LinearLayout.VERTICAL }
        content.addView(lista)

        val etBuscar = buscador.findViewById<EditText>(R.id.etBuscar)
        etBuscar.setHint(R.string.asistentes_buscar)
        etBuscar.doAfterTextChanged { mostrar(it?.toString().orEmpty()) }
        // TODO: filtros
        buscador.findViewById<View>(R.id.btnFiltros).setOnClickListener { }
        view.showFab(R.string.asistentes_crear_cuenta) { formularioAlta() }

        cargar()
    }

    private fun cargar() {
        val usuario = (requireActivity() as MainActivity).usuario ?: return
        viewLifecycleOwner.lifecycleScope.launch {
            asistentes = AsistenteRepository(requireContext()).listar(usuario.id)
            if (view != null) mostrar(view?.findViewById<EditText>(R.id.etBuscar)?.text?.toString().orEmpty())
        }
    }

    /** Alta de un asistente: nombre, mail, teléfono y los edificios en los que va a trabajar (como en la web). */
    private fun formularioAlta() {
        val usuario = (requireActivity() as MainActivity).usuario ?: return
        viewLifecycleOwner.lifecycleScope.launch {
            val edificios = ConsorcioRepository(requireContext()).listarVisibles(usuario)
            if (!isAdded) return@launch
            val ctx = requireContext()
            val dp = resources.displayMetrics.density
            fun campo(pista: String, tipo: Int) = TextInputLayout(ctx).apply {
                hint = pista
                layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT)
                    .apply { topMargin = (8 * dp).toInt() }
                addView(TextInputEditText(context).apply { inputType = tipo; isSingleLine = true })
            }
            val nombre = campo("Nombre y apellido", InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_CAP_WORDS)
            val mail = campo("Email", InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_EMAIL_ADDRESS)
            val telefono = campo("Teléfono con código de área (opcional)", InputType.TYPE_CLASS_PHONE)
            val checks = edificios.map { c -> CheckBox(ctx).apply { text = c.nombre; tag = c.id } }
            val cuerpo = LinearLayout(ctx).apply {
                orientation = LinearLayout.VERTICAL
                setPadding((24 * dp).toInt(), (8 * dp).toInt(), (24 * dp).toInt(), 0)
                addView(nombre); addView(mail); addView(telefono)
                addView(TextView(ctx).apply {
                    text = if (edificios.isEmpty()) "Todavía no tenés edificios a cargo: lo vas a poder habilitar más adelante."
                        else "Edificios en los que va a trabajar"
                    setTextColor(ContextCompat.getColor(ctx, R.color.consora_navy))
                    setTypeface(typeface, Typeface.BOLD)
                    setPadding(0, (16 * dp).toInt(), 0, (4 * dp).toInt())
                })
                checks.forEach { addView(it) }
                addView(TextView(ctx).apply {
                    text = if (ApiConsora.conSesion(ctx)) "Le mandamos un mail para que elija su contraseña y active la cuenta."
                        else "Sin conexión, la cuenta queda guardada en este teléfono."
                    setTextColor(ContextCompat.getColor(ctx, R.color.consora_gray))
                    textSize = 13f
                    setPadding(0, (8 * dp).toInt(), 0, 0)
                })
            }
            val dialogo = MaterialAlertDialogBuilder(ctx)
                .setTitle("Nuevo asistente")
                .setView(ScrollView(ctx).apply { addView(cuerpo) })
                .setNegativeButton("Cancelar", null)
                .setPositiveButton("Crear cuenta", null)
                .show()
            dialogo.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener { boton ->
                boton.isEnabled = false
                viewLifecycleOwner.lifecycleScope.launch {
                    try {
                        val mensaje = AsistenteRepository(ctx).crear(
                            usuario.id, nombre.editText?.text.toString(), mail.editText?.text.toString(),
                            telefono.editText?.text.toString(), checks.filter { it.isChecked }.map { it.tag as Long },
                        )
                        dialogo.dismiss()
                        Toast.makeText(ctx, mensaje, Toast.LENGTH_LONG).show()
                        cargar()
                    } catch (e: IllegalArgumentException) {
                        boton.isEnabled = true
                        Toast.makeText(ctx, e.message, Toast.LENGTH_LONG).show()
                    }
                }
            }
        }
    }

    private fun mostrar(busqueda: String) {
        val q = busqueda.trim()
        val filtrados = asistentes.filter {
            q.isEmpty() || it.nombre.contains(q, ignoreCase = true) || it.mail.contains(q, ignoreCase = true)
        }
        lista.removeAllViews()
        if (filtrados.isEmpty()) {
            lista.addEmptyState(
                R.drawable.ic_nav_asistentes,
                getString(R.string.asistentes_vacio_titulo),
                getString(if (q.isEmpty()) R.string.asistentes_vacio_mensaje else R.string.asistentes_sin_resultados),
            )
            return
        }
        filtrados.forEach { lista.addView(itemAsistente(lista, it)) }
    }

    // Misma fila que en el Marketplace, sin la calificación
    private fun itemAsistente(parent: ViewGroup, a: Asistente): View =
        layoutInflater.inflate(R.layout.item_proveedor, parent, false).apply {
            mostrarAvatar(viewLifecycleOwner.lifecycleScope, findViewById(R.id.tvAvatar), findViewById(R.id.ivAvatar), a.nombre, a.img)
            findViewById<TextView>(R.id.tvNombre).text = a.nombre
            setOnClickListener {
                (requireActivity() as MainActivity).showOverlay(AsistentePerfilFragment.newInstance(a.id, a.nombre, a.mail, a.img))
            }
            findViewById<TextView>(R.id.tvServicio).text = a.mail
            findViewById<View>(R.id.ivEstrella).visibility = View.GONE
            findViewById<View>(R.id.tvEstrellas).visibility = View.GONE
        }
}
