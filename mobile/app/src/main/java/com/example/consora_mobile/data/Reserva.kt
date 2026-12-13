package com.example.consora_mobile.data

import android.content.ContentValues
import android.content.Context
import android.database.Cursor
import android.database.sqlite.SQLiteDatabase
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.LocalTime

/** Espacio o actividad reservable de un consorcio (lo da de alta el administrador). */
data class EspacioComun(
    val id: Long = 0,
    val idConsorcio: Long,
    val nombre: String,
    val tipo: String,
    val descripcion: String?,
    val capacidad: Int,
    val maxInvitados: Int,
    val duracion: Int,
    val desde: Int,
    val hasta: Int,
    val costo: Double?,
    val normas: List<String>,
    val maxReservas: Int,
    val activo: Boolean,
    /** Reservas próximas (lo usa la pantalla del administrador). */
    val proximas: Int = 0,
) {
    /** Horas de inicio de los turnos del día. */
    val turnos: List<Int> get() = if (desde + duracion > hasta) emptyList() else (desde..(hasta - duracion) step duracion).toList()

    companion object {
        val TIPOS = listOf(
            "pileta" to "Pileta", "sum" to "SUM", "parrilla" to "Parrilla", "gimnasio" to "Gimnasio",
            "laundry" to "Laundry", "cowork" to "Cowork", "cancha" to "Cancha", "otro" to "Otro",
        )
    }
}

data class ReservaEspacio(
    val id: Long,
    val idEspacio: Long,
    val espacio: String,
    val tipo: String,
    val fecha: LocalDate,
    val desde: Int,
    val hasta: Int,
    val invitados: Int,
    val costo: Double?,
    val unidad: String?,
    val idUsuario: Long,
    val usuario: String,
    val imgUsuario: String?,
)

data class TurnoEspacio(val desde: Int, val hasta: Int, val estado: Estado) {
    enum class Estado { LIBRE, OCUPADO, MIA, PASADO }
}

/** Tablas, datos de ejemplo y consultas de las reservas (las mismas tablas que en la web). */
class ReservaRepository(private val context: Context) {

    private val db get() = ConsoraDatabase.get(context)

    // ---- Con sesión en el servidor, los espacios y reservas salen de la API (id negativo = dato del servidor) ----

    private val remota by lazy { ReservaRemota(context) }
    private val conServidor get() = ApiConsora.conSesion(context)

    /** [soloActivos]: la vista del vecino para reservar; si no, la del administrador. */
    suspend fun espacios(idConsorcio: Long, soloActivos: Boolean): List<EspacioComun> {
        if (conServidor) try {
            return remota.espacios(idConsorcio, paraReservar = soloActivos)
        } catch (e: ApiConsora.ApiException) {
            // Sin conexión: se usa la base local
        }
        return espaciosLocal(idConsorcio, soloActivos)
    }

    suspend fun turnos(espacio: EspacioComun, fecha: LocalDate, idUsuario: Long): List<TurnoEspacio> =
        if (espacio.id < 0) remota.turnos(espacio, fecha) else turnosLocal(espacio, fecha, idUsuario)

    /** Devuelve null si se reservó, o el motivo por el que no se pudo. */
    suspend fun reservar(espacio: EspacioComun, idUsuario: Long, fecha: LocalDate, desde: Int, invitados: Int): String? =
        if (espacio.id < 0) remota.reservar(espacio, fecha, desde, invitados) else reservarLocal(espacio, idUsuario, fecha, desde, invitados)

    suspend fun proximas(idConsorcio: Long, idUsuario: Long? = null, idEspacio: Long? = null): List<ReservaEspacio> {
        if (conServidor && (idEspacio == null || idEspacio < 0)) try {
            return remota.proximas(idConsorcio, idUsuario, idEspacio)
        } catch (e: ApiConsora.ApiException) {
            // Sin conexión: se usa la base local
        }
        return proximasLocal(idConsorcio, idUsuario, idEspacio)
    }

    suspend fun cancelar(idReserva: Long, porUsuario: Long) {
        if (idReserva < 0) remota.cancelar(idReserva) else cancelarLocal(idReserva, porUsuario)
    }

    /** Crea o edita el espacio (en el servidor si hay sesión). Devuelve su id, o null si se rechazó. */
    suspend fun guardar(e: EspacioComun): Long? =
        if (e.id < 0 || (e.id == 0L && conServidor)) remota.guardar(e) else guardarLocal(e)

