package com.example.consora_mobile

import android.net.Uri
import android.os.Bundle
import android.provider.OpenableColumns
import android.view.View
import android.widget.ArrayAdapter
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ProgressBar
import androidx.core.content.ContextCompat
import androidx.core.widget.doAfterTextChanged
import android.widget.TextView
import android.widget.Toast
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.view.ViewCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.lifecycle.lifecycleScope
import com.example.consora_mobile.data.Carpeta
import com.example.consora_mobile.data.ComprobanteLector
import com.example.consora_mobile.data.DatosComprobante
import com.example.consora_mobile.data.DatosPago
import com.example.consora_mobile.data.MediosPago
import com.example.consora_mobile.data.Consorcio
import com.example.consora_mobile.data.ConsorcioRepository
import com.example.consora_mobile.data.Deuda
import com.example.consora_mobile.data.FacturaRepository
import com.example.consora_mobile.data.SessionManager
import com.example.consora_mobile.ui.Formatos
import com.google.android.material.datepicker.MaterialDatePicker
import com.google.android.material.textfield.MaterialAutoCompleteTextView
import com.google.android.material.textfield.TextInputEditText
import com.google.android.material.textfield.TextInputLayout
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneOffset

/**
 * Registrar el pago de una deuda de un consorcio.
 * Al subir el comprobante (PDF o foto) se leen sus datos en el teléfono y se completan solos:
 * fecha, importe, N° de operación, CBU/CVU, alias, CUIT, titular, banco y medio de pago.
 * La deuda y el proveedor los elige siempre el usuario.
 */
class FacturaFormActivity : AppCompatActivity() {

    private var consorcios: List<Consorcio> = emptyList()
    private var consorcioSeleccionado: Consorcio? = null
    private var deudaSeleccionada: Deuda? = null
    private var fecha: LocalDate = LocalDate.now()
    private var archivoUri: Uri? = null

    private lateinit var tilConsorcio: TextInputLayout
    private lateinit var acConsorcio: MaterialAutoCompleteTextView
    private lateinit var tilDeuda: TextInputLayout
    private lateinit var acDeuda: MaterialAutoCompleteTextView
    private lateinit var tilProveedor: TextInputLayout
    private lateinit var tilNro: TextInputLayout
    private lateinit var tilImporte: TextInputLayout
    private lateinit var etFecha: TextInputEditText
    private lateinit var tvArchivo: TextView
    private lateinit var btnGuardar: Button
    private lateinit var acMedio: MaterialAutoCompleteTextView
    private lateinit var tilTitular: TextInputLayout
    private lateinit var tilCuit: TextInputLayout
    private lateinit var tilCbu: TextInputLayout
    private lateinit var tilAlias: TextInputLayout
    private lateinit var tilBanco: TextInputLayout
    private lateinit var tilObservaciones: TextInputLayout
    private var medioPago: String? = null

    /** Campos que se completaron leyendo el comprobante (se marcan en verde hasta que el usuario los toque). */
    private val autocompletados = mutableSetOf<TextInputLayout>()
    private var completando = false

