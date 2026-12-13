package com.example.consora_mobile.ui

import org.json.JSONObject
import java.time.LocalDateTime
import java.time.OffsetDateTime
import java.time.ZoneId

/**
 * Cartelera del edificio (igual que en la web). Con sesión en el servidor los avisos salen de /api/cartelera/ con
 * [cargar] y cada acción se guarda allá; sin servidor son de ejemplo y lo que se publica queda en memoria.
 */
object CarteleraDemo {

    /** true cuando los avisos vienen del servidor. */
    var remoto = false
        private set
    var consorcioId: Long? = null
        private set
    var edificio: String? = null
        private set
    var unidadServidor: String? = null
        private set
    /** La administración deshabilitó la cartelera del edificio (los vecinos no ven avisos). */
    var deshabilitada = false
        private set

    data class Categoria(val clave: String, val nombre: String, val corto: String, val emoji: String, val color: String, val fondo: String)

    val categorias = listOf(
        Categoria("comunicado", "Comunicado de la administración", "Comunicados", "📢", "#2563EB", "#EFF6FF"),
        Categoria("aviso", "Aviso de vecinos", "Avisos", "💬", "#0D9488", "#F0FDFA"),
        Categoria("venta", "Compra y venta", "Compra y venta", "🏷️", "#7C3AED", "#F5F3FF"),
        Categoria("perdido", "Perdidos y encontrados", "Perdidos", "🔎", "#EA580C", "#FFF7ED"),
        Categoria("evento", "Eventos", "Eventos", "🎉", "#DB2777", "#FDF2F8"),
    )

    fun categoria(clave: String) = categorias.first { it.clave == clave }

    val motivos = listOf(
        "No respeta el reglamento del edificio", "Ya no está vigente", "Está repetido",
        "Contenido ofensivo o inapropiado", "Otro motivo",
    )

    data class Nota(
        val id: Long,
        val categoria: String,
        val titulo: String,
        val texto: String,
        val autor: String,
        val mail: String?,
        val unidad: String?,
        val admin: Boolean,
        val fecha: LocalDateTime,
        val megusta: Int,
        val megustaYo: Boolean = false,
        val fijada: Boolean = false,
        val precio: String? = null,
        val mia: Boolean = false,
        val pendiente: Boolean = false,
        val oculta: Boolean = false,
    )

    /** Toma la respuesta de GET /api/cartelera/ (la misma que usa la web). */
    fun cargar(r: JSONObject) {
        remoto = true
        consorcioId = r.optJSONObject("consorcio")?.getLong("id")
        edificio = r.optJSONObject("consorcio")?.getString("nombre")
        unidadServidor = r.optString("unidad").takeIf { it.isNotBlank() && it != "null" }
        deshabilitada = r.optJSONObject("config")?.optBoolean("habilitada", true) == false && !r.optBoolean("modera")
        val claves = categorias.map { it.clave }.toSet()
        val a = r.optJSONArray("notas")
        notas = (0 until (a?.length() ?: 0)).map { a!!.getJSONObject(it) }.filter { it.getString("categoria") in claves }.map { j ->
            Nota(
                id = j.getLong("id"), categoria = j.getString("categoria"), titulo = j.getString("titulo"), texto = j.getString("texto"),
                autor = j.getString("autor"), mail = null, unidad = j.optString("unidad").takeIf { it.isNotBlank() && it != "null" },
                admin = j.optBoolean("admin"),
                fecha = runCatching { OffsetDateTime.parse(j.getString("fecha")).atZoneSameInstant(ZoneId.systemDefault()).toLocalDateTime() }
                    .getOrDefault(LocalDateTime.now()),
                megusta = j.optInt("megusta"), megustaYo = j.optBoolean("megustaYo"), fijada = j.optBoolean("fijada"),
                precio = j.optString("precio").takeIf { it.isNotBlank() && it != "null" }, mia = j.optBoolean("mia"),
                pendiente = j.optBoolean("pendiente"), oculta = j.optBoolean("oculta"),
            )
        }
    }

