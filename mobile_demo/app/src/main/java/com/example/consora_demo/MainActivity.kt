package com.example.consora_demo

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

// Paleta CONSORA
private val Navy = Color(0xFF0D2A4F)
private val NavyDeep = Color(0xFF071833)
private val Teal = Color(0xFF14B8A6)
private val TealDark = Color(0xFF0C8A96)
private val Fondo = Color(0xFFF4F6FA)
private val Gris = Color(0xFF667085)
private val Linea = Color(0xFFE8ECF2)
private val Tonal = Color(0xFFEAF7F6)

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            MaterialTheme(colorScheme = lightColorScheme(primary = Navy, secondary = Teal, background = Fondo, surface = Color.White)) {
                var rol by remember { mutableStateOf<Rol?>(null) }
                AnimatedContent(rol, transitionSpec = { fadeIn() togetherWith fadeOut() }, label = "app") {
                    if (it != null) App(it) else Login { r -> rol = r }
                }
            }
        }
    }
}

/* ---------- Login ---------- */

@Composable
fun Login(onIngresar: (Rol) -> Unit) {
    var rol by remember { mutableStateOf(Rol.Administrador) }
    var email by remember { mutableStateOf("") }
    var clave by remember { mutableStateOf("") }
    Box(Modifier.fillMaxSize().background(Brush.verticalGradient(listOf(NavyDeep, Navy, TealDark)))) {
        Column(Modifier.fillMaxSize().systemBarsPadding().padding(24.dp), verticalArrangement = Arrangement.Bottom) {
            Box(Modifier.size(84.dp).clip(RoundedCornerShape(26.dp)).background(Color.White), contentAlignment = Alignment.Center) {
                Image(painterResource(R.drawable.logo_consora), null, Modifier.size(70.dp))
            }
            Spacer(Modifier.height(24.dp))
            Text("Tu consorcio,\nen un solo lugar.", color = Color.White, fontSize = 34.sp, fontWeight = FontWeight.Bold, lineHeight = 40.sp)
            Spacer(Modifier.height(8.dp))
            Text("Expensas, votaciones, reuniones y proveedores.", color = Color.White.copy(.75f), fontSize = 15.sp)
            Spacer(Modifier.height(20.dp))
            Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(50)).background(Color.White.copy(.12f)).padding(4.dp)) {
                Rol.entries.forEach { r ->
                    Text(r.name, Modifier.weight(1f).clip(RoundedCornerShape(50)).background(if (r == rol) Color.White else Color.Transparent)
                        .clickable { rol = r }.padding(vertical = 10.dp), color = if (r == rol) Navy else Color.White,
                        fontSize = 13.sp, fontWeight = FontWeight.SemiBold, textAlign = androidx.compose.ui.text.style.TextAlign.Center)
                }
            }
            Spacer(Modifier.height(16.dp))
            Card(shape = RoundedCornerShape(28.dp), colors = CardDefaults.cardColors(Color.White)) {
                Column(Modifier.padding(20.dp)) {
                    Campo(email, { email = it }, "Correo electrónico", Icons.Rounded.Email, KeyboardType.Email)
                    Spacer(Modifier.height(12.dp))
                    Campo(clave, { clave = it }, "Contraseña", Icons.Rounded.Lock, KeyboardType.Password, oculto = true)
                    Text("¿Olvidaste tu contraseña?", color = TealDark, fontSize = 13.sp, fontWeight = FontWeight.Medium,
                        modifier = Modifier.align(Alignment.End).padding(vertical = 12.dp))
                    BotonPrincipal("Ingresar") { onIngresar(rol) }
                    Spacer(Modifier.height(10.dp))
                    OutlinedButton({ onIngresar(rol) }, Modifier.fillMaxWidth().height(54.dp), shape = RoundedCornerShape(18.dp),
                        border = androidx.compose.foundation.BorderStroke(1.dp, Linea)) {
                        Text("G", color = Color(0xFF4285F4), fontWeight = FontWeight.Black, fontSize = 18.sp)
                        Spacer(Modifier.width(10.dp))
                        Text("Continuar con Google", color = Navy, fontWeight = FontWeight.Medium)
                    }
                }
            }
            Spacer(Modifier.height(16.dp))
            Text("¿No tenés cuenta? Registrate", color = Color.White.copy(.85f), fontSize = 14.sp, modifier = Modifier.align(Alignment.CenterHorizontally))
        }
    }
}

