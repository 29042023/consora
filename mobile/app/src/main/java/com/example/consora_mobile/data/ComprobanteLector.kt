package com.example.consora_mobile.data

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Color
import android.graphics.pdf.PdfRenderer
import android.net.Uri
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.text.TextRecognition
import com.google.mlkit.vision.text.latin.TextRecognizerOptions
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withContext
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException

/**
 * Lee un comprobante de pago en el teléfono, sin conexión: las imágenes con OCR (ML Kit) y los PDF
 * dibujando la primera página y pasándola por el mismo OCR. Después [ComprobanteParser] busca los datos.
 */
object ComprobanteLector {

    suspend fun leer(context: Context, uri: Uri): DatosComprobante {
        val bitmap = withContext(Dispatchers.IO) { cargarBitmap(context, uri) }
            ?: throw IllegalArgumentException("No se pudo abrir el archivo")
        return ComprobanteParser.analizar(texto(bitmap))
    }

    private fun cargarBitmap(context: Context, uri: Uri): Bitmap? {
        val tipo = context.contentResolver.getType(uri).orEmpty()
        return if (tipo == "application/pdf" || uri.toString().endsWith(".pdf", ignoreCase = true)) primeraPaginaPdf(context, uri)
        else context.contentResolver.openInputStream(uri)?.use { BitmapFactory.decodeStream(it) }
    }

    /** Dibuja la primera página del PDF a buena resolución (fondo blanco, como se ve impreso). */
    private fun primeraPaginaPdf(context: Context, uri: Uri): Bitmap? {
        val fd = context.contentResolver.openFileDescriptor(uri, "r") ?: return null
        return fd.use {
            PdfRenderer(it).use { pdf ->
                if (pdf.pageCount == 0) return null
                pdf.openPage(0).use { pagina ->
                    val escala = (2000f / maxOf(pagina.width, pagina.height)).coerceIn(1f, 4f)
                    Bitmap.createBitmap((pagina.width * escala).toInt(), (pagina.height * escala).toInt(), Bitmap.Config.ARGB_8888).apply {
                        eraseColor(Color.WHITE)
                        pagina.render(this, null, null, PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY)
                    }
                }
            }
        }
    }

    /**
     * Texto de la imagen armado en renglones (de arriba hacia abajo y de izquierda a derecha), para que
     * "Monto:" y "$ 38.900" queden en el mismo renglón aunque ML Kit los separe en bloques distintos.
     */
    private suspend fun texto(bitmap: Bitmap): String {
        val reconocedor = TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS)
        try {
            val resultado = suspendCancellableCoroutine { cont ->
                reconocedor.process(InputImage.fromBitmap(bitmap, 0))
                    .addOnSuccessListener { cont.resume(it) }
                    .addOnFailureListener { cont.resumeWithException(it) }
            }
            val lineas = resultado.textBlocks.flatMap { it.lines }
                .mapNotNull { l -> l.boundingBox?.let { Triple(it.top, it.left, it.height()) to l.text } }
                .sortedWith(compareBy({ it.first.first }, { it.first.second }))
            val renglones = mutableListOf<MutableList<Pair<Int, String>>>()
            var base = Int.MIN_VALUE
            for ((caja, texto) in lineas) {
                val (top, left, alto) = caja
                if (renglones.isEmpty() || top - base > maxOf(alto * 0.6, 8.0)) {
                    renglones.add(mutableListOf())
                    base = top
                }
                renglones.last().add(left to texto)
            }
            return renglones.joinToString("\n") { r -> r.sortedBy { it.first }.joinToString(" ") { it.second } }
        } finally {
            reconocedor.close()
        }
    }
}
