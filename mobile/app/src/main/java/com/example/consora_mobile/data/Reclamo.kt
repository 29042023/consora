package com.example.consora_mobile.data

import android.content.ContentValues
import android.content.Context
import android.database.Cursor
import android.database.sqlite.SQLiteDatabase
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.time.LocalDateTime

/**
 * Qué le pasa al vecino. La prioridad la define este catálogo, no el propietario:
 * alta (rojo) = riesgo para las personas, media (naranja) = algo roto que afecta al edificio,
 * baja (amarillo) = quejas, convivencia, limpieza, mantenimiento y servicios básicos.
 */
data class TipoReclamo(
    val id: Long,
    val codigo: String,
    val nombre: String,
    val categoria: String,
    val descripcion: String,
    val prioridad: String,
)

data class Reclamo(
    val id: Long,
    val idConsorcio: Long,
    val consorcio: String,
    val idUsuario: Long,
    val vecino: String,
    val imgVecino: String?,
    val unidad: String?,
    val codigoTipo: String,
    val tipo: String,
    val prioridad: String,
    val ubicacion: String?,
    val descripcion: String,
    val estado: String,
    val visto: Boolean,
    val respuesta: String?,
    val atendidoPor: String?,
    val creadoEn: LocalDateTime,
) {
    val resuelto get() = estado == RESUELTO

    companion object {
        const val ALTA = "alta"
        const val MEDIA = "media"
        const val BAJA = "baja"
        const val PENDIENTE = "pendiente"
        const val EN_CURSO = "en_curso"
        const val RESUELTO = "resuelto"
        val PRIORIDADES = listOf(ALTA, MEDIA, BAJA)
    }
}

/** Cantidad de reclamos abiertos por prioridad y cuántos no vio todavía el administrador. */
data class ResumenReclamos(val alta: Int, val media: Int, val baja: Int, val nuevos: Int) {
    val total get() = alta + media + baja
    fun de(prioridad: String) = when (prioridad) { Reclamo.ALTA -> alta; Reclamo.MEDIA -> media; else -> baja }
    /** La prioridad más alta que tiene algo abierto (para el color de la campana). */
    val nivel get() = Reclamo.PRIORIDADES.firstOrNull { de(it) > 0 }
}

class ReclamoRepository(private val context: Context) {

    private val db get() = ConsoraDatabase.get(context)

    private suspend fun tiposLocal(): List<TipoReclamo> = withContext(Dispatchers.IO) {
        db.readableDatabase.rawQuery(
            "SELECT id_tipo_reclamo, codigo, nombre, categoria, descripcion, prioridad FROM tipo_reclamo WHERE activo = 1 ORDER BY orden",
            null,
        ).use { c ->
            buildList { while (c.moveToNext()) add(TipoReclamo(c.getLong(0), c.getString(1), c.getString(2), c.getString(3), c.getString(4) ?: "", c.getString(5))) }
        }
    }

    private suspend fun crearLocal(usuario: Usuario, idConsorcio: Long, tipo: TipoReclamo, ubicacion: String, descripcion: String): String =
        withContext(Dispatchers.IO) {
            val w = db.writableDatabase
            val unidad = w.rawQuery(
                "SELECT unidad FROM propietario_consorcio WHERE id_user = ? AND id_consorcio = ?",
                arrayOf(usuario.id.toString(), idConsorcio.toString()),
            ).use { if (it.moveToFirst()) it.getString(0) else null }
            insertar(w, idConsorcio, usuario.id, unidad, tipo.id, tipo.prioridad, ubicacion.ifBlank { null }, descripcion, Reclamo.PENDIENTE, false, null, ahora())
            tipo.prioridad
        }

    private suspend fun miosLocal(idUsuario: Long): List<Reclamo> = withContext(Dispatchers.IO) {
        consultar("WHERE r.id_user = ? ORDER BY r.creado_en DESC", arrayOf(idUsuario.toString()))
    }

    private suspend fun bandejaLocal(usuario: Usuario, estado: String, prioridad: String?): List<Reclamo> = withContext(Dispatchers.IO) {
        val filtroEstado = when (estado) {
            "abiertos" -> "AND r.estado <> '${Reclamo.RESUELTO}'"
            "resueltos" -> "AND r.estado = '${Reclamo.RESUELTO}'"
            else -> ""
        }
        val args = mutableListOf(usuario.id.toString())
        val filtroPrioridad = if (prioridad != null) { args += prioridad; "AND r.prioridad = ?" } else ""
        consultar(
            """WHERE r.id_consorcio IN (${usuario.sqlConsorciosVisibles}) $filtroEstado $filtroPrioridad
               ORDER BY r.estado = '${Reclamo.RESUELTO}',
                        CASE r.prioridad WHEN 'alta' THEN 0 WHEN 'media' THEN 1 ELSE 2 END,
                        r.creado_en DESC""",
            args.toTypedArray(),
        )
    }

