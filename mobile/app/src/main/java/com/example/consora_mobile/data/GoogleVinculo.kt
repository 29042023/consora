package com.example.consora_mobile.data

import android.content.Context
import android.content.Intent
import android.net.Uri

/**
 * Cuenta de Google del administrador, vinculada en el servidor para que las reuniones virtuales
 * se creen en Google Calendar con su link de Meet (lo mismo que "Mi cuenta" en la web).
 *
 * La autorización se hace en el navegador: la app pide a /api/google/conectar/ una dirección con un
 * pase de pocos minutos, la abre y, al terminar, el servidor vuelve con consora://google?resultado=...
 */
object GoogleVinculo {

    /** [disponible]: el servidor tiene Google configurado. [email]: la cuenta vinculada, o null. */
    data class Estado(val disponible: Boolean, val email: String?)

    /** null en modo local o si no se pudo consultar. */
    suspend fun estado(context: Context): Estado? {
        if (!ApiConsora.conSesion(context)) return null
        return try {
            val g = ApiConsora.get(context, "/api/cuenta/").optJSONObject("google") ?: return null
            Estado(g.optBoolean("disponible"), VotacionRemota.texto(g, "email"))
        } catch (e: ApiConsora.ApiException) {
            null
        }
    }

    /** Mail de Google con el que entró una administración sin Meet vinculado (se le ofrece usarlo). */
    var sugerencia: String? = null

    /** Abre la autorización de Google en el navegador ([cuenta]: la que Google propone de entrada). Devuelve el motivo si no se pudo. */
    suspend fun vincular(context: Context, cuenta: String? = null): String? = try {
        val url = ApiConsora.post(context, "/api/google/conectar/", org.json.JSONObject().put("cuenta", cuenta ?: "")).getString("url")
        context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
        null
    } catch (e: ApiConsora.ApiException) {
        e.message ?: "No se pudo abrir Google."
    }

    /** Devuelve el motivo si no se pudo. */
    suspend fun desvincular(context: Context): String? = try {
        ApiConsora.postForm(context, "/api/cuenta/", listOf("accion" to "desvincular_google"))
        null
    } catch (e: ApiConsora.ApiException) {
        e.message ?: "No se pudo desvincular la cuenta."
    }

    // ---- Vuelta del navegador (la recibe PagoRetornoActivity) ----

    private var resultadoPendiente: String? = null

    fun recibir(uri: Uri) {
        resultadoPendiente = uri.getQueryParameter("resultado") ?: "error"
    }

    /** Devuelve (y consume) el resultado: "ok", "cancelado", "vencido" o "error". */
    fun tomarResultado(): String? = resultadoPendiente.also { resultadoPendiente = null }
}
