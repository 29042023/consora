package com.example.consora_mobile.ui

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.os.Bundle
import android.provider.OpenableColumns
import android.util.TypedValue
import android.view.Gravity
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.content.ContextCompat
import androidx.fragment.app.Fragment
import androidx.lifecycle.lifecycleScope
import com.example.consora_mobile.MainActivity
import com.example.consora_mobile.R
import com.example.consora_mobile.data.ApiConsora
import org.json.JSONObject
import com.example.consora_mobile.data.InicioRepository
import com.example.consora_mobile.data.MercadoPago
import com.example.consora_mobile.ui.ExpensasDemo.Estado
import com.example.consora_mobile.ui.ExpensasDemo.Expensa
import com.google.android.material.bottomsheet.BottomSheetBehavior
import com.google.android.material.bottomsheet.BottomSheetDialog
import com.google.android.material.button.MaterialButton
import com.google.android.material.card.MaterialCardView
import com.google.android.material.progressindicator.CircularProgressIndicator
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import java.util.Locale

/**
 * Expensas del propietario: la expensa del mes, el detalle por rubro, el historial y el pago
 * (Mercado Pago o transferencia). Por ahora es solo la parte visual: datos de ejemplo y pago simulado.
 */
class ExpensasFragment : Fragment() {

    private val main get() = requireActivity() as MainActivity
    private val dp get() = resources.displayMetrics.density
    private lateinit var content: LinearLayout
    private lateinit var t: Tarjetas

    private var edificio = "Edificio San Martín"
    private var unidad = ExpensasDemo.UNIDAD_EJEMPLO