    private suspend fun resumenLocal(usuario: Usuario): ResumenReclamos = withContext(Dispatchers.IO) {
        db.readableDatabase.rawQuery(
            """SELECT SUM(prioridad = 'alta'), SUM(prioridad = 'media'), SUM(prioridad = 'baja'), SUM(visto = 0)
               FROM reclamo WHERE estado <> '${Reclamo.RESUELTO}' AND id_consorcio IN (${usuario.sqlConsorciosVisibles})""",
            arrayOf(usuario.id.toString()),
        ).use { c ->
            c.moveToFirst()
            ResumenReclamos(c.getInt(0), c.getInt(1), c.getInt(2), c.getInt(3))
        }
    }

    private suspend fun resueltosLocal(usuario: Usuario): Int = withContext(Dispatchers.IO) {
        db.readableDatabase.rawQuery(
            "SELECT COUNT(*) FROM reclamo WHERE estado = '${Reclamo.RESUELTO}' AND id_consorcio IN (${usuario.sqlConsorciosVisibles})",
            arrayOf(usuario.id.toString()),
        ).use { it.moveToFirst(); it.getInt(0) }
    }

    suspend fun marcarVistos(ids: List<Long>) = withContext(Dispatchers.IO) {
        // Los del servidor (id negativo) ya quedaron vistos al pedir la bandeja
        val ids = ids.filter { it > 0 }
        if (ids.isEmpty()) return@withContext
        db.writableDatabase.execSQL("UPDATE reclamo SET visto = 1 WHERE id_reclamo IN (${ids.joinToString(",")})")
    }

    private suspend fun cambiarEstadoLocal(idReclamo: Long, estado: String, respuesta: String?, porUsuario: Long) = withContext(Dispatchers.IO) {
        db.writableDatabase.update("reclamo", ContentValues().apply {
            put("estado", estado)
            put("visto", 1)
            put("atendido_por", porUsuario)
            put("actualizado_en", ahora())
            if (!respuesta.isNullOrBlank()) put("respuesta", respuesta.trim())
        }, "id_reclamo = ?", arrayOf(idReclamo.toString()))
    }

    // ---- Con sesión en el servidor, los reclamos salen de la API; sin conexión, de la base local ----

    private val remoto by lazy { ReclamoRemoto(context) }
    private val conServidor get() = ApiConsora.conSesion(context)

    private suspend fun <T> delServidor(remota: suspend () -> T, local: suspend () -> T): T {
        if (conServidor) try {
            return remota()
        } catch (e: ApiConsora.ApiException) {
            // Sin conexión o sin unidad en el servidor: se usa la base local
        }
        return local()
    }

    suspend fun tipos(): List<TipoReclamo> = delServidor({ remoto.tipos() }, { tiposLocal() })

    suspend fun mios(idUsuario: Long): List<Reclamo> = delServidor({ remoto.mios() }, { miosLocal(idUsuario) })

    /** El propietario carga el reclamo; la prioridad se copia del tipo. Devuelve la prioridad o null si no se pudo. */
    suspend fun crear(usuario: Usuario, idConsorcio: Long, tipo: TipoReclamo, ubicacion: String, descripcion: String): String? =
        if (tipo.id < 0) remoto.crear(idConsorcio, tipo, ubicacion, descripcion)
        else crearLocal(usuario, idConsorcio, tipo, ubicacion, descripcion)

    /** Bandeja del administrador o asistente: abiertos primero y, entre ellos, los de mayor prioridad. */
    suspend fun bandeja(usuario: Usuario, estado: String, prioridad: String?): List<Reclamo> =
        delServidor({ remoto.bandeja(estado, prioridad) }, { bandejaLocal(usuario, estado, prioridad) })

    suspend fun resumen(usuario: Usuario): ResumenReclamos = delServidor({ remoto.resumen().first }, { resumenLocal(usuario) })

    suspend fun resueltos(usuario: Usuario): Int = delServidor({ remoto.resumen().second }, { resueltosLocal(usuario) })

    suspend fun cambiarEstado(idReclamo: Long, estado: String, respuesta: String?, porUsuario: Long) {
        if (idReclamo < 0) remoto.cambiarEstado(idReclamo, estado, respuesta)
        else cambiarEstadoLocal(idReclamo, estado, respuesta, porUsuario)
    }

