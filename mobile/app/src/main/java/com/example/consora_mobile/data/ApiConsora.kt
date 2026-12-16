package com.example.consora_mobile.data

import android.content.Context
import com.example.consora_mobile.BuildConfig
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder

/**
 * Cliente de la API de CONSORA (el mismo backend Django que usa la web, publicado en Render).
 *
 * Se activa poniendo CONSORA_API_URL en local.properties (ej.: https://<tu-servicio>.onrender.com).
 * Sin esa variable la app sigue trabajando solo con su base local, como hasta ahora.
 *
 * La app inicia sesión en /api/app/login/ y recibe un token firmado; después lo manda en la
 * cabecera «Authorization: Token …». El token vence a los 30 días o al cambiar la contraseña.
 */
object ApiConsora {

    private const val PREFS = "consora_api"
    private const val CLAVE_TOKEN = "token"
    private const val TIMEOUT_MS = 60_000 // el plan gratuito de Render tarda en despertar

    val urlBase: String get() = BuildConfig.CONSORA_API_URL.trimEnd('/')
    val configurado: Boolean get() = urlBase.isNotEmpty()

    /** Error de la API: código HTTP (0 si no hubo conexión) y el mensaje para mostrar. */
    class ApiException(val codigo: Int, mensaje: String) : Exception(mensaje)

    private fun prefs(context: Context) = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    fun token(context: Context): String? = prefs(context).getString(CLAVE_TOKEN, null)
    fun conSesion(context: Context): Boolean = configurado && token(context) != null
    fun cerrarSesion(context: Context) = prefs(context).edit().remove(CLAVE_TOKEN).apply()

    /** Inicia sesión en el servidor; devuelve los datos del usuario («usuario» de la respuesta). */
    suspend fun login(context: Context, email: String, password: String): JSONObject {
        val r = pedir(context, "POST", "/api/app/login/", JSONObject().put("email", email).put("password", password), conToken = false)
        prefs(context).edit().putString(CLAVE_TOKEN, r.getString("token")).apply()
        return r.getJSONObject("usuario")
    }

    /** Login con Google: el servidor valida el ID token y devuelve el token de CONSORA, como el login común. */
    /** Cambia el código que devolvió el ingreso con Google en el navegador por el token de la app. */
    suspend fun loginGoogleCodigo(context: Context, codigo: String): JSONObject {
        val r = pedir(context, "POST", "/api/app/login/google/codigo/", JSONObject().put("codigo", codigo), conToken = false)
        prefs(context).edit().putString(CLAVE_TOKEN, r.getString("token")).apply()
        return r.getJSONObject("usuario")
    }

    suspend fun loginGoogle(context: Context, idToken: String): JSONObject {
        val r = pedir(context, "POST", "/api/app/login/google/", JSONObject().put("id_token", idToken), conToken = false)
        prefs(context).edit().putString(CLAVE_TOKEN, r.getString("token")).apply()
        return r.getJSONObject("usuario")
    }

    /**
     * Pide el mail para elegir una contraseña nueva. El servidor responde siempre el mismo mensaje,
     * exista o no la cuenta, para no revelar qué emails están registrados.
     */
    suspend fun recuperar(context: Context, email: String): String =
        pedir(context, "POST", "/api/recuperar/", JSONObject().put("email", email), conToken = false).optString("mensaje")

    suspend fun get(context: Context, ruta: String): JSONObject = pedir(context, "GET", ruta, null, conToken = true)

    suspend fun post(context: Context, ruta: String, datos: JSONObject): JSONObject = pedir(context, "POST", ruta, datos, conToken = true)

    /**
     * POST como formulario (application/x-www-form-urlencoded): las acciones de la API que reutilizan
     * las vistas de la web (votar, cerrar, contratar…) leen los campos así. Se pueden repetir claves.
     */
    suspend fun postForm(context: Context, ruta: String, campos: List<Pair<String, String>>): JSONObject {
        val cuerpo = campos.joinToString("&") { (k, v) -> URLEncoder.encode(k, "UTF-8") + "=" + URLEncoder.encode(v, "UTF-8") }
        return pedir(context, "POST", ruta, null, conToken = true, form = cuerpo)
    }

