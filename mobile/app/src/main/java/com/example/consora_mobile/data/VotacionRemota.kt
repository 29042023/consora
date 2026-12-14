package com.example.consora_mobile.data

import android.content.Context
import android.widget.Toast
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject

/**
 * Votaciones leídas y gestionadas en el servidor (la misma base que la web).
 *
 * Para no chocar con los ids de la base local, en la app una votación remota lleva el id negativo
 * (-id del servidor). Los consorcios se vinculan por nombre con los de la base local, igual que en la lista
 * de consorcios; si no existe acá, también llevan el id negativo.
 */
class VotacionRemota(private val context: Context) {

    private val db get() = ConsoraDatabase.get(context)

    suspend fun listar(usuarioId: Long, consorcioId: Long?): List<Votacion> {
        val lista = ApiConsora.get(context, "/api/votaciones/").getJSONArray("votaciones")
        return objetos(lista).map { v ->
            votacion(v, usuarioId, v.optInt("cant_votos"), v.optInt("cant_propuestas"),
                aceptadas = if (v.optBoolean("lanzada")) 1 else 0, yaVote = v.optBoolean("ya_vote"))
        }.filter { consorcioId == null || it.consorcioId == consorcioId }
    }

    suspend fun detalle(votacionId: Long, usuarioId: Long): DetalleVotacion? = try {
        val d = ApiConsora.get(context, "/api/votaciones/${-votacionId}/")
        val invitaciones = objetos(d.getJSONArray("invitaciones"))
        val votos = objetos(d.getJSONArray("votos"))
        val miVoto = d.optString("mi_voto").takeUnless { d.isNull("mi_voto") }
        DetalleVotacion(
            votacion = votacion(d, usuarioId, votos.size, invitaciones.size,
                aceptadas = invitaciones.count { !it.isNull("aceptacion") && it.getBoolean("aceptacion") }, yaVote = miVoto != null),
            propuestas = invitaciones.map { i ->
                val p = i.getJSONObject("proveedor")
                Propuesta(
                    id = i.getLong("id"), proveedorId = -p.getLong("id"), proveedor = p.getString("nombre"), img = null,
                    pdf = texto(i, "propuesta_pdf"),
                    aceptacion = if (i.isNull("aceptacion")) null else i.getBoolean("aceptacion"),
                    contratado = i.optBoolean("contratado"),
                )
            },
            opciones = objetos(d.getJSONArray("resultados")).map {
                OpcionVoto(it.getString("valor"), it.getString("texto"), it.optInt("cantidad"), it.optInt("porcentaje"), it.optBoolean("gana"))
            },
            votos = votos.map { Voto(it.getJSONObject("usuario").getString("nombre"), it.optString("voto")) },
            documentos = objetos(d.getJSONArray("documentos")).mapNotNull { doc ->
                texto(doc, "url")?.let { DocVotacion(doc.getLong("id"), it) }
            },
            miVoto = miVoto,
            puedoVotar = d.optBoolean("puedo_votar"),
            habilitados = d.optJSONObject("participacion")?.optInt("habilitados") ?: 0,
            renovacion = d.optJSONObject("renovacion"),
            remocion = d.optJSONObject("remocion"),
            cambioCuenta = d.optJSONObject("cambio_cuenta"),
        )
    } catch (e: ApiConsora.ApiException) {
        avisar(e.message)
        null
    }

    /** Crea la votación en el servidor; devuelve el id para la app (negativo) o null si no se pudo. */
    suspend fun crear(consorcio: String, tipo: String, detalle: String, fechaLimite: String, proveedores: List<String>): Long? =
        try {
            // Los ids del servidor (consorcio y proveedores) se buscan por nombre
            val datos = ApiConsora.get(context, "/api/votaciones/")
            val idConsorcio = objetos(datos.getJSONArray("mis_consorcios"))
                .firstOrNull { it.getString("nombre").equals(consorcio, ignoreCase = true) }?.getLong("id")
                ?: throw ApiConsora.ApiException(404, "Ese consorcio todavía no está en el servidor.")
            val remotos = objetos(datos.getJSONArray("proveedores"))
            val campos = mutableListOf(
                "id_consorcio" to idConsorcio.toString(), "tipo" to tipo, "detalle" to detalle,
                // La web recibe la fecha como en un <input type="datetime-local">
                "fecha_limite" to fechaLimite.take(16).replace(' ', 'T'),
            )
            proveedores.forEach { nombre ->
                remotos.firstOrNull { it.getString("nombre").equals(nombre, ignoreCase = true) }
                    ?.let { campos += "proveedores" to it.getLong("id").toString() }
            }
            val r = ApiConsora.postForm(context, "/api/votaciones/", campos)
            ApiConsora.idDeDestino(r)?.let { -it } ?: 0L
        } catch (e: ApiConsora.ApiException) {
            avisar(e.message)
            null
        }

