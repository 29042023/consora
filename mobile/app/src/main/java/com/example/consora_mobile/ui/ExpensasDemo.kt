package com.example.consora_mobile.ui

import org.json.JSONArray
import org.json.JSONObject
import java.time.LocalDate
import kotlin.math.roundToLong

/**
 * Expensas del propietario. Con sesión en el servidor se cargan de la API (/api/expensas/, la misma base que la web)
 * con [cargar]; sin servidor quedan los datos de ejemplo y el pago es simulado, en memoria mientras la app está abierta.
 */
object ExpensasDemo {

    var COEFICIENTE = 3.85
        private set
    const val UNIDAD_EJEMPLO = "4° B"

    /** true cuando los datos vienen del servidor. */
    var remoto = false
        private set
    var unidad = UNIDAD_EJEMPLO
        private set
    var edificio = "Edificio San Martín"
        private set
    var mercadoPagoServidor = false
        private set

    data class Rubro(val grupo: String, val emoji: String, val nombre: String, val total: Double, val parte: Double? = null) {
        val tuParte get() = parte ?: (total * COEFICIENTE / 100).roundToLong().toDouble()
    }

    data class Cargo(val emoji: String, val nombre: String, val importe: Double)

    enum class Estado(val texto: String) {
        PENDIENTE("Pendiente"), REVISION("En revisión"), PAGADA("Pagada"), ARRASTRADA("Pasó al mes siguiente")
    }

    data class Movimiento(val tipo: String, val tipoTexto: String, val importe: Double, val concepto: String, val fecha: String)

    data class Fondo(val saldo: Double, val aportado: Double, val usado: Double, val movimientos: List<Movimiento>)

    data class Expensa(
        val id: Int,
        val periodo: String,
        val vencimiento: String,
        val importe: Double,
        val estado: Estado,
        val pago: String? = null,
        val medio: String? = null,
        val recargo: Double = 0.0,
        val nroOperacion: String? = null,
        val segundoVencimiento: String? = null,
        val importeSegundo: Double? = null,
        val recargoPct: Double = 3.0,
        val motivoRechazo: String? = null,
    ) {
        val total get() = importe + recargo
        val operacion get() = nroOperacion ?: (88412000L + id * 7313L).toString()
    }

    data class Cuenta(val banco: String, val titular: String, val cuit: String, val cbu: String, val alias: String)

