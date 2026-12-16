package com.example.consora_mobile.data

import android.app.Activity
import androidx.credentials.CredentialManager
import androidx.credentials.CustomCredential
import androidx.credentials.GetCredentialRequest
import androidx.credentials.exceptions.GetCredentialCancellationException
import androidx.credentials.exceptions.GetCredentialException
import androidx.credentials.exceptions.NoCredentialException
import com.example.consora_mobile.BuildConfig
import com.google.android.libraries.identity.googleid.GetSignInWithGoogleOption
import com.google.android.libraries.identity.googleid.GoogleIdTokenCredential

/**
 * Iniciar sesión con Google para cuentas que ya existen en CONSORA (Credential Manager).
 *
 * Necesita GOOGLE_WEB_CLIENT_ID en local.properties (ID de cliente "Aplicación web" de
 * Google Cloud) y, en el mismo proyecto de Google Cloud, un cliente "Android" con el
 * paquete com.example.consora_mobile y la huella SHA-1 del certificado con que se firma la app.
 */
object GoogleLogin {

    class Cancelado : Exception()
    class Error(message: String) : Exception(message)

    val configurado: Boolean get() = BuildConfig.GOOGLE_WEB_CLIENT_ID.isNotBlank()

    /** Cuenta elegida: el mail y el ID token firmado por Google, que el servidor valida. */
    data class Cuenta(val email: String, val idToken: String)

    /** Abre el selector de cuentas de Google y devuelve la cuenta elegida. */
    suspend fun elegirCuenta(activity: Activity): Cuenta {
        val opcion = GetSignInWithGoogleOption.Builder(BuildConfig.GOOGLE_WEB_CLIENT_ID).build()
        val pedido = GetCredentialRequest.Builder().addCredentialOption(opcion).build()
        val respuesta = try {
            CredentialManager.create(activity).getCredential(activity, pedido)
        } catch (e: GetCredentialCancellationException) {
            throw Cancelado()
        } catch (e: NoCredentialException) {
            throw Error("No hay cuentas de Google en este teléfono.")
        } catch (e: GetCredentialException) {
            throw Error("No se pudo iniciar sesión con Google. Probá de nuevo.")
        }
        val credencial = respuesta.credential
        if (credencial is CustomCredential && credencial.type == GoogleIdTokenCredential.TYPE_GOOGLE_ID_TOKEN_CREDENTIAL) {
            val google = GoogleIdTokenCredential.createFrom(credencial.data)
            return Cuenta(google.id, google.idToken)
        }
        throw Error("Google devolvió una credencial que no se reconoce.")
    }

    // ---- Ingreso con Google en el navegador (con servidor) ----
    // La app abre /google/login/?volver=android; al terminar, el servidor vuelve con
    // consora://login?codigo=... (o ?error=sin_cuenta&mail=...), que recibe PagoRetornoActivity.

    /** Resultado de la vuelta del navegador: [codigo] para canjear, o [error] (y el [mail] si no tiene cuenta). */
    data class Vuelta(val codigo: String?, val error: String?, val mail: String?)

    private var vueltaPendiente: Vuelta? = null

    fun recibir(uri: android.net.Uri) {
        vueltaPendiente = Vuelta(uri.getQueryParameter("codigo"), uri.getQueryParameter("error"), uri.getQueryParameter("mail"))
    }

    /** Devuelve (y consume) la vuelta del navegador, si hubo. */
    fun tomarVuelta(): Vuelta? = vueltaPendiente.also { vueltaPendiente = null }

    /** Abre el ingreso con Google de CONSORA en el navegador. Devuelve false si no hay a dónde ir. */
    fun abrirEnNavegador(context: android.content.Context): Boolean {
        val web = BuildConfig.CONSORA_WEB_URL.ifBlank { BuildConfig.CONSORA_API_URL }.trimEnd('/')
        if (web.isBlank()) return false
        return try {
            context.startActivity(android.content.Intent(android.content.Intent.ACTION_VIEW,
                android.net.Uri.parse("$web/google/login/?volver=android")))
            true
        } catch (e: android.content.ActivityNotFoundException) {
            false
        }
    }
}