    /** Devuelve null si salió bien, o el motivo por el que no se pudo. */
    suspend fun cambiarActivo(idEspacio: Long, activo: Boolean): String? {
        if (idEspacio < 0) return remota.accion(idEspacio, if (activo) "activar" else "pausar")
        cambiarActivoLocal(idEspacio, activo)
        return null
    }

    /** Elimina el espacio si no tiene reservas próximas. Devuelve null si se eliminó, o el motivo. */
    suspend fun eliminar(e: EspacioComun): String? =
        if (e.id < 0) remota.accion(e.id, "eliminar") else eliminarLocal(e)

    private suspend fun espaciosLocal(idConsorcio: Long, soloActivos: Boolean): List<EspacioComun> = withContext(Dispatchers.IO) {
        db.readableDatabase.rawQuery(
            """SELECT e.*, (SELECT COUNT(*) FROM reserva r WHERE r.id_espacio = e.id_espacio AND $SQL_ACTIVA) AS proximas
               FROM espacio_comun e WHERE e.id_consorcio = ? ${if (soloActivos) "AND e.activo = 1" else ""}
               ORDER BY e.id_espacio""",
            arrayOf(hoy(), hoy(), horaActual(), idConsorcio.toString()),
        ).use { c -> buildList { while (c.moveToNext()) add(espacio(c)) } }
    }

    private suspend fun turnosLocal(espacio: EspacioComun, fecha: LocalDate, idUsuario: Long): List<TurnoEspacio> = withContext(Dispatchers.IO) {
        val tomadas = db.readableDatabase.rawQuery(
            "SELECT hora_desde, id_user FROM reserva WHERE id_espacio = ? AND fecha = ? AND estado = 'confirmada'",
            arrayOf(espacio.id.toString(), fecha.toString()),
        ).use { c -> buildMap { while (c.moveToNext()) put(c.getInt(0), c.getLong(1)) } }
        val hoy = LocalDate.now()
        val horaActual = LocalTime.now().hour
        espacio.turnos.map { h ->
            val estado = when {
                tomadas[h] == idUsuario -> TurnoEspacio.Estado.MIA
                tomadas.containsKey(h) -> TurnoEspacio.Estado.OCUPADO
                fecha < hoy || (fecha == hoy && h <= horaActual) -> TurnoEspacio.Estado.PASADO
                else -> TurnoEspacio.Estado.LIBRE
            }
            TurnoEspacio(h, h + espacio.duracion, estado)
        }
    }

    /** Reserva un turno. Devuelve null si salió bien, o el motivo por el que no se pudo. */
    private suspend fun reservarLocal(espacio: EspacioComun, idUsuario: Long, fecha: LocalDate, desde: Int, invitados: Int): String? =
        withContext(Dispatchers.IO) {
            val w = db.writableDatabase
            val hoy = LocalDate.now()
            when {
                fecha < hoy || fecha >= hoy.plusDays(DIAS_RESERVABLES) -> return@withContext "Se puede reservar desde hoy y hasta ${DIAS_RESERVABLES - 1} días adelante."
                desde !in espacio.turnos -> return@withContext "Ese horario no es un turno del espacio."
                fecha == hoy && desde <= LocalTime.now().hour -> return@withContext "Ese turno ya pasó."
                invitados !in 0..espacio.maxInvitados -> return@withContext "Podés llevar hasta ${espacio.maxInvitados} invitados."
            }
            w.beginTransaction()
            try {
                val tomado = w.rawQuery(
                    "SELECT 1 FROM reserva WHERE id_espacio = ? AND fecha = ? AND hora_desde = ? AND estado = 'confirmada'",
                    arrayOf(espacio.id.toString(), fecha.toString(), desde.toString()),
                ).use { it.moveToFirst() }
                if (tomado) return@withContext "Ese turno ya está reservado. Elegí otro."
                val activas = w.rawQuery(
                    "SELECT COUNT(*) FROM reserva r WHERE r.id_espacio = ? AND r.id_user = ? AND $SQL_ACTIVA",
                    arrayOf(espacio.id.toString(), idUsuario.toString(), hoy(), hoy(), horaActual()),
                ).use { it.moveToFirst(); it.getInt(0) }
                if (activas >= espacio.maxReservas) {
                    return@withContext "Ya tenés ${espacio.maxReservas} reservas activas de ${espacio.nombre}. Cancelá una o esperá a que pase."
                }
                val unidad = w.rawQuery(
                    "SELECT unidad FROM propietario_consorcio WHERE id_user = ? AND id_consorcio = ?",
                    arrayOf(idUsuario.toString(), espacio.idConsorcio.toString()),
                ).use { if (it.moveToFirst() && !it.isNull(0)) it.getString(0) else null }
                insertarReserva(w, espacio.id, idUsuario, unidad, fecha, desde, desde + espacio.duracion, invitados, espacio.costo)
                w.setTransactionSuccessful()
                null
            } finally {
                w.endTransaction()
            }
        }

