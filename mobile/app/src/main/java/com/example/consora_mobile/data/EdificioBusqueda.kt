package com.example.consora_mobile.data

import android.content.Context
import android.net.Uri
import org.json.JSONObject

/** Edificio publicado en el Marketplace porque busca administración (como en la web). */
data class EdificioBusqueda(
    val id: Long,
    val nombre: String,
    val direccion: String,
    val zona: String,
    val resumen: String,
    val descripcion: String = "",
    val unidades: Int,
    val pisos: Int? = null,
    val antiguedad: Int? = null,
    val amenities: List<String> = emptyList(),
    val contacto: String = "",
    val postulaciones: Int,
    /** Fin del contrato actual si es la búsqueda de una renovación (aaaa-mm-dd). */
    val vence: String? = null,
    val puedoPostularme: Boolean = true,
    /** Motivo por el que no se puede postular (remoción votada, votación cerrada…). */
    val aviso: String? = null,
    /** Honorarios de la propuesta ya enviada, o null si todavía no se postuló. */
    val misHonorarios: String? = null,
    val miMensaje: String = "",
)

class EdificioBusquedaRepository(private val context: Context) {

    private val prefs get() = context.getSharedPreferences("postulaciones_locales", Context.MODE_PRIVATE)

    /** Edificios que buscan administración: del servidor si hay sesión, si no los de ejemplo. */
    suspend fun listar(idUsuario: Long): List<EdificioBusqueda> {
        if (!ApiConsora.conSesion(context)) return EJEMPLOS.map { conMiPostulacion(it, idUsuario) }
        val a = ApiConsora.get(context, "/api/marketplace/consorcios/").getJSONArray("edificios")
        return (0 until a.length()).map { desdeJson(a.getJSONObject(it)) }
    }

    suspend fun detalle(id: Long, idUsuario: Long): EdificioBusqueda {
        if (!ApiConsora.conSesion(context)) {
            return EJEMPLOS.firstOrNull { it.id == id }?.let { conMiPostulacion(it, idUsuario) }
                ?: throw ApiConsora.ApiException(404, "No encontramos ese edificio.")
        }
        return desdeJson(ApiConsora.get(context, "/api/marketplace/consorcios/$id/").getJSONObject("edificio"))
    }

    /** Envía (o actualiza) la propuesta con honorarios mensuales y el PDF. Devuelve el mensaje para mostrar. */
    suspend fun postular(id: Long, idUsuario: Long, honorarios: String, mensaje: String, pdf: Pair<String, Uri>?): String {
        val monto = honorarios.replace(".", "").replace(',', '.').toBigDecimalOrNull()
        if (monto == null || monto.signum() <= 0) throw ApiConsora.ApiException(400, "Indicá los honorarios mensuales.")
        if (pdf == null) throw ApiConsora.ApiException(400, "Adjuntá la propuesta en PDF.")
        if (!pdf.first.lowercase().endsWith(".pdf")) throw ApiConsora.ApiException(400, "La propuesta tiene que ser un PDF de hasta 15 MB.")
        if (!ApiConsora.conSesion(context)) {
            val clave = "p_${idUsuario}_$id"
            val nueva = !prefs.contains(clave)
            prefs.edit().putString(clave, JSONObject().put("honorarios", monto.toPlainString()).put("mensaje", mensaje.trim())
                .put("pdf", pdf.first).toString()).apply()
            return if (nueva) "Propuesta enviada." else "Propuesta actualizada."
        }
        val r = ApiConsora.postMultipart(
            context, "/api/marketplace/consorcios/$id/postular/",
            mapOf("honorarios" to monto.toPlainString(), "mensaje" to mensaje.trim()), Triple("pdf", pdf.first, pdf.second),
        )
        return r.optString("mensaje", "Propuesta enviada.")
    }

    private fun conMiPostulacion(e: EdificioBusqueda, idUsuario: Long): EdificioBusqueda {
        val guardada = prefs.getString("p_${idUsuario}_${e.id}", null)?.let { JSONObject(it) } ?: return e
        return e.copy(misHonorarios = guardada.optString("honorarios"), miMensaje = guardada.optString("mensaje"),
            postulaciones = e.postulaciones + 1)
    }

    private fun desdeJson(o: JSONObject): EdificioBusqueda {
        val amenities = o.optJSONArray("amenities")?.let { a -> (0 until a.length()).map { a.getString(it) } }.orEmpty()
        val mia = o.optJSONObject("mi_postulacion")
        val aviso = if (o.optBoolean("rescindido") && o.optBoolean("soy_actual"))
            "Los propietarios votaron tu remoción: no podés postularte a este edificio." else null
        return EdificioBusqueda(
            id = o.getLong("id"), nombre = o.optString("nombre"), direccion = o.optString("direccion"), zona = o.optString("zona"),
            resumen = o.optString("texto"), descripcion = o.optString("descripcion"), unidades = o.optInt("unidades"),
            pisos = if (o.isNull("pisos") || !o.has("pisos")) null else o.optInt("pisos"),
            antiguedad = if (o.isNull("antiguedad") || !o.has("antiguedad")) null else o.optInt("antiguedad"),
            amenities = amenities, contacto = o.optString("contacto"), postulaciones = o.optInt("postulaciones"),
            vence = if (o.isNull("vence")) null else o.optString("vence").takeIf { it.isNotBlank() },
            puedoPostularme = !o.has("puedo_postularme") || o.optBoolean("puedo_postularme"),
            aviso = aviso,
            misHonorarios = mia?.optString("honorarios"), miMensaje = mia?.optString("mensaje").orEmpty(),
        )
    }

