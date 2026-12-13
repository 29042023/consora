package com.example.consora_mobile.ui

import android.content.Context
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Typeface
import android.graphics.pdf.PdfDocument
import com.example.consora_mobile.ui.ExpensasDemo.Expensa
import java.io.File
import java.time.LocalDate

/** Liquidación de expensas de la unidad en PDF (A4), armada con los datos que muestra la pantalla de Expensas. */
object LiquidacionPdf {

    private const val ANCHO = 595
    private const val ALTO = 842
    private const val MARGEN = 40f

    fun generar(context: Context, e: Expensa, edificio: String, unidad: String): File {
        val doc = PdfDocument()
        var pagina = doc.startPage(PdfDocument.PageInfo.Builder(ANCHO, ALTO, 1).create())
        var c = pagina.canvas
        var y = MARGEN

        val navy = Color.parseColor("#0B1F3A")
        val gris = Color.parseColor("#64748B")
        val teal = Color.parseColor("#0F766E")
        fun pincel(tam: Float, color: Int = navy, negrita: Boolean = false, derecha: Boolean = false) = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            textSize = tam
            this.color = color
            typeface = Typeface.create(Typeface.SANS_SERIF, if (negrita) Typeface.BOLD else Typeface.NORMAL)
            if (derecha) textAlign = Paint.Align.RIGHT
        }
        fun nuevaPaginaSiHaceFalta(alto: Float) {
            if (y + alto < ALTO - MARGEN) return
            doc.finishPage(pagina)
            pagina = doc.startPage(PdfDocument.PageInfo.Builder(ANCHO, ALTO, doc.pages.size + 1).create())
            c = pagina.canvas
            y = MARGEN
        }
        fun linea(color: Int = Color.parseColor("#E2E8F0")) {
            c.drawLine(MARGEN, y, ANCHO - MARGEN, y, Paint().apply { this.color = color; strokeWidth = 1f })
        }
        fun fila(izq: String, der: String, tam: Float = 10.5f, negrita: Boolean = false, detalle: String? = null) {
            nuevaPaginaSiHaceFalta(if (detalle != null) 30f else 18f)
            y += 15f
            c.drawText(recortar(izq, 62), MARGEN, y, pincel(tam, negrita = negrita))
            c.drawText(der, ANCHO - MARGEN, y, pincel(tam, negrita = negrita, derecha = true))
            if (detalle != null) { y += 12f; c.drawText(detalle, MARGEN, y, pincel(8.5f, gris)) }
        }

        // Encabezado
        c.drawRect(0f, 0f, ANCHO.toFloat(), 92f, Paint().apply { color = navy })
        c.drawText("CONSORA", MARGEN, 38f, pincel(20f, Color.WHITE, negrita = true))
        c.drawText("Liquidación de expensas", MARGEN, 60f, pincel(12f, Color.WHITE))
        c.drawText(e.periodo, ANCHO - MARGEN, 38f, pincel(14f, Color.WHITE, negrita = true, derecha = true))
        c.drawText("Emitida el ${Formatos.fecha(LocalDate.now())}", ANCHO - MARGEN, 60f, pincel(9.5f, Color.WHITE, derecha = true))
        y = 120f
        c.drawText(edificio, MARGEN, y, pincel(13f, negrita = true))
        y += 16f
        c.drawText("Unidad $unidad · coeficiente ${Formatos.numero(ExpensasDemo.COEFICIENTE)} %", MARGEN, y, pincel(10.5f, gris))
        y += 22f
        linea()

        // Rubros
        listOf("Ordinarias", "Extraordinarias").forEach { grupo ->
            val rubros = ExpensasDemo.rubros.filter { it.grupo == grupo }
            if (rubros.isEmpty()) return@forEach
            y += 22f
            c.drawText("EXPENSAS ${grupo.uppercase()}", MARGEN, y, pincel(9f, teal, negrita = true))
            rubros.forEach { r -> fila(r.nombre, Formatos.moneda(r.tuParte), detalle = "Total del edificio: ${Formatos.moneda(r.total)}") }
        }
        val cargos = ExpensasDemo.cargos + ExpensasDemo.ajustes
        if (cargos.isNotEmpty()) {
            y += 22f
            c.drawText("CARGOS DE TU UNIDAD", MARGEN, y, pincel(9f, teal, negrita = true))
            cargos.forEach { fila(it.nombre, Formatos.moneda(it.importe)) }
        }
        y += 12f
        linea(navy)
        fila("Total de la expensa", Formatos.moneda(ExpensasDemo.totalMes), tam = 13f, negrita = true)
        y += 8f
        fila("1.er vencimiento", Formatos.fecha(e.vencimiento))
        e.segundoVencimiento?.let { fila("2.º vencimiento (+${Formatos.numero(e.recargoPct)} %)", "${Formatos.fecha(it)} · ${Formatos.moneda(ExpensasDemo.segundoVencimiento)}") }
        fila("Estado", e.estado.texto + (e.pago?.let { " · ${Formatos.fecha(it)}" } ?: ""))

        // Cuenta para transferir
        ExpensasDemo.cuenta?.let { cta ->
            y += 24f
            nuevaPaginaSiHaceFalta(90f)
            c.drawText("CUENTA DEL CONSORCIO", MARGEN, y, pincel(9f, teal, negrita = true))
            fila("Banco", cta.banco); fila("Titular", cta.titular); fila("CUIT", cta.cuit); fila("CBU", cta.cbu); fila("Alias", cta.alias)
        }
        c.drawText("Generado con la aplicación CONSORA.", MARGEN, ALTO - 24f, pincel(8f, gris))
        doc.finishPage(pagina)

        val carpeta = File(context.cacheDir, "abrir").apply { mkdirs() }
        val nombre = "Liquidacion_${e.periodo.replace(' ', '_')}_${unidad.replace(Regex("[^A-Za-z0-9]"), "")}.pdf"
        val archivo = File(carpeta, nombre)
        archivo.outputStream().use { doc.writeTo(it) }
        doc.close()
        return archivo
    }

    private fun recortar(t: String, max: Int) = if (t.length <= max) t else t.take(max - 1) + "…"
}
