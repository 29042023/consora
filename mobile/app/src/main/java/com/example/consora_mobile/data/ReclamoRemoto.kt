package com.example.consora_mobile.data

import android.content.Context
import android.widget.Toast
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.time.LocalDateTime
import java.time.OffsetDateTime
import java.time.ZoneId

/**
 * Reclamos leídos y gestionados en el servidor (la misma base que la web).
 *
 * En la app, un reclamo o un tipo de reclamo del servidor lleva el id negativo para no chocar con la base local.
 * El catálogo de tipos es el mismo en los dos lados, así que la prioridad y el código se toman de la base local
 * por el nombre del tipo (la API no le muestra la prioridad al propietario).
 */
class ReclamoRemoto(private val context: Context) {

    private val db get() = ConsoraDatabase.get(context)

    // ---- Propietario ----

    suspend fun tipos(): List<TipoReclamo> =
        VotacionRemota.objetos(ApiConsora.get(context, "/api/reclamos/").getJSONArray("tipos")).map { t ->
            val local = tipoLocal(t.getString("nombre"))
            TipoReclamo(-t.getLong("id"), local?.first ?: codigoPorIcono(t.optString("icono")), t.getString("nombre"), t.optString("categoria"),
                t.optString("descripcion"), local?.second ?: Reclamo.BAJA)
        }

    /** Reclamos del propietario en todas sus unidades. */
    suspend fun mios(): List<Reclamo> {
        val primero = ApiConsora.get(context, "/api/reclamos/")
        val otros = VotacionRemota.objetos(primero.getJSONArray("consorcios"))
            .map { it.getLong("id") }
            .filter { it != primero.getJSONObject("consorcio").getLong("id") }
            .map { ApiConsora.get(context, "/api/reclamos/?consorcio=$it") }
        return (listOf(primero) + otros)
            .flatMap { r -> VotacionRemota.objetos(r.getJSONArray("reclamos")).map { reclamo(it, r) } }
            .sortedByDescending { it.creadoEn }
    }

    /** Carga el reclamo; devuelve la prioridad asignada o null si el servidor lo rechazó (ya se avisó el motivo). */
    suspend fun crear(consorcioId: Long, tipo: TipoReclamo, ubicacion: String, descripcion: String): String? = try {
        val idServidor = if (consorcioId < 0) -consorcioId else {
            val nombre = nombreConsorcio(consorcioId)
            VotacionRemota.objetos(ApiConsora.get(context, "/api/reclamos/").getJSONArray("consorcios"))
                .firstOrNull { it.getString("nombre").equals(nombre, ignoreCase = true) }?.getLong("id")
                ?: throw ApiConsora.ApiException(404, "Ese consorcio todavía no está en el servidor.")
        }
        val respuesta = ApiConsora.post(context, "/api/reclamos/", JSONObject()
            .put("consorcio", idServidor).put("tipo", -tipo.id).put("ubicacion", ubicacion).put("descripcion", descripcion))
        // Los tipos que agrega el administrador del sistema no están en la base local: la prioridad la dice el servidor
        respuesta.optString("prioridad").ifBlank { tipo.prioridad }
    } catch (e: ApiConsora.ApiException) {
        avisar(e.message)
        null
    }

    // ---- Administrador o asistente ----

    /** El servidor marca como vistos los reclamos que devuelve en la bandeja. */
    suspend fun bandeja(estado: String, prioridad: String?): List<Reclamo> {
        val r = ApiConsora.get(context, "/api/reclamos/?estado=$estado" + (prioridad?.let { "&prioridad=$it" } ?: ""))
        return VotacionRemota.objetos(r.getJSONArray("reclamos")).map { reclamo(it, null) }
    }

    /** Resumen para la campana; se pide la vista de resueltos para no marcar como vistos los abiertos. */
    suspend fun resumen(): Pair<ResumenReclamos, Int> {
        val r = ApiConsora.get(context, "/api/reclamos/?estado=resueltos")
        val c = r.getJSONObject("conteo")
        return ResumenReclamos(c.optInt(Reclamo.ALTA), c.optInt(Reclamo.MEDIA), c.optInt(Reclamo.BAJA), r.optInt("nuevos")) to
            r.optInt("resueltos")
    }

    suspend fun cambiarEstado(idReclamo: Long, estado: String, respuesta: String?): Boolean = try {
        val accion = when (estado) {
            Reclamo.EN_CURSO -> "en_curso"
            Reclamo.RESUELTO -> "resolver"
            else -> "reabrir"
        }
        ApiConsora.post(context, "/api/reclamos/${-idReclamo}/", JSONObject().put("accion", accion).put("respuesta", respuesta ?: ""))
        true
    } catch (e: ApiConsora.ApiException) {
        avisar(e.message)
        false
    }

