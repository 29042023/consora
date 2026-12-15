package com.example.consora_mobile

import android.app.Application
import com.example.consora_mobile.ui.Tema

/** Al abrir la app se aplica el tema (claro u oscuro) que eligió el usuario. */
class ConsoraApp : Application() {
    override fun onCreate() {
        super.onCreate()
        Tema.aplicarGuardado(this)
    }
}
