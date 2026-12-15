package com.example.consora_mobile.ui

import android.content.Context
import androidx.appcompat.app.AppCompatDelegate

/**
 * Tema de la app: claro (el de siempre) u oscuro. Se elige con el botón de la luna del encabezado
 * y queda guardado en el teléfono. Los colores de los recursos cambian solos (values-night);
 * los que están escritos en el código pasan por [c], que devuelve su versión oscura.
 */
object Tema {
    private const val PREFS = "consora_tema"
    private const val CLAVE = "oscuro"

    /** true si la app está en modo oscuro. */
    var oscuro = false
        private set

    fun aplicarGuardado(context: Context) {
        oscuro = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getBoolean(CLAVE, false)
        AppCompatDelegate.setDefaultNightMode(if (oscuro) AppCompatDelegate.MODE_NIGHT_YES else AppCompatDelegate.MODE_NIGHT_NO)
    }

    /** Pasa de claro a oscuro o al revés; las pantallas abiertas se vuelven a dibujar con el tema nuevo. */
    fun alternar(context: Context) {
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putBoolean(CLAVE, !oscuro).apply()
        aplicarGuardado(context)
    }

    /** Equivalentes oscuros de los colores claros que se usan en el código (fondos suaves, bordes y textos). */
    private val OSCUROS = mapOf(
        0xFFFFFFFF to 0xFF111C2E, 0xFFF3F4F6 to 0xFF1A2638, 0xFFF1F5F9 to 0xFF1A2638, 0xFFE5E7EB to 0xFF26344D,
        0xFFD1D5DB to 0xFF33435F, 0xFF9CA3AF to 0xFF7D8BA0, 0xFF6B7280 to 0xFF9AA6B8,
        0xFFFEF2F2 to 0xFF3A1418, 0xFFFECACA to 0xFF6B2128, 0xFFFFF7ED to 0xFF3A220D, 0xFFFED7AA to 0xFF6B3A12,
        0xFFFEFCE8 to 0xFF33290A, 0xFFFDE68A to 0xFF5E4A10, 0xFFFEF3C7 to 0xFF3A2B0A, 0xFFFCD34D to 0xFF8A6A12,
        0xFF92400E to 0xFFFCD34D, 0xFFF0FDFA to 0xFF0B2B2B, 0xFFF0FDF4 to 0xFF0C2A20, 0xFFBBF7D0 to 0xFF14532D,
        0xFF065F46 to 0xFF6EE7B7, 0xFFDCFCE7 to 0xFF0F3526, 0xFFA7F3D0 to 0xFF14532D, 0xFFE3F8EF to 0xFF0C2A20,
        0xFFE8F8EE to 0xFF0C2A20, 0xFFDBEAFE to 0xFF173462, 0xFFE8F0FE to 0xFF132A4A, 0xFFEEF2FF to 0xFF1C2250,
        0xFFF1ECFF to 0xFF24194A, 0xFFE0F7FA to 0xFF0B2B33, 0xFFE0F5F3 to 0xFF0B2B2B, 0xFFFFF1E6 to 0xFF3A220D,
        0xFF0D2A4F to 0xFFE6EDF7,
    )

    /** El color tal cual en el tema claro; en el oscuro, su equivalente si lo tiene. */
    fun c(color: Long): Int = (if (oscuro) OSCUROS[color] ?: color else color).toInt()
}
