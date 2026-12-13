package com.example.consora_mobile.data

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.time.LocalDate

/**
 * Espacios comunes y reservas en el servidor (la misma base que la web).
 * En la app, los espacios y reservas del servidor llevan el id negativo.
 * El propietario usa /api/reservas/; el administrador o asistente, /api/espacios/.
 */
class ReservaRemota(private val context: Context) {

    private suspend fun srv(idConsorcio: Long) = IdsServidor.consorcioServidor(context, idConsorcio)

    /** [paraReservar]: vista del propietario (solo los activos); si no, la del administrador (todos). */
    suspend fun espacios(idConsorcio: Long, paraReservar: Boolean): List<EspacioComun> {
        val r = if (paraReservar) ApiConsora.get(context, "/api/reservas/?consorcio=${srv(idConsorcio)}")
            else ApiConsora.get(context, "/api/espacios/?consorcio=${srv(idConsorcio)}")
        return VotacionRemota.objetos(r.getJSONArray("espacios")).map { e ->
            EspacioComun(
                id = -e.getLong("id"), idConsorcio = idConsorcio, nombre = e.getString("nombre"), tipo = e.getString("tipo"),
                descripcion = VotacionRemota.texto(e, "descripcion"), capacidad = e.optInt("capacidad"),
                maxInvitados = e.optInt("max_invitados"), duracion = e.optInt("duracion", 1), desde = e.optInt("desde"),
                hasta = e.optInt("hasta"), costo = if (e.isNull("costo")) null else e.optDouble("costo"),
                normas = e.optJSONArray("normas")?.let { a -> (0 until a.length()).map { a.getString(it) } }.orEmpty(),
                maxReservas = e.optInt("max_reservas", 2), activo = e.optBoolean("activo", true), proximas = e.optInt("proximas"),
            )
        }
    }

    suspend fun turnos(espacio: EspacioComun, fecha: LocalDate): List<TurnoEspacio> {
        val r = ApiConsora.get(context, "/api/reservas/?consorcio=${srv(espacio.idConsorcio)}&espacio=${-espacio.id}&fecha=$fecha")
        return VotacionRemota.objetos(r.getJSONArray("turnos")).map { t ->
            val estado = when (t.getString("estado")) {
                "mia" -> TurnoEspacio.Estado.MIA
                "ocupado" -> TurnoEspacio.Estado.OCUPADO
                "pasado" -> TurnoEspacio.Estado.PASADO
                else -> TurnoEspacio.Estado.LIBRE
            }
            TurnoEspacio(t.getInt("desde"), t.getInt("hasta"), estado)
        }
    }

    /** Del propietario ([idUsuario] no nulo) o todas las del consorcio (administrador), opcionalmente de un espacio. */
    suspend fun proximas(idConsorcio: Long, idUsuario: Long?, idEspacio: Long?): List<ReservaEspacio> {
        val lista: JSONArray = if (idUsuario != null) {
            ApiConsora.get(context, "/api/reservas/?consorcio=${srv(idConsorcio)}").getJSONArray("mis_reservas")
        } else {
            val filtro = idEspacio?.let { "&espacio=${-it}" } ?: ""
            ApiConsora.get(context, "/api/espacios/?consorcio=${srv(idConsorcio)}$filtro").getJSONArray("reservas")
        }
        return VotacionRemota.objetos(lista).map { r ->
            val u = r.optJSONObject("usuario")
            ReservaEspacio(
                id = -r.getLong("id"), idEspacio = -r.getLong("espacio"), espacio = r.getString("espacio_nombre"), tipo = r.getString("tipo"),
                fecha = LocalDate.parse(r.getString("fecha").take(10)), desde = r.getInt("desde"), hasta = r.getInt("hasta"),
                invitados = r.optInt("invitados"), costo = if (r.isNull("costo")) null else r.optDouble("costo"),
                unidad = VotacionRemota.texto(r, "unidad"),
                idUsuario = idUsuario ?: u?.let { IdsServidor.usuarioPorNombre(context, it.getString("nombre")) } ?: 0L,
                usuario = u?.getString("nombre") ?: "", imgUsuario = null,
            )
        }
    }

    /** Devuelve null si se reservó, o el motivo por el que no se pudo. */
    suspend fun reservar(espacio: EspacioComun, fecha: LocalDate, desde: Int, invitados: Int): String? = try {
        ApiConsora.post(context, "/api/reservas/", JSONObject()
            .put("consorcio", srv(espacio.idConsorcio)).put("espacio", -espacio.id)
            .put("fecha", fecha.toString()).put("desde", desde).put("invitados", invitados))
        null
    } catch (e: ApiConsora.ApiException) {
        e.message ?: "No se pudo reservar."
    }

    suspend fun cancelar(idReserva: Long): Boolean = try {
        ApiConsora.post(context, "/api/reservas/${-idReserva}/cancelar/", JSONObject())
        true
    } catch (e: ApiConsora.ApiException) {
        IdsServidor.avisar(context, e.message)
        false
    }

    /** Crea o edita el espacio; devuelve su id para la app (negativo) o null si se rechazó. */
    suspend fun guardar(e: EspacioComun): Long? = try {
        val datos = JSONObject()
            .put("consorcio", srv(e.idConsorcio)).put("nombre", e.nombre).put("tipo", e.tipo).put("descripcion", e.descripcion ?: "")
            .put("capacidad", e.capacidad).put("max_invitados", e.maxInvitados).put("duracion", e.duracion)
            .put("desde", e.desde).put("hasta", e.hasta).put("costo", e.costo?.toString() ?: "")
            .put("normas", e.normas.joinToString("\n")).put("max_reservas", e.maxReservas).put("activo", e.activo)
        if (e.id < 0) datos.put("id", -e.id)
        -ApiConsora.post(context, "/api/espacios/", datos).getJSONObject("espacio").getLong("id")
    } catch (err: ApiConsora.ApiException) {
        IdsServidor.avisar(context, err.message)
        null
    }

    /** pausar / activar / eliminar. Devuelve null si salió bien, o el motivo. */
    suspend fun accion(idEspacio: Long, accion: String): String? = try {
        ApiConsora.post(context, "/api/espacios/${-idEspacio}/", JSONObject().put("accion", accion))
        null
    } catch (e: ApiConsora.ApiException) {
        e.message ?: "No se pudo completar la acción."
    }
}
