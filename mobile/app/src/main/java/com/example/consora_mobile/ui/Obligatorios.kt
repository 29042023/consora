package com.example.consora_mobile.ui

import android.text.Editable
import android.text.TextWatcher
import android.view.View
import android.view.ViewGroup
import android.widget.EditText
import androidx.appcompat.app.AlertDialog
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import com.google.android.material.textfield.TextInputLayout

/**
 * Campos obligatorios en todos los formularios de la app.
 * Antes de guardar, todo campo visible que esté vacío se marca y frena el envío,
 * salvo que su etiqueta (pista) diga "opcional" o tenga el tag "opcional".
 */
object Obligatorios {
    const val MENSAJE = "Completá este campo"

    /** Revisa los campos dentro de [vistas]. Devuelve true si están todos completos. */
    fun completos(vararg vistas: View?): Boolean {
        val faltan = vistas.filterNotNull().flatMap { campos(it) }
            .filter { it.isShown && it.isEnabled && it.text.toString().isBlank() && !esOpcional(it) }
        faltan.forEach { marcar(it) }
        faltan.firstOrNull()?.requestFocus()
        return faltan.isEmpty()
    }

    private fun campos(v: View): List<EditText> = when (v) {
        is EditText -> listOf(v)
        is ViewGroup -> (0 until v.childCount).flatMap { campos(v.getChildAt(it)) }
        else -> emptyList()
    }

    private fun contenedor(campo: EditText): TextInputLayout? {
        var p = campo.parent
        while (p != null && p !is TextInputLayout) p = p.parent
        return p as? TextInputLayout
    }

    private fun esOpcional(campo: EditText): Boolean {
        if (campo.tag == "opcional") return true
        val textos = listOf(campo.hint, contenedor(campo)?.hint)
        return textos.any { it?.toString()?.contains("opcional", ignoreCase = true) == true }
    }

    private fun marcar(campo: EditText) {
        val til = contenedor(campo)
        if (til != null) til.error = MENSAJE else campo.error = MENSAJE
        if (campo.getTag(com.example.consora_mobile.R.id.obligatorio_vigilado) == null) {
            campo.setTag(com.example.consora_mobile.R.id.obligatorio_vigilado, true)
            campo.addTextChangedListener(object : TextWatcher {
                override fun beforeTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
                override fun onTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
                override fun afterTextChanged(s: Editable?) {
                    if (!s.isNullOrBlank()) { if (til != null) til.error = null else campo.error = null }
                }
            })
        }
    }
}

/**
 * Muestra el diálogo con un botón principal que no lo cierra mientras falten campos obligatorios
 * dentro de [formulario]. Con todo completo, cierra el diálogo y ejecuta [accion].
 */
fun MaterialAlertDialogBuilder.mostrarValidando(textoBoton: CharSequence, formulario: View, accion: () -> Unit): AlertDialog {
    setPositiveButton(textoBoton, null)
    val dialogo = create()
    dialogo.setOnShowListener {
        dialogo.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener {
            if (Obligatorios.completos(formulario)) { dialogo.dismiss(); accion() }
        }
    }
    dialogo.show()
    return dialogo
}

fun MaterialAlertDialogBuilder.mostrarValidando(textoBoton: Int, formulario: View, accion: () -> Unit): AlertDialog =
    mostrarValidando(context.getString(textoBoton), formulario, accion)