    suspend fun votar(votacionId: Long, voto: String) = accion(votacionId, "accion" to "votar", "voto" to voto)
    suspend fun cerrar(votacionId: Long) = accion(votacionId, "accion" to "cerrar")
    suspend fun eliminar(votacionId: Long) = accion(votacionId, "accion" to "eliminar")
    suspend fun contratar(votacionId: Long, propuestaId: Long) =
        accion(votacionId, "accion" to "contratar", "id_propuesta" to propuestaId.toString())
    suspend fun cancelarInvitacion(votacionId: Long, propuestaId: Long) =
        accion(votacionId, "accion" to "cancelar_invitacion", "id_propuesta" to propuestaId.toString())

    /** Invita a un proveedor (se busca por nombre entre los que el servidor ofrece para esta votación). */
    suspend fun invitar(votacionId: Long, proveedor: String): Boolean = try {
        val disponibles = objetos(ApiConsora.get(context, "/api/votaciones/${-votacionId}/").getJSONArray("proveedores"))
        val id = disponibles.firstOrNull { it.getString("nombre").equals(proveedor, ignoreCase = true) }?.getLong("id")
            ?: throw ApiConsora.ApiException(404, "Ese proveedor no está disponible en el servidor.")
        accion(votacionId, "accion" to "invitar", "id_proveedor" to id.toString())
    } catch (e: ApiConsora.ApiException) {
        avisar(e.message)
        false
    }

    /** Ejecuta una acción sobre la votación; si el servidor la rechaza muestra el motivo y devuelve false. */
    private suspend fun accion(votacionId: Long, vararg campos: Pair<String, String>): Boolean = try {
        ApiConsora.postForm(context, "/api/votaciones/${-votacionId}/", campos.toList())
        true
    } catch (e: ApiConsora.ApiException) {
        avisar(e.message)
        false
    }

    private suspend fun votacion(v: JSONObject, usuarioId: Long, votos: Int, propuestas: Int, aceptadas: Int, yaVote: Boolean): Votacion {
        val c = v.getJSONObject("consorcio")
        return Votacion(
            id = -v.getLong("id"),
            consorcioId = idConsorcioLocal(c.getString("nombre")) ?: -c.getLong("id"),
            consorcio = c.getString("nombre"),
            tipo = v.getString("tipo"),
            detalle = v.getString("detalle"),
            fecha = fecha(v.getString("fecha")),
            fechaLimite = fecha(v.getString("fecha_limite")),
            cantidadVotos = votos,
            cantidadPropuestas = propuestas,
            aceptadas = aceptadas,
            yaVote = yaVote,
            // La API dice si el usuario es quien la gestiona; la pantalla lo compara con el id local
            representanteId = if (v.optBoolean("gestiona")) usuarioId else 0L,
        )
    }

    private suspend fun idConsorcioLocal(nombre: String): Long? = withContext(Dispatchers.IO) {
        db.readableDatabase.rawQuery("SELECT id_consorcio FROM consorcio WHERE name_consorcio = ? COLLATE NOCASE", arrayOf(nombre))
            .use { if (it.moveToFirst()) it.getLong(0) else null }
    }

    private suspend fun avisar(mensaje: String?) = withContext(Dispatchers.Main) {
        Toast.makeText(context, mensaje ?: "No se pudo completar la acción.", Toast.LENGTH_LONG).show()
    }

    companion object {
        /** "2026-12-08T19:00:00-03:00" → "2026-12-08 19:00:00", el formato de la base local. */
        fun fecha(iso: String): String = iso.take(19).replace('T', ' ')

        fun objetos(a: JSONArray): List<JSONObject> = (0 until a.length()).map { a.getJSONObject(it) }

        fun texto(o: JSONObject, clave: String): String? = o.optString(clave).takeUnless { o.isNull(clave) || it.isBlank() }
    }
}