@Composable
fun Campo(valor: String, cambio: (String) -> Unit, etiqueta: String, icono: ImageVector, tipo: KeyboardType, oculto: Boolean = false) {
    TextField(valor, cambio, Modifier.fillMaxWidth(), placeholder = { Text(etiqueta) }, singleLine = true,
        leadingIcon = { Icon(icono, null, tint = Gris) }, shape = RoundedCornerShape(18.dp),
        visualTransformation = if (oculto) PasswordVisualTransformation() else androidx.compose.ui.text.input.VisualTransformation.None,
        keyboardOptions = KeyboardOptions(keyboardType = tipo),
        colors = TextFieldDefaults.colors(focusedContainerColor = Fondo, unfocusedContainerColor = Fondo,
            focusedIndicatorColor = Color.Transparent, unfocusedIndicatorColor = Color.Transparent))
}

@Composable
fun BotonPrincipal(texto: String, onClick: () -> Unit) {
    Box(Modifier.fillMaxWidth().height(54.dp).clip(RoundedCornerShape(18.dp))
        .background(Brush.horizontalGradient(listOf(Navy, TealDark))).clickable(onClick = onClick), contentAlignment = Alignment.Center) {
        Text(texto, color = Color.White, fontWeight = FontWeight.SemiBold, fontSize = 16.sp)
    }
}

/* ---------- Estructura principal ---------- */

enum class Rol(val nombre: String, val iniciales: String) {
    Administrador("Franco", "FR"), Propietario("Carlos", "CP"), Proveedor("ElectroHogar", "EH")
}

data class Seccion(val titulo: String, val subtitulo: String, val icono: ImageVector, val pantalla: @Composable () -> Unit)

fun secciones(rol: Rol): List<Seccion> {
    val consorcios = Seccion("Consorcios", "Edificios que administrás", Icons.Rounded.Home) { Consorcios() }
    val marketplace = Seccion("Marketplace", "Proveedores para tus edificios", Icons.Rounded.ShoppingCart) { Marketplace() }
    val agenda = Seccion("Agenda", "Visitas, trabajos y vencimientos", Icons.Rounded.DateRange) { Agenda() }
    val chats = Seccion("Chats", "Conversaciones", Icons.Rounded.Email) { Chats() }
    val asistentes = Seccion("Asistentes", "Tu equipo de trabajo", Icons.Rounded.Person) { Asistentes() }
    val inicio = Seccion("Inicio", "Resumen de tu actividad", Icons.Rounded.Star) { Inicio(rol) }
    return when (rol) {
        Rol.Administrador -> listOf(consorcios, marketplace, agenda, chats, asistentes)
        Rol.Propietario -> listOf(inicio, Seccion("Mi edificio", "Edificio Norte · 4° B", Icons.Rounded.Home) { MiEdificio() },
            Seccion("Reservas", "Espacios comunes", Icons.Rounded.CheckCircle) { Reservas() }, agenda, chats)
        Rol.Proveedor -> listOf(inicio, Seccion("Reuniones", "Invitaciones de los consorcios", Icons.Rounded.DateRange) { Reuniones() },
            chats, Seccion("Marketplace", "Tu perfil y tus servicios", Icons.Rounded.ShoppingCart) { Marketplace() })
    }
}