    // Selector del comprobante de la transferencia (PDF o imagen)
    private var alElegirComprobante: ((Uri) -> Unit)? = null
    private val elegirComprobante = registerForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) alElegirComprobante?.invoke(uri)
    }

    override fun onCreateView(inflater: LayoutInflater, container: ViewGroup?, savedInstanceState: Bundle?): View =
        inflateSection(inflater, container, getString(R.string.expensas_titulo), "Lo que pagás cada mes por tu unidad")

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        bloquearCapturas()
        content = view.findViewById(R.id.sectionContent)
        t = Tarjetas(requireContext(), content)
        mostrar()
        // Edificio y unidad reales del propietario (el resto de los datos son de ejemplo)
        val u = main.usuario ?: return
        viewLifecycleOwner.lifecycleScope.launch {
            InicioRepository(requireContext()).unidades(u.id).firstOrNull()?.let { un ->
                edificio = un.consorcio
                un.unidad?.let { unidad = it }
            }
            view.findViewById<TextView>(R.id.tvSectionSubtitle).text = "$edificio · Unidad $unidad"
        }
    }

    // ---------- Mercado Pago (credenciales de prueba) ----------

    /**
     * Abre el checkout de prueba de Mercado Pago; el resultado llega por PagoRetornoActivity.
     * Con sesión en el servidor, el pago lo crea la API (la app no necesita el token de Mercado Pago);
     * si el servidor no tiene Mercado Pago configurado, se usa el token local o se simula el pago.
     */
    private fun pagarConMercadoPago() {
        val e = ExpensasDemo.actual
        val u = main.usuario ?: return
        Toast.makeText(requireContext(), R.string.mp_conectando, Toast.LENGTH_SHORT).show()
        viewLifecycleOwner.lifecycleScope.launch {
            if (ApiConsora.conSesion(requireContext())) {
                try {
                    val r = ApiConsora.post(requireContext(), "/api/pagos/mercadopago/",
                        JSONObject().put("monto", e.total).put("periodo", e.periodo))
                    if (r.optBoolean("configurado") && r.optString("url").isNotBlank()) {
                        MercadoPago.abrir(requireContext(), r.getString("url"))
                        return@launch
                    }
                } catch (err: ApiConsora.ApiException) {
                    Toast.makeText(requireContext(), err.message, Toast.LENGTH_LONG).show()
                    return@launch
                }
                if (!MercadoPago.configurado) { procesar("Mercado Pago"); return@launch }
            }
            try {
                val url = MercadoPago.crearPago("Expensa ${e.periodo} · Unidad $unidad", e.total,
                    MercadoPago.referencia("expensa", u.id, e.periodo), u.mail)
                MercadoPago.abrir(requireContext(), url)
            } catch (err: MercadoPago.Error) {
                Toast.makeText(requireContext(), R.string.mp_error, Toast.LENGTH_LONG).show()
            }
        }
    }

    override fun onResume() {
        super.onResume()
        val r = MercadoPago.tomarResultado("expensa-") ?: return
        when {
            r.aprobado -> {
                ExpensasDemo.pagar("Mercado Pago", false)
                mostrar()
                comprobante(ExpensasDemo.actual, recien = true)
            }
            r.pendiente -> Toast.makeText(requireContext(), R.string.mp_pendiente, Toast.LENGTH_LONG).show()
            else -> Toast.makeText(requireContext(), R.string.mp_rechazado, Toast.LENGTH_LONG).show()
        }
    }

    private fun mostrar() {
        content.removeAllViews()
        val e = ExpensasDemo.actual
        tarjetaDelMes(e)
        tarjetaResumen(e)
        tarjetaDetalle(e)
        tarjetaHistorial()
        tarjetaCuenta()
    }

    // ---------- Expensa del mes ----------

    private fun tarjetaDelMes(e: Expensa) {
        val ctx = requireContext()
        val pendiente = e.estado == Estado.PENDIENTE
        val colores = if (pendiente) intArrayOf(color(R.color.consora_navy_deep), color(R.color.consora_header_end), color(R.color.consora_teal_dark))
            else intArrayOf(Color.parseColor("#047857"), Color.parseColor("#059669"), Color.parseColor("#10B981"))

        val cuerpo = LinearLayout(ctx).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(px(20), px(18), px(20), px(18))
            background = GradientDrawable(GradientDrawable.Orientation.TL_BR, colores)
            addView(blanco("EXPENSA DE ${e.periodo.uppercase(LOCALE)}", 12f, bold = true, alpha = 0.8f))
            addView(blanco(Formatos.moneda(e.importe), 34f, bold = true).apply { setPadding(0, px(2), 0, px(8)) })
            when (e.estado) {
                Estado.PENDIENTE -> {
                    addView(blanco("📅  1.er vencimiento: ${Formatos.fecha(e.vencimiento)}", 14f))
                    addView(blanco("📅  2.º vencimiento: 20/12/2026 · ${Formatos.moneda(ExpensasDemo.segundoVencimiento)} (+3%)", 13f, alpha = 0.9f))
                }
                Estado.REVISION -> addView(blanco("⏳  Informaste el pago por transferencia el ${Formatos.fecha(e.pago!!)}. La administración lo está revisando.", 14f))
                Estado.PAGADA -> addView(blanco("✅  Pagada el ${Formatos.fecha(e.pago!!)} con ${e.medio}. ¡Estás al día!", 14f))
            }
            addView(MaterialButton(ctx).apply {
                text = if (pendiente) "Pagar expensa" else "Ver comprobante"
                setTextColor(colores.first())
                backgroundTintList = ColorStateList.valueOf(Color.WHITE)
                setTypeface(typeface, Typeface.BOLD)
                layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, px(52)).apply { topMargin = px(16) }
                setOnClickListener { if (pendiente) elegirMedio() else comprobante(e) }
            })
            addView(MaterialButton(ctx, null, com.google.android.material.R.attr.materialButtonOutlinedStyle).apply {
                text = "Descargar liquidación"
                setTextColor(Color.WHITE)
                strokeColor = ColorStateList.valueOf(Color.argb(150, 255, 255, 255))
                layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT)
                setOnClickListener { Toast.makeText(ctx, "La liquidación en PDF se descargará cuando la sección esté conectada.", Toast.LENGTH_SHORT).show() }
            })
        }
        content.addView(MaterialCardView(ctx).apply {
            radius = 24 * dp
            cardElevation = 6 * dp
            strokeWidth = 0
            layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT)
                .apply { bottomMargin = px(14) }
            addView(cuerpo)
        })
    }

    private fun tarjetaResumen(e: Expensa) {
        val ultimo = ExpensasDemo.historial.firstOrNull { it.estado == Estado.PAGADA }
        val variacion = ExpensasDemo.variacion
        t.tarjeta().apply {
            addView(titulo("Resumen"))
            addView(t.fila("Saldo a pagar", Formatos.moneda(if (e.estado == Estado.PENDIENTE) e.importe else 0.0),
                if (e.estado == Estado.PENDIENTE) R.color.consora_error else R.color.consora_teal))
            addView(t.fila("Respecto del mes anterior", String.format(LOCALE, "%+.1f%%", variacion)))
            addView(t.fila("Último pago", ultimo?.let { "${Formatos.fecha(it.pago!!)} · ${it.medio}" } ?: "—"))
            addView(t.fila("Coeficiente de tu unidad", String.format(LOCALE, "%.2f%%", ExpensasDemo.COEFICIENTE)))
        }
    }

    // ---------- Detalle por rubro ----------

    private fun tarjetaDetalle(e: Expensa) {
        t.tarjeta().apply {
            addView(titulo("Detalle de ${e.periodo.lowercase(LOCALE)}"))
            addView(t.texto("Lo que gastó el edificio y la parte que te toca según el coeficiente de tu unidad.", R.color.consora_gray, sp = 13f))
            listOf("Ordinarias", "Extraordinarias").forEach { grupo ->
                addView(grupoTitulo("Expensas ${grupo.lowercase(LOCALE)}"))
                ExpensasDemo.rubros.filter { it.grupo == grupo }.forEach { r ->
                    addView(filaRubro("${r.emoji}  ${r.nombre}", "Edificio: ${Formatos.moneda(r.total)}", Formatos.moneda(r.tuParte)))
                }
            }
            addView(grupoTitulo("Cargos de tu unidad"))
            ExpensasDemo.cargos.forEach { c -> addView(filaRubro("${c.emoji}  ${c.nombre}", null, Formatos.moneda(c.importe))) }
            addView(View(requireContext()).apply {
                setBackgroundColor(color(R.color.consora_divider))
                layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, px(1)).apply { topMargin = px(10); bottomMargin = px(6) }
            })
            addView(t.fila("Total a pagar", Formatos.moneda(ExpensasDemo.totalMes)).apply {
                (getChildAt(0) as TextView).apply { setTextColor(color(R.color.consora_navy)); setTypeface(typeface, Typeface.BOLD) }
                (getChildAt(1) as TextView).setTextSize(TypedValue.COMPLEX_UNIT_SP, 18f)
            })
        }
    }

    private fun filaRubro(nombre: String, detalle: String?, valor: String) = LinearLayout(requireContext()).apply {
        orientation = LinearLayout.HORIZONTAL
        gravity = Gravity.CENTER_VERTICAL
        setPadding(0, px(7), 0, px(7))
        addView(LinearLayout(context).apply {
            orientation = LinearLayout.VERTICAL
            layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f).apply { marginEnd = px(10) }
            addView(t.texto(nombre, R.color.consora_navy))
            if (detalle != null) addView(t.texto(detalle, R.color.consora_gray, sp = 12f))
        })
        addView(t.texto(valor, R.color.consora_navy, bold = true))
    }

    // ---------- Historial ----------

    private fun tarjetaHistorial() {
        t.tarjeta().apply {
            addView(titulo("Historial de expensas"))
            ExpensasDemo.historial.forEachIndexed { i, e ->
                if (i > 0) addView(View(requireContext()).apply {
                    setBackgroundColor(color(R.color.consora_divider))
                    layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, px(1))
                })
                addView(LinearLayout(requireContext()).apply {
                    orientation = LinearLayout.HORIZONTAL
                    gravity = Gravity.CENTER_VERTICAL
                    setPadding(0, px(10), 0, px(10))
                    isClickable = true
                    setOnClickListener { if (e.estado == Estado.PENDIENTE) elegirMedio() else comprobante(e) }
                    addView(LinearLayout(context).apply {
                        orientation = LinearLayout.VERTICAL
                        layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
                        addView(t.texto(e.periodo, R.color.consora_navy, bold = true, sp = 15f))
                        addView(t.texto(
                            if (e.estado == Estado.PENDIENTE) "Vence el ${Formatos.fecha(e.vencimiento)}" else "Pagada el ${Formatos.fecha(e.pago!!)} · ${e.medio}",
                            R.color.consora_gray, sp = 13f,
                        ))
                        if (e.recargo > 0) addView(t.texto("Recargo por 2.º vencimiento: ${Formatos.moneda(e.recargo)}", R.color.consora_error, sp = 12f))
                    })
                    addView(LinearLayout(context).apply {
                        orientation = LinearLayout.VERTICAL
                        gravity = Gravity.END
                        layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT)
                            .apply { marginStart = px(8) }
                        addView(t.texto(Formatos.moneda(e.total), R.color.consora_navy, bold = true).apply {
                            isSingleLine = true
                            layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT)
                        })
                        addView(pastilla(e.estado).apply {
                            layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT)
                                .apply { topMargin = px(4) }
                        })
                    })
                })
            }
        }
    }

    private fun pastilla(estado: Estado): TextView {
        val (fondo, texto) = when (estado) {
            Estado.PENDIENTE -> "#FEF3C7" to "#B45309"
            Estado.REVISION -> "#DBEAFE" to "#1D4ED8"
            Estado.PAGADA -> "#ECFDF5" to "#047857"
        }
        return TextView(requireContext()).apply {
            text = estado.texto
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 11f)
            setTypeface(typeface, Typeface.BOLD)
            setTextColor(Color.parseColor(texto))
            setPadding(px(9), px(2), px(9), px(3))
            background = GradientDrawable().apply { setColor(Color.parseColor(fondo)); cornerRadius = 50 * dp }
        }
    }

    // ---------- Cuenta del consorcio ----------

    private fun tarjetaCuenta() {
        t.tarjeta().apply {
            addView(titulo("Cuenta del consorcio"))
            datosCuenta(this)
        }
    }

    private fun datosCuenta(contenedor: LinearLayout) {
        val c = ExpensasDemo.cuenta
        contenedor.addView(t.fila("Banco", c.banco))
        contenedor.addView(t.fila("Titular", c.titular))
        contenedor.addView(t.fila("CUIT", c.cuit))
        contenedor.addView(t.fila("CBU", "${c.cbu}  📋", R.color.consora_teal).apply { setOnClickListener { copiar("CBU", c.cbu) } })
        contenedor.addView(t.fila("Alias", "${c.alias}  📋", R.color.consora_teal).apply { setOnClickListener { copiar("Alias", c.alias) } })
        contenedor.addView(t.texto("Tocá el CBU o el alias para copiarlo.", R.color.consora_gray, sp = 12f))
    }

    private fun copiar(que: String, valor: String) {
        val cm = requireContext().getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
        cm.setPrimaryClip(ClipData.newPlainText(que, valor))
        Toast.makeText(requireContext(), "$que copiado", Toast.LENGTH_SHORT).show()
    }

    // ---------- Pago (simulado) ----------

    private fun elegirMedio() {
        val e = ExpensasDemo.actual
        val sheet = BottomSheetDialog(requireContext())
        val v = layoutInflater.inflate(R.layout.sheet_pago_expensa, null)
        v.findViewById<TextView>(R.id.tvPagoResumen).text = "Expensa de ${e.periodo.lowercase(LOCALE)} · vence el ${Formatos.fecha(e.vencimiento)}"
        v.findViewById<TextView>(R.id.tvPagoTotal).text = Formatos.moneda(e.importe)
        v.findViewById<View>(R.id.opcionMercadoPago).setOnClickListener {
            sheet.dismiss()
            if (ApiConsora.conSesion(requireContext()) || MercadoPago.configurado) pagarConMercadoPago() else procesar("Mercado Pago")
        }
        v.findViewById<View>(R.id.opcionTransferencia).setOnClickListener { sheet.dismiss(); transferencia() }
        // Si Mercado Pago no responde: aviso y la opción queda deshabilitada
        viewLifecycleOwner.lifecycleScope.launch {
            if (!com.example.consora_mobile.data.EstadoServicios.mercadoPagoCaido(requireContext())) return@launch
            v.findViewById<View>(R.id.tvMpCaido).visibility = View.VISIBLE
            v.findViewById<View>(R.id.opcionMercadoPago).apply { isEnabled = false; alpha = 0.5f }
        }
        sheet.setContentView(v)
        sheet.behavior.state = BottomSheetBehavior.STATE_EXPANDED
        sheet.behavior.skipCollapsed = true
        sheet.show()
    }

    private fun transferencia() {
        val ctx = requireContext()
        val e = ExpensasDemo.actual
        val sheet = BottomSheetDialog(ctx)
        var archivo: String? = null
        val cuerpo = LinearLayout(ctx).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(px(24), px(8), px(24), px(24))
        }
        val hoja = Tarjetas(ctx, cuerpo)
        cuerpo.addView(hoja.texto("Pagar por transferencia", R.color.consora_navy, bold = true, sp = 20f))
        cuerpo.addView(hoja.texto("Transferí exactamente", R.color.consora_gray).apply { setPadding(0, px(4), 0, 0) })
        cuerpo.addView(hoja.texto(Formatos.moneda(e.importe), R.color.consora_navy, bold = true, sp = 26f).apply { setPadding(0, 0, 0, px(10)) })
        datosCuenta(cuerpo)

        val btnInformar = MaterialButton(ctx).apply {
            text = "Informar pago"
            isEnabled = false
            layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f).apply { marginStart = px(6) }
        }
        val tvArchivo = hoja.texto("📎  Adjuntá el comprobante de la transferencia", R.color.consora_navy, bold = true).apply { gravity = Gravity.CENTER }
        val tvAyuda = hoja.texto("PDF o imagen", R.color.consora_gray, sp = 12f).apply { gravity = Gravity.CENTER }
        val zona = LinearLayout(ctx).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
            setPadding(px(16), px(18), px(16), px(18))
            setBackgroundResource(R.drawable.bg_receipt_drop)
            layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT).apply { topMargin = px(16) }
            addView(tvArchivo)
            addView(tvAyuda)
            setOnClickListener {
                alElegirComprobante = { uri ->
                    archivo = nombreArchivo(uri)
                    tvArchivo.text = "✅  $archivo"
                    tvAyuda.text = "Tocá para cambiarlo"
                    setBackgroundResource(R.drawable.bg_receipt_drop_ok)
                    btnInformar.isEnabled = true
                }
                elegirComprobante.launch(arrayOf("application/pdf", "image/*"))
            }
        }
        cuerpo.addView(zona)
        cuerpo.addView(LinearLayout(ctx).apply {
            orientation = LinearLayout.HORIZONTAL
            layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT).apply { topMargin = px(16) }
            addView(MaterialButton(ctx, null, com.google.android.material.R.attr.materialButtonOutlinedStyle).apply {
                text = "Volver"
                layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f).apply { marginEnd = px(6) }
                setOnClickListener { sheet.dismiss(); elegirMedio() }
            })
            addView(btnInformar)
        })
        btnInformar.setOnClickListener { sheet.dismiss(); procesar("Transferencia", archivo) }

        sheet.setContentView(ScrollView(ctx).apply { addView(cuerpo) })
        sheet.behavior.state = BottomSheetBehavior.STATE_EXPANDED
        sheet.behavior.skipCollapsed = true
        sheet.show()
    }

    /** Simula la conexión con el medio de pago y después muestra el comprobante. */
    private fun procesar(medio: String, archivo: String? = null) {
        val ctx = requireContext()
        val esTransferencia = medio == "Transferencia"
        val sheet = BottomSheetDialog(ctx).apply { setCancelable(false) }
        val cuerpo = LinearLayout(ctx).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER_HORIZONTAL
            setPadding(px(24), px(32), px(24), px(40))
            addView(CircularProgressIndicator(ctx).apply {
                isIndeterminate = true
                setIndicatorColor(color(R.color.consora_teal))
            })
            addView(t.texto(if (esTransferencia) "Enviando el comprobante…" else "Conectando con $medio…", R.color.consora_navy, bold = true, sp = 16f)
                .apply { gravity = Gravity.CENTER; setPadding(0, px(16), 0, px(2)) })
            addView(t.texto("No cierres esta pantalla.", R.color.consora_gray, sp = 13f).apply { gravity = Gravity.CENTER })
        }
        sheet.setContentView(cuerpo)
        sheet.show()
        viewLifecycleOwner.lifecycleScope.launch {
            delay(if (esTransferencia) 1200 else 1800)
            sheet.dismiss()
            ExpensasDemo.pagar(medio, esTransferencia)
            mostrar()
            comprobante(ExpensasDemo.actual, recien = true, archivo = archivo)
        }
    }

    /** Comprobante del pago: recién hecho (o informado) o de un mes anterior. */
    private fun comprobante(e: Expensa, recien: Boolean = false, archivo: String? = null) {
        val ctx = requireContext()
        val revision = e.estado == Estado.REVISION
        val sheet = BottomSheetDialog(ctx)
        val cuerpo = LinearLayout(ctx).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(px(24), px(8), px(24), px(24))
        }
        val hoja = Tarjetas(ctx, cuerpo)
        cuerpo.addView(TextView(ctx).apply {
            text = if (revision) "⏳" else "✓"
            gravity = Gravity.CENTER
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 30f)
            setTypeface(typeface, Typeface.BOLD)
            setTextColor(Color.parseColor(if (revision) "#1D4ED8" else "#059669"))
            background = GradientDrawable().apply {
                shape = GradientDrawable.OVAL
                setColor(Color.parseColor(if (revision) "#DBEAFE" else "#ECFDF5"))
            }
            layoutParams = LinearLayout.LayoutParams(px(64), px(64)).apply { gravity = Gravity.CENTER_HORIZONTAL; topMargin = px(8) }
        })
        val titulo = when {
            recien && revision -> "Pago informado"
            recien -> "Pago realizado"
            else -> "Comprobante · ${e.periodo}"
        }
        cuerpo.addView(hoja.texto(titulo, R.color.consora_navy, bold = true, sp = 18f).apply { gravity = Gravity.CENTER; setPadding(0, px(10), 0, 0) })
        cuerpo.addView(hoja.texto(Formatos.moneda(e.total), R.color.consora_navy, bold = true, sp = 28f).apply { gravity = Gravity.CENTER })
        cuerpo.addView(hoja.texto(
            if (revision) "La administración va a revisar el comprobante y te avisa cuando lo acredite."
            else "Expensa de ${e.periodo.lowercase(LOCALE)} pagada con ${e.medio}.",
            R.color.consora_gray, sp = 13f,
        ).apply { gravity = Gravity.CENTER; setPadding(0, 0, 0, px(12)) })
        cuerpo.addView(hoja.fila("Unidad", "$unidad · $edificio"))
        cuerpo.addView(hoja.fila("Fecha de pago", Formatos.fecha(e.pago!!)))
        cuerpo.addView(hoja.fila("Medio", if (e.medio == "Transferencia") "Transferencia bancaria" else e.medio.orEmpty()))
        if (revision && archivo != null) cuerpo.addView(hoja.fila("Comprobante", archivo))
        else if (!revision) cuerpo.addView(hoja.fila("N.º de operación", e.operacion))
        if (e.recargo > 0) cuerpo.addView(hoja.fila("Recargo por 2.º vencimiento", Formatos.moneda(e.recargo), R.color.consora_error))
        cuerpo.addView(MaterialButton(ctx).apply {
            text = "Listo"
            layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT).apply { topMargin = px(16) }
            setOnClickListener { sheet.dismiss() }
        })
        sheet.setContentView(ScrollView(ctx).apply { addView(cuerpo) })
        sheet.behavior.state = BottomSheetBehavior.STATE_EXPANDED
        sheet.behavior.skipCollapsed = true
        sheet.show()
    }

    // ---------- Ayudas ----------

    private fun titulo(texto: String) = TextView(requireContext(), null, 0, R.style.ConsoraCardTitle).apply { text = texto }

    private fun grupoTitulo(texto: String) = TextView(requireContext()).apply {
        text = texto.uppercase(LOCALE)
        setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f)
        setTypeface(typeface, Typeface.BOLD)
        letterSpacing = 0.06f
        setTextColor(color(R.color.consora_teal_dark))
        setPadding(0, px(14), 0, px(2))
    }

    private fun blanco(texto: String, sp: Float, bold: Boolean = false, alpha: Float = 1f) = TextView(requireContext()).apply {
        text = texto
        setTextSize(TypedValue.COMPLEX_UNIT_SP, sp)
        setTextColor(Color.WHITE)
        this.alpha = alpha
        if (bold) setTypeface(typeface, Typeface.BOLD)
        setPadding(0, px(2), 0, px(2))
    }

    private fun nombreArchivo(uri: Uri): String =
        requireContext().contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { c ->
            if (c.moveToFirst()) c.getString(0) else null
        } ?: "comprobante"

    private fun color(id: Int) = ContextCompat.getColor(requireContext(), id)
    private fun px(valor: Int) = (valor * dp).toInt()

    companion object {
        private val LOCALE = Locale("es", "AR")

        /** Acceso desde Inicio: la expensa del mes con su estado; al tocarla se abre Expensas. */
        fun tarjetaAcceso(content: LinearLayout, alTocar: () -> Unit) {
            val ctx = content.context
            val dp = ctx.resources.displayMetrics.density
            fun px(v: Int) = (v * dp).toInt()
            val e = ExpensasDemo.actual
            val pendiente = e.estado == Estado.PENDIENTE
            val colores = if (pendiente) intArrayOf(ContextCompat.getColor(ctx, R.color.consora_navy_deep), ContextCompat.getColor(ctx, R.color.consora_teal_dark))
                else intArrayOf(Color.parseColor("#047857"), Color.parseColor("#10B981"))
            fun texto(t: String, sp: Float, bold: Boolean = false, alpha: Float = 1f) = TextView(ctx).apply {
                text = t
                setTextSize(TypedValue.COMPLEX_UNIT_SP, sp)
                setTextColor(Color.WHITE)
                this.alpha = alpha
                if (bold) setTypeface(typeface, Typeface.BOLD)
            }
            val cuerpo = LinearLayout(ctx).apply {
                orientation = LinearLayout.HORIZONTAL
                gravity = Gravity.CENTER_VERTICAL
                setPadding(px(18), px(16), px(16), px(16))
                background = GradientDrawable(GradientDrawable.Orientation.TL_BR, colores)
                addView(LinearLayout(ctx).apply {
                    orientation = LinearLayout.VERTICAL
                    layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
                    addView(texto("💳  Expensa de ${e.periodo.substringBefore(' ').lowercase(LOCALE)}", 13f, alpha = 0.85f))
                    addView(texto(Formatos.moneda(e.importe), 24f, bold = true))
                    addView(texto(when (e.estado) {
                        Estado.PENDIENTE -> "Vence el ${Formatos.fecha(e.vencimiento)}"
                        Estado.REVISION -> "Pago informado, en revisión"
                        Estado.PAGADA -> "Pagada · ¡Estás al día!"
                    }, 13f, alpha = 0.9f))
                })
                addView(TextView(ctx).apply {
                    text = if (pendiente) "Pagar  ›" else "Ver  ›"
                    setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
                    setTypeface(typeface, Typeface.BOLD)
                    setTextColor(colores.first())
                    setPadding(px(14), px(8), px(14), px(8))
                    background = GradientDrawable().apply { setColor(Color.WHITE); cornerRadius = 50 * dp }
                })
            }
            content.addView(MaterialCardView(ctx).apply {
                radius = 20 * dp
                cardElevation = 4 * dp
                strokeWidth = 0
                isClickable = true
                layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT)
                    .apply { bottomMargin = px(12) }
                addView(cuerpo)
                setOnClickListener { alTocar() }
            })
        }
    }
}
