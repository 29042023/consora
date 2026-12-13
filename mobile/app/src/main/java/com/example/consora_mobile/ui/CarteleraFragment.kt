package com.example.consora_mobile.ui

import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.text.InputType
import android.util.TypedValue
import android.view.Gravity
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.HorizontalScrollView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import androidx.core.content.ContextCompat
import androidx.fragment.app.Fragment
import androidx.lifecycle.lifecycleScope
import com.example.consora_mobile.MainActivity
import com.example.consora_mobile.R
import com.example.consora_mobile.data.ApiConsora
import org.json.JSONObject
import com.example.consora_mobile.data.InicioRepository
import com.example.consora_mobile.ui.CarteleraDemo.Nota
import com.google.android.material.bottomsheet.BottomSheetBehavior
import com.google.android.material.bottomsheet.BottomSheetDialog
import com.google.android.material.button.MaterialButton
import com.google.android.material.card.MaterialCardView
import com.google.android.material.checkbox.MaterialCheckBox
import com.google.android.material.chip.Chip
import com.google.android.material.chip.ChipGroup
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import com.google.android.material.textfield.TextInputLayout
import kotlinx.coroutines.launch
import java.time.LocalDateTime

/**
 * Cartelera del edificio: los vecinos publican avisos y la administración (o su asistente) los fija o elimina.
 * Por ahora es solo la parte visual: avisos de ejemplo en memoria.
 */
class CarteleraFragment : Fragment() {

    private val main get() = requireActivity() as MainActivity
    private val dp get() = resources.displayMetrics.density
    private val modera get() = main.usuario?.let { it.esAdmin || it.esAsistente } == true
    private lateinit var lista: LinearLayout
    private lateinit var chips: ChipGroup
    private var filtro: String? = null
    private var unidad: String? = null

