package com.example.consora_mobile.data

import android.content.Context
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.net.HttpURLConnection
import java.net.URL

/**
 * Estado de los servicios de los que depende la app (igual que en la web):
 * - Base de datos: si la base local no se puede abrir, se muestra la pantalla "Estamos en refacción".
 * - Google: si no responde, se entra igual con email y contraseña y aparece un aviso de que
 *   Meet y Google Calendar pueden fallar.
 * - Mercado Pago: si no responde, al pagar aparece un aviso que ofrece pagar por transferencia
 *   o esperar, y la opción de Mercado Pago queda deshabilitada.
 *
 * Para la demostración se pueden simular las tres fallas: manteniendo apretado el logo del login.
 */
object EstadoServicios {

    private const val PREFS = "consora_demo"
    private const val CLAVE_BASE = "simular_base_caida"
    private const val CLAVE_GOOGLE = "simular_google_caido"
    private const val CLAVE_MP = "simular_mp_caido"
    private const val CACHE_MS = 2 * 60 * 1000L

    private var googleCaidoCache: Boolean? = null
    private var revisadoEn = 0L
    private var mpCaidoCache: Boolean? = null
    private var mpRevisadoEn = 0L

    /** En esta sesión ya se mostró el aviso de Google (no se repite en cada pantalla). */
    var avisoGoogleMostrado = false

    private fun prefs(context: Context) = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    fun simulaBaseCaida(context: Context) = prefs(context).getBoolean(CLAVE_BASE, false)
    fun simulaGoogleCaido(context: Context) = prefs(context).getBoolean(CLAVE_GOOGLE, false)
    fun simulaMpCaido(context: Context) = prefs(context).getBoolean(CLAVE_MP, false)

    fun simular(context: Context, baseCaida: Boolean, googleCaido: Boolean, mpCaido: Boolean = simulaMpCaido(context)) {
        prefs(context).edit().putBoolean(CLAVE_BASE, baseCaida).putBoolean(CLAVE_GOOGLE, googleCaido)
            .putBoolean(CLAVE_MP, mpCaido).apply()
        googleCaidoCache = null
        mpCaidoCache = null
        avisoGoogleMostrado = false
    }

    /** ¿Se puede leer la base local? (abre la base y hace una consulta mínima) */
    suspend fun baseDisponible(context: Context): Boolean = withContext(Dispatchers.IO) {
        if (simulaBaseCaida(context)) return@withContext false
        try {
            ConsoraDatabase.get(context).readableDatabase.rawQuery("SELECT 1 FROM user LIMIT 1", null).use { true }
        } catch (e: Exception) {
            false
        }
    }

    /** ¿Google no responde? Se revisa como mucho cada 2 minutos. */
    suspend fun googleCaido(context: Context): Boolean = withContext(Dispatchers.IO) {
        if (simulaGoogleCaido(context)) return@withContext true
        val ahora = System.currentTimeMillis()
        googleCaidoCache?.takeIf { ahora - revisadoEn < CACHE_MS }?.let { return@withContext it }
        val caido = try {
            val conexion = URL("https://www.googleapis.com/generate_204").openConnection() as HttpURLConnection
            conexion.connectTimeout = 3000
            conexion.readTimeout = 3000
            val codigo = conexion.responseCode
            conexion.disconnect()
            codigo >= 500
        } catch (e: Exception) {
            true
        }
        googleCaidoCache = caido
        revisadoEn = ahora
        caido
    }

    /** ¿La API de Mercado Pago no responde? Cualquier respuesta que no sea 5xx cuenta como en línea. */
    suspend fun mercadoPagoCaido(context: Context): Boolean = withContext(Dispatchers.IO) {
        if (simulaMpCaido(context)) return@withContext true
        val ahora = System.currentTimeMillis()
        mpCaidoCache?.takeIf { ahora - mpRevisadoEn < CACHE_MS }?.let { return@withContext it }
        val caido = try {
            val conexion = URL("https://api.mercadopago.com/").openConnection() as HttpURLConnection
            conexion.connectTimeout = 3000
            conexion.readTimeout = 3000
            val codigo = conexion.responseCode
            conexion.disconnect()
            codigo >= 500
        } catch (e: Exception) {
            true
        }
        mpCaidoCache = caido
        mpRevisadoEn = ahora
        caido
    }
}