    private fun haceHoras(h: Long) = LocalDateTime.now().minusHours(h)

    var notas: List<Nota> = listOf(
        Nota(1, "comunicado", "Corte de agua el jueves 10 de 9 a 13 h",
            "Se va a hacer la limpieza semestral de los tanques. Les pedimos juntar agua el día anterior. Los ascensores funcionan con normalidad.",
            "Franco Russo", null, null, admin = true, fecha = haceHoras(5), megusta = 14, fijada = true),
        Nota(2, "comunicado", "Asamblea ordinaria: viernes 18/12 a las 19 h",
            "Será en el SUM y también por Google Meet. Temas: rendición de cuentas del semestre, presupuesto 2027 y elección del consejo de propietarios.",
            "Franco Russo", null, null, admin = true, fecha = haceHoras(30), megusta = 6),
        Nota(3, "perdido", "Encontré un juego de llaves en el palier del 3.er piso",
            "Tiene un llavero rojo con forma de corazón. Lo dejé en portería con Ramón; pasen a buscarlo con la descripción.",
            "Ana Fernández", "ana.fernandez@mail.com", "2° A", admin = false, fecha = haceHoras(2), megusta = 3),
        Nota(4, "venta", "Vendo bicicleta rodado 26, poco uso",
            "Bicicleta mountain bike con cambios Shimano y luces delanteras y traseras. Se puede ver en la cochera, cualquier día después de las 18 h.",
            "Carlos Pérez", "carlos.perez@mail.com", "4° B", admin = false, fecha = haceHoras(20), megusta = 2, precio = "$ 120.000"),
        Nota(5, "aviso", "Clases de apoyo escolar para primaria",
            "Soy maestra y doy clases de apoyo de lunes a viernes por la tarde. Para chicos del edificio, primera clase sin cargo.",
            "Martina Sosa", "martina.sosa@mail.com", "6° C", admin = false, fecha = haceHoras(48), megusta = 5),
        Nota(6, "evento", "Feria de plantas en la terraza, sábado 13 a las 11 h",
            "Intercambio de esquejes y macetas entre vecinos. Traigan lo que les sobre, y si quieren, algo para compartir.",
            "Jorge Medina", "jorge.medina@mail.com", "1° B", admin = false, fecha = haceHoras(72), megusta = 9),
        Nota(7, "aviso", "Pedido: no dejar bolsas de residuos en el palier",
            "Desde hace unos días aparecen bolsas en el palier del 5.º piso hasta la noche. Recordemos que se sacan en el horario de recolección.",
            "Lucía Benítez", "lucia.benitez@mail.com", "5° A", admin = false, fecha = haceHoras(96), megusta = 11),
    )

    /** Fijadas primero; después, las más nuevas. */
    val ordenadas get() = notas.sortedWith(compareByDescending<Nota> { it.fijada }.thenByDescending { it.fecha })

    fun publicar(nota: Nota) { notas = listOf(nota) + notas }
    fun eliminar(id: Long) { notas = notas.filterNot { it.id == id } }
    fun fijar(id: Long) { notas = notas.map { if (it.id == id) it.copy(fijada = !it.fijada) else it } }
    fun meGusta(id: Long) {
        notas = notas.map { if (it.id == id) it.copy(megustaYo = !it.megustaYo, megusta = it.megusta + if (it.megustaYo) -1 else 1) else it }
    }

    /** "hace 5 h", "ayer", "hace 3 días" */
    fun haceCuanto(fecha: LocalDateTime): String {
        val min = java.time.Duration.between(fecha, LocalDateTime.now()).toMinutes().coerceAtLeast(0)
        if (min < 1) return "recién"
        if (min < 60) return "hace $min min"
        val h = Math.round(min / 60.0)
        if (h < 24) return "hace $h h"
        val d = Math.round(h / 24.0)
        return if (d == 1L) "ayer" else "hace $d días"
    }
}
