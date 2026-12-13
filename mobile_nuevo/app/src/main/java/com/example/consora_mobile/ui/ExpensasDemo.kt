package com.example.consora_mobile.ui

import java.time.LocalDate
import kotlin.math.roundToLong

/**
 * Expensas del propietario: por ahora es solo la parte visual (igual que en la web).
 * Los datos son de ejemplo y el pago es simulado: queda en memoria mientras la app está abierta.
 */
object ExpensasDemo {

    const val COEFICIENTE = 3.85
    const val UNIDAD_EJEMPLO = "4° B"

    data class Rubro(val grupo: String, val emoji: String, val nombre: String, val total: Double) {
        val tuParte get() = (total * COEFICIENTE / 100).roundToLong().toDouble()
    }

    data class Cargo(val emoji: String, val nombre: String, val importe: Double)

    enum class Estado(val texto: String) { PENDIENTE("Pendiente"), REVISION("En revisión"), PAGADA("Pagada") }

    data class Expensa(
        val id: Int,
        val periodo: String,
        val vencimiento: String,
        val importe: Double,
        val estado: Estado,
        val pago: String? = null,
        val medio: String? = null,
        val recargo: Double = 0.0,
    ) {
        val total get() = importe + recargo
        val operacion get() = (88412000L + id * 7313L).toString()
    }

    data class Cuenta(val banco: String, val titular: String, val cuit: String, val cbu: String, val alias: String)

    val rubros = listOf(
        Rubro("Ordinarias", "👷", "Sueldo y cargas sociales del encargado", 1_850_000.0),
        Rubro("Ordinarias", "💡", "Servicios públicos (AySA y luz común)", 412_000.0),
        Rubro("Ordinarias", "🛗", "Abono de ascensores (AscenSur)", 380_000.0),
        Rubro("Ordinarias", "🧹", "Limpieza y mantenimiento", 265_000.0),
        Rubro("Ordinarias", "🛡️", "Seguro integral (La Segunda)", 132_000.0),
        Rubro("Ordinarias", "💼", "Honorarios de la administración", 290_000.0),
        Rubro("Ordinarias", "🏦", "Gastos bancarios", 18_000.0),
        Rubro("Extraordinarias", "🐷", "Fondo de reserva", 150_000.0),
        Rubro("Extraordinarias", "🏗️", "Impermeabilización terraza (CIMECO), cuota 2/6", 600_000.0),
    )

    val cargos = listOf(Cargo("📅", "Reserva del SUM del 21/11", 15_000.0))

    val totalMes = rubros.sumOf { it.tuParte } + cargos.sumOf { it.importe }

    val cuenta = Cuenta("Banco Galicia", "Consorcio de Propietarios", "30-71234567-8", "0070999820000012345678", "CONSORCIO.SANMARTIN")

    /** Historial (la primera es la del mes); se modifica al pagar. */
    var historial = listOf(
        Expensa(12, "Diciembre 2026", "2026-12-10", totalMes, Estado.PENDIENTE),
        Expensa(11, "Noviembre 2026", "2026-11-10", 171_480.0, Estado.PAGADA, "2026-11-08", "Mercado Pago"),
        Expensa(10, "Octubre 2026", "2026-10-10", 168_950.0, Estado.PAGADA, "2026-10-09", "Mercado Pago"),
        Expensa(9, "Septiembre 2026", "2026-09-10", 164_300.0, Estado.PAGADA, "2026-09-14", "Transferencia", recargo = 4_929.0),
        Expensa(8, "Agosto 2026", "2026-08-10", 158_720.0, Estado.PAGADA, "2026-08-07", "Mercado Pago"),
        Expensa(7, "Julio 2026", "2026-07-10", 152_400.0, Estado.PAGADA, "2026-07-10", "Mercado Pago"),
    )
        private set

    val actual get() = historial.first()
    val segundoVencimiento get() = (actual.importe * 1.03).roundToLong().toDouble()

    /** Variación de la expensa del mes respecto de la anterior, en %. */
    val variacion get() = (actual.importe / historial[1].importe - 1) * 100

    fun pagar(medio: String, transferencia: Boolean) {
        historial = historial.mapIndexed { i, e ->
            if (i == 0) e.copy(estado = if (transferencia) Estado.REVISION else Estado.PAGADA, pago = LocalDate.now().toString(), medio = medio) else e
        }
    }
}
