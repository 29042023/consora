package com.example.consora_mobile.data

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test
import java.time.LocalDate

/** Comprobantes de ejemplo (los mismos que se usaron para probar la web). */
class ComprobanteParserTest {

    @Test
    fun transferenciaBancaria() {
        val d = ComprobanteParser.analizar(
            """
            Banco Galicia
            Comprobante de transferencia
            Fecha: 28/11/2026 14:32
            Importe: $ 310.000,00
            Cuenta origen
            CBU 0070999030004012345678
            Destinatario: Portones Mendez SRL
            CUIT: 30-71234567-9
            CBU destino: 0110599520000012345671
            Alias: PORTON.MENDEZ.CASA
            Banco destino: Banco Nación
            Número de operación: 784512369
            """.trimIndent()
        )
        assertEquals(LocalDate.of(2026, 11, 28), d.fecha)
        assertEquals(310000.0, d.importe!!, 0.001)
        assertEquals("784512369", d.nroComprobante)
        assertEquals("0110599520000012345671", d.cbuCvu)
        assertEquals("PORTON.MENDEZ.CASA", d.alias)
        assertEquals("30-71234567-9", d.cuit)
        assertEquals("Portones Mendez SRL", d.titular)
        assertEquals("Banco Nación", d.banco)
        assertEquals("transferencia", d.medioPago)
    }

    @Test
    fun mercadoPago() {
        val d = ComprobanteParser.analizar(
            """
            Comprobante de transferencia
            Viernes, 27 de noviembre de 2026 a las 18:05 hs
            $ 38.900
            De
            Franco Russo
            CUIT/CUIL: 20-38123456-4
            Mercado Pago
            Para
            Metrogas SA
            CUIT/CUIL: 30-65786367-6
            CVU: 0000003100045678912345
            Código de identificación
            Número de operación de Mercado Pago
            112233445566
            """.trimIndent()
        )
        assertEquals(LocalDate.of(2026, 11, 27), d.fecha)
        assertEquals(38900.0, d.importe!!, 0.001)
        assertEquals("112233445566", d.nroComprobante)
        assertEquals("0000003100045678912345", d.cbuCvu)
        assertNull(d.alias)
        assertEquals("30-65786367-6", d.cuit)
        assertEquals("Metrogas SA", d.titular)
        assertEquals("Mercado Pago", d.banco)
        assertEquals("mercado_pago", d.medioPago)
    }

    @Test
    fun montos() {
        assertEquals(38900.5, ComprobanteParser.monto("$ 38.900,50")!!, 0.001)
        assertEquals(1200000.0, ComprobanteParser.monto("1.200.000")!!, 0.001)
        assertEquals(96350.5, ComprobanteParser.monto("96350.5")!!, 0.001)
    }
}
