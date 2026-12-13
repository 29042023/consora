package com.example.consora_mobile.data

import java.text.Normalizer
import java.time.LocalDate

/**
 * Datos del pago que se guardan junto a la factura (todos opcionales).
 * Se pueden completar solos leyendo el comprobante: ver [ComprobanteParser] y [ComprobanteLector].
 */
data class DatosPago(
    val medioPago: String? = null,
    val cbuCvu: String? = null,
    val alias: String? = null,
    val cuit: String? = null,
    val titular: String? = null,
    val banco: String? = null,
    val observaciones: String? = null,
)

/** Lo que se encontró en un comprobante. Lo que no aparece queda en null. */
data class DatosComprobante(
    val fecha: LocalDate? = null,
    val importe: Double? = null,
    val nroComprobante: String? = null,
    val cbuCvu: String? = null,
    val alias: String? = null,
    val cuit: String? = null,
    val titular: String? = null,
    val banco: String? = null,
    val medioPago: String? = null,
)

/** Medios de pago (mismos valores que en la web). */
object MediosPago {
    val lista = listOf(
        "transferencia" to "Transferencia bancaria",
        "mercado_pago" to "Mercado Pago / billetera virtual",
        "deposito" to "Depósito",
        "efectivo" to "Efectivo",
        "cheque" to "Cheque / e-cheq",
        "debito" to "Débito automático",
        "tarjeta" to "Tarjeta",
        "otro" to "Otro",
    )

    fun texto(valor: String?): String? = lista.firstOrNull { it.first == valor }?.second
}

/**
 * Busca en el texto de un comprobante argentino (transferencia, Mercado Pago, depósito...)
 * fecha, monto, N° de operación, CBU/CVU, alias, CUIT, titular, banco y medio de pago.
 * Es la misma lógica que la web (web/comprobantes.py). Nunca completa la deuda ni el proveedor.
 */
object ComprobanteParser {

    private val BANCOS = listOf(
        "Mercado Pago", "Banco Nación", "Banco Provincia", "Banco Ciudad", "Galicia", "Santander", "BBVA", "Macro",
        "ICBC", "HSBC", "Credicoop", "Supervielle", "Patagonia", "Comafi", "Hipotecario", "Itaú", "Brubank", "Ualá",
        "Naranja X", "Personal Pay", "Lemon", "Prex", "Cuenta DNI", "MODO", "Banco del Sol", "Bancor", "Banco Santa Fe",
        "Banco Entre Ríos", "Banco San Juan", "Banco de Córdoba", "Openbank", "Reba",
    )

    private val MESES = mapOf(
        "enero" to 1, "febrero" to 2, "marzo" to 3, "abril" to 4, "mayo" to 5, "junio" to 6, "julio" to 7,
        "agosto" to 8, "septiembre" to 9, "setiembre" to 9, "octubre" to 10, "noviembre" to 11, "diciembre" to 12,
        "ene" to 1, "feb" to 2, "mar" to 3, "abr" to 4, "may" to 5, "jun" to 6, "jul" to 7, "ago" to 8,
        "sep" to 9, "set" to 9, "oct" to 10, "nov" to 11, "dic" to 12,
    )

    private val LETRAS = Regex("[A-Za-zÁÉÍÓÚÑáéíóúñ]{3,}")

    fun sinTildes(t: String): String =
        Normalizer.normalize(t, Normalizer.Form.NFD).replace(Regex("\\p{M}"), "")

    fun analizar(texto: String): DatosComprobante {
        val plano = sinTildes(texto).lowercase()
        val cuits = Regex("\\b(\\d{2})-?(\\d{8})-?(\\d)\\b").findAll(texto).toList()
        return DatosComprobante(
            fecha = buscarFecha(plano),
            importe = buscarMonto(texto),
            nroComprobante = buscarOperacion(texto),
            cbuCvu = buscarCbu(texto),
            alias = buscarAlias(plano),
            // Si hay dos CUIT (origen y destino), el destino suele ir último
            cuit = cuits.lastOrNull()?.groupValues?.let { "${it[1]}-${it[2]}-${it[3]}" },
            titular = buscarTitular(texto),
            banco = buscarBanco(texto, plano),
            medioPago = buscarMedio(plano),
        )
    }