@Composable
fun App(rol: Rol) {
    val secciones = remember(rol) { secciones(rol) }
    var actual by remember { mutableIntStateOf(0) }
    val s = secciones[actual]
    Box(Modifier.fillMaxSize().background(Fondo)) {
        Column(Modifier.fillMaxSize()) {
            Encabezado(s, rol)
            AnimatedContent(actual, transitionSpec = { fadeIn() togetherWith fadeOut() }, label = "seccion") { i ->
                Box(Modifier.fillMaxSize().offset(y = (-28).dp).clip(RoundedCornerShape(topStart = 32.dp, topEnd = 32.dp)).background(Fondo)) {
                    secciones[i].pantalla()
                }
            }
        }
        if (rol == Rol.Administrador && actual != 1) FloatingActionButton({}, Modifier.align(Alignment.BottomEnd).navigationBarsPadding().padding(end = 20.dp, bottom = 104.dp),
            shape = RoundedCornerShape(20.dp), containerColor = Teal, contentColor = Color.White) { Icon(Icons.Rounded.Add, null) }
        BarraNavegacion(secciones, actual, Modifier.align(Alignment.BottomCenter)) { actual = it }
    }
}

@Composable
fun Encabezado(s: Seccion, rol: Rol) {
    Box(Modifier.fillMaxWidth().background(Brush.linearGradient(listOf(NavyDeep, Navy, TealDark))).statusBarsPadding()
        .padding(start = 24.dp, end = 20.dp, top = 20.dp, bottom = 52.dp)) {
        Column(Modifier.align(Alignment.CenterStart)) {
            Text("Hola, ${rol.nombre} 👋", color = Color.White.copy(.7f), fontSize = 14.sp)
            Text(s.titulo, color = Color.White, fontSize = 32.sp, fontWeight = FontWeight.Bold)
            Text(s.subtitulo, color = Color.White.copy(.7f), fontSize = 14.sp)
        }
        Row(Modifier.align(Alignment.TopEnd), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            BadgedBox(badge = { Badge(containerColor = Color(0xFFEF4444)) { Text("5") } }) {
                Box(Modifier.size(44.dp).clip(CircleShape).background(Color.White.copy(.15f))
                    .border(1.dp, Color.White.copy(.25f), CircleShape), contentAlignment = Alignment.Center) {
                    Icon(Icons.Rounded.Notifications, null, tint = Color.White)
                }
            }
            Avatar(rol.iniciales, 44.dp, Brush.linearGradient(listOf(Teal, Color(0xFF2DD4BF))))
        }
    }
}

@Composable
fun BarraNavegacion(secciones: List<Seccion>, actual: Int, modifier: Modifier, onCambio: (Int) -> Unit) {
    Row(modifier.navigationBarsPadding().padding(16.dp).fillMaxWidth().shadow(18.dp, RoundedCornerShape(28.dp))
        .clip(RoundedCornerShape(28.dp)).background(Color.White).padding(8.dp),
        horizontalArrangement = Arrangement.SpaceBetween) {
        secciones.forEachIndexed { i, s ->
            val sel = i == actual
            Column(Modifier.weight(1f).clip(RoundedCornerShape(20.dp)).clickable { onCambio(i) }.padding(vertical = 6.dp),
                horizontalAlignment = Alignment.CenterHorizontally) {
                Box(Modifier.clip(RoundedCornerShape(14.dp)).background(if (sel) Navy else Color.Transparent).padding(horizontal = 16.dp, vertical = 6.dp)) {
                    Icon(s.icono, null, tint = if (sel) Color.White else Gris, modifier = Modifier.size(22.dp))
                }
                Text(s.titulo, fontSize = 10.sp, color = if (sel) Navy else Gris, fontWeight = if (sel) FontWeight.SemiBold else FontWeight.Normal, maxLines = 1)
            }
        }
    }
}

/* ---------- Componentes comunes ---------- */

@Composable
fun Avatar(iniciales: String, tam: androidx.compose.ui.unit.Dp = 48.dp, fondo: Brush = Brush.linearGradient(listOf(Navy, TealDark))) {
    Box(Modifier.size(tam).clip(CircleShape).background(fondo), contentAlignment = Alignment.Center) {
        Text(iniciales, color = Color.White, fontWeight = FontWeight.SemiBold, fontSize = (tam.value * .34f).sp)
    }
}

@Composable
fun Tarjeta(modifier: Modifier = Modifier, contenido: @Composable ColumnScope.() -> Unit) {
    Column(modifier.fillMaxWidth().clip(RoundedCornerShape(24.dp)).background(Color.White).border(1.dp, Linea, RoundedCornerShape(24.dp)).padding(16.dp), content = contenido)
}

