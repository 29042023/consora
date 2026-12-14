package com.example.consora_mobile.ui

/** Pantalla que sabe volver a cargar sus datos sin rearmarse: la usa la sincronización en vivo de MainActivity. */
interface Recargable {
    fun recargar()
}