    /** "$ 38.900,50" / "38900.50" / "38.900" -> 38900.5 */
    fun monto(textoNumero: String): Double? {
        var t = textoNumero.replace(Regex("[^\\d.,]"), "")
        if (t.isEmpty()) return null
        t = when {
            ',' in t && '.' in t -> if (t.lastIndexOf(',') > t.lastIndexOf('.')) t.replace(".", "").replace(',', '.') else t.replace(",", "")
            ',' in t -> if (t.substringAfterLast(',').length in 1..2) t.replace(',', '.') else t.replace(",", "")
            '.' in t -> if (t.substringAfterLast('.').length == 3) t.replace(".", "") else t
            else -> t
        }
        return t.toDoubleOrNull()?.takeIf { it > 0 }
    }

    private fun buscarMonto(texto: String): Double? {
        val etiquetas = Regex("(monto|importe|total|transferiste|pagaste|enviaste|valor|depositaste|abonaste)")
        val numero = Regex("\\$\\s?([\\d.,]+)|(\\d{1,3}(?:\\.\\d{3})+(?:,\\d{1,2})?|\\d+,\\d{2})")
        val lineas = texto.lines()
        lineas.forEachIndexed { i, linea ->
            if (etiquetas.containsMatchIn(sinTildes(linea).lowercase())) {
                for (candidata in listOf(linea, lineas.getOrElse(i + 1) { "" })) {
                    val m = numero.find(candidata) ?: continue
                    monto(m.groupValues[1].ifEmpty { m.groupValues[2] })?.let { return it }
                }
            }
        }
        // Si no, el mayor importe con signo $
        return Regex("\\$\\s?([\\d.,]+)").findAll(texto).mapNotNull { monto(it.groupValues[1]) }.maxOrNull()
    }

    private fun buscarFecha(plano: String): LocalDate? {
        Regex("\\b(\\d{1,2})[/\\-.](\\d{1,2})[/\\-.](\\d{2,4})\\b").find(plano)?.let { m ->
            val (d, mes, a) = m.destructured
            val anio = a.toInt().let { if (it < 100) it + 2000 else it }
            runCatching { return LocalDate.of(anio, mes.toInt(), d.toInt()) }
        }
        Regex("\\b(\\d{1,2})\\s*(?:de\\s+)?([a-z]{3,10})\\.?\\s*(?:de\\s+|del\\s+)?(\\d{4})\\b").findAll(plano).forEach { m ->
            val mes = MESES[m.groupValues[2]] ?: return@forEach
            runCatching { return LocalDate.of(m.groupValues[3].toInt(), mes, m.groupValues[1].toInt()) }
        }
        Regex("\\b(\\d{4})-(\\d{2})-(\\d{2})\\b").find(plano)?.let { m ->
            runCatching { return LocalDate.of(m.groupValues[1].toInt(), m.groupValues[2].toInt(), m.groupValues[3].toInt()) }
        }
        return null
    }

    /** CBU/CVU (22 dígitos). Si hay dos (origen y destino), prefiere el que está cerca de "destino"/"para". */
    private fun buscarCbu(texto: String): String? {
        val candidatos = texto.lines().flatMap { linea ->
            Regex("(?<!\\d)(\\d[\\d\\s-]{20,30}\\d)(?!\\d)").findAll(linea)
                .map { linea to it.groupValues[1].filter(Char::isDigit) }
                .filter { it.second.length == 22 }.toList()
        }
        if (candidatos.isEmpty()) return null
        candidatos.firstOrNull { Regex("destin|para|benefic|receptor|acredit").containsMatchIn(sinTildes(it.first).lowercase()) }
            ?.let { return it.second }
        return candidatos.last().second
    }

    private fun buscarAlias(plano: String): String? {
        Regex("\\balias\\b\\s*[:\\-]?\\s*([a-z0-9]+(?:\\.[a-z0-9]+){1,3})").find(plano)?.let { return it.groupValues[1].uppercase() }
        val m = Regex("\\b([a-z0-9]{2,}\\.[a-z0-9]{2,}\\.[a-z0-9]{2,})\\b").find(plano) ?: return null
        return if (Regex("\\.(com|ar|net|org)\\b").containsMatchIn(m.groupValues[1])) null else m.groupValues[1].uppercase()
    }

