package com.example.consora_mobile.data

import android.content.Context
import android.widget.Toast
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.time.LocalDateTime

/**
 * Reuniones leídas y gestionadas en el servidor (la misma base que la web).
 *
 * En la app, una reunión del servidor lleva el id negativo (-id del servidor) para no chocar con la base local.
 * Los participantes y documentos conservan el id del servidor (solo se usan para mandarlos de vuelta a la API).
 * Por ahora los documentos se suben desde la web.
 */
class ReunionRemota(private val context: Context) {

    private val db get() = ConsoraDatabase.get(context)

    /** Próximas y pasadas, ordenadas por fecha de inicio (como la lista local). */
    suspend fun listar(usuarioId: Long, consorcioId: Long?): List<Reunion> {
        val proximas = ApiConsora.get(context, "/api/reuniones/").getJSONArray("reuniones")
        val pasadas = ApiConsora.get(context, "/api/reuniones/?estado=pasadas").getJSONArray("reuniones")
        return (VotacionRemota.objetos(proximas) + VotacionRemota.objetos(pasadas))
            .map { r -> reunion(r, usuarioId, gestiona = false, confirmados = r.optInt("cant_confirmados"), miRespuesta = VotacionRemota.texto(r, "mi_respuesta")) }
            .filter { consorcioId == null || it.consorcioId == consorcioId }
            .sortedBy { it.fechaInicio }
    }

    suspend fun detalle(reunionId: Long, usuarioId: Long): DetalleReunion? = try {
        val d = ApiConsora.get(context, "/api/reuniones/${-reunionId}/")
        val participantes = VotacionRemota.objetos(d.getJSONArray("participantes")).map { p ->
            val u = p.getJSONObject("usuario")
            Participante(
                id = p.getLong("id"),
                usuarioId = -u.getLong("id"),
                nombre = u.getString("nombre"),
                img = null,
                rol = p.getString("rol"),
                esOpcional = p.optBoolean("es_opcional"),
                respuesta = p.getString("respuesta"),
                asistio = if (p.isNull("asistio")) null else p.getBoolean("asistio"),
            )
        }
        val yo = d.optJSONObject("yo")?.let { y ->
            participantes.firstOrNull { it.id == y.getLong("id") }?.copy(usuarioId = usuarioId)
                ?: Participante(y.getLong("id"), usuarioId, "", null, "", y.optBoolean("es_opcional"), y.getString("respuesta"), null)
        }
        DetalleReunion(
            reunion = reunion(d, usuarioId, gestiona = d.optBoolean("gestiona"),
                confirmados = participantes.count { it.respuesta == Reunion.ACEPTA }, miRespuesta = yo?.respuesta),
            participantes = participantes,
            documentos = VotacionRemota.objetos(d.getJSONArray("documentos")).mapNotNull { doc ->
                VotacionRemota.texto(doc, "url")?.let { DocReunion(doc.getLong("id"), it, doc.optString("tipo")) }
            },
            yo = yo,
        )
    } catch (e: ApiConsora.ApiException) {
        avisar(e.message)
        null
    }

    /** Crea la reunión en el servidor; devuelve el id para la app (negativo), 0 si no se supo cuál, o null si falló. */
    suspend fun crear(
        consorcio: String, titulo: String, descripcion: String?, modalidad: String, lugar: String?,
        inicio: LocalDateTime, minutos: Long, meetLink: String?, proveedores: List<String>,
    ): Long? = try {
        val datos = ApiConsora.get(context, "/api/reuniones/")
        val idConsorcio = VotacionRemota.objetos(datos.getJSONArray("mis_consorcios"))
            .firstOrNull { it.getString("nombre").equals(consorcio, ignoreCase = true) }?.getLong("id")
            ?: throw ApiConsora.ApiException(404, "Ese consorcio todavía no está en el servidor.")
        val remotos = VotacionRemota.objetos(datos.getJSONArray("proveedores"))
        val campos = mutableListOf(
            "id_consorcio" to idConsorcio.toString(), "titulo" to titulo, "descripcion" to (descripcion ?: ""),
            "modalidad" to modalidad, "lugar" to (lugar ?: ""), "meet_link" to (meetLink ?: ""),
            "fecha_inicio" to inicio.toString().take(16), "duracion" to minutos.toString(),
        )
        val ids = proveedores.mapNotNull { nombre ->
            remotos.firstOrNull { it.getString("nombre").equals(nombre, ignoreCase = true) }?.getLong("id")
        }
        if (ids.isNotEmpty()) {
            campos += "invitar_proveedor" to "1"
            ids.forEach { campos += "proveedores" to it.toString() }
        }
        val r = ApiConsora.postForm(context, "/api/reuniones/", campos)
        ApiConsora.idDeDestino(r)?.let { -it } ?: 0L
    } catch (e: ApiConsora.ApiException) {
        avisar(e.message)
        null
    }