@Composable
fun Buscador(texto: String) {
    Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(18.dp)).background(Color.White).border(1.dp, Linea, RoundedCornerShape(18.dp)).padding(16.dp),
        verticalAlignment = Alignment.CenterVertically) {
        Icon(Icons.Rounded.Search, null, tint = Gris)
        Spacer(Modifier.width(10.dp))
        Text(texto, color = Gris, fontSize = 15.sp)
    }
}

@Composable
fun Pastilla(texto: String, fondo: Color, color: Color) {
    Text(texto, color = color, fontSize = 11.sp, fontWeight = FontWeight.SemiBold,
        modifier = Modifier.clip(RoundedCornerShape(50)).background(fondo).padding(horizontal = 10.dp, vertical = 4.dp))
}

@Composable
fun Lista(contenido: androidx.compose.foundation.lazy.LazyListScope.() -> Unit) {
    LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(start = 20.dp, end = 20.dp, top = 20.dp, bottom = 140.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp), content = contenido)
}

@Composable
fun Chips(opciones: List<String>) {
    var sel by remember { mutableIntStateOf(0) }
    Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        opciones.forEachIndexed { i, o ->
            Text(o, color = if (i == sel) Color.White else Navy, fontWeight = FontWeight.Medium, fontSize = 14.sp,
                modifier = Modifier.clip(RoundedCornerShape(50)).background(if (i == sel) Navy else Color.White)
                    .border(1.dp, if (i == sel) Navy else Linea, RoundedCornerShape(50)).clickable { sel = i }
                    .padding(horizontal = 16.dp, vertical = 9.dp))
        }
    }
}

/* ---------- Consorcios ---------- */

@Composable
fun Consorcios() {
    val accesos = listOf(
        "Votaciones" to Icons.Rounded.ThumbUp, "Reuniones" to Icons.Rounded.Phone, "Contratos" to Icons.Rounded.Create,
        "Historial" to Icons.Rounded.Refresh, "Trabajos" to Icons.Rounded.Build, "Facturas" to Icons.Rounded.List,
    )
    Lista {
        item {
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Resumen("Expensas cobradas", "87%", Modifier.weight(1f), true)
                Resumen("Votaciones abiertas", "3", Modifier.weight(1f), false)
            }
        }
        item { Buscador("Buscar por nombre o dirección") }
        item {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                accesos.chunked(3).forEach { fila ->
                    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        fila.forEach { (t, ic) ->
                            Column(Modifier.weight(1f).clip(RoundedCornerShape(22.dp)).background(Color.White)
                                .border(1.dp, Linea, RoundedCornerShape(22.dp)).clickable {}.padding(vertical = 14.dp),
                                horizontalAlignment = Alignment.CenterHorizontally) {
                                Box(Modifier.size(42.dp).clip(RoundedCornerShape(14.dp)).background(Tonal), contentAlignment = Alignment.Center) {
                                    Icon(ic, null, tint = TealDark)
                                }
                                Spacer(Modifier.height(8.dp))
                                Text(t, fontSize = 13.sp, color = Navy, fontWeight = FontWeight.Medium)
                            }
                        }
                    }
                }
            }
        }
        item { Text("Tus edificios", fontWeight = FontWeight.Bold, fontSize = 18.sp, color = Navy, modifier = Modifier.padding(top = 6.dp)) }
        items(listOf(
            Triple("Edificio Norte", "Av. del Libertador 6200, CABA", "54 unidades"),
            Triple("Edificio San Martín", "San Martín 850, CABA", "32 unidades"),
            Triple("Torre Belgrano", "Cabildo 2100, CABA", "78 unidades"),
        )) { (n, d, u) -> Edificio(n, d, u) }
    }
}

@Composable
fun Resumen(titulo: String, valor: String, modifier: Modifier, oscuro: Boolean) {
    Column(modifier.clip(RoundedCornerShape(24.dp))
        .background(if (oscuro) Brush.linearGradient(listOf(Navy, TealDark)) else Brush.linearGradient(listOf(Color.White, Color.White)))
        .border(1.dp, if (oscuro) Color.Transparent else Linea, RoundedCornerShape(24.dp)).padding(18.dp)) {
        Text(valor, fontSize = 28.sp, fontWeight = FontWeight.Bold, color = if (oscuro) Color.White else Navy)
        Text(titulo, fontSize = 13.sp, color = if (oscuro) Color.White.copy(.75f) else Gris)
    }
}