    /** Próximas reservas confirmadas: las de un usuario, o todas las de un consorcio (administrador). */
    private suspend fun proximasLocal(idConsorcio: Long, idUsuario: Long?, idEspacio: Long?): List<ReservaEspacio> =
        withContext(Dispatchers.IO) {
            val filtros = mutableListOf("e.id_consorcio = ?")
            val args = mutableListOf(hoy(), hoy(), horaActual(), idConsorcio.toString())
            if (idUsuario != null) { filtros += "r.id_user = ?"; args += idUsuario.toString() }
            if (idEspacio != null) { filtros += "r.id_espacio = ?"; args += idEspacio.toString() }
            db.readableDatabase.rawQuery(
                """SELECT r.id_reserva, r.id_espacio, e.nombre, e.tipo, r.fecha, r.hora_desde, r.hora_hasta, r.invitados,
                          r.costo, r.unidad, u.id_user, u.name_surname, u.img
                   FROM reserva r JOIN espacio_comun e ON e.id_espacio = r.id_espacio JOIN user u ON u.id_user = r.id_user
                   WHERE $SQL_ACTIVA AND ${filtros.joinToString(" AND ")}
                   ORDER BY r.fecha, r.hora_desde""",
                args.toTypedArray(),
            ).use { c ->
                buildList {
                    while (c.moveToNext()) add(
                        ReservaEspacio(
                            c.getLong(0), c.getLong(1), c.getString(2), c.getString(3), LocalDate.parse(c.getString(4)),
                            c.getInt(5), c.getInt(6), c.getInt(7), if (c.isNull(8)) null else c.getDouble(8),
                            if (c.isNull(9)) null else c.getString(9), c.getLong(10), c.getString(11),
                            if (c.isNull(12)) null else c.getString(12),
                        )
                    )
                }
            }
        }

    private suspend fun cancelarLocal(idReserva: Long, porUsuario: Long) = withContext(Dispatchers.IO) {
        db.writableDatabase.update("reserva", ContentValues().apply {
            put("estado", "cancelada")
            put("cancelada_en", LocalDateTime.now().withNano(0).toString().replace('T', ' '))
            put("cancelada_por", porUsuario)
        }, "id_reserva = ?", arrayOf(idReserva.toString()))
    }

    private suspend fun guardarLocal(e: EspacioComun): Long = withContext(Dispatchers.IO) {
        val valores = valores(e)
        if (e.id == 0L) {
            valores.put("creado_en", LocalDateTime.now().withNano(0).toString().replace('T', ' '))
            db.writableDatabase.insertOrThrow("espacio_comun", null, valores)
        } else {
            db.writableDatabase.update("espacio_comun", valores, "id_espacio = ?", arrayOf(e.id.toString()))
            e.id
        }
    }

    private suspend fun cambiarActivoLocal(idEspacio: Long, activo: Boolean) = withContext(Dispatchers.IO) {
        db.writableDatabase.update("espacio_comun", ContentValues().apply { put("activo", if (activo) 1 else 0) },
            "id_espacio = ?", arrayOf(idEspacio.toString()))
    }

    private suspend fun eliminarLocal(e: EspacioComun): String? = withContext(Dispatchers.IO) {
        if (e.proximas > 0) return@withContext "${e.nombre} tiene ${e.proximas} reservas próximas. Cancelalas o pausá el espacio."
        db.writableDatabase.delete("espacio_comun", "id_espacio = ?", arrayOf(e.id.toString()))
        null
    }

