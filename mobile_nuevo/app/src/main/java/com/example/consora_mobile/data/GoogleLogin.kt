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

    /** Abre el selector de cuentas de Google y devuelve el mail elegido. */
    suspend fun elegirCuenta(activity: Activity): String {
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
            // Cuando el login pase por la API de Django, se manda credencial.idToken para validarlo en el servidor
            return GoogleIdTokenCredential.createFrom(credencial.data).id
        }
        throw Error("Google devolvió una credencial que no se reconoce.")
    }
}
