package com.example.consora_mobile.data

import android.content.Context
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

/** Asistente que aparece en la pestaña Asistentes. */
data class Asistente(
    val id: Long,
    val nombre: String,
    val mail: String,
    /** Imagen de perfil ("asset:..." o ruta de archivo), o null para mostrar iniciales. */
    val img: String?,
)

class AsistenteRepository(private val context: Context) {

    private val db get() = ConsoraDatabase.get(context).readableDatabase

    /** Asistentes del administrador: del servidor si hay sesión, si no de la base local. */
    suspend fun listar(idAdmin: Long): List<Asistente> {
        if (ApiConsora.conSesion(context)) try {
            return AsistenteRemoto(context).listar()
        } catch (e: ApiConsora.ApiException) {
            // Sin conexión: se usa la base local
        }
        return listarLocal(idAdmin)
    }

    /** Asistentes habilitados y con cuenta activa del administrador indicado, ordenados por nombre. */
    private suspend fun listarLocal(idAdmin: Long): List<Asistente> = withContext(Dispatchers.IO) {
        db.rawQuery(
            """SELECT u.id_user, u.name_surname, u.mail, u.img
               FROM asistente a JOIN user u ON u.id_user = a.id_user
               LEFT JOIN estados_cuenta e ON e.id_estado_cuenta = u.id_estado_cuenta
               WHERE a.id_admin = ? AND a.habilitado = 1 AND (e.estado IS NULL OR e.estado = 'Activa')
               ORDER BY u.name_surname""",
            arrayOf(idAdmin.toString()),
        ).use { c ->
            buildList {
                while (c.moveToNext()) {
                    add(Asistente(c.getLong(0), c.getString(1), c.getString(2), if (c.isNull(3)) null else c.getString(3)))
                }
            }
        }
    }

    /**
     * Da de alta un asistente con los edificios elegidos (ids locales). Con sesión lo crea el servidor, que le
     * manda el mail para elegir la contraseña; sin conexión queda en la base del teléfono con la contraseña de prueba.
     * Devuelve el mensaje para mostrar; si algo está mal, lanza IllegalArgumentException con el motivo.
     */
    suspend fun crear(idAdmin: Long, nombre: String, mail: String, telefono: String, consorcios: List<Long>): String {
        val n = nombre.split(Regex("\\s+")).filter { it.isNotEmpty() }.joinToString(" ")
        val m = mail.trim().lowercase()
        val t = telefono.trim()
        when {
            n.length < 3 -> throw IllegalArgumentException("Escribí el nombre completo del asistente.")
            !android.util.Patterns.EMAIL_ADDRESS.matcher(m).matches() -> throw IllegalArgumentException("Escribí un email válido.")
            t.isNotEmpty() && t.count { it.isDigit() } < 8 -> throw IllegalArgumentException("El teléfono tiene que tener el código de área.")
        }
        if (ApiConsora.conSesion(context)) {
            val r = try {
                val campos = mutableListOf("accion" to "nuevo_asistente", "nombre" to n, "mail" to m, "telefono" to t)
                consorcios.forEach { campos += "consorcios" to IdsServidor.consorcioServidor(context, it).toString() }
                ApiConsora.postForm(context, "/api/asistentes/", campos)
            } catch (e: ApiConsora.ApiException) {
                throw IllegalArgumentException(e.message ?: "No se pudo crear la cuenta.")
            }
            val msjs = r.optJSONArray("mensajes")
            return (0 until (msjs?.length() ?: 0)).map { msjs!!.getJSONObject(it).optString("texto") }.firstOrNull { it.isNotBlank() }
                ?: "Le mandamos el mail a $m para que active su cuenta."
        }
        return withContext(Dispatchers.IO) {
            val w = ConsoraDatabase.get(context).writableDatabase
            val existe = w.rawQuery("SELECT 1 FROM user WHERE mail = ? COLLATE NOCASE", arrayOf(m)).use { it.moveToFirst() }
            if (existe) throw IllegalArgumentException("Ya hay una cuenta de CONSORA con ese email.")
            val rol = w.rawQuery("SELECT id_rol FROM roles WHERE rol = ?", arrayOf(Usuario.ROL_ASISTENTE)).use { it.moveToFirst(); it.getLong(0) }
            val activa = w.rawQuery("SELECT id_estado_cuenta FROM estados_cuenta WHERE estado = 'Activa'", null)
                .use { if (it.moveToFirst()) it.getLong(0) else null }
            w.beginTransaction()
            try {
                val idUser = w.insertOrThrow("user", null, android.content.ContentValues().apply {
                    put("mail", m)
                    put("name_surname", n)
                    put("password", PasswordHasher.hash(CLAVE_LOCAL))
                    put("role", rol)
                    put("phone", t.ifEmpty { null })
                    put("id_estado_cuenta", activa)
                })
                val idAsistente = w.insertOrThrow("asistente", null, android.content.ContentValues().apply {
                    put("id_user", idUser)
                    put("id_admin", idAdmin)
                })
                consorcios.filter { it > 0 }.forEach { c ->
                    w.insertOrThrow("edificios_asistente", null, android.content.ContentValues().apply {
                        put("id_consorcio", c)
                        put("id_user", idAsistente)
                    })
                }
                w.setTransactionSuccessful()
            } finally {
                w.endTransaction()
            }
            "Cuenta creada en el teléfono. $n entra con su mail y la contraseña de prueba de la app."
        }
    }

    private companion object {
        /** Contraseña de las cuentas de ejemplo de la base local (la misma que el resto de los datos de prueba). */
        const val CLAVE_LOCAL = "consora123"
    }
}
