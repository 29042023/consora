import java.util.Properties

// Credenciales de las integraciones, en local.properties (no se suben al repositorio):
//   MP_ACCESS_TOKEN_PRUEBA=TEST-...   Access Token de PRUEBA de Mercado Pago (nunca el de producción)
//   CONSORA_WEB_URL=https://...       dominio de la web; Mercado Pago vuelve ahí y la web redirige a la app
//   GOOGLE_WEB_CLIENT_ID=...apps.googleusercontent.com   ID de cliente "Aplicación web" de Google Cloud
//   CONSORA_API_URL=https://...       backend Django (Render): login y consorcios salen de la misma base que la web
// Si faltan, el pago con Mercado Pago sigue simulado y el botón de Google avisa que no está configurado.
val integraciones = Properties().apply {
    rootProject.file("local.properties").takeIf { it.exists() }?.inputStream()?.use { load(it) }
}
// También se puede pasar al compilar: ./gradlew assembleDebug -PCONSORA_API_URL=https://...
fun integracion(clave: String) = "\"" + (findProperty(clave)?.toString() ?: integraciones.getProperty(clave, "")).trim() + "\""

plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.android)
}

android {
    namespace = "com.example.consora_mobile"
    compileSdk = 36

    defaultConfig {
        applicationId = "com.example.consora_mobile"
        minSdk = 26
        targetSdk = 36
        versionCode = 1
        versionName = "1.0"

        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"

        buildConfigField("String", "MP_ACCESS_TOKEN_PRUEBA", integracion("MP_ACCESS_TOKEN_PRUEBA"))
        buildConfigField("String", "CONSORA_WEB_URL", integracion("CONSORA_WEB_URL"))
        buildConfigField("String", "GOOGLE_WEB_CLIENT_ID", integracion("GOOGLE_WEB_CLIENT_ID"))
        buildConfigField("String", "CONSORA_API_URL", integracion("CONSORA_API_URL"))
    }

    buildFeatures {
        buildConfig = true
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_11
        targetCompatibility = JavaVersion.VERSION_11
    }
    kotlinOptions {
        jvmTarget = "11"
    }
}

dependencies {

    implementation(libs.androidx.core.ktx)
    implementation(libs.androidx.appcompat)
    implementation(libs.material)
    implementation(libs.androidx.activity)
    implementation(libs.androidx.constraintlayout)
    implementation(libs.androidx.lifecycle.runtime.ktx)
    // Lectura de comprobantes de pago en el teléfono (OCR sin conexión)
    implementation(libs.mlkit.text.recognition)
    // Iniciar sesión con Google (Credential Manager)
    implementation(libs.androidx.credentials)
    implementation(libs.androidx.credentials.play.services)
    implementation(libs.googleid)
    testImplementation(libs.junit)
    androidTestImplementation(libs.androidx.junit)
    androidTestImplementation(libs.androidx.espresso.core)
}