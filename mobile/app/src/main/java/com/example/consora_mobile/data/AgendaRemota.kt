package com.example.consora_mobile.data

import android.content.Context
import android.widget.Toast
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

/**
 * Agenda leída y cargada en el servidor (la misma base que la web).
 * En la app, un evento del servidor lleva el id negativo (-id del servidor).
 */
class AgendaRemota(private val context: Context) {

    private val db get() = ConsoraDatabase.get(context)

    suspend fun proximos(): List<Evento> =
        VotacionRemota.objetos(ApiConsora.get(context, "/api/agenda/").getJSONArray("dias")).flatMap { dia ->
            VotacionRemota.objetos(dia.getJSONArray("eventos")).map { e ->
                Evento(
                    id = -e.getLong("id"),
                    titulo = e.getString("titulo"),
                    descripcion = VotacionRemota.texto(e, "descripcion"),
                    fecha = dia.getString("fecha").take(10),
                    hora = VotacionRemota.texto(e, "hora"),
                    consorcio = VotacionRemota.texto(e, "consorcio"),
                    propio = e.optBoolean("propio"),
                )
            }
        }

    /** Carga el evento en el servidor; devuelve true si se guardó (si no, ya se mostró el motivo). */
    suspend fun insert(idConsorcio: Long?, titulo: String, descripcion: String?, fecha: String, hora: String?): Boolean = try {
        val campos = mutableListOf("titulo" to titulo, "descripcion" to (descripcion ?: ""), "fecha" to fecha, "hora" to (hora ?: ""))
        idConsorcio?.let { campos += "id_consorcio" to idConsorcioServidor(it).toString() }
        ApiConsora.postForm(context, "/api/agenda/", campos)
        true
    } catch (e: ApiConsora.ApiException) {
        avisar(e.message)
        false
    }

    suspend fun delete(idEvento: Long): Boolean = try {
        ApiConsora.postForm(context, "/api/agenda/", listOf("accion" to "eliminar", "id_evento" to (-idEvento).toString()))
        true
    } catch (e: ApiConsora.ApiException) {
        avisar(e.message)
        false
    }

    /** Id del consorcio en el servidor: los negativos ya lo son; los locales se buscan por nombre. */
    private suspend fun idConsorcioServidor(id: Long): Long {
        if (id < 0) return -id
        val nombre = withContext(Dispatchers.IO) {
            db.readableDatabase.rawQuery("SELECT name_consorcio FROM consorcio WHERE id_consorcio = ?", arrayOf(id.toString()))
                .use { if (it.moveToFirst()) it.getString(0) else "" }
        }
        return VotacionRemota.objetos(ApiConsora.get(context, "/api/agenda/").getJSONArray("mis_consorcios"))
            .firstOrNull { it.getString("nombre").equals(nombre, ignoreCase = true) }?.getLong("id")
            ?: throw ApiConsora.ApiException(404, "Ese consorcio todavía no está en el servidor.")
    }

    private suspend fun avisar(mensaje: String?) = withContext(Dispatchers.Main) {
        Toast.makeText(context, mensaje ?: "No se pudo completar la acción.", Toast.LENGTH_LONG).show()
    }
}