@Composable
fun Edificio(nombre: String, direccion: String, unidades: String) {
    Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(26.dp)).background(Color.White).border(1.dp, Linea, RoundedCornerShape(26.dp))) {
        Box(Modifier.fillMaxWidth().height(130.dp).background(Brush.linearGradient(listOf(Color(0xFF1E3A8A), TealDark, Color(0xFF5EEAD4))))) {
            Box(Modifier.padding(14.dp)) { Pastilla(unidades, Color.White.copy(.22f), Color.White) }
            Column(Modifier.align(Alignment.BottomStart).padding(16.dp)) {
                Text(nombre, color = Color.White, fontSize = 22.sp, fontWeight = FontWeight.Bold)
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.Rounded.LocationOn, null, tint = Color.White.copy(.85f), modifier = Modifier.size(14.dp))
                    Text(" $direccion", color = Color.White.copy(.85f), fontSize = 13.sp)
                }
            }
        }
        Row(Modifier.fillMaxWidth().padding(14.dp), horizontalArrangement = Arrangement.SpaceBetween) {
            Dato("2", "Facturas"); Dato("1", "Votación"); Dato("12/12", "Reunión"); Dato("$ 1,2 M", "Fondo")
        }
    }
}

@Composable
fun Dato(valor: String, etiqueta: String) {
    Column(horizontalAlignment = Alignment.CenterHorizontally) {
        Text(valor, fontWeight = FontWeight.Bold, color = Navy, fontSize = 15.sp)
        Text(etiqueta, color = Gris, fontSize = 12.sp)
    }
}

/* ---------- Marketplace ---------- */

@Composable
fun Marketplace() {
    Lista {
        item { Buscador("Buscar por nombre o servicio") }
        item { Chips(listOf("Todos", "Ascensores", "Plomería", "Electricidad", "Limpieza", "Jardinería")) }
        items(listOf(
            Triple("AscenSur Ascensores", "Ascensores", 4.8), Triple("CIMECO Ingeniería", "Mantenimiento", 4.6),
            Triple("ElectroHogar SRL", "Electricidad", 4.7), Triple("Jorge Ruiz Plomería", "Plomería", 4.5),
            Triple("Limpieza Total", "Limpieza", 5.0), Triple("Jardines Verdes", "Jardinería", 4.2),
        )) { (n, r, e) ->
            Tarjeta(Modifier.clickable {}) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Avatar(n.split(" ").take(2).joinToString("") { it.take(1) }, 52.dp)
                    Spacer(Modifier.width(14.dp))
                    Column(Modifier.weight(1f)) {
                        Text(n, fontWeight = FontWeight.SemiBold, color = Navy, fontSize = 16.sp)
                        Spacer(Modifier.height(4.dp))
                        Pastilla(r, Tonal, TealDark)
                    }
                    Row(Modifier.clip(RoundedCornerShape(12.dp)).background(Color(0xFFFFF7E6)).padding(horizontal = 8.dp, vertical = 4.dp),
                        verticalAlignment = Alignment.CenterVertically) {
                        Icon(Icons.Rounded.Star, null, tint = Color(0xFFF59E0B), modifier = Modifier.size(16.dp))
                        Text(" $e", fontWeight = FontWeight.SemiBold, color = Navy, fontSize = 13.sp)
                    }
                }
            }
        }
    }
}

/* ---------- Agenda ---------- */

