package com.example.consora_mobile.data

import android.database.sqlite.SQLiteDatabase

/**
 * Controles de acceso de la app (igual que en la web): además de que las listas ya muestran solo
 * lo del usuario, cada pantalla de detalle vuelve a revisar que tenga relación con lo que abre.
 */
object Permisos {

    /** ¿El usuario ve este consorcio? (lo administra, está habilitado como asistente o tiene una unidad) */
    fun veConsorcio(db: SQLiteDatabase, usuarioId: Long, consorcioId: Long): Boolean {
        val id = usuarioId.toString()
        return db.rawQuery(
            """SELECT 1 FROM consorcio WHERE id_consorcio = ? AND (
                   representante = ?
                   OR id_consorcio IN (SELECT ea.id_consorcio FROM edificios_asistente ea
                                       JOIN asistente a ON a.id_asistente = ea.id_user
                                       WHERE a.id_user = ? AND ea.habilitado = 1)
                   OR id_consorcio IN (SELECT id_consorcio FROM propietario_consorcio WHERE id_user = ?))""",
            arrayOf(consorcioId.toString(), id, id, id),
        ).use { it.moveToFirst() }
    }

    fun existe(db: SQLiteDatabase, sql: String, vararg args: Any): Boolean =
        db.rawQuery(sql, args.map { it.toString() }.toTypedArray()).use { it.moveToFirst() }
}