    private fun consultar(where: String, args: Array<String>): List<Reclamo> =
        db.readableDatabase.rawQuery(
            """SELECT r.id_reclamo, r.id_consorcio, c.name_consorcio, r.id_user, u.name_surname, u.img, r.unidad,
                      t.codigo, t.nombre, r.prioridad, r.ubicacion, r.descripcion, r.estado, r.visto, r.respuesta,
                      a.name_surname, r.creado_en
               FROM reclamo r
               JOIN tipo_reclamo t ON t.id_tipo_reclamo = r.id_tipo_reclamo
               JOIN consorcio c ON c.id_consorcio = r.id_consorcio
               JOIN user u ON u.id_user = r.id_user
               LEFT JOIN user a ON a.id_user = r.atendido_por
               $where""",
            args,
        ).use { c -> buildList { while (c.moveToNext()) add(reclamo(c)) } }

    private fun reclamo(c: Cursor) = Reclamo(
        id = c.getLong(0), idConsorcio = c.getLong(1), consorcio = c.getString(2), idUsuario = c.getLong(3),
        vecino = c.getString(4), imgVecino = c.getStringOrNull(5), unidad = c.getStringOrNull(6), codigoTipo = c.getString(7),
        tipo = c.getString(8), prioridad = c.getString(9), ubicacion = c.getStringOrNull(10), descripcion = c.getString(11),
        estado = c.getString(12), visto = c.getInt(13) == 1, respuesta = c.getStringOrNull(14), atendidoPor = c.getStringOrNull(15),
        creadoEn = LocalDateTime.parse(c.getString(16).replace(' ', 'T')),
    )

    private fun Cursor.getStringOrNull(i: Int) = if (isNull(i)) null else getString(i)