    private fun espacio(c: Cursor) = EspacioComun(
        id = c.getLong(c.getColumnIndexOrThrow("id_espacio")),
        idConsorcio = c.getLong(c.getColumnIndexOrThrow("id_consorcio")),
        nombre = c.getString(c.getColumnIndexOrThrow("nombre")),
        tipo = c.getString(c.getColumnIndexOrThrow("tipo")),
        descripcion = c.getString(c.getColumnIndexOrThrow("descripcion")),
        capacidad = c.getInt(c.getColumnIndexOrThrow("capacidad")),
        maxInvitados = c.getInt(c.getColumnIndexOrThrow("max_invitados")),
        duracion = c.getInt(c.getColumnIndexOrThrow("duracion_turno")),
        desde = c.getInt(c.getColumnIndexOrThrow("hora_desde")),
        hasta = c.getInt(c.getColumnIndexOrThrow("hora_hasta")),
        costo = c.getColumnIndexOrThrow("costo").let { if (c.isNull(it)) null else c.getDouble(it) },
        normas = (c.getString(c.getColumnIndexOrThrow("normas")) ?: "").lines().map { it.trim() }.filter { it.isNotEmpty() },
        maxReservas = c.getInt(c.getColumnIndexOrThrow("max_reservas_activas")),
        activo = c.getInt(c.getColumnIndexOrThrow("activo")) == 1,
        proximas = c.getColumnIndex("proximas").let { if (it < 0) 0 else c.getInt(it) },
    )

