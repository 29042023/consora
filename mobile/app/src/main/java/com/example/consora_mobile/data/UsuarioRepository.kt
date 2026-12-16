package com.example.consora_mobile.data

import android.content.Context
import android.database.Cursor
import com.example.consora_mobile.R
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

/** Error de login con un mensaje listo para mostrar. */
/** [sinCuenta]: entró con Google y ese mail no tiene cuenta en CONSORA (la app ofrece crearla). */
class LoginException(message: String, val credencialesInvalidas: Boolean, val sinCuenta: Boolean = false) : Exception(message)

/**
 * Acceso a los usuarios guardados en la base local. Más adelante se puede
 * reemplazar por llamadas a la API de Django sin cambiar las pantallas.
 */
class UsuarioRepository(private val context: Context) {

    private val db get() = ConsoraDatabase.get(context).readableDatabase

    /**
     * Valida correo y contraseña; devuelve el usuario o lanza [LoginException].
     * Con la API configurada valida contra el servidor (la misma base que la web) y deja el token guardado.
     */
    suspend fun login(email: String, password: String): Usuario =
        if (ApiConsora.configurado) loginRemoto(email, password) else loginLocal(email, password)

    private suspend fun loginRemoto(email: String, password: String): Usuario {
        val remoto = try {
            ApiConsora.login(context, email, password)
        } catch (e: ApiConsora.ApiException) {
            throw LoginException(e.message ?: context.getString(R.string.error_login_invalid), credencialesInvalidas = e.codigo == 401)
        }
        return asegurarLocal(remoto, password)
    }

    /**
     * Mientras el resto de las pantallas siguen leyendo la base local, el usuario del servidor se
     * vincula con el local por el mail (si no existe, se crea con su nombre y su rol).
     */
    private suspend fun asegurarLocal(remoto: org.json.JSONObject, password: String): Usuario = withContext(Dispatchers.IO) {
        val mail = remoto.getString("mail")
        val w = ConsoraDatabase.get(context).writableDatabase
        val id = w.rawQuery("SELECT id_user FROM user WHERE mail = ? COLLATE NOCASE", arrayOf(mail))
            .use { c -> if (c.moveToFirst()) c.getLong(0) else null }
            ?: run {
                val rol = w.rawQuery("SELECT id_rol FROM roles WHERE rol = ?", arrayOf(remoto.getString("rol")))
                    .use { c -> if (c.moveToFirst()) c.getLong(0) else null }
                    ?: throw LoginException(context.getString(R.string.error_login_invalid), credencialesInvalidas = false)
                val activa = w.rawQuery("SELECT id_estado_cuenta FROM estados_cuenta WHERE estado = 'Activa'", null)
                    .use { c -> if (c.moveToFirst()) c.getLong(0) else null }
                w.insertOrThrow("user", null, android.content.ContentValues().apply {
                    put("mail", mail)
                    put("name_surname", remoto.optString("nombre", mail))
                    put("password", PasswordHasher.hash(password))
                    put("role", rol)
                    put("id_estado_cuenta", activa)
                })
            }
        findById(id)!!
    }

    private suspend fun loginLocal(email: String, password: String): Usuario = withContext(Dispatchers.IO) {
        val intentos = LoginIntentos(context)
        intentos.minutosBloqueado(email)?.let { minutos ->
            throw LoginException(context.getString(R.string.error_login_bloqueado, minutos), credencialesInvalidas = true)
        }
        val row = db.rawQuery(
            """SELECT u.id_user, u.password, e.estado
               FROM user u LEFT JOIN estados_cuenta e ON e.id_estado_cuenta = u.id_estado_cuenta
               WHERE u.mail = ? COLLATE NOCASE""",
            arrayOf(email),
        ).use { c -> if (c.moveToFirst()) Triple(c.getLong(0), c.getString(1), c.getStringOrNull(2)) else null }

        if (row == null || !PasswordHasher.check(password, row.second)) {
            intentos.registrarFallo(email)
            throw LoginException(context.getString(R.string.error_login_invalid), credencialesInvalidas = true)
        }
        if (row.third != null && row.third != "Activa") {
            throw LoginException(context.getString(R.string.error_login_inactive), credencialesInvalidas = false)
        }
        intentos.limpiar(email)
        findById(row.first)!!
    }