@Composable
fun Agenda() {
    var dia by remember { mutableIntStateOf(1) }
    val dias = listOf("Lun" to "8", "Mar" to "9", "Mié" to "10", "Jue" to "11", "Vie" to "12", "Sáb" to "13", "Dom" to "14")
    Lista {
        item {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                dias.forEachIndexed { i, (d, n) ->
                    val sel = i == dia
                    Column(Modifier.weight(1f).clip(RoundedCornerShape(18.dp)).background(if (sel) Navy else Color.White)
                        .border(1.dp, if (sel) Navy else Linea, RoundedCornerShape(18.dp)).clickable { dia = i }.padding(vertical = 10.dp),
                        horizontalAlignment = Alignment.CenterHorizontally) {
                        Text(d, fontSize = 11.sp, color = if (sel) Color.White.copy(.7f) else Gris)
                        Text(n, fontSize = 18.sp, fontWeight = FontWeight.Bold, color = if (sel) Color.White else Navy)
                    }
                }
            }
        }
        items(listOf(
            listOf("10:00", "Visita técnica ascensor", "Edificio San Martín", "Visita"),
            listOf("14:30", "Fumigación de cocheras", "Edificio Norte", "Trabajo"),
            listOf("19:30", "Reunión de consorcio", "Edificio Norte · SUM", "Reunión"),
            listOf("Día", "Vencimiento seguro edificio", "Torre Belgrano", "Vencimiento"),
        )) { (h, t, e, tipo) ->
            Row(Modifier.height(IntrinsicSize.Min)) {
                Column(Modifier.width(56.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                    Text(h, fontWeight = FontWeight.Bold, color = Navy, fontSize = 14.sp)
                    Box(Modifier.padding(top = 6.dp).width(2.dp).fillMaxHeight().background(Linea))
                }
                Tarjeta(Modifier.weight(1f)) {
                    Pastilla(tipo, if (tipo == "Vencimiento") Color(0xFFFDECEC) else Tonal, if (tipo == "Vencimiento") Color(0xFFDC2626) else TealDark)
                    Spacer(Modifier.height(8.dp))
                    Text(t, fontWeight = FontWeight.SemiBold, color = Navy, fontSize = 16.sp)
                    Text(e, color = Gris, fontSize = 13.sp)
                }
            }
        }
    }
}

/* ---------- Chats ---------- */

@Composable
fun Chats() {
    Lista {
        item { Buscador("Buscar por nombre o mensaje") }
        items(listOf(
            listOf("Carlos Pérez", "Genial, gracias!", "14:37", "2"), listOf("CIMECO Ingeniería", "Te adjunto el presupuesto.", "Ayer", "0"),
            listOf("Ana Fernández", "Sí, va a ser en el SUM.", "Ayer", "1"), listOf("ElectroHogar SRL", "Perfecto, te lo mando mañana.", "05/12", "0"),
            listOf("AscenSur Ascensores", "Acepto la invitación.", "04/12", "0"), listOf("Camila Díaz", "Ya cargué las facturas.", "03/12", "0"),
        )) { (n, m, h, p) ->
            Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(22.dp)).background(Color.White).clickable {}.padding(14.dp),
                verticalAlignment = Alignment.CenterVertically) {
                Avatar(n.split(" ").take(2).joinToString("") { it.take(1) }, 50.dp)
                Spacer(Modifier.width(14.dp))
                Column(Modifier.weight(1f)) {
                    Text(n, fontWeight = FontWeight.SemiBold, color = Navy, fontSize = 16.sp)
                    Text(m, color = Gris, fontSize = 14.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                }
                Column(horizontalAlignment = Alignment.End) {
                    Text(h, color = if (p != "0") TealDark else Gris, fontSize = 12.sp)
                    if (p != "0") Box(Modifier.padding(top = 4.dp).size(20.dp).clip(CircleShape).background(Teal), contentAlignment = Alignment.Center) {
                        Text(p, color = Color.White, fontSize = 11.sp, fontWeight = FontWeight.Bold)
                    }
                }
            }
        }
    }
}

/* ---------- Asistentes ---------- */