    private val elegirArchivo = registerForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) {
            archivoUri = uri
            tvArchivo.text = nombreArchivo(uri)
            findViewById<TextView>(R.id.tvArchivoAyuda).setText(R.string.pago_cambiar_comprobante)
            findViewById<View>(R.id.btnAdjuntar).setBackgroundResource(R.drawable.bg_receipt_drop_ok)
            leerComprobante(uri)
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContentView(R.layout.activity_factura_form)
        // Datos de pago (CBU, CUIT): no se permiten capturas de pantalla
        window.addFlags(android.view.WindowManager.LayoutParams.FLAG_SECURE)
        val root = findViewById<View>(R.id.main)
        WindowCompat.getInsetsController(window, root).isAppearanceLightStatusBars = false
        val form = findViewById<View>(R.id.formContent)
        val padding = form.paddingBottom
        ViewCompat.setOnApplyWindowInsetsListener(root) { v, insets ->
            // ime() = teclado: así el botón Guardar no queda tapado al escribir
            val bars = insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.ime())
            v.setPadding(bars.left, bars.top, bars.right, 0)
            form.setPadding(form.paddingLeft, form.paddingTop, form.paddingRight, padding + bars.bottom)
            insets
        }

        tilConsorcio = findViewById(R.id.tilConsorcio)
        acConsorcio = findViewById(R.id.acConsorcio)
        tilDeuda = findViewById(R.id.tilDeuda)
        acDeuda = findViewById(R.id.acDeuda)
        tilProveedor = findViewById(R.id.tilProveedor)
        tilNro = findViewById(R.id.tilNro)
        tilImporte = findViewById(R.id.tilImporte)
        etFecha = findViewById(R.id.etFecha)
        tvArchivo = findViewById(R.id.tvArchivo)
        btnGuardar = findViewById(R.id.btnGuardar)
        acMedio = findViewById(R.id.acMedio)
        tilTitular = findViewById(R.id.tilTitular)
        tilCuit = findViewById(R.id.tilCuit)
        tilCbu = findViewById(R.id.tilCbu)
        tilAlias = findViewById(R.id.tilAlias)
        tilBanco = findViewById(R.id.tilBanco)
        tilObservaciones = findViewById(R.id.tilObservaciones)

        acMedio.setAdapter(ArrayAdapter(this, android.R.layout.simple_list_item_1, MediosPago.lista.map { it.second }))
        acMedio.setOnItemClickListener { _, _, position, _ ->
            medioPago = MediosPago.lista[position].first
            desmarcar(findViewById(R.id.tilMedio))
        }
        // Si el usuario corrige un dato leído, deja de marcarse como autocompletado
        listOf(tilNro, tilImporte, tilTitular, tilCuit, tilCbu, tilAlias, tilBanco).forEach { til ->
            til.editText?.doAfterTextChanged { if (!completando) desmarcar(til) }
        }

        findViewById<View>(R.id.btnBack).setOnClickListener { finish() }
        etFecha.setText(Formatos.fecha(fecha))
        etFecha.setOnClickListener { elegirFecha() }
        findViewById<View>(R.id.btnAdjuntar).setOnClickListener {
            elegirArchivo.launch(arrayOf("application/pdf", "image/*"))
        }
        btnGuardar.setOnClickListener { guardar() }

        cargarConsorcios(intent.getLongExtra(EXTRA_CONSORCIO_ID, -1L))
    }

    /** Carga las deudas pendientes (sin factura) del consorcio elegido. */
    private fun cargarDeudas(consorcio: Consorcio) {
        deudaSeleccionada = null
        acDeuda.setText("", false)
        lifecycleScope.launch {
            val deudas = FacturaRepository(this@FacturaFormActivity).deudasPendientes(consorcio.id)
            tilDeuda.isEnabled = deudas.isNotEmpty()
            tilDeuda.helperText = if (deudas.isEmpty()) getString(R.string.factura_sin_deudas) else null
            acDeuda.setAdapter(
                ArrayAdapter(this@FacturaFormActivity, android.R.layout.simple_list_item_1, deudas.map(::textoDeuda))
            )
            acDeuda.setOnItemClickListener { _, _, position, _ ->
                val deuda = deudas[position]
                deudaSeleccionada = deuda
                tilDeuda.error = null
                // En el campo se muestra solo la primera línea (la lista muestra también importe y vencimiento)
                acDeuda.setText("${deuda.tipo} · ${deuda.descripcion}", false)
                // Se completan proveedor e importe con los datos de la deuda, si están vacíos
                tilProveedor.editText?.let { if (it.text.isNullOrBlank()) it.setText(deuda.proveedor) }
                tilImporte.editText?.let { if (it.text.isNullOrBlank()) it.setText(formatoImporte(deuda.importe)) }
            }
        }
    }

    private fun textoDeuda(d: Deuda): String = buildString {
        append("${d.tipo} · ${d.descripcion}\n${Formatos.moneda(d.importe)}")
        d.vencimiento?.let { append(" · ").append(getString(R.string.factura_vence, Formatos.fecha(it))) }
    }

    /** 54200.0 -> "54200"; 96350.5 -> "96350.5" */
    private fun formatoImporte(importe: Double): String =
        if (importe % 1.0 == 0.0) importe.toLong().toString() else importe.toString()

    private fun cargarConsorcios(preseleccionado: Long) {
        val usuarioId = SessionManager(this).usuarioId ?: return finish()
        lifecycleScope.launch {
            // Consorcios del administrador, o los habilitados si es asistente
            val usuario = com.example.consora_mobile.data.UsuarioRepository(this@FacturaFormActivity).getById(usuarioId)
            consorcios = if (usuario != null) ConsorcioRepository(this@FacturaFormActivity).listarVisibles(usuario) else emptyList()
            if (consorcios.isEmpty()) {
                Toast.makeText(this@FacturaFormActivity, R.string.factura_sin_consorcios, Toast.LENGTH_LONG).show()
                finish()
                return@launch
            }
            acConsorcio.setAdapter(
                ArrayAdapter(this@FacturaFormActivity, android.R.layout.simple_list_item_1, consorcios.map { it.nombre })
            )
            acConsorcio.setOnItemClickListener { _, _, position, _ ->
                consorcioSeleccionado = consorcios[position]
                tilConsorcio.error = null
                cargarDeudas(consorcios[position])
            }
            val inicial = consorcios.firstOrNull { it.id == preseleccionado } ?: consorcios.singleOrNull()
            if (inicial != null) {
                consorcioSeleccionado = inicial
                acConsorcio.setText(inicial.nombre, false)
                cargarDeudas(inicial)
            } else {
                // Hasta elegir un consorcio no se puede elegir la deuda
                tilDeuda.isEnabled = false
            }
        }
    }

    private fun elegirFecha() {
        val picker = MaterialDatePicker.Builder.datePicker()
            .setTitleText(R.string.factura_fecha)
            .setSelection(fecha.atStartOfDay(ZoneOffset.UTC).toInstant().toEpochMilli())
            .build()
        picker.addOnPositiveButtonClickListener { millis ->
            fecha = Instant.ofEpochMilli(millis).atZone(ZoneOffset.UTC).toLocalDate()
            etFecha.setText(Formatos.fecha(fecha))
            desmarcar(findViewById(R.id.tilFecha))
        }
        picker.show(supportFragmentManager, "fecha")
    }

    private fun guardar() {
        listOf(tilConsorcio, tilDeuda, tilProveedor, tilNro, tilImporte).forEach { it.error = null }
        if (!com.example.consora_mobile.ui.Obligatorios.completos(findViewById(android.R.id.content))) return

        val consorcio = consorcioSeleccionado
        val deuda = deudaSeleccionada
        val proveedor = tilProveedor.editText?.text?.toString()?.trim().orEmpty()
        val nro = tilNro.editText?.text?.toString()?.trim().orEmpty()
        val importe = tilImporte.editText?.text?.toString()?.replace(',', '.')?.toDoubleOrNull()

        var ok = true
        if (consorcio == null) { tilConsorcio.error = getString(R.string.error_requerido); ok = false }
        if (deuda == null) { tilDeuda.error = getString(R.string.error_requerido); ok = false }
        if (proveedor.isEmpty()) { tilProveedor.error = getString(R.string.error_requerido); ok = false }
        if (nro.isEmpty()) { tilNro.error = getString(R.string.error_requerido); ok = false }
        if (importe == null || importe <= 0) { tilImporte.error = getString(R.string.error_importe); ok = false }
        listOf(tilCbu, tilCuit).forEach { it.error = null }
        val cbu = texto(tilCbu)?.filter(Char::isDigit)?.ifEmpty { null }
        if (cbu != null && cbu.length != 22) { tilCbu.error = getString(R.string.pago_error_cbu); ok = false }
        var cuit = texto(tilCuit)?.filter(Char::isDigit)?.ifEmpty { null }
        if (cuit != null) {
            if (cuit.length != 11) { tilCuit.error = getString(R.string.pago_error_cuit); ok = false }
            else cuit = "${cuit.take(2)}-${cuit.substring(2, 10)}-${cuit.last()}"
        }
        if (!ok || consorcio == null || deuda == null || importe == null) return
        val pago = DatosPago(
            medioPago = medioPago, cbuCvu = cbu, alias = texto(tilAlias)?.uppercase(), cuit = cuit,
            titular = texto(tilTitular), banco = texto(tilBanco), observaciones = texto(tilObservaciones),
        )

        val usuarioId = SessionManager(this).usuarioId ?: return
        btnGuardar.isEnabled = false
        lifecycleScope.launch {
            val archivo = archivoUri?.let { copiarArchivo(it) }
            FacturaRepository(this@FacturaFormActivity).insert(
                consorcio.id, deuda.id, usuarioId, proveedor, nro, fecha.toString(), importe, archivo, pago,
            ) ?: run { btnGuardar.isEnabled = true; return@launch } // el servidor la rechazó (ya se mostró el motivo)
            Toast.makeText(this@FacturaFormActivity, R.string.factura_guardada, Toast.LENGTH_SHORT).show()
            setResult(RESULT_OK)
            finish()
        }
    }

    private fun texto(til: TextInputLayout): String? = til.editText?.text?.toString()?.trim()?.ifEmpty { null }

    /** Lee el comprobante en el teléfono y completa los campos que encontró. */
    private fun leerComprobante(uri: Uri) {
        autocompletados.toList().forEach(::desmarcar)
        mostrarLectura(R.drawable.bg_lectura_leyendo, R.color.consora_info_texto, getString(R.string.pago_leyendo), cargando = true)
        btnGuardar.isEnabled = false
        lifecycleScope.launch {
            val datos = runCatching { ComprobanteLector.leer(this@FacturaFormActivity, uri) }.getOrNull()
            btnGuardar.isEnabled = true
            if (datos == null) {
                mostrarLectura(R.drawable.bg_lectura_aviso, R.color.consora_aviso_texto, getString(R.string.pago_error_lectura))
                return@launch
            }
            val completos = completar(datos)
            if (completos.isEmpty()) {
                mostrarLectura(R.drawable.bg_lectura_aviso, R.color.consora_aviso_texto, getString(R.string.pago_sin_datos))
            } else {
                mostrarLectura(R.drawable.bg_lectura_ok, R.color.consora_autocompletado_texto,
                    "✨ " + getString(R.string.pago_completamos, completos.joinToString(", ")))
            }
        }
    }

    /** Pone en el formulario lo que se leyó y devuelve los nombres de los campos completados. */
    private fun completar(d: DatosComprobante): List<String> {
        val completos = mutableListOf<String>()
        completando = true
        fun poner(til: TextInputLayout, valor: String?, nombre: String) {
            if (valor.isNullOrBlank()) return
            til.editText?.setText(valor)
            marcar(til)
            completos += nombre
        }
        d.fecha?.let {
            fecha = it
            etFecha.setText(Formatos.fecha(it))
            marcar(findViewById(R.id.tilFecha))
            completos += "fecha"
        }
        poner(tilImporte, d.importe?.let(::formatoImporte), "importe")
        poner(tilNro, d.nroComprobante, "N° de operación")
        poner(tilCbu, d.cbuCvu, "CBU/CVU")
        poner(tilAlias, d.alias, "alias")
        poner(tilCuit, d.cuit, "CUIT")
        poner(tilTitular, d.titular, "titular")
        poner(tilBanco, d.banco, "banco")
        MediosPago.texto(d.medioPago)?.let {
            medioPago = d.medioPago
            acMedio.setText(it, false)
            marcar(findViewById(R.id.tilMedio))
            completos += "medio de pago"
        }
        completando = false
        return completos
    }

    private fun marcar(til: TextInputLayout) {
        til.boxBackgroundColor = ContextCompat.getColor(this, R.color.consora_autocompletado_bg)
        autocompletados += til
    }

    private fun desmarcar(til: TextInputLayout) {
        if (autocompletados.remove(til)) til.boxBackgroundColor = ContextCompat.getColor(this, R.color.consora_input_bg)
    }

    private fun mostrarLectura(fondo: Int, color: Int, mensaje: String, cargando: Boolean = false) {
        findViewById<LinearLayout>(R.id.lecturaRow).apply {
            visibility = View.VISIBLE
            setBackgroundResource(fondo)
        }
        findViewById<ProgressBar>(R.id.pbLectura).visibility = if (cargando) View.VISIBLE else View.GONE
        findViewById<TextView>(R.id.tvLectura).apply {
            text = mensaje
            setTextColor(ContextCompat.getColor(context, color))
        }
    }

    /** Copia el archivo elegido al almacenamiento interno de la app y devuelve su ruta. */
    private suspend fun copiarArchivo(uri: Uri): String? = withContext(Dispatchers.IO) {
        runCatching {
            val dir = Carpeta.DOCS_FACTURAS.dir(this@FacturaFormActivity)
            val destino = File(dir, "${System.currentTimeMillis()}_${nombreArchivo(uri)}")
            contentResolver.openInputStream(uri)!!.use { input ->
                destino.outputStream().use { input.copyTo(it) }
            }
            destino.absolutePath
        }.getOrNull()
    }

    private fun nombreArchivo(uri: Uri): String =
        contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { c ->
            if (c.moveToFirst()) c.getString(0) else null
        } ?: "comprobante"

    companion object {
        const val EXTRA_CONSORCIO_ID = "consorcio_id"
    }
}