    /**
     * Login con Google. Con servidor, Django valida el ID token y devuelve el usuario; sin servidor
     * (modo local), se busca la cuenta por el mail que confirmó Credential Manager.
     */
    suspend fun loginConGoogle(cuenta: GoogleLogin.Cuenta): Usuario =
        if (ApiConsora.configurado) loginGoogleRemoto(cuenta.idToken) else loginGoogleLocal(cuenta.email)

    /** Ingreso con Google hecho en el navegador: canjea el código por el token y devuelve el usuario. */
    suspend fun loginConCodigoGoogle(codigo: String): Usuario {
        val remoto = try {
            ApiConsora.loginGoogleCodigo(context, codigo)
        } catch (e: ApiConsora.ApiException) {
            throw LoginException(e.message ?: context.getString(R.string.error_login_invalid), credencialesInvalidas = false)
        }
        GoogleVinculo.sugerencia = remoto.optString("sugerir_meet").ifBlank { null }
        return asegurarLocal(remoto, java.util.UUID.randomUUID().toString())
    }

    private suspend fun loginGoogleRemoto(idToken: String): Usuario {
        val remoto = try {
            ApiConsora.loginGoogle(context, idToken)
        } catch (e: ApiConsora.ApiException) {
            throw LoginException(e.message ?: context.getString(R.string.error_login_invalid), credencialesInvalidas = false,
                sinCuenta = e.codigo == 404)
        }
        // Administración sin Meet vinculado: después de entrar se le ofrece usar esta cuenta de Google
        GoogleVinculo.sugerencia = remoto.optString("sugerir_meet").ifBlank { null }
        // La copia local no se usa para entrar con contraseña: queda con una clave al azar
        return asegurarLocal(remoto, java.util.UUID.randomUUID().toString())
    }

    private suspend fun loginGoogleLocal(email: String): Usuario = withContext(Dispatchers.IO) {
        val row = db.rawQuery(
            """SELECT u.id_user, e.estado
               FROM user u LEFT JOIN estados_cuenta e ON e.id_estado_cuenta = u.id_estado_cuenta
               WHERE u.mail = ? COLLATE NOCASE""",
            arrayOf(email),
        ).use { c -> if (c.moveToFirst()) c.getLong(0) to c.getStringOrNull(1) else null }
            ?: throw LoginException(context.getString(R.string.error_google_sin_cuenta, email), credencialesInvalidas = false, sinCuenta = true)
        if (row.second != null && row.second != "Activa") {
            throw LoginException(context.getString(R.string.error_login_inactive), credencialesInvalidas = false)
        }
        LoginIntentos(context).limpiar(email)
        findById(row.first)!!
    }

    suspend fun getById(id: Long): Usuario? = withContext(Dispatchers.IO) { findById(id) }

    private fun findById(id: Long): Usuario? =
        db.rawQuery(
            """SELECT u.id_user, u.name_surname, u.mail, u.img, r.rol, u.dni, u.phone,
                      u.date_nacimiento, e.estado, u.created_at,
                      (SELECT COUNT(*) FROM consorcio c WHERE c.representante = u.id_user),
                      a.matricula, a.fecha_alta_matricula, a.ente_otorgante
               FROM user u
               JOIN roles r ON r.id_rol = u.role
               LEFT JOIN estados_cuenta e ON e.id_estado_cuenta = u.id_estado_cuenta
               LEFT JOIN administrador a ON a.id_user = u.id_user
               WHERE u.id_user = ?""",
            arrayOf(id.toString()),
        ).use { c ->
            if (!c.moveToFirst()) return null
            Usuario(
                id = c.getLong(0),
                nameSurname = c.getString(1),
                mail = c.getString(2),
                img = c.getStringOrNull(3),
                rol = c.getString(4),
                dni = c.getStringOrNull(5),
                phone = c.getStringOrNull(6),
                dateNacimiento = c.getStringOrNull(7),
                estadoCuenta = c.getStringOrNull(8),
                createdAt = c.getString(9),
                cantidadConsorcios = c.getInt(10),
                administrador = c.getStringOrNull(11)?.let { matricula ->
                    Usuario.DatosAdministrador(matricula, c.getStringOrNull(12), c.getStringOrNull(13))
                },
            )
        }
}

private fun Cursor.getStringOrNull(index: Int): String? = if (isNull(index)) null else getString(index)
