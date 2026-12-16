package com.example.consora_mobile

import android.content.Intent
import android.os.Bundle
import android.app.Activity
import com.example.consora_mobile.data.MercadoPago
import com.example.consora_mobile.data.SessionManager

/**
 * Recibe la vuelta del navegador: el checkout de Mercado Pago (consora://pago?estado=...&ref=...)
 * o la vinculación de la cuenta de Google (consora://google?resultado=...).
 * Guarda el resultado y vuelve a la pantalla desde donde se abrió.
 */
class PagoRetornoActivity : Activity() {

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        intent?.data?.let {
            when (it.host) {
                "google" -> com.example.consora_mobile.data.GoogleVinculo.recibir(it)
                "login" -> com.example.consora_mobile.data.GoogleLogin.recibir(it)
                else -> MercadoPago.recibir(it)
            }
        }
        val destino = if (SessionManager(this).isLoggedIn) MainActivity::class.java else LoginActivity::class.java
        startActivity(Intent(this, destino).addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP))
        finish()
    }
}
