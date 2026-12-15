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
}
