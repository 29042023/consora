package com.example.consora_mobile.data

import android.content.Context

/**
 * Límite de intentos de inicio de sesión (igual que en la web): después de 5 contraseñas
 * incorrectas para un mismo correo, se bloquea ese correo durante 15 minutos en este dispositivo.
 */
class LoginIntentos(context: Context) {

    private val prefs = context.getSharedPreferences("consora_seguridad", Context.MODE_PRIVATE)

    private fun clave(email: String) = email.trim().lowercase()

    /** Minutos que faltan para poder volver a intentar, o null si no está bloqueado. */
    fun minutosBloqueado(email: String): Long? {
        val hasta = prefs.getLong("bloqueo_${clave(email)}", 0L)
        val resta = hasta - System.currentTimeMillis()
        return if (resta > 0) (resta + 59_999) / 60_000 else null
    }

    fun registrarFallo(email: String) {
        val k = clave(email)
        val fallos = prefs.getInt("fallos_$k", 0) + 1
        val editor = prefs.edit()
        if (fallos >= MAX_INTENTOS) {
            editor.putLong("bloqueo_$k", System.currentTimeMillis() + BLOQUEO_MS).putInt("fallos_$k", 0)
        } else {
            editor.putInt("fallos_$k", fallos)
        }
        editor.apply()
    }

    fun limpiar(email: String) {
        val k = clave(email)
        prefs.edit().remove("fallos_$k").remove("bloqueo_$k").apply()
    }

    companion object {
        const val MAX_INTENTOS = 5
        const val BLOQUEO_MS = 15 * 60 * 1000L
    }
}
