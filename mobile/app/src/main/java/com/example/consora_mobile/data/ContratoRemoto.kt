package com.example.consora_mobile.data

import android.content.Context
import org.json.JSONObject
import java.time.LocalDate

/**
 * Contratos (y trabajos) leídos y gestionados en el servidor (la misma base que la web).
 * En la app, un contrato del servidor lleva el id negativo. El PDF del contrato formal, por ahora, se sube desde la web.
 */
class ContratoRemoto(private val context: Context) {

    suspend fun listar(usuarioId: Long, consorcioId: Long?): List<Contrato> {
        val filtro = consorcioId?.let { "?consorcio=" + IdsServidor.consorcioServidor(context, it) } ?: ""
        return VotacionRemota.objetos(ApiConsora.get(context, "/api/contratos/$filtro").getJSONArray("contratos"))
            .map { contrato(it, usuarioId) }
    }

    /** Contrato y sus cuotas (un solo pedido para las dos cosas). */
    suspend fun detalle(id: Long, usuarioId: Long): Pair<Contrato, List<Cuota>>? = try {
        val d = ApiConsora.get(context, "/api/contratos/${-id}/")
        val cuotas = VotacionRemota.objetos(d.getJSONArray("cuotas_detalle")).map { q ->
            Cuota(
                deudaId = -q.getLong("id"),
                nro = q.getInt("nro"),
                importe = q.getDouble("importe"),
                vencimiento = q.getString("vencimiento").take(10),
                pagadaEl = VotacionRemota.texto(q, "pagada_el")?.take(10),
                comprobante = VotacionRemota.texto(q, "comprobante"),
            )
        }
        val votacion = d.optJSONObject("votacion")?.let { -it.getLong("id") }
        contrato(d, usuarioId).copy(votacionId = votacion) to cuotas
    } catch (e: ApiConsora.ApiException) {
        IdsServidor.avisar(context, e.message)
        null
    }

    /** Crea el contrato en el servidor; devuelve su id para la app (negativo) o null si se rechazó. */
    suspend fun crear(
        consorcioId: Long, proveedor: String, descripcion: String, precio: Double, cuotas: Int, primerPago: LocalDate, propuestaId: Long?,
    ): Long? = try {
        val op = ApiConsora.get(context, "/api/contratos/opciones/")
        val idProveedor = VotacionRemota.objetos(op.getJSONArray("proveedores"))
            .firstOrNull { it.getString("nombre").equals(proveedor, ignoreCase = true) }?.getLong("id")
            ?: throw ApiConsora.ApiException(404, "Ese proveedor todavía no está en el servidor.")
        // Las cuotas que no están en la lista (por ejemplo 36) viajan como cantidad escrita a mano
        val idForma = VotacionRemota.objetos(op.getJSONArray("formas_pago")).firstOrNull { it.getInt("cuotas") == cuotas }?.getLong("id")
        val datos = JSONObject()
            .put("id_consorcio", IdsServidor.consorcioServidor(context, consorcioId)).put("id_proveedor", idProveedor)
            .put("id_forma_pago", idForma ?: "").put("cuotas_otra", if (idForma == null) cuotas.toString() else "")
            .put("descripcion", descripcion).put("precio", precio.toString())
            .put("fecha", primerPago.toString())
        // Propuesta ganadora de una votación del servidor (el servidor la ignora si no corresponde)
        propuestaId?.let { datos.put("id_propuesta", it) }
        -ApiConsora.post(context, "/api/contratos/", datos).getLong("id")
    } catch (e: ApiConsora.ApiException) {
        IdsServidor.avisar(context, e.message)
        null
    }

    /** Ejecuta una acción del detalle (terminar_trabajo, reabrir_trabajo, quitar_pdf, cancelar, eliminar). */
    suspend fun accion(id: Long, accion: String, fecha: LocalDate? = null): JSONObject? = try {
        val datos = JSONObject().put("accion", accion)
        fecha?.let { datos.put("fecha", it.toString()) }
        ApiConsora.post(context, "/api/contratos/${-id}/", datos)
    } catch (e: ApiConsora.ApiException) {
        IdsServidor.avisar(context, e.message)
        null
    }

    /** Contrato cargado a partir de una votación del servidor (id para la app), si existe. */
    suspend fun deVotacion(votacionId: Long): Long? = try {
        val d = ApiConsora.get(context, "/api/votaciones/${-votacionId}/")
        if (d.isNull("contrato_id")) null else -d.getLong("contrato_id")
    } catch (e: ApiConsora.ApiException) {
        null
    }

    private suspend fun contrato(c: JSONObject, usuarioId: Long): Contrato {
        val con = c.getJSONObject("consorcio")
        val prov = c.getJSONObject("proveedor")
        val proxima = c.optJSONObject("proxima")
        return Contrato(
            id = -c.getLong("id"),
            consorcioId = IdsServidor.consorcioLocal(context, con.getString("nombre")) ?: -con.getLong("id"),
            consorcio = con.getString("nombre"),
            // Quien gestiona (o es el proveedor) se marca con el id local del usuario
            representanteId = if (c.optBoolean("gestiona")) usuarioId else 0L,
            proveedorId = if (c.optBoolean("es_el_proveedor")) usuarioId
                else IdsServidor.usuarioPorNombre(context, prov.getString("nombre")) ?: -prov.getLong("id"),
            proveedor = prov.getString("nombre"),
            descripcion = c.getString("descripcion"),
            precio = c.getDouble("precio"),
            cuotas = c.getInt("cuotas"),
            estado = c.getString("estado"),
            fecha = c.getString("fecha").take(10),
            votacionId = null,
            cantCuotas = c.optInt("cant_cuotas"),
            cantPagas = c.optInt("cant_pagas"),
            pagado = c.optDouble("pagado", 0.0),
            proximaVence = proxima?.let { VotacionRemota.texto(it, "vencimiento")?.take(10) },
            proximaImporte = proxima?.optDouble("importe"),
            trabajoTerminadoEn = VotacionRemota.texto(c, "trabajo_terminado_en")?.take(10),
            contratoPdf = VotacionRemota.texto(c, "contrato_pdf"),
        )
    }
}
