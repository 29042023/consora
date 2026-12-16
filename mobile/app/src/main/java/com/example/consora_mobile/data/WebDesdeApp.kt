package com.example.consora_mobile.data

import android.content.Intent
import android.net.Uri
import android.widget.Toast
import androidx.fragment.app.Fragment
import androidx.lifecycle.lifecycleScope
import com.example.consora_mobile.BuildConfig
import com.example.consora_mobile.R
import kotlinx.coroutines.launch
import org.json.JSONObject

/**
 * Abre una pantalla de la web con la misma sesión de la app (por ejemplo, para pagar con el botón de
 * Mercado Pago de la web). La app pide al servidor un enlace de un solo uso, que vence a los dos minutos.
 */
object WebDesdeApp {

    fun abrir(fragment: Fragment, destino: String) {
        val context = fragment.requireContext()
        val web = BuildConfig.CONSORA_WEB_URL.ifBlank { BuildConfig.CONSORA_API_URL }.trimEnd('/')
        Toast.makeText(context, R.string.pago_abriendo_web, Toast.LENGTH_SHORT).show()
        fragment.viewLifecycleOwner.lifecycleScope.launch {
            try {
                val r = ApiConsora.post(context, "/api/app/web/enlace/", JSONObject().put("ir", destino))
                fragment.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(web + r.getString("ruta"))))
            } catch (e: ApiConsora.ApiException) {
                Toast.makeText(context, e.message, Toast.LENGTH_LONG).show()
            } catch (e: android.content.ActivityNotFoundException) {
                Toast.makeText(context, R.string.registro_sin_web, Toast.LENGTH_LONG).show()
            }
        }
    }
}
