package com.example.consora_mobile.data

import android.content.Context
import android.widget.Toast
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.time.LocalDate

/**
 * Vínculo entre los ids de la base local y los del servidor.
 * Los consorcios y usuarios se reconocen por nombre (o mail); lo que no está en el teléfono lleva el id negativo.
 */
object IdsServidor {

    private fun db(context: Context) = ConsoraDatabase.get(context).readableDatabase

    suspend fun idLocal(context: Context, sql: String, valor: String): Long? = withContext(Dispatchers.IO) {
        db(context).rawQuery(sql, arrayOf(valor)).use { if (it.moveToFirst()) it.getLong(0) else null }
    }

    suspend fun consorcioLocal(context: Context, nombre: String): Long? =
        idLocal(context, "SELECT id_consorcio FROM consorcio WHERE name_consorcio = ? COLLATE NOCASE", nombre)

    suspend fun usuarioPorNombre(context: Context, nombre: String): Long? =
        idLocal(context, "SELECT id_user FROM user WHERE name_surname = ? COLLATE NOCASE", nombre)

    suspend fun usuarioPorMail(context: Context, mail: String): Long? =
        idLocal(context, "SELECT id_user FROM user WHERE mail = ? COLLATE NOCASE", mail)

    /** Id del consorcio en el servidor: los negativos ya lo son; los locales se buscan por nombre en /api/consorcios/. */
    suspend fun consorcioServidor(context: Context, id: Long): Long {
        if (id < 0) return -id
        val nombre = withContext(Dispatchers.IO) {
            db(context).rawQuery("SELECT name_consorcio FROM consorcio WHERE id_consorcio = ?", arrayOf(id.toString()))
                .use { if (it.moveToFirst()) it.getString(0) else "" }
        }
        return VotacionRemota.objetos(ApiConsora.get(context, "/api/consorcios/").getJSONArray("consorcios"))
            .firstOrNull { it.getString("nombre").equals(nombre, ignoreCase = true) }?.getLong("id")
            ?: throw ApiConsora.ApiException(404, "Ese consorcio todavía no está en el servidor.")
    }

    suspend fun avisar(context: Context, mensaje: String?) = withContext(Dispatchers.Main) {
        Toast.makeText(context, mensaje ?: "No se pudo completar la acción.", Toast.LENGTH_LONG).show()
    }
}

/** Facturas y deudas del servidor. Las deudas llevan el id negativo (así la carga de la factura va a la API). */
class FacturaRemota(private val context: Context) {

    suspend fun procesadas(): List<FacturaProcesada> =
        VotacionRemota.objetos(ApiConsora.get(context, "/api/facturas/").getJSONArray("facturas")).map { f ->
            val c = f.getJSONObject("consorcio")
            FacturaProcesada(
                id = -f.getLong("id"),
                consorcioId = IdsServidor.consorcioLocal(context, c.getString("nombre")) ?: -c.getLong("id"),
                consorcio = c.getString("nombre"),
                tipo = f.getString("tipo"),
                deuda = f.getString("descripcion"),
                proveedor = f.getString("proveedor"),
                nroComprobante = f.getString("nro_comprobante"),
                fecha = f.getString("fecha").take(10),
                importe = f.getDouble("importe"),
                archivo = VotacionRemota.texto(f, "archivo"),
                cargadaPor = f.optString("cargada_por"),
                contratoId = if (f.isNull("contrato_id")) null else -f.getLong("contrato_id"),
            )
        }

    private suspend fun facturacion(idConsorcio: Long): JSONObject =
        ApiConsora.get(context, "/api/consorcios/${IdsServidor.consorcioServidor(context, idConsorcio)}/facturacion/")

    suspend fun listByConsorcio(idConsorcio: Long): List<Factura> =
        VotacionRemota.objetos(facturacion(idConsorcio).getJSONArray("facturas")).map { f ->
            Factura(
                id = -f.getLong("id"),
                idConsorcio = idConsorcio,
                tipoDeuda = f.getString("tipo"),
                deuda = f.getString("descripcion"),
                proveedor = f.getString("proveedor"),
                nroComprobante = f.getString("nro_comprobante"),
                fecha = f.getString("fecha").take(10),
                importe = f.getDouble("importe"),
                archivo = VotacionRemota.texto(f, "archivo"),
                medioPago = VotacionRemota.texto(f, "medio_pago"),
            )
        }

    suspend fun deudasPendientes(idConsorcio: Long): List<Deuda> =
        VotacionRemota.objetos(facturacion(idConsorcio).getJSONArray("pendientes")).map { d ->
            Deuda(
                id = -d.getLong("id"),
                tipo = d.getString("tipo"),
                descripcion = d.getString("descripcion"),
                proveedor = VotacionRemota.texto(d, "proveedor"),
                importe = d.getDouble("importe"),
                vencimiento = VotacionRemota.texto(d, "vencimiento")?.take(10),
            )
        }