    override fun onCreateView(inflater: LayoutInflater, container: ViewGroup?, savedInstanceState: Bundle?): View =
        inflateSection(inflater, container, getString(R.string.cartelera_titulo),
            if (modera) "Podés fijar o eliminar cualquier aviso" else "Avisos y comunicados de tu edificio")

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        val content = view.findViewById<LinearLayout>(R.id.sectionContent)
        chips = ChipGroup(requireContext()).apply { isSingleSelection = true; isSelectionRequired = true; isSingleLine = true }
        content.addView(HorizontalScrollView(requireContext()).apply {
            isHorizontalScrollBarEnabled = false
            addView(chips)
        })
        lista = LinearLayout(requireContext()).apply { orientation = LinearLayout.VERTICAL }
        content.addView(lista)
        if (!ApiConsora.conSesion(requireContext())) content.addView(TextView(requireContext()).apply {
            text = "Avisos de ejemplo para la demostración: lo que publiques se borra al cerrar la app."
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f)
            setTextColor(color(R.color.consora_gray))
            gravity = Gravity.CENTER
            setPadding(px(8), px(4), px(8), 0)
        })
        view.showFab(if (modera) R.string.cartelera_nuevo_comunicado else R.string.cartelera_publicar) { publicar() }
        // Que se vea el texto del botón, no solo el "+"
        view.findViewById<com.google.android.material.floatingactionbutton.ExtendedFloatingActionButton>(R.id.fab).post {
            view.findViewById<com.google.android.material.floatingactionbutton.ExtendedFloatingActionButton>(R.id.fab)?.extend()
        }

        if (ApiConsora.conSesion(requireContext())) { mostrar(); cargarServidor(); return }
        // Edificio y unidad reales del propietario (los avisos son de ejemplo)
        main.usuario?.takeIf { it.esPropietario }?.let { u ->
            viewLifecycleOwner.lifecycleScope.launch {
                InicioRepository(requireContext()).unidades(u.id).firstOrNull()?.let { un ->
                    unidad = un.unidad
                    view.findViewById<TextView>(R.id.tvSectionSubtitle).text = "${un.consorcio} · avisos de los vecinos"
                }
            }
        }
        mostrar()
    }

    /** Trae los avisos de /api/cartelera/ y vuelve a dibujar. */
    private fun cargarServidor() {
        viewLifecycleOwner.lifecycleScope.launch {
            try {
                CarteleraDemo.cargar(ApiConsora.get(requireContext(), "/api/cartelera/"))
                unidad = CarteleraDemo.unidadServidor
                CarteleraDemo.edificio?.let { view?.findViewById<TextView>(R.id.tvSectionSubtitle)?.text = "$it · avisos de los vecinos" }
                if (view != null) mostrar()
            } catch (err: ApiConsora.ApiException) {
                Toast.makeText(requireContext(), err.message, Toast.LENGTH_LONG).show()
            }
        }
    }

    /** Acción sobre un aviso en el servidor (megusta, fijar, eliminar, aprobar); al terminar recarga la cartelera. */
    private fun accionServidor(n: Nota, accion: String, motivo: String? = null) {
        viewLifecycleOwner.lifecycleScope.launch {
            try {
                val datos = JSONObject().put("accion", accion)
                motivo?.let { datos.put("motivo", it) }
                val r = ApiConsora.post(requireContext(), "/api/cartelera/${n.id}/", datos)
                r.optString("mensaje").takeIf { it.isNotBlank() }?.let { Toast.makeText(requireContext(), it, Toast.LENGTH_SHORT).show() }
                cargarServidor()
            } catch (err: ApiConsora.ApiException) {
                Toast.makeText(requireContext(), err.message, Toast.LENGTH_LONG).show()
            }
        }
    }

    private fun mostrar() {
        // Filtros con la cantidad de avisos de cada tipo
        chips.removeAllViews()
        (listOf<CarteleraDemo.Categoria?>(null) + CarteleraDemo.categorias).forEach { c ->
            val cant = CarteleraDemo.notas.count { c == null || it.categoria == c.clave }
            chips.addView(Chip(requireContext(), null, com.google.android.material.R.attr.chipStyle).apply {
                text = if (c == null) "Todos ($cant)" else "${c.emoji} ${c.corto} ($cant)"
                isCheckable = true
                isChecked = c?.clave == filtro
                setOnClickListener { filtro = c?.clave; mostrar() }
            })
        }

        lista.removeAllViews()
        if (CarteleraDemo.remoto && CarteleraDemo.deshabilitada) {
            lista.addEmptyState(R.drawable.ic_pin, "Cartelera deshabilitada", "La administración deshabilitó la cartelera de tu edificio.")
            return
        }
        val visibles = CarteleraDemo.ordenadas.filter { filtro == null || it.categoria == filtro }
        if (visibles.isEmpty()) {
            lista.addEmptyState(R.drawable.ic_pin, "No hay avisos", "Sé el primero en publicar algo para tus vecinos.")
            return
        }
        visibles.forEach { lista.addView(tarjeta(it)) }
    }

    private fun tarjeta(n: Nota): View {
        val ctx = requireContext()
        val c = CarteleraDemo.categoria(n.categoria)
        val colorCat = Color.parseColor(c.color)
        val fondoCat = Color.parseColor(c.fondo)
        val mia = n.mia || (n.mail != null && n.mail == main.usuario?.mail)
        val puedeBorrar = modera || mia

        val cuerpo = LinearLayout(ctx).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(px(16), px(14), px(16), px(6))
        }
        if (n.fijada) cuerpo.addView(texto("📌  FIJADO POR LA ADMINISTRACIÓN", colorCat, 11f, bold = true).apply { setPadding(0, 0, 0, px(8)) })
        if (n.pendiente) cuerpo.addView(texto(if (modera) "⏳  PENDIENTE: APROBALO PARA QUE LO VEAN LOS VECINOS" else "⏳  PENDIENTE DE APROBACIÓN DE LA ADMINISTRACIÓN",
            Color.parseColor("#B45309"), 11f, bold = true).apply { setPadding(0, 0, 0, px(8)) })
        if (n.oculta) cuerpo.addView(texto("🙈  OCULTO: LOS VECINOS NO LO VEN", color(R.color.consora_gray), 11f, bold = true).apply { setPadding(0, 0, 0, px(8)) })

        // Autor y tipo de aviso
        cuerpo.addView(LinearLayout(ctx).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            addView(TextView(ctx).apply {
                text = if (n.admin) "🏢" else Formatos.iniciales(n.autor)
                gravity = Gravity.CENTER
                setTextSize(TypedValue.COMPLEX_UNIT_SP, if (n.admin) 16f else 13f)
                setTypeface(typeface, Typeface.BOLD)
                setTextColor(colorCat)
                background = GradientDrawable().apply { shape = GradientDrawable.OVAL; setColor(fondoCat) }
                layoutParams = LinearLayout.LayoutParams(px(38), px(38)).apply { marginEnd = px(10) }
            })
            addView(LinearLayout(ctx).apply {
                orientation = LinearLayout.VERTICAL
                layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
                addView(texto((if (n.admin) "Administración" else n.autor) + if (mia) "  · Vos" else "", color(R.color.consora_navy), 14f, bold = true))
                addView(texto("${if (n.admin) n.autor else "Unidad ${n.unidad}"} · ${CarteleraDemo.haceCuanto(n.fecha)}", color(R.color.consora_gray), 12f))
            })
            addView(texto("${c.emoji} ${c.corto}", colorCat, 11f, bold = true).apply {
                setPadding(px(9), px(3), px(9), px(3))
                background = GradientDrawable().apply { setColor(fondoCat); cornerRadius = 50 * dp }
            })
        })

        cuerpo.addView(texto(n.titulo, color(R.color.consora_navy), 16f, bold = true).apply { setPadding(0, px(10), 0, px(2)) })
        cuerpo.addView(texto(n.texto, color(R.color.consora_gray), 14f))
        n.precio?.let { cuerpo.addView(texto("🏷️  $it", colorCat, 15f, bold = true).apply { setPadding(0, px(6), 0, 0) }) }

        // Pie: "Me sirve", fijar y eliminar
        cuerpo.addView(View(ctx).apply {
            setBackgroundColor(color(R.color.consora_divider))
            layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, px(1)).apply { topMargin = px(10) }
        })
        cuerpo.addView(LinearLayout(ctx).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            addView(accion((if (n.megustaYo) "👍 " else "👍🏻 ") + (if (n.megusta > 0) "${n.megusta}  " else "") + "Me sirve",
                if (n.megustaYo) color(R.color.consora_teal) else color(R.color.consora_gray)) {
                if (CarteleraDemo.remoto) accionServidor(n, "megusta") else { CarteleraDemo.meGusta(n.id); mostrar() }
            })
            addView(View(ctx).apply { layoutParams = LinearLayout.LayoutParams(0, 1, 1f) })
            if (modera && n.pendiente) addView(accion("✅ Aprobar", color(R.color.consora_teal)) { accionServidor(n, "aprobar") })
            if (modera && n.oculta) addView(accion("👁 Mostrar", color(R.color.consora_teal)) { accionServidor(n, "mostrar") })
            if (modera && !n.pendiente && !n.oculta) addView(accion(if (n.fijada) "📌 Desfijar" else "📌 Fijar", color(R.color.consora_teal)) {
                if (CarteleraDemo.remoto) { accionServidor(n, "fijar"); return@accion }
                CarteleraDemo.fijar(n.id)
                Toast.makeText(ctx, if (n.fijada) "El aviso ya no está fijado" else "Fijaste el aviso arriba de todo", Toast.LENGTH_SHORT).show()
                mostrar()
            })
            if (puedeBorrar) addView(accion("🗑 Eliminar", color(R.color.consora_error)) { eliminar(n, mia) })
        })

        return MaterialCardView(ctx, null, com.google.android.material.R.attr.materialCardViewOutlinedStyle).apply {
            radius = 20 * dp
            strokeColor = if (n.fijada) colorCat else color(R.color.consora_divider)
            strokeWidth = px(if (n.fijada) 2 else 1)
            if (n.fijada) setCardBackgroundColor(fondoCat)
            layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT)
                .apply { bottomMargin = px(12) }
            addView(LinearLayout(ctx).apply {
                orientation = LinearLayout.VERTICAL
                // Franja de color arriba, según el tipo de aviso
                addView(View(ctx).apply {
                    setBackgroundColor(colorCat)
                    layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, px(4))
                })
                addView(cuerpo)
            })
        }
    }

    // ---------- Eliminar ----------

    private fun eliminar(n: Nota, propia: Boolean) {
        val dialogo = MaterialAlertDialogBuilder(requireContext()).setTitle("Eliminar aviso")
        if (propia) {
            dialogo.setMessage("¿Eliminar \"${n.titulo}\"? Deja de verse en la cartelera.")
                .setPositiveButton("Eliminar") { _, _ -> borrar(n, null) }
        } else {
            // La administración elige el motivo, que se le avisa al vecino
            var motivo = 0
            dialogo.setSingleChoiceItems(CarteleraDemo.motivos.toTypedArray(), 0) { _, i -> motivo = i }
                .setPositiveButton("Eliminar") { _, _ -> borrar(n, CarteleraDemo.motivos[motivo]) }
        }
        dialogo.setNegativeButton("Cancelar", null).show()
    }

    private fun borrar(n: Nota, motivo: String?) {
        if (CarteleraDemo.remoto) { accionServidor(n, "eliminar", motivo); return }
        CarteleraDemo.eliminar(n.id)
        Toast.makeText(requireContext(),
            if (motivo == null) "Eliminaste tu aviso" else "Eliminaste el aviso de ${n.autor}. Le avisamos el motivo.",
            Toast.LENGTH_LONG).show()
        mostrar()
    }

    // ---------- Publicar ----------

    private fun publicar() {
        val ctx = requireContext()
        val u = main.usuario ?: return
        val sheet = BottomSheetDialog(ctx)
        var categoria = if (modera) "comunicado" else "aviso"
        val form = LinearLayout(ctx).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(px(24), px(8), px(24), px(24))
        }
        form.addView(texto(if (modera) "Nuevo comunicado" else "Publicar en la cartelera", color(R.color.consora_navy), 20f, bold = true))
        form.addView(texto("Tipo de aviso", color(R.color.consora_gray), 13f, bold = true).apply { setPadding(0, px(14), 0, px(4)) })

        val campoPrecio = campo("Precio (opcional)").apply { visibility = View.GONE }
        val tipos = ChipGroup(ctx).apply { isSingleSelection = true; isSelectionRequired = true }
        // Los vecinos no publican comunicados oficiales: eso queda para la administración
        CarteleraDemo.categorias.filter { modera || it.clave != "comunicado" }.forEach { c ->
            tipos.addView(Chip(ctx, null, com.google.android.material.R.attr.chipStyle).apply {
                text = "${c.emoji} ${c.nombre}"
                isCheckable = true
                isChecked = c.clave == categoria
                setOnClickListener {
                    categoria = c.clave
                    campoPrecio.visibility = if (c.clave == "venta") View.VISIBLE else View.GONE
                }
            })
        }
        form.addView(tipos)

        val campoTitulo = campo("Título")
        val campoTexto = campo("Texto", multilinea = true)
        form.addView(campoTitulo.apply { (layoutParams as? LinearLayout.LayoutParams)?.topMargin = px(10) })
        form.addView(campoTexto)
        form.addView(campoPrecio)
        val fijar = MaterialCheckBox(ctx).apply { text = "Fijar arriba de todo"; isChecked = true }
        if (modera) form.addView(fijar)
        else form.addView(texto("🛡️  La administración puede eliminar los avisos que no respeten el reglamento del edificio.", color(R.color.consora_gray), 12f)
            .apply { setPadding(0, px(8), 0, 0) })

        form.addView(MaterialButton(ctx).apply {
            text = "Publicar"
            layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT).apply { topMargin = px(16) }
            setOnClickListener {
                val titulo = campoTitulo.editText?.text?.toString()?.trim().orEmpty()
                val cuerpo = campoTexto.editText?.text?.toString()?.trim().orEmpty()
                campoTitulo.error = if (titulo.isEmpty()) "Escribí un título" else null
                campoTexto.error = if (cuerpo.isEmpty()) "Escribí el texto del aviso" else null
                if (titulo.isEmpty() || cuerpo.isEmpty()) return@setOnClickListener
                val precio = campoPrecio.editText?.text?.toString()?.trim()?.ifEmpty { null }?.takeIf { categoria == "venta" }
                if (CarteleraDemo.remoto) {
                    isEnabled = false
                    viewLifecycleOwner.lifecycleScope.launch {
                        try {
                            val datos = JSONObject().put("categoria", categoria).put("titulo", titulo).put("texto", cuerpo)
                                .put("fijada", modera && fijar.isChecked)
                            CarteleraDemo.consorcioId?.let { datos.put("consorcio", it) }
                            precio?.let { datos.put("precio", it) }
                            val r = ApiConsora.post(ctx, "/api/cartelera/", datos)
                            sheet.dismiss()
                            filtro = null
                            Toast.makeText(ctx, r.optString("mensaje", "Publicaste el aviso"), Toast.LENGTH_LONG).show()
                            cargarServidor()
                        } catch (err: ApiConsora.ApiException) {
                            isEnabled = true
                            Toast.makeText(ctx, err.message, Toast.LENGTH_LONG).show()
                        }
                    }
                    return@setOnClickListener
                }
                CarteleraDemo.publicar(Nota(
                    id = System.currentTimeMillis(), categoria = categoria, titulo = titulo, texto = cuerpo,
                    autor = u.nameSurname, mail = u.mail, unidad = if (modera) null else unidad ?: "—", admin = modera,
                    fecha = LocalDateTime.now(), megusta = 0, fijada = modera && fijar.isChecked, precio = precio,
                ))
                sheet.dismiss()
                filtro = null
                mostrar()
                Toast.makeText(ctx, if (modera) "Publicaste el comunicado" else "Tu aviso ya está en la cartelera", Toast.LENGTH_SHORT).show()
            }
        })

        sheet.setContentView(ScrollView(ctx).apply { addView(form) })
        sheet.behavior.state = BottomSheetBehavior.STATE_EXPANDED
        sheet.behavior.skipCollapsed = true
        sheet.show()
    }

    // ---------- Ayudas ----------

    private fun campo(hint: String, multilinea: Boolean = false): TextInputLayout =
        (layoutInflater.inflate(R.layout.campo_texto, null, false) as TextInputLayout).apply {
            this.hint = hint
            layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT)
                .apply { topMargin = px(8) }
            if (multilinea) editText?.apply {
                inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES
                minLines = 3
                gravity = Gravity.TOP
            } else editText?.inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES
        }

    private fun accion(t: String, color: Int, alTocar: () -> Unit) = TextView(requireContext()).apply {
        text = t
        setTextSize(TypedValue.COMPLEX_UNIT_SP, 13f)
        setTypeface(typeface, Typeface.BOLD)
        setTextColor(color)
        setPadding(px(8), px(10), px(8), px(10))
        setOnClickListener { alTocar() }
    }

    private fun texto(t: String, color: Int, sp: Float, bold: Boolean = false) = TextView(requireContext()).apply {
        text = t
        setTextSize(TypedValue.COMPLEX_UNIT_SP, sp)
        setTextColor(color)
        if (bold) setTypeface(typeface, Typeface.BOLD)
    }

    private fun color(id: Int) = ContextCompat.getColor(requireContext(), id)
    private fun px(v: Int) = (v * dp).toInt()

    companion object {
        /** Acceso desde Inicio: los últimos avisos de la cartelera; al tocar se abre la cartelera. */
        fun tarjetaAcceso(content: LinearLayout, alTocar: () -> Unit) {
            val ctx = content.context
            val dp = ctx.resources.displayMetrics.density
            fun px(v: Int) = (v * dp).toInt()
            val cuerpo = LinearLayout(ctx).apply {
                orientation = LinearLayout.VERTICAL
                setPadding(px(16), px(14), px(16), px(14))
                addView(TextView(ctx, null, 0, R.style.ConsoraCardTitle).apply { text = "Cartelera del edificio" })
                CarteleraDemo.ordenadas.take(3).forEach { n ->
                    val c = CarteleraDemo.categoria(n.categoria)
                    addView(TextView(ctx).apply {
                        text = "${if (n.fijada) "📌" else c.emoji}  ${n.titulo}"
                        setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
                        setTypeface(typeface, Typeface.BOLD)
                        setTextColor(ContextCompat.getColor(ctx, R.color.consora_navy))
                        setPadding(0, px(8), 0, 0)
                    })
                    addView(TextView(ctx).apply {
                        text = "${if (n.admin) "Administración" else "${n.autor} · ${n.unidad}"} · ${CarteleraDemo.haceCuanto(n.fecha)}"
                        setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f)
                        setTextColor(ContextCompat.getColor(ctx, R.color.consora_gray))
                        setPadding(px(26), 0, 0, 0)
                    })
                }
                addView(TextView(ctx).apply {
                    text = "Ver la cartelera  ›"
                    setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
                    setTypeface(typeface, Typeface.BOLD)
                    setTextColor(ContextCompat.getColor(ctx, R.color.consora_teal))
                    setPadding(0, px(12), 0, 0)
                })
            }
            content.addView(MaterialCardView(ctx, null, com.google.android.material.R.attr.materialCardViewOutlinedStyle).apply {
                radius = 20 * dp
                strokeColor = ContextCompat.getColor(ctx, R.color.consora_divider)
                isClickable = true
                layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT)
                    .apply { bottomMargin = px(12) }
                addView(cuerpo)
                setOnClickListener { alTocar() }
            })
        }
    }
}