    var rubros = listOf(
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

    var cargos = listOf(Cargo("📅", "Reserva del SUM del 21/11", 15_000.0))
        private set
    /** Saldo anterior e intereses de la expensa del mes (solo con datos del servidor). */
    var ajustes = listOf<Cargo>()
        private set

    var totalMes = rubros.sumOf { it.tuParte } + cargos.sumOf { it.importe }
        private set

    var fondo: Fondo? = Fondo(2_852_500.0, 1_350_000.0, 380_000.0, listOf(
        Movimiento("aporte", "Aporte mensual", 150_000.0, "Aporte de noviembre 2026", "2026-12-01"),
        Movimiento("uso", "Uso", 380_000.0, "Reparación de la bomba de agua del tanque", "2026-10-14"),
        Movimiento("aporte", "Aporte mensual", 150_000.0, "Aporte de octubre 2026", "2026-11-01"),
    ))
        private set

    var cuenta: Cuenta? = Cuenta("Banco Galicia", "Consorcio de Propietarios", "30-71234567-8", "0070999820000012345678", "CONSORCIO.SANMARTIN")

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

    val hayExpensas get() = historial.isNotEmpty()
    val actual get() = historial.first()
    val segundoVencimiento get() = actual.importeSegundo ?: (actual.importe * 1.03).roundToLong().toDouble()

    /** Variación de la expensa del mes respecto de la anterior, en % (null si no hay mes anterior). */
    val variacion: Double? get() = historial.getOrNull(1)?.takeIf { it.importe > 0 }?.let { (actual.importe / it.importe - 1) * 100 }

    // ---------- Datos del servidor ----------

    private val EMOJI = mapOf(
        "bi-person-badge" to "👷", "bi-lightning-charge" to "💡", "bi-droplet" to "💧", "bi-arrow-up-square" to "🛗",
        "bi-brush" to "🧹", "bi-shield-check" to "🛡️", "bi-briefcase" to "💼", "bi-bank" to "🏦", "bi-piggy-bank" to "🐷",
        "bi-tools" to "🛠️", "bi-laptop" to "💻", "bi-calendar-event" to "📅", "bi-receipt" to "🧾",
        "bi-cone-striped" to "🏗️", "bi-arrow-down-up" to "🛗", "bi-stars" to "🧹", "bi-calendar2-check" to "📅",
    )
    private fun emoji(icono: String?) = EMOJI[icono] ?: "🧾"

    private fun objetos(a: JSONArray?) = if (a == null) emptyList() else (0 until a.length()).map { a.getJSONObject(it) }

    private fun estado(e: String) = when (e) {
        "informada" -> Estado.REVISION
        "pagada" -> Estado.PAGADA
        "arrastrada" -> Estado.ARRASTRADA
        else -> Estado.PENDIENTE
    }

    private fun medio(m: String?) = when (m) {
        "mercado_pago" -> "Mercado Pago"
        "transferencia" -> "Transferencia"
        "efectivo" -> "Efectivo"
        null, "" -> null
        else -> "Otro medio"
    }

    private fun expensa(j: JSONObject): Expensa {
        val pagos = objetos(j.optJSONArray("pagos"))
        val pago = pagos.firstOrNull { it.optString("estado") == "aprobado" } ?: pagos.firstOrNull { it.optString("estado") == "en_revision" }
        val rechazado = pagos.firstOrNull()?.takeIf { it.optString("estado") == "rechazado" }
        val estado = estado(j.getString("estado"))
        val total = j.getDouble("total")
        return Expensa(
            id = j.getInt("id"),
            periodo = j.getString("periodo_texto"),
            vencimiento = j.getString("vencimiento"),
            importe = if (estado == Estado.PENDIENTE && j.optDouble("a_pagar", 0.0) > 0) j.getDouble("a_pagar") - j.optDouble("recargo_hoy", 0.0) else total,
            estado = estado,
            pago = pago?.optString("fecha")?.takeIf { it.isNotBlank() } ?: j.optString("pagada_en").takeIf { it.isNotBlank() && it != "null" },
            medio = medio(pago?.optString("medio")),
            recargo = if (estado == Estado.PENDIENTE) j.optDouble("recargo_hoy", 0.0) else pago?.optDouble("recargo", 0.0) ?: 0.0,
            nroOperacion = pago?.optString("nro_operacion")?.takeIf { it.isNotBlank() },
            segundoVencimiento = j.optString("segundo_vencimiento").takeIf { it.isNotBlank() && it != "null" },
            importeSegundo = j.optDouble("importe_segundo").takeIf { !it.isNaN() },
            recargoPct = j.optDouble("recargo_pct", 3.0),
            motivoRechazo = rechazado?.optString("motivo_rechazo")?.takeIf { it.isNotBlank() && it != "null" },
        )
    }

    /** Toma la respuesta de GET /api/expensas/ (la misma que usa la web). */
    fun cargar(r: JSONObject) {
        remoto = true
        mercadoPagoServidor = r.optBoolean("mercadopago")
        r.optJSONObject("unidad")?.let { unidad = it.getString("nombre"); COEFICIENTE = it.optDouble("coeficiente", COEFICIENTE) }
        r.optJSONObject("consorcio")?.let { edificio = it.getString("nombre") }
        historial = objetos(r.optJSONArray("historial")).map { expensa(it) }
        val actualJ = r.optJSONObject("actual")
        val det = actualJ?.optJSONObject("detalle")
        rubros = objetos(det?.optJSONArray("rubros")).map {
            Rubro(it.optString("grupo").replaceFirstChar { c -> c.uppercase() }.let { g -> if (g.startsWith("Extra")) "Extraordinarias" else "Ordinarias" },
                emoji(it.optString("icono")), it.getString("nombre"), it.getDouble("total"), it.getDouble("parte"))
        }
        cargos = objetos(det?.optJSONArray("particulares")).map { Cargo(emoji(it.optString("icono")), it.getString("nombre"), it.getDouble("importe")) }
        ajustes = buildList {
            det?.optDouble("saldo_anterior", 0.0)?.takeIf { it != 0.0 }?.let { add(Cargo("↩️", "Saldo del mes anterior", it)) }
            det?.optDouble("intereses", 0.0)?.takeIf { it != 0.0 }?.let { add(Cargo("📈", "Intereses por mora", it)) }
        }
        totalMes = det?.optDouble("total", 0.0) ?: 0.0
        cuenta = r.optJSONObject("cuenta")?.let { Cuenta(it.optString("banco"), it.optString("titular"), it.optString("cuit"), it.optString("cbu"), it.optString("alias")) }
        fondo = r.optJSONObject("fondo")?.takeIf { it.optBoolean("hay_movimientos") }?.let { f ->
            Fondo(f.getDouble("saldo"), f.optDouble("aportado_12m", 0.0), f.optDouble("usado_12m", 0.0),
                objetos(f.optJSONArray("movimientos")).map {
                    Movimiento(it.getString("tipo"), it.getString("tipo_texto"), it.getDouble("importe"), it.getString("concepto"), it.getString("fecha"))
                })
        }
    }

    fun pagar(medio: String, transferencia: Boolean) {
        historial = historial.mapIndexed { i, e ->
            if (i == 0) e.copy(estado = if (transferencia) Estado.REVISION else Estado.PAGADA, pago = LocalDate.now().toString(), medio = medio) else e
        }
    }
}
