package com.example.consora_mobile.data

import android.content.Context
import android.content.Intent
import android.net.Uri
import com.example.consora_mobile.BuildConfig
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.util.Locale

/**
 * Mercado Pago (Checkout Pro) en modo de PRUEBA.
 *
 * Usa el Access Token de prueba de local.properties (MP_ACCESS_TOKEN_PRUEBA). Sin él,
 * [configurado] da false y las pantallas siguen con el pago simulado.
 * El checkout se abre en el navegador; al terminar, Mercado Pago vuelve a la web
 * (CONSORA_WEB_URL/pagos/mercadopago/retorno/?origen=app), que redirige a consora://pago
 * y lo recibe [com.example.consora_mobile.PagoRetornoActivity].
 */
object MercadoPago {

    class Error(message: String) : Exception(message)

    /** Resultado que llegó de Mercado Pago y todavía no mostró ninguna pantalla. */
    data class Resultado(val estado: String, val referencia: String, val idPago: String?) {
        val aprobado get() = estado == "aprobado"
        val pendiente get() = estado == "pendiente"
    }

    private const val API = "https://api.mercadopago.com"

    @Volatile
    private var resultadoPendiente: Resultado? = null

    val configurado: Boolean get() = BuildConfig.MP_ACCESS_TOKEN_PRUEBA.isNotBlank()

    /** Crea la preferencia y devuelve la URL del checkout de prueba. */
    suspend fun crearPago(titulo: String, monto: Double, referencia: String, email: String?): String =
        withContext(Dispatchers.IO) {
            val item = JSONObject()
                .put("title", titulo.take(250))
                .put("quantity", 1)
                .put("currency_id", "ARS")
                .put("unit_price", Math.round(monto * 100) / 100.0)
            val datos = JSONObject()
                .put("items", JSONArray().put(item))
                .put("external_reference", referencia)
                .put("statement_descriptor", "CONSORA")
            val web = BuildConfig.CONSORA_WEB_URL.trimEnd('/')
            if (web.startsWith("https://")) {
                val retorno = "$web/pagos/mercadopago/retorno/?origen=app"
                datos.put("back_urls", JSONObject().put("success", retorno).put("pending", retorno).put("failure", retorno))
                datos.put("auto_return", "approved")
            }
            if (!email.isNullOrBlank()) datos.put("payer", JSONObject().put("email", email))

            val conexion = (URL("$API/checkout/preferences").openConnection() as HttpURLConnection).apply {
                requestMethod = "POST"
                connectTimeout = 15_000
                readTimeout = 15_000
                doOutput = true
                setRequestProperty("Authorization", "Bearer ${BuildConfig.MP_ACCESS_TOKEN_PRUEBA}")
                setRequestProperty("Content-Type", "application/json")
            }
            try {
                conexion.outputStream.use { it.write(datos.toString().toByteArray()) }
                if (conexion.responseCode !in 200..299) throw Error("Mercado Pago respondió ${conexion.responseCode}")
                val respuesta = JSONObject(conexion.inputStream.bufferedReader().use { it.readText() })
                respuesta.optString("sandbox_init_point").ifBlank { respuesta.optString("init_point") }
                    .ifBlank { throw Error("Mercado Pago no devolvió el link de pago") }
            } catch (e: java.io.IOException) {
                throw Error("No se pudo conectar con Mercado Pago")
            } finally {
                conexion.disconnect()
            }
        }

    /** Abre el checkout en el navegador. */
    fun abrir(context: Context, url: String) {
        context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
    }

    fun recibir(uri: Uri) {
        resultadoPendiente = Resultado(
            estado = uri.getQueryParameter("estado") ?: "rechazado",
            referencia = uri.getQueryParameter("ref").orEmpty(),
            idPago = uri.getQueryParameter("id")?.takeIf { it.isNotBlank() && it != "null" },
        )
    }

    /** Devuelve (y consume) el resultado si corresponde a una referencia que empieza con [prefijo]. */
    fun tomarResultado(prefijo: String): Resultado? {
        val r = resultadoPendiente ?: return null
        if (!r.referencia.startsWith(prefijo)) return null
        resultadoPendiente = null
        return r
    }

    fun referencia(concepto: String, usuarioId: Long, periodo: String): String =
        "$concepto-$usuarioId-" + periodo.lowercase(Locale("es", "AR")).replace(' ', '-')
}