    suspend fun responder(reunionId: Long, acepta: Boolean) =
        accion(reunionId, "accion" to "responder", "respuesta" to if (acepta) Reunion.ACEPTA else Reunion.RECHAZA)

    suspend fun cancelarInvitacion(reunionId: Long, participanteId: Long) =
        accion(reunionId, "accion" to "cancelar_invitacion", "id_participante" to participanteId.toString())

    suspend fun guardarLink(reunionId: Long, link: String?, codigo: String?) =
        accion(reunionId, "accion" to "guardar_link", "meet_link" to (link ?: ""), "meet_codigo" to (codigo ?: ""))

    suspend fun guardarAsistencia(reunionId: Long, presentes: Set<Long>) =
        accion(reunionId, *(listOf("accion" to "asistencia") + presentes.map { "presentes" to it.toString() }).toTypedArray())

    suspend fun cancelar(reunionId: Long) = accion(reunionId, "accion" to "cancelar")
    suspend fun eliminar(reunionId: Long) = accion(reunionId, "accion" to "eliminar")

    /** Invita a un proveedor (se busca por nombre entre los que el servidor ofrece para esta reunión). */
    suspend fun invitar(reunionId: Long, proveedor: String): Boolean = try {
        val disponibles = VotacionRemota.objetos(ApiConsora.get(context, "/api/reuniones/${-reunionId}/").getJSONArray("proveedores"))
        val id = disponibles.firstOrNull { it.getString("nombre").equals(proveedor, ignoreCase = true) }?.getLong("id")
            ?: throw ApiConsora.ApiException(404, "Ese proveedor no está disponible en el servidor.")
        accion(reunionId, "accion" to "invitar", "id_proveedor" to id.toString())
    } catch (e: ApiConsora.ApiException) {
        avisar(e.message)
        false
    }

    private suspend fun accion(reunionId: Long, vararg campos: Pair<String, String>): Boolean = try {
        ApiConsora.postForm(context, "/api/reuniones/${-reunionId}/", campos.toList())
        true
    } catch (e: ApiConsora.ApiException) {
        avisar(e.message)
        false
    }

    private suspend fun reunion(r: JSONObject, usuarioId: Long, gestiona: Boolean, confirmados: Int, miRespuesta: String?): Reunion {
        val c = r.getJSONObject("consorcio")
        // La API manda el estado ya calculado; la app solo guarda «programada» o «cancelada» y calcula el resto por la hora
        val estado = if (r.optString("estado") == Reunion.CANCELADA) Reunion.CANCELADA else Reunion.PROGRAMADA
        // Quien gestiona la reunión (organizador o administrador del consorcio) se marca con el id local del usuario
        val gestor = if (gestiona) usuarioId else 0L
        return Reunion(
            id = -r.getLong("id"),
            consorcioId = idConsorcioLocal(c.getString("nombre")) ?: -c.getLong("id"),
            consorcio = c.getString("nombre"),
            organizadorId = gestor,
            organizador = r.optString("organizador"),
            representanteId = gestor,
            titulo = r.getString("titulo"),
            descripcion = VotacionRemota.texto(r, "descripcion"),
            modalidad = r.getString("modalidad"),
            lugar = VotacionRemota.texto(r, "lugar"),
            fechaInicio = VotacionRemota.fecha(r.getString("fecha_inicio")),
            fechaFin = VotacionRemota.fecha(r.getString("fecha_fin")),
            meetLink = VotacionRemota.texto(r, "meet_link"),
            meetCodigo = VotacionRemota.texto(r, "meet_codigo"),
            estado = estado,
            confirmados = confirmados,
            miRespuesta = miRespuesta,
        )
    }

    private suspend fun idConsorcioLocal(nombre: String): Long? = withContext(Dispatchers.IO) {
        db.readableDatabase.rawQuery("SELECT id_consorcio FROM consorcio WHERE name_consorcio = ? COLLATE NOCASE", arrayOf(nombre))
            .use { if (it.moveToFirst()) it.getLong(0) else null }
    }

    private suspend fun avisar(mensaje: String?) = withContext(Dispatchers.Main) {
        Toast.makeText(context, mensaje ?: "No se pudo completar la acción.", Toast.LENGTH_LONG).show()
    }
}