    companion object {
        private fun ahora() = LocalDateTime.now().withNano(0).toString().replace('T', ' ')

        /** (código, nombre, categoría, descripción, prioridad) — mismo catálogo que la web. */
        private val TIPOS = listOf(
            listOf("gas", "Olor o pérdida de gas", "Gas", "Olor a gas en pasillos, cocheras o en una unidad.", "alta"),
            listOf("electricidad", "Problema eléctrico", "Electricidad", "Chispas, cables a la vista, tablero que salta o huele a quemado.", "alta"),
            listOf("inundacion", "Pérdida de agua grande", "Agua", "Caño roto, inundación o agua que cae por la instalación eléctrica.", "alta"),
            listOf("incendio", "Humo o principio de incendio", "Seguridad", "Humo en el edificio, olor a quemado o fuego.", "alta"),
            listOf("atrapado", "Persona atrapada en el ascensor", "Ascensor", "El ascensor se detuvo con alguien adentro.", "alta"),
            listOf("luz_comun", "Sin luz en espacios comunes", "Electricidad", "Pasillos, escaleras o cocheras sin luz.", "media"),
            listOf("ascensor", "Ascensor fuera de servicio", "Ascensor", "No funciona o hace ruidos raros.", "media"),
            listOf("filtracion", "Filtración o humedad", "Agua", "Manchas de humedad o goteras desde otra unidad o el techo.", "media"),
            listOf("acceso", "Puerta o portón de entrada roto", "Seguridad", "La puerta no cierra, el portón no abre o falla el portero.", "media"),
            listOf("pasillo", "Queja de pasillo o espacios comunes", "Convivencia", "Objetos en el pasillo, bicicletas, basura fuera de lugar.", "baja"),
            listOf("ruidos", "Ruidos molestos", "Convivencia", "Música alta, obras fuera de horario o mascotas.", "baja"),
            listOf("limpieza", "Limpieza", "Limpieza", "Espacios comunes sucios o falta de limpieza.", "baja"),
            listOf("mantenimiento", "Mantenimiento general", "Mantenimiento", "Lámpara quemada, pintura, picaportes, plantas.", "baja"),
            listOf("servicio", "Servicio básico", "Servicios", "Agua caliente, presión de agua, cable o internet del edificio.", "baja"),
            listOf("otro", "Otro", "Otros", "Algo que no está en la lista.", "baja"),
        )

        val SQL_TABLAS = listOf(
            """CREATE TABLE tipo_reclamo (
                id_tipo_reclamo INTEGER PRIMARY KEY AUTOINCREMENT,
                codigo TEXT NOT NULL UNIQUE,
                nombre TEXT NOT NULL,
                categoria TEXT NOT NULL,
                descripcion TEXT,
                prioridad TEXT NOT NULL CHECK (prioridad IN ('alta', 'media', 'baja')),
                orden INTEGER NOT NULL DEFAULT 0,
                activo INTEGER NOT NULL DEFAULT 1
            )""",
            """CREATE TABLE reclamo (
                id_reclamo INTEGER PRIMARY KEY AUTOINCREMENT,
                id_consorcio INTEGER NOT NULL REFERENCES consorcio(id_consorcio) ON DELETE CASCADE,
                id_user INTEGER NOT NULL REFERENCES user(id_user) ON DELETE CASCADE,
                unidad TEXT,
                id_tipo_reclamo INTEGER NOT NULL REFERENCES tipo_reclamo(id_tipo_reclamo),
                prioridad TEXT NOT NULL,
                ubicacion TEXT,
                descripcion TEXT NOT NULL,
                estado TEXT NOT NULL DEFAULT 'pendiente',
                visto INTEGER NOT NULL DEFAULT 0,
                respuesta TEXT,
                atendido_por INTEGER REFERENCES user(id_user) ON DELETE SET NULL,
                creado_en TEXT NOT NULL,
                actualizado_en TEXT NOT NULL
            )""",
            "CREATE INDEX idx_reclamo_consorcio_estado ON reclamo(id_consorcio, estado)",
        )

        private fun insertar(
            w: SQLiteDatabase, consorcio: Long, usuario: Long, unidad: String?, tipo: Long, prioridad: String,
            ubicacion: String?, descripcion: String, estado: String, visto: Boolean, respuesta: String?, creado: String,
        ) = w.insertOrThrow("reclamo", null, ContentValues().apply {
            put("id_consorcio", consorcio); put("id_user", usuario); put("unidad", unidad); put("id_tipo_reclamo", tipo)
            put("prioridad", prioridad); put("ubicacion", ubicacion); put("descripcion", descripcion); put("estado", estado)
            put("visto", if (visto) 1 else 0); put("respuesta", respuesta); put("creado_en", creado); put("actualizado_en", creado)
        })

        fun cargarEjemplo(w: SQLiteDatabase) {
            TIPOS.forEachIndexed { i, t ->
                w.insertOrThrow("tipo_reclamo", null, ContentValues().apply {
                    put("codigo", t[0]); put("nombre", t[1]); put("categoria", t[2]); put("descripcion", t[3])
                    put("prioridad", t[4]); put("orden", i)
                })
            }
            fun id(sql: String, arg: String) = w.rawQuery(sql, arrayOf(arg)).use { if (it.moveToFirst()) it.getLong(0) else null }
            class Ej(val mail: String, val edificio: String, val codigo: String, val ubicacion: String, val texto: String, val estado: String, val horas: Long)
            listOf(
                Ej("ana.fernandez@mail.com", "Edificio Norte", "gas", "Palier del 2° piso",
                    "Se siente olor a gas cerca del medidor del segundo piso desde hace un rato.", Reclamo.PENDIENTE, 1),
                Ej("franco.russo.dev@gmail.com", "Edificio Norte", "luz_comun", "Escalera, 3° al 5° piso",
                    "Las luces de la escalera no prenden entre el tercer y el quinto piso.", Reclamo.EN_CURSO, 20),
                Ej("ana.fernandez@mail.com", "Edificio Norte", "pasillo", "Pasillo del 2° piso",
                    "Dejaron dos bicicletas en el pasillo y no se puede pasar con el carrito.", Reclamo.PENDIENTE, 30),
                Ej("franco.russo.dev@gmail.com", "Edificio Norte", "mantenimiento", "Hall de entrada",
                    "Hay una lámpara quemada en el hall y el picaporte de la puerta está flojo.", Reclamo.PENDIENTE, 50),
                Ej("carlos.perez@mail.com", "Edificio San Martín", "filtracion", "Baño, unidad 4° B",
                    "Aparece una mancha de humedad en el techo del baño que viene del piso de arriba.", Reclamo.PENDIENTE, 6),
                Ej("carlos.perez@mail.com", "Edificio San Martín", "ruidos", "Unidad 5° A",
                    "Música fuerte todas las noches después de las 23.", Reclamo.RESUELTO, 96),
            ).forEach { r ->
                val usuario = id("SELECT id_user FROM user WHERE mail = ?", r.mail) ?: return@forEach
                val consorcio = id("SELECT id_consorcio FROM consorcio WHERE name_consorcio = ?", r.edificio) ?: return@forEach
                val (tipo, prioridad) = w.rawQuery("SELECT id_tipo_reclamo, prioridad FROM tipo_reclamo WHERE codigo = ?", arrayOf(r.codigo))
                    .use { it.moveToFirst(); it.getLong(0) to it.getString(1) }
                val unidad = w.rawQuery(
                    "SELECT unidad FROM propietario_consorcio WHERE id_user = ? AND id_consorcio = ?",
                    arrayOf(usuario.toString(), consorcio.toString()),
                ).use { if (it.moveToFirst()) it.getString(0) else null }
                val creado = LocalDateTime.now().minusHours(r.horas).withNano(0).toString().replace('T', ' ')
                insertar(w, consorcio, usuario, unidad, tipo, prioridad, r.ubicacion, r.texto, r.estado, r.estado != Reclamo.PENDIENTE,
                    if (r.estado == Reclamo.RESUELTO) "Hablamos con el vecino y se comprometió a bajar el volumen." else null, creado)
            }
        }
    }
}
