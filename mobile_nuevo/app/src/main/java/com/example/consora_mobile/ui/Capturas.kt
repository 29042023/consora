package com.example.consora_mobile.ui

import android.view.WindowManager
import androidx.fragment.app.Fragment
import androidx.lifecycle.DefaultLifecycleObserver
import androidx.lifecycle.LifecycleOwner

/**
 * Bloquea las capturas y la grabación de pantalla mientras se ve esta pantalla
 * (datos de pago, DNI, facturas, contratos). Además, en "Recientes" se ve en blanco.
 * Al salir de la pantalla se vuelve a permitir.
 */
fun Fragment.bloquearCapturas() {
    viewLifecycleOwner.lifecycle.addObserver(object : DefaultLifecycleObserver {
        override fun onResume(owner: LifecycleOwner) {
            activity?.window?.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        }

        override fun onPause(owner: LifecycleOwner) {
            activity?.window?.clearFlags(WindowManager.LayoutParams.FLAG_SECURE)
        }
    })
}