    companion object {
        /** Los mismos edificios de ejemplo que carga la web, para usar la app sin conexión. */
        val EJEMPLOS = listOf(
            EdificioBusqueda(1, "Edificio Mirador", "Av. Santa Fe 4850, Palermo, CABA", "Palermo, CABA",
                "Buscamos administración con experiencia en edificios con amenities",
                "Torre de 2015 con pileta, gimnasio y SUM. Queremos una administración que mantenga al día los abonos de las amenities y rinda cuentas todos los meses por la plataforma.",
                64, 16, 11, listOf("Pileta", "Gimnasio", "SUM", "Laundry"), "Consejo de propietarios", 12),
            EdificioBusqueda(2, "Torre Alvear", "Av. Alvear 1660, Recoleta, CABA", "Recoleta, CABA",
                "Cambio de administración: priorizamos rendiciones claras y online",
                "La asamblea decidió cambiar de administración. Buscamos liquidaciones claras, pagos online y respuesta rápida a los reclamos.",
                120, 24, 18, listOf("SUM", "Cocheras", "Seguridad 24 h"), "Consejo de propietarios", 23),
            EdificioBusqueda(3, "Complejo Los Álamos", "Av. de los Lagos 7008, Nordelta, Tigre", "Nordelta, Tigre",
                "Barrio cerrado de 3 torres busca administrador matriculado",
                "Tres torres con espacios verdes compartidos y muelle. Necesitamos administrador matriculado con experiencia en complejos grandes.",
                210, 12, 8, listOf("Pileta", "Muelle", "Quincho", "Seguridad 24 h"), "Comisión directiva", 31),
            EdificioBusqueda(4, "Edificio Rivadavia 7800", "Av. Rivadavia 7800, Flores, CABA", "Flores, CABA",
                "Edificio antiguo, necesitamos ordenar deudas y mantenimiento",
                "Edificio de 1972 con deudas atrasadas y mantenimiento pendiente en ascensores y cañerías. Buscamos alguien que ordene las cuentas.",
                28, 8, 54, listOf("Terraza"), "Propietarios del edificio", 7),
            EdificioBusqueda(5, "Residencias del Parque", "Av. Pedro Goyena 950, Caballito, CABA", "Caballito, CABA",
                "Consorcio nuevo, primera administración del edificio",
                "Edificio a estrenar frente a Parque Chacabuco. Es la primera administración, hay que armar el reglamento interno y el fondo de reserva.",
                48, 12, 1, listOf("SUM", "Parrillas", "Bicicletero"), "Desarrolladora y propietarios", 15),
            EdificioBusqueda(6, "Torres del Río", "Av. Estanislao López 2671, Rosario, Santa Fe", "Rosario, Santa Fe",
                "Dos torres frente al río, buscamos atención presencial semanal",
                "Dos torres sobre la costanera. Pedimos una visita presencial por semana además de la atención por la plataforma.",
                156, 30, 9, listOf("Pileta", "Gimnasio", "Sauna", "Cocheras"), "Consejo de propietarios", 19),
            EdificioBusqueda(7, "Edificio Cabildo", "Av. Cabildo 2230, Belgrano, CABA", "Belgrano, CABA",
                "Buscamos administrador con buena gestión de proveedores",
                "Edificio con locales en planta baja. Necesitamos buena gestión de proveedores y presupuestos comparados antes de cada obra.",
                72, 14, 30, listOf("SUM", "Locales comerciales"), "Consejo de propietarios", 10),
            EdificioBusqueda(8, "Altos de Nueva Córdoba", "Av. Hipólito Yrigoyen 450, Córdoba", "Córdoba Capital",
                "Edificio de estudiantes, alta rotación de inquilinos",
                "Mayoría de unidades alquiladas a estudiantes. Buscamos un buen control de ingresos, reservas de espacios y comunicación con inquilinos.",
                96, 18, 12, listOf("Terraza", "Laundry", "Bicicletero"), "Propietarios del edificio", 14),
            EdificioBusqueda(9, "Edificio Sarmiento", "Sarmiento 250, Mendoza", "Centro, Mendoza",
                "Asamblea aprobó buscar nueva administración este mes",
                "Edificio céntrico de oficinas y departamentos. La asamblea aprobó el cambio y queremos definirlo antes de fin de mes.",
                36, 10, 25, listOf("Cocheras"), "Asamblea de propietarios", 5),
            EdificioBusqueda(10, "Condominio La Plata", "Calle 7 1200, La Plata, Buenos Aires", "La Plata, Bs. As.",
                "Condominio de casas con espacios comunes y pileta",
                "Condominio de casas con pileta, parque y quincho. Buscamos administración para mantenimiento de espacios verdes y seguridad.",
                40, 2, 15, listOf("Pileta", "Quincho", "Parque"), "Comisión de vecinos", 9),
            EdificioBusqueda(11, "Torre Libertador", "Av. del Libertador 7300, Núñez, CABA", "Núñez, CABA",
                "Torre con seguridad 24 h y cocheras, buscamos administración integral",
                "Torre con seguridad 24 h, cocheras y amenities. Buscamos administración integral con liquidación de sueldos del personal.",
                180, 35, 6, listOf("Pileta", "Gimnasio", "SUM", "Seguridad 24 h", "Cocheras"), "Consejo de propietarios", 27),
            EdificioBusqueda(12, "Edificio San Telmo", "Defensa 1050, San Telmo, CABA", "San Telmo, CABA",
                "Edificio histórico, buscamos experiencia en obras de fachada",
                "Edificio catalogado de principios del siglo XX. Hay que hacer la restauración de la fachada con los permisos correspondientes.",
                22, 5, 110, listOf("Patio interno"), "Propietarios del edificio", 4),
        )
    }
}
