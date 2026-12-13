package com.example.consora_mobile

import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.view.View
import android.widget.Button
import android.widget.TextView
import androidx.activity.enableEdgeToEdge
import androidx.appcompat.app.AppCompatActivity
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.lifecycle.lifecycleScope
import com.example.consora_mobile.data.EstadoServicios
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/**
 * Pantalla cuando la base de datos no responde: edificio en refacción, aviso de que se va a
 * intentar más tarde y botón para reintentar (además se reintenta sola cada minuto).
 */
class BaseCaidaActivity : AppCompatActivity() {

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContentView(R.layout.activity_base_caida)
        ViewCompat.setOnApplyWindowInsetsListener(findViewById(R.id.main)) { v, insets ->
            val bars = insets.getInsets(WindowInsetsCompat.Type.systemBars())
            v.setPadding(bars.left, bars.top, bars.right, bars.bottom)
            insets
        }
        findViewById<View>(R.id.puntoEstado).animate().alpha(0.3f).setDuration(700)
            .withEndAction { titilar(findViewById(R.id.puntoEstado)) }.start()
        findViewById<Button>(R.id.btnReintentar).setOnClickListener { reintentar(manual = true) }

        // Reintento automático cada minuto
        lifecycleScope.launch {
            while (true) {
                delay(60_000)
                reintentar(manual = false)
            }
        }
    }

    private fun titilar(v: View) {
        v.animate().alpha(if (v.alpha < 0.5f) 1f else 0.3f).setDuration(700).withEndAction { titilar(v) }.start()
    }

    private fun reintentar(manual: Boolean) {
        val boton = findViewById<Button>(R.id.btnReintentar)
        val estado = findViewById<TextView>(R.id.tvReintento)
        boton.isEnabled = false
        estado.setText(R.string.base_caida_probando)
        lifecycleScope.launch {
            if (EstadoServicios.baseDisponible(this@BaseCaidaActivity)) {
                // Volvió: se arranca de nuevo la app desde la pantalla de carga
                startActivity(Intent(this@BaseCaidaActivity, SplashActivity::class.java)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TASK))
                finish()
            } else {
                boton.isEnabled = true
                estado.setText(if (manual) R.string.base_caida_sigue else R.string.base_caida_auto)
            }
        }
    }

    companion object {
        /** Abre la pantalla de mantenimiento y cierra todo lo demás. */
        fun abrir(context: Context) {
            context.startActivity(Intent(context, BaseCaidaActivity::class.java)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TASK))
        }
    }
}
