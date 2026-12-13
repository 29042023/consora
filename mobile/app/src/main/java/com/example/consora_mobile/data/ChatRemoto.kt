package com.example.consora_mobile.data

import android.content.Context
import android.widget.Toast
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.time.LocalDateTime

/**
 * Chats leídos y enviados en el servidor (la misma base que la web).
 *
 * En la app, un chat del servidor lleva el id negativo (-id del servidor) para no chocar con la base local.
 * Los mensajes propios se marcan con el id local del usuario; los ajenos, con -1.
 * Por ahora se mandan solo textos: los adjuntos todavía se suben desde la web.
 */
class ChatRemoto(private val context: Context) {

    private val db get() = ConsoraDatabase.get(context)

    suspend fun listar(): List<ChatResumen> =
        VotacionRemota.objetos(ApiConsora.get(context, "/api/chats/").getJSONArray("chats")).map { c ->
            val otro = c.optJSONObject("otro")
            val ultimo = c.optJSONObject("ultimo")
            ChatResumen(
                id = -c.getLong("id"),
                otroNombre = otro?.getString("nombre") ?: "",
                otroSubtitulo = otro?.optString("rol") ?: "",
                otroImg = null,
                ultimoMensaje = ultimo?.optString("texto"),
                ultimoEnviadoEn = ultimo?.let { VotacionRemota.texto(it, "enviado_en")?.let(VotacionRemota::fecha) },
                ultimoEsMio = ultimo?.optBoolean("mio") ?: false,
            )
        }

    /** Nombre de la otra persona del chat (para buscarla en la base local y abrir su perfil). */
    suspend fun nombreDelOtro(chatId: Long): String? = try {
        ApiConsora.get(context, "/api/chats/${-chatId}/").optJSONObject("otro")?.getString("nombre")
    } catch (e: ApiConsora.ApiException) {
        null
    }

    suspend fun mensajes(chatId: Long, miId: Long): List<Mensaje> = try {
        VotacionRemota.objetos(ApiConsora.get(context, "/api/chats/${-chatId}/").getJSONArray("mensajes")).map { m ->
            val autor = if (m.optBoolean("mio")) miId else -1L
            Mensaje(
                id = m.getLong("id"),
                usuarioId = autor,
                texto = m.optString("texto"),
                enviadoEn = VotacionRemota.fecha(m.getString("enviado_en")),
                archivo = VotacionRemota.texto(m, "archivo"),
                nombreArchivo = VotacionRemota.texto(m, "nombre_archivo"),
                invitacion = m.optJSONObject("invitacion")?.let { invitacion(it, miId) },
                invitacionReunion = m.optJSONObject("invitacion_reunion")?.let { invitacionReunion(it, miId) },
            )
        }
    } catch (e: ApiConsora.ApiException) {
        avisar(e.message)
        emptyList()
    }

    /** Manda un texto; devuelve el mensaje para mostrarlo, o null si el servidor lo rechazó. */
    suspend fun enviar(chatId: Long, miId: Long, texto: String): Mensaje? = try {
        ApiConsora.postForm(context, "/api/chats/${-chatId}/", listOf("chat_id" to (-chatId).toString(), "mensaje" to texto))
        Mensaje(0L, miId, texto, LocalDateTime.now().format(ChatFormato.FECHA_HORA))
    } catch (e: ApiConsora.ApiException) {
        avisar(e.message)
        null
    }

    /** Abre (o crea) en el servidor el chat con la persona de ese mail; devuelve el id para la app o null. */
    suspend fun abrirCon(mail: String): Long? = try {
        -ApiConsora.post(context, "/api/chats/con/", JSONObject().put("mail", mail)).getLong("id")
    } catch (e: ApiConsora.ApiException) {
        avisar(e.message)
        null
    }

    /** El proveedor acepta (sin PDF) o rechaza una invitación a cotizar. */
    suspend fun responderInvitacion(invitacionId: Long, acepta: Boolean): Boolean =
        responder("/api/invitaciones/votacion/$invitacionId/", acepta)

    suspend fun responderReunion(participanteId: Long, acepta: Boolean): Boolean =
        responder("/api/invitaciones/reunion/$participanteId/", acepta)

    private suspend fun responder(ruta: String, acepta: Boolean): Boolean = try {
        ApiConsora.postForm(context, ruta, listOf("respuesta" to if (acepta) "aceptar" else "rechazar"))
        true
    } catch (e: ApiConsora.ApiException) {
        avisar(e.message)
        false
    }

    private fun invitacion(i: JSONObject, miId: Long): InvitacionChat {
        val v = i.getJSONObject("votacion")
        return InvitacionChat(
            id = i.getLong("id"),
            votacionId = -v.getLong("id"),
            proveedorId = if (i.optBoolean("para_mi")) miId else -1L,
            consorcio = v.getJSONObject("consorcio").getString("nombre"),
            fechaLimite = VotacionRemota.fecha(v.getString("fecha_limite")),
            aceptacion = if (i.isNull("aceptacion")) null else i.getBoolean("aceptacion"),
            contratado = i.optBoolean("contratado"),
        )
    }

    private fun invitacionReunion(p: JSONObject, miId: Long): InvitacionReunionChat {
        val r = p.getJSONObject("reunion")
        return InvitacionReunionChat(
            id = p.getLong("id"),
            reunionId = -r.getLong("id"),
            usuarioId = if (p.optBoolean("para_mi")) miId else -1L,
            titulo = r.getString("titulo"),
            consorcio = r.getJSONObject("consorcio").getString("nombre"),
            fechaInicio = VotacionRemota.fecha(r.getString("fecha_inicio")),
            fechaFin = VotacionRemota.fecha(r.getString("fecha_fin")),
            estado = r.getString("estado"),
            modalidad = r.getString("modalidad"),
            lugar = VotacionRemota.texto(r, "lugar"),
            respuesta = p.getString("respuesta"),
        )
    }

    /** Id local de un usuario por su nombre (null si no está en la base del teléfono). */
    suspend fun idLocal(nombre: String): Long? = withContext(Dispatchers.IO) {
        db.readableDatabase.rawQuery("SELECT id_user FROM user WHERE name_surname = ? COLLATE NOCASE", arrayOf(nombre))
            .use { if (it.moveToFirst()) it.getLong(0) else null }
    }

    private suspend fun avisar(mensaje: String?) = withContext(Dispatchers.Main) {
        Toast.makeText(context, mensaje ?: "No se pudo completar la acción.", Toast.LENGTH_LONG).show()
    }
}