    /**
     * POST multipart/form-data: campos de texto y, si hay, un archivo elegido por el usuario (ej. el comprobante
     * de una transferencia). El archivo se lee del Uri del selector de documentos.
     */
    suspend fun postMultipart(
        context: Context, ruta: String, campos: Map<String, String>, archivo: Triple<String, String, android.net.Uri>? = null,
    ): JSONObject = withContext(Dispatchers.IO) {
        val limite = "----consora" + System.currentTimeMillis()
        val cuerpo = java.io.ByteArrayOutputStream()
        fun escribir(t: String) = cuerpo.write(t.toByteArray(Charsets.UTF_8))
        campos.forEach { (k, v) ->
            escribir("--$limite\r\nContent-Disposition: form-data; name=\"$k\"\r\n\r\n$v\r\n")
        }
        if (archivo != null) {
            val (campo, nombre, uri) = archivo
            val mime = context.contentResolver.getType(uri) ?: "application/octet-stream"
            escribir("--$limite\r\nContent-Disposition: form-data; name=\"$campo\"; filename=\"${nombre.replace("\"", "")}\"\r\nContent-Type: $mime\r\n\r\n")
            context.contentResolver.openInputStream(uri)?.use { it.copyTo(cuerpo) }
            escribir("\r\n")
        }
        escribir("--$limite--\r\n")
        pedir(context, "POST", ruta, null, conToken = true, binario = cuerpo.toByteArray() to "multipart/form-data; boundary=$limite")
    }

    /** Dirección completa de un archivo del servidor (la API puede devolver rutas relativas, ej. /media/...). */
    fun urlArchivo(ref: String): String = if (ref.startsWith("http")) ref else urlBase + "/" + ref.trimStart('/')

    /** Número final de una ruta como «/panel/votaciones/12/» (la API la devuelve en «destino»). */
    fun idDeDestino(r: JSONObject): Long? =
        r.optString("destino").trimEnd('/').substringAfterLast('/').toLongOrNull()

    private suspend fun pedir(
        context: Context, metodo: String, ruta: String, datos: JSONObject?, conToken: Boolean, form: String? = null,
        binario: Pair<ByteArray, String>? = null,
    ): JSONObject =
        withContext(Dispatchers.IO) {
            val conexion = (URL(urlBase + ruta).openConnection() as HttpURLConnection).apply {
                requestMethod = metodo
                connectTimeout = TIMEOUT_MS
                readTimeout = TIMEOUT_MS
                setRequestProperty("Accept", "application/json")
                if (conToken) token(context)?.let { setRequestProperty("Authorization", "Token $it") }
                if (datos != null) {
                    doOutput = true
                    setRequestProperty("Content-Type", "application/json; charset=utf-8")
                    outputStream.use { it.write(datos.toString().toByteArray(Charsets.UTF_8)) }
                }
                if (binario != null) {
                    doOutput = true
                    setRequestProperty("Content-Type", binario.second)
                    outputStream.use { it.write(binario.first) }
                }
                if (form != null) {
                    doOutput = true
                    setRequestProperty("Content-Type", "application/x-www-form-urlencoded; charset=utf-8")
                    outputStream.use { it.write(form.toByteArray(Charsets.UTF_8)) }
                }
            }
            try {
                val codigo = conexion.responseCode
                val cuerpo = (if (codigo < 400) conexion.inputStream else conexion.errorStream)
                    ?.bufferedReader(Charsets.UTF_8)?.use { it.readText() }.orEmpty()
                val json = runCatching { JSONObject(cuerpo) }.getOrNull()
                if (codigo >= 400) {
                    if (codigo == 401 && conToken) cerrarSesion(context)
                    throw ApiException(codigo, mensajeDeError(json) ?: "El servidor respondió con un error ($codigo).")
                }
                json ?: JSONObject()
            } catch (e: IOException) {
                throw ApiException(0, "No se pudo conectar con el servidor de CONSORA. Revisá tu conexión.")
            } finally {
                conexion.disconnect()
            }
        }

    /** La API devuelve los errores como {"errores": [...]}, {"mensajes": [...]} (acciones) o {"detail": "..."} (DRF). */
    private fun mensajeDeError(json: JSONObject?): String? {
        json ?: return null
        json.optJSONArray("errores")?.let { if (it.length() > 0) return it.getString(0) }
        json.optJSONArray("mensajes")?.let { m ->
            (0 until m.length()).map { m.getJSONObject(it) }.firstOrNull { it.optString("tipo") == "error" }
                ?.let { return it.optString("texto") }
        }
        return json.optString("detail").takeIf { it.isNotBlank() }
    }
}