    // ---- Conversión ----

    /** [contexto]: respuesta del propietario (trae su consorcio y unidad); null para la bandeja del administrador. */
    private suspend fun reclamo(j: JSONObject, contexto: JSONObject?): Reclamo {
        val tipo = j.getString("tipo")
        val local = tipoLocal(tipo)
        val vecino = j.optJSONObject("usuario")
        val consorcio = j.getString("consorcio")
        return Reclamo(
            id = -j.getLong("id"),
            idConsorcio = idConsorcioLocal(consorcio) ?: contexto?.getJSONObject("consorcio")?.getLong("id")?.let { -it } ?: 0L,
            consorcio = consorcio,
            idUsuario = vecino?.let { -it.getLong("id") } ?: 0L,
            vecino = vecino?.getString("nombre") ?: "",
            imgVecino = null,
            unidad = VotacionRemota.texto(j, "unidad"),
            codigoTipo = local?.first ?: codigoPorIcono(j.optString("icono")),
            tipo = tipo,
            prioridad = VotacionRemota.texto(j, "prioridad") ?: local?.second ?: Reclamo.BAJA,
            ubicacion = VotacionRemota.texto(j, "ubicacion"),
            descripcion = j.getString("descripcion"),
            estado = j.getString("estado"),
            visto = j.optBoolean("visto", true),
            respuesta = VotacionRemota.texto(j, "respuesta"),
            atendidoPor = VotacionRemota.texto(j, "atendido_por"),
            creadoEn = horaLocal(j.getString("creado")),
        )
    }

    /** (código, prioridad) del tipo en la base local. */
    /**
     * Los tipos que agrega el administrador del sistema no están en la base local: el ícono de la app se elige
     * por el ícono que se le puso en la web (Bootstrap Icons).
     */
    private fun codigoPorIcono(icono: String): String = when {
        icono.contains("fire") || icono.contains("exclamation-octagon") -> "gas"
        icono.contains("lightning") -> "electricidad"
        icono.contains("lightbulb") -> "luz_comun"
        icono.contains("water") || icono.contains("droplet") -> "inundacion"
        icono.contains("arrow-down-up") || icono.contains("person-fill-lock") -> "ascensor"
        icono.contains("door") || icono.contains("key") || icono.contains("shield") || icono.contains("camera") -> "acceso"
        icono.contains("volume") -> "ruidos"
        icono.contains("stars") || icono.contains("trash") -> "limpieza"
        icono.contains("tools") || icono.contains("paint") || icono.contains("tree") || icono.contains("bug") -> "mantenimiento"
        icono.contains("plug") || icono.contains("wifi") || icono.contains("telephone") || icono.contains("thermometer")
            || icono.contains("snow") -> "servicio"
        icono.contains("signpost") -> "pasillo"
        else -> "otro"
    }

    private suspend fun tipoLocal(nombre: String): Pair<String, String>? = withContext(Dispatchers.IO) {
        db.readableDatabase.rawQuery("SELECT codigo, prioridad FROM tipo_reclamo WHERE nombre = ? COLLATE NOCASE", arrayOf(nombre))
            .use { if (it.moveToFirst()) it.getString(0) to it.getString(1) else null }
    }

    private suspend fun idConsorcioLocal(nombre: String): Long? = withContext(Dispatchers.IO) {
        db.readableDatabase.rawQuery("SELECT id_consorcio FROM consorcio WHERE name_consorcio = ? COLLATE NOCASE", arrayOf(nombre))
            .use { if (it.moveToFirst()) it.getLong(0) else null }
    }

    private suspend fun nombreConsorcio(id: Long): String = withContext(Dispatchers.IO) {
        db.readableDatabase.rawQuery("SELECT name_consorcio FROM consorcio WHERE id_consorcio = ?", arrayOf(id.toString()))
            .use { if (it.moveToFirst()) it.getString(0) else "" }
    }

    private suspend fun avisar(mensaje: String?) = withContext(Dispatchers.Main) {
        Toast.makeText(context, mensaje ?: "No se pudo completar la acción.", Toast.LENGTH_LONG).show()
    }

    companion object {
        /** La API manda la fecha con zona horaria (ej. en UTC); se pasa a la hora del teléfono. */
        fun horaLocal(iso: String): LocalDateTime =
            runCatching { OffsetDateTime.parse(iso).atZoneSameInstant(ZoneId.systemDefault()).toLocalDateTime() }
                .getOrElse { LocalDateTime.parse(iso.take(19)) }
    }
}