    companion object {
        const val DIAS_RESERVABLES = 14L

        /** Reserva confirmada que todavía no terminó. Usa 3 parámetros: hoy, hoy y la hora actual. */
        private const val SQL_ACTIVA =
            "r.estado = 'confirmada' AND (r.fecha > ? OR (r.fecha = ? AND r.hora_hasta > ?))"

        private fun hoy() = LocalDate.now().toString()
        private fun horaActual() = LocalTime.now().hour.toString()

        val SQL_TABLAS = listOf(
            """CREATE TABLE espacio_comun (
                id_espacio INTEGER PRIMARY KEY AUTOINCREMENT,
                id_consorcio INTEGER NOT NULL REFERENCES consorcio(id_consorcio) ON DELETE CASCADE,
                nombre TEXT NOT NULL,
                tipo TEXT NOT NULL DEFAULT 'otro',
                descripcion TEXT,
                capacidad INTEGER NOT NULL DEFAULT 10,
                max_invitados INTEGER NOT NULL DEFAULT 0,
                duracion_turno INTEGER NOT NULL DEFAULT 1,
                hora_desde INTEGER NOT NULL DEFAULT 8,
                hora_hasta INTEGER NOT NULL DEFAULT 22,
                costo REAL,
                normas TEXT,
                max_reservas_activas INTEGER NOT NULL DEFAULT 2,
                activo INTEGER NOT NULL DEFAULT 1,
                creado_en TEXT NOT NULL
            )""",
            """CREATE TABLE reserva (
                id_reserva INTEGER PRIMARY KEY AUTOINCREMENT,
                id_espacio INTEGER NOT NULL REFERENCES espacio_comun(id_espacio) ON DELETE CASCADE,
                id_user INTEGER NOT NULL REFERENCES user(id_user) ON DELETE CASCADE,
                unidad TEXT,
                fecha TEXT NOT NULL,
                hora_desde INTEGER NOT NULL,
                hora_hasta INTEGER NOT NULL,
                invitados INTEGER NOT NULL DEFAULT 0,
                costo REAL,
                estado TEXT NOT NULL DEFAULT 'confirmada' CHECK (estado IN ('confirmada', 'cancelada')),
                creada_en TEXT NOT NULL,
                cancelada_en TEXT,
                cancelada_por INTEGER REFERENCES user(id_user) ON DELETE SET NULL
            )""",
            "CREATE INDEX idx_reserva_espacio_fecha ON reserva(id_espacio, fecha)",
        )

        private fun valores(e: EspacioComun) = ContentValues().apply {
            put("id_consorcio", e.idConsorcio)
            put("nombre", e.nombre)
            put("tipo", e.tipo)
            put("descripcion", e.descripcion)
            put("capacidad", e.capacidad)
            put("max_invitados", e.maxInvitados)
            put("duracion_turno", e.duracion)
            put("hora_desde", e.desde)
            put("hora_hasta", e.hasta)
            if (e.costo == null) putNull("costo") else put("costo", e.costo)
            put("normas", e.normas.joinToString("\n").ifBlank { null })
            put("max_reservas_activas", e.maxReservas)
            put("activo", if (e.activo) 1 else 0)
        }

        private fun insertarReserva(
            w: SQLiteDatabase, espacio: Long, usuario: Long, unidad: String?, fecha: LocalDate, desde: Int, hasta: Int,
            invitados: Int, costo: Double?,
        ) = w.insertOrThrow("reserva", null, ContentValues().apply {
            put("id_espacio", espacio)
            put("id_user", usuario)
            put("unidad", unidad)
            put("fecha", fecha.toString())
            put("hora_desde", desde)
            put("hora_hasta", hasta)
            put("invitados", invitados)
            if (costo == null) putNull("costo") else put("costo", costo)
            put("creada_en", LocalDateTime.now().withNano(0).toString().replace('T', ' '))
        })

        /** Espacios y reservas de ejemplo, los mismos que carga el seed de la web. */
        fun cargarEjemplo(w: SQLiteDatabase) {
            fun id(sql: String, arg: String) = w.rawQuery(sql, arrayOf(arg)).use { if (it.moveToFirst()) it.getLong(0) else null }
            val ejemplo = listOf(
                EspacioComun(0, 0, "Pileta", "pileta", "Pileta descubierta en la terraza, con solárium y reposeras.", 12, 2, 2, 10, 20, null,
                    listOf("Ducharse antes de ingresar", "Menores de 12 años con un adulto", "Sin vidrio ni comida en el borde"), 2, true),
                EspacioComun(0, 0, "SUM", "sum", "Salón de usos múltiples con cocina, mesas para 40 personas y TV.", 40, 30, 4, 10, 22, 15000.0,
                    listOf("Dejar el salón limpio y ordenado", "Música a volumen moderado después de las 22 h"), 2, true),
                EspacioComun(0, 0, "Parrilla", "parrilla", "Quincho con parrilla, mesada y mesa para 12 personas.", 12, 10, 4, 12, 24, 8000.0,
                    listOf("Traer carbón y elementos de limpieza", "Apagar las brasas al terminar", "Retirar la basura"), 2, true),
                EspacioComun(0, 0, "Gimnasio", "gimnasio", "Cintas, bicicletas fijas y zona de pesas.", 6, 0, 1, 7, 23, null,
                    listOf("Usar toalla", "Devolver las pesas a su lugar"), 2, true),
                EspacioComun(0, 0, "Laundry", "laundry", "2 lavarropas y 2 secarropas industriales.", 2, 0, 1, 8, 22, null,
                    listOf("Retirar la ropa al terminar el turno", "Limpiar el filtro del secarropas"), 2, true),
            )
            val creados = mutableMapOf<Pair<String, String>, EspacioComun>()
            mapOf(
                "Edificio Norte" to listOf("Pileta", "SUM", "Parrilla", "Gimnasio", "Laundry"),
                "Edificio San Martín" to listOf("SUM", "Parrilla", "Laundry"),
            ).forEach { (edificio, nombres) ->
                val consorcio = id("SELECT id_consorcio FROM consorcio WHERE name_consorcio = ?", edificio) ?: return@forEach
                ejemplo.filter { it.nombre in nombres }.forEach { e ->
                    val nuevo = e.copy(idConsorcio = consorcio)
                    val idEspacio = w.insertOrThrow("espacio_comun", null, valores(nuevo).apply {
                        put("creado_en", LocalDateTime.now().withNano(0).toString().replace('T', ' '))
                    })
                    creados[edificio to e.nombre] = nuevo.copy(id = idEspacio)
                }
            }
            val hoy = LocalDate.now()
            class Ej(val mail: String, val edificio: String, val espacio: String, val dias: Long, val desde: Int, val invitados: Int)
            listOf(
                Ej("ana.fernandez@mail.com", "Edificio Norte", "SUM", 4, 18, 20),
                Ej("ana.fernandez@mail.com", "Edificio Norte", "Gimnasio", 1, 8, 0),
                Ej("franco.russo.dev@gmail.com", "Edificio Norte", "Parrilla", 3, 20, 8),
                Ej("franco.russo.dev@gmail.com", "Edificio Norte", "Pileta", 2, 14, 2),
                Ej("carlos.perez@mail.com", "Edificio San Martín", "SUM", 6, 14, 15),
                Ej("carlos.perez@mail.com", "Edificio San Martín", "Laundry", 1, 10, 0),
            ).forEach { r ->
                val e = creados[r.edificio to r.espacio] ?: return@forEach
                val usuario = id("SELECT id_user FROM user WHERE mail = ?", r.mail) ?: return@forEach
                val unidad = w.rawQuery(
                    "SELECT unidad FROM propietario_consorcio WHERE id_user = ? AND id_consorcio = ?",
                    arrayOf(usuario.toString(), e.idConsorcio.toString()),
                ).use { if (it.moveToFirst()) it.getString(0) else null }
                insertarReserva(w, e.id, usuario, unidad, hoy.plusDays(r.dias), r.desde, r.desde + e.duracion, r.invitados, e.costo)
            }
        }
    }
}