@Composable
fun Asistentes() {
    Lista {
        item { Buscador("Buscar asistente") }
        items(listOf(
            Triple("Camila Díaz", "Edificio Norte · Torre Belgrano", true),
            Triple("Martín Gómez", "Edificio San Martín", true),
            Triple("Lucía Herrera", "Sin edificios asignados", false),
        )) { (n, e, activo) ->
            Tarjeta {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Avatar(n.split(" ").joinToString("") { it.take(1) }, 52.dp, Brush.linearGradient(listOf(Teal, Color(0xFF2DD4BF))))
                    Spacer(Modifier.width(14.dp))
                    Column(Modifier.weight(1f)) {
                        Text(n, fontWeight = FontWeight.SemiBold, color = Navy, fontSize = 16.sp)
                        Text(e, color = Gris, fontSize = 13.sp)
                    }
                    Pastilla(if (activo) "Activo" else "Pendiente", if (activo) Tonal else Color(0xFFFFF7E6), if (activo) TealDark else Color(0xFFB45309))
                }
                Spacer(Modifier.height(14.dp))
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    listOf("Mensaje" to Icons.Rounded.Email, "Permisos" to Icons.Rounded.Settings).forEach { (t, ic) ->
                        Row(Modifier.weight(1f).clip(RoundedCornerShape(14.dp)).background(Fondo).clickable {}.padding(12.dp),
                            horizontalArrangement = Arrangement.Center, verticalAlignment = Alignment.CenterVertically) {
                            Icon(ic, null, tint = Navy, modifier = Modifier.size(18.dp))
                            Text("  $t", color = Navy, fontWeight = FontWeight.Medium, fontSize = 14.sp)
                        }
                    }
                }
            }
        }
    }
}

/* ---------- Pantallas de propietario y proveedor ---------- */

@Composable
fun Inicio(rol: Rol) {
    val propietario = rol == Rol.Propietario
    Lista {
        item {
            Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(26.dp)).background(Brush.linearGradient(listOf(Navy, TealDark))).padding(20.dp)) {
                Text(if (propietario) "Expensas de diciembre" else "Trabajos este mes", color = Color.White.copy(.75f), fontSize = 14.sp)
                Text(if (propietario) "$ 148.500" else "$ 925.000", color = Color.White, fontSize = 34.sp, fontWeight = FontWeight.Bold)
                Text(if (propietario) "Vence el 15/12" else "3 contratos activos", color = Color.White.copy(.75f), fontSize = 13.sp)
                Spacer(Modifier.height(16.dp))
                Box(Modifier.clip(RoundedCornerShape(14.dp)).background(Color.White).clickable {}.padding(horizontal = 18.dp, vertical = 10.dp)) {
                    Text(if (propietario) "Pagar con Mercado Pago" else "Ver contratos", color = Navy, fontWeight = FontWeight.SemiBold, fontSize = 14.sp)
                }
            }
        }
        item {
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                if (propietario) { Resumen("Votaciones abiertas", "2", Modifier.weight(1f), false); Resumen("Próxima reunión", "12/12", Modifier.weight(1f), false) }
                else { Resumen("Reuniones", "2", Modifier.weight(1f), false); Resumen("Calificación", "4,7 ★", Modifier.weight(1f), false) }
            }
        }
        item { Text("Novedades", fontWeight = FontWeight.Bold, fontSize = 18.sp, color = Navy, modifier = Modifier.padding(top = 6.dp)) }
        items(if (propietario) listOf(
            Triple("Votación", "Impermeabilización de la terraza", "Cierra 15/12"),
            Triple("Cartelera", "Corte de agua el jueves de 9 a 13 h", "Administración"),
            Triple("Reunión", "Asamblea ordinaria en el SUM", "12/12 · 19:30"),
        ) else listOf(
            Triple("Invitación", "Presentación de propuestas: terraza", "Edificio Norte · 10/12"),
            Triple("Pago", "Factura 0003-00001245 acreditada", "$ 540.000"),
            Triple("Reseña", "Excelente trabajo, muy prolijos", "Edificio San Martín"),
        )) { (tipo, t, d) ->
            Tarjeta {
                Pastilla(tipo, Tonal, TealDark)
                Spacer(Modifier.height(8.dp))
                Text(t, fontWeight = FontWeight.SemiBold, color = Navy, fontSize = 16.sp)
                Text(d, color = Gris, fontSize = 13.sp)
            }
        }
    }
}