    /**
     * Lo que sigue a una etiqueta ("Titular: Juan Pérez") o, si está sola, alguna de las líneas de abajo.
     * Las etiquetas van de la más específica a la más general; [valido] descarta valores que no sirven.
     */
    private fun valorDeEtiqueta(texto: String, etiquetas: List<String>, valido: (String) -> Boolean = { true }): String? {
        val lineas = texto.lines().map { it.trim() }
        for (etiqueta in etiquetas) {
            val patron = Regex("^\\s*$etiqueta\\b\\s*[:\\-]?\\s*(.*)$")
            lineas.forEachIndexed { i, linea ->
                val m = patron.find(sinTildes(linea).lowercase()) ?: return@forEachIndexed
                val largoResto = m.groupValues[1].length
                val resto = if (largoResto > 0) linea.takeLast(largoResto).trim() else ""
                (listOf(resto) + lineas.drop(i + 1).take(2)).firstOrNull { it.isNotEmpty() && valido(it) }?.let { return it }
            }
        }
        return null
    }

    private fun buscarOperacion(texto: String): String? {
        val etiquetas = listOf(
            "n(?:ro|°|º|o)?\\.?\\s*de\\s+operacion", "numero\\s+de\\s+operacion", "operacion\\s+n(?:ro|°|º)?\\.?",
            "n(?:ro|°|º)?\\.?\\s*de\\s+comprobante", "numero\\s+de\\s+comprobante", "comprobante\\s+n(?:ro|°|º)?\\.?",
            "id\\s+de\\s+(?:la\\s+)?(?:transaccion|operacion)", "n(?:ro|°|º)?\\.?\\s*de\\s+transaccion",
            "n(?:ro|°|º)\\.?\\s*de\\s+transferencia", "codigo\\s+de\\s+(?:operacion|identificacion|referencia)",
            "nro\\.?\\s*de\\s+control", "referencia", "id\\s+coelsa",
        )
        fun codigo(v: String): String? {
            val m = Regex("[A-Za-z0-9][A-Za-z0-9\\-/]{3,}").find(v.replace(" ", "")) ?: return null
            return m.value.takeIf { it.count(Char::isDigit) >= 4 }
        }
        valorDeEtiqueta(texto, etiquetas) { codigo(it) != null }?.let { return codigo(it)!!.take(50) }
        return Regex("(?:operacion|comprobante|transaccion)\\D{0,40}(\\d{6,})").find(sinTildes(texto).lowercase())?.groupValues?.get(1)?.take(50)
    }

    private fun buscarTitular(texto: String): String? {
        val etiquetas = listOf(
            "destinatario", "beneficiario", "titular(?:\\s+de\\s+la\\s+cuenta)?\\s+destino", "nombre\\s+del\\s+destinatario",
            "le\\s+transferiste\\s+a", "a\\s+nombre\\s+de", "para", "titular(?:\\s+de\\s+la\\s+cuenta)?",
        )
        val valor = valorDeEtiqueta(texto, etiquetas) {
            LETRAS.containsMatchIn(it) && !Regex("(?i)^\\s*(cuit|cuil|cbu|cvu|dni)").containsMatchIn(it)
        } ?: return null
        val limpio = valor.split(Regex("\\s{2,}|\\b(?:CUIT|CUIL|CBU|CVU|DNI)\\b"))[0].trim(' ', ':', '-')
        return limpio.take(150).takeIf { LETRAS.containsMatchIn(it) }
    }

    private fun buscarBanco(texto: String, plano: String): String? {
        valorDeEtiqueta(texto, listOf("banco\\s+destino", "entidad\\s+destino", "banco\\s+receptor", "entidad")) {
            !Regex("[\\d\\s:-]+").matches(it)
        }?.let { return it.take(100) }
        return BANCOS.firstOrNull { sinTildes(it).lowercase() in plano }
    }

    private fun buscarMedio(plano: String): String? = when {
        "mercado pago" in plano || "mercadopago" in plano || "billetera" in plano -> "mercado_pago"
        "transferencia" in plano || "transferiste" in plano || "cvu" in plano || "cbu" in plano -> "transferencia"
        "deposito" in plano -> "deposito"
        "cheque" in plano || "echeq" in plano -> "cheque"
        "debito automatico" in plano -> "debito"
        "tarjeta" in plano -> "tarjeta"
        "efectivo" in plano -> "efectivo"
        else -> null
    }
}