    /** Carga la factura de una deuda del servidor; el comprobante adjunto, por ahora, se sube desde la web. */
    suspend fun insert(
        idConsorcio: Long, idDeuda: Long, proveedor: String, nroComprobante: String, fecha: String, importe: Double, pago: DatosPago,
    ): Boolean = try {
        val datos = JSONObject()
            .put("id_deuda", -idDeuda).put("proveedor", proveedor).put("nro_comprobante", nroComprobante)
            .put("fecha", fecha).put("importe", importe.toString())
            .put("medio_pago", pago.medioPago ?: "").put("cbu_cvu", pago.cbuCvu ?: "").put("alias", pago.alias ?: "")
            .put("cuit", pago.cuit ?: "").put("titular", pago.titular ?: "").put("banco", pago.banco ?: "")
            .put("observaciones", pago.observaciones ?: "")
        ApiConsora.post(context, "/api/consorcios/${IdsServidor.consorcioServidor(context, idConsorcio)}/facturacion/", datos)
        true
    } catch (e: ApiConsora.ApiException) {
        IdsServidor.avisar(context, e.message)
        false
    }
}

/** Marketplace del servidor. El id es el local si el proveedor está en el teléfono (para abrir su perfil). */
class ProveedorRemoto(private val context: Context) {
    suspend fun listar(): List<Proveedor> =
        VotacionRemota.objetos(ApiConsora.get(context, "/api/marketplace/").getJSONArray("proveedores")).map { p ->
            val nombre = p.getString("nombre")
            Proveedor(
                id = IdsServidor.usuarioPorNombre(context, nombre) ?: -p.getLong("id"),
                nombre = nombre,
                img = null,
                servicio = VotacionRemota.texto(p, "descripcion"),
                estrellas = if (p.isNull("promedio")) null else p.optString("promedio").replace(',', '.').toDoubleOrNull(),
            )
        }
}

/** Asistentes del administrador en el servidor (vinculados por mail con los del teléfono). */
class AsistenteRemoto(private val context: Context) {
    suspend fun listar(): List<Asistente> =
        VotacionRemota.objetos(ApiConsora.get(context, "/api/asistentes/").getJSONArray("asistentes")).map { a ->
            val u = a.getJSONObject("usuario")
            val mail = u.optString("mail")
            Asistente(id = IdsServidor.usuarioPorMail(context, mail) ?: -u.getLong("id"), nombre = u.getString("nombre"), mail = mail, img = null)
        }
}

/** Historial de los edificios en el servidor. Los eventos llevan el id negativo. */
class HistorialRemoto(private val context: Context) {

    suspend fun listar(usuarioId: Long, consorcioId: Long?): List<EventoHistorial> {
        val filtro = consorcioId?.let { "?consorcio=" + IdsServidor.consorcioServidor(context, it) } ?: ""
        return VotacionRemota.objetos(ApiConsora.get(context, "/api/historial/$filtro").getJSONArray("meses")).flatMap { mes ->
            VotacionRemota.objetos(mes.getJSONArray("eventos")).map { e ->
                val consorcio = e.getString("consorcio")
                EventoHistorial(
                    id = -e.getLong("id"),
                    consorcioId = IdsServidor.consorcioLocal(context, consorcio) ?: 0L,
                    consorcio = consorcio,
                    categoria = e.getString("categoria"),
                    descripcion = e.getString("descripcion"),
                    usuario = VotacionRemota.texto(e, "usuario"),
                    fecha = e.getString("fecha").take(10),
                    hora = (VotacionRemota.texto(e, "hora") ?: "00:00") + ":00",
                    manual = e.optBoolean("manual"),
                    // Solo se puede borrar si el servidor lo permite: se marca con el id local del usuario
                    representanteId = if (e.optBoolean("puede_borrar")) usuarioId else 0L,
                )
            }
        }
    }

    suspend fun agregar(consorcioId: Long, categoria: String, descripcion: String, fecha: LocalDate): Boolean = try {
        ApiConsora.postForm(context, "/api/historial/", listOf(
            "accion" to "agregar", "id_consorcio" to IdsServidor.consorcioServidor(context, consorcioId).toString(),
            "categoria" to categoria, "descripcion" to descripcion, "fecha" to fecha.toString(),
        ))
        true
    } catch (e: ApiConsora.ApiException) {
        IdsServidor.avisar(context, e.message)
        false
    }

    suspend fun borrar(id: Long): Boolean = try {
        ApiConsora.postForm(context, "/api/historial/", listOf("accion" to "borrar", "id_historial" to (-id).toString()))
        true
    } catch (e: ApiConsora.ApiException) {
        IdsServidor.avisar(context, e.message)
        false
    }
}
