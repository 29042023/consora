package com.example.consora_mobile.data

import com.example.consora_mobile.ui.Formatos
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.util.Locale

/**
 * Lo que el usuario le paga a CONSORA por mes (plan + asistentes adicionales).
 * Planes según el documento de la tesis (2.8): Bronce y Oro, tanto para administraciones como para proveedores.
 */
data class Suscripcion(
    val plan: String,
    val lineas: List<Linea>,
    val proximoVencimiento: LocalDate,
    val pagada: Boolean,
    /** Mes que se está facturando, ej. "octubre 2026". */
    val periodo: String,
) {
    /** Un concepto de la factura: "Plan Oro", "Edificios administrados (2 × $ 85.000)", "IVA"... */
    data class Linea(val concepto: String, val detalle: String?, val importe: Double)

    val total: Double get() = lineas.sumOf { it.importe }
}

/**
 * Suscripción según el modelo de negocio (documento de la tesis, 2.8), igual que en la web:
 * administraciones: plan Bronce $ 35.000 u Oro $ 55.000, más $ 85.000 por cada edificio y $ 8.000 por cada asistente;
 * proveedores: plan Bronce $ 20.000 u Oro $ 45.000. Todo por mes y más IVA.
 */
object SuscripcionRepository {

    private const val PRECIO_ASISTENTE = 8_000.0
    private const val PRECIO_EDIFICIO = 85_000.0
    private const val IVA = 0.21

    private val preciosAdministracion = mapOf("Bronce" to 35_000.0, "Oro" to 55_000.0)
    private val preciosProveedor = mapOf("Bronce" to 20_000.0, "Oro" to 45_000.0)

    /**
     * Suscripción del usuario, o null si su rol no paga suscripción (propietarios, asistentes).
     * [edificios] y [asistentes]: los que tiene a cargo la administración.
     */
    fun para(usuario: Usuario, edificios: Int = 1, asistentes: Int = 0): Suscripcion? {
        val lineas = mutableListOf<Suscripcion.Linea>()
        val plan = when {
            usuario.administrador != null -> {
                val plan = "Oro"
                lineas += Suscripcion.Linea("Plan $plan", "Mensual", preciosAdministracion.getValue(plan))
                if (edificios > 0) lineas += Suscripcion.Linea("Edificios administrados", "$edificios × ${Formatos.moneda(PRECIO_EDIFICIO)}", edificios * PRECIO_EDIFICIO)
                if (asistentes > 0) lineas += Suscripcion.Linea("Asistentes", "$asistentes × ${Formatos.moneda(PRECIO_ASISTENTE)}", asistentes * PRECIO_ASISTENTE)
                plan
            }
            usuario.rol == "Proveedor" -> {
                lineas += Suscripcion.Linea("Plan Bronce", "Mensual", preciosProveedor.getValue("Bronce"))
                "Bronce"
            }
            else -> return null
        }
        val subtotal = lineas.sumOf { it.importe }
        lineas += Suscripcion.Linea("IVA", "21 %", subtotal * IVA)

        // Vence el día 10 del mes siguiente
        val hoy = LocalDate.now()
        val vencimiento = hoy.plusMonths(1).withDayOfMonth(10)
        val periodo = hoy.format(DateTimeFormatter.ofPattern("MMMM yyyy", Locale("es", "AR")))
        return Suscripcion(plan, lineas, vencimiento, pagada = usuario.id in pagados, periodo = periodo)
    }

    /**
     * Usuarios que ya "pagaron" en esta ejecución. Se guarda solo en memoria a propósito:
     * al cerrar y volver a abrir la app, la factura vuelve a figurar pendiente (para la demo).
     */
    private val pagados = mutableSetOf<Long>()

    /** Pago simulado: marca la factura del usuario como pagada hasta que se reinicie la app. */
    fun registrarPago(usuario: Usuario) {
        pagados += usuario.id
    }
}