@Composable
fun MiEdificio() {
    Lista {
        item { Edificio("Edificio Norte", "Av. del Libertador 6200, CABA", "Unidad 4° B") }
        item {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                listOf(listOf("Expensas" to Icons.Rounded.List, "Votaciones" to Icons.Rounded.ThumbUp, "Reuniones" to Icons.Rounded.Phone),
                    listOf("Cartelera" to Icons.Rounded.Info, "Reclamos" to Icons.Rounded.Warning, "Documentos" to Icons.Rounded.Create)).forEach { fila ->
                    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        fila.forEach { (t, ic) ->
                            Column(Modifier.weight(1f).clip(RoundedCornerShape(22.dp)).background(Color.White)
                                .border(1.dp, Linea, RoundedCornerShape(22.dp)).clickable {}.padding(vertical = 14.dp),
                                horizontalAlignment = Alignment.CenterHorizontally) {
                                Box(Modifier.size(42.dp).clip(RoundedCornerShape(14.dp)).background(Tonal), contentAlignment = Alignment.Center) {
                                    Icon(ic, null, tint = TealDark)
                                }
                                Spacer(Modifier.height(8.dp))
                                Text(t, fontSize = 13.sp, color = Navy, fontWeight = FontWeight.Medium)
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
fun Reservas() {
    Lista {
        item { Chips(listOf("Todos", "SUM", "Parrilla", "Pileta", "Gimnasio")) }
        items(listOf(
            Triple("SUM", "Capacidad 40 personas", "Libre hoy"), Triple("Parrilla", "Terraza · 2 parrillas", "Libre hoy"),
            Triple("Pileta", "Temporada de verano", "Ocupada 16 a 18 h"), Triple("Gimnasio", "Planta baja", "Libre hoy"),
        )) { (n, d, e) ->
            Tarjeta {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Box(Modifier.size(52.dp).clip(RoundedCornerShape(16.dp)).background(Brush.linearGradient(listOf(Navy, TealDark))), contentAlignment = Alignment.Center) {
                        Icon(Icons.Rounded.Place, null, tint = Color.White)
                    }
                    Spacer(Modifier.width(14.dp))
                    Column(Modifier.weight(1f)) {
                        Text(n, fontWeight = FontWeight.SemiBold, color = Navy, fontSize = 16.sp)
                        Text(d, color = Gris, fontSize = 13.sp)
                    }
                    Pastilla(e, if (e.startsWith("Libre")) Tonal else Color(0xFFFFF7E6), if (e.startsWith("Libre")) TealDark else Color(0xFFB45309))
                }
                Spacer(Modifier.height(12.dp))
                BotonPrincipal("Reservar") {}
            }
        }
    }
}

@Composable
fun Reuniones() {
    Lista {
        item { Chips(listOf("Próximas", "Pendientes", "Pasadas")) }
        items(listOf(
            listOf("Jue 10/12 · 20:00", "Presentación de propuestas: terraza", "Edificio Norte", "Confirmada"),
            listOf("Lun 14/12 · 10:00", "Relevamiento de luces de emergencia", "Edificio San Martín", "Pendiente"),
            listOf("Vie 18/12 · 18:30", "Revisión del tablero general", "Torre Belgrano", "Pendiente"),
        )) { (f, t, e, est) ->
            Tarjeta {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(f, color = TealDark, fontWeight = FontWeight.SemiBold, fontSize = 13.sp, modifier = Modifier.weight(1f))
                    Pastilla(est, if (est == "Confirmada") Tonal else Color(0xFFFFF7E6), if (est == "Confirmada") TealDark else Color(0xFFB45309))
                }
                Spacer(Modifier.height(6.dp))
                Text(t, fontWeight = FontWeight.SemiBold, color = Navy, fontSize = 16.sp)
                Text(e, color = Gris, fontSize = 13.sp)
                if (est == "Pendiente") {
                    Spacer(Modifier.height(12.dp))
                    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        Box(Modifier.weight(1f)) { BotonPrincipal("Aceptar") {} }
                        Box(Modifier.weight(1f).height(54.dp).clip(RoundedCornerShape(18.dp)).background(Fondo).clickable {}, contentAlignment = Alignment.Center) {
                            Text("Rechazar", color = Navy, fontWeight = FontWeight.SemiBold)
                        }
                    }
                }
            }
        }
    }
}
