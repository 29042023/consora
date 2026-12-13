document.addEventListener("DOMContentLoaded", () => {

    /* =========================
       HELPERS
    ========================= */

    const showMessage = (element, message, type = "success") => {
        element.textContent = message;
        element.className = `form-message text-${type}`;
    };


    /* =========================
       PASSWORD TOGGLE
    ========================= */

    const password = document.getElementById("password");
    const togglePassword = document.getElementById("togglePassword");

    togglePassword.addEventListener("click", () => {

        const isPassword = password.type === "password";

        password.type = isPassword ? "text" : "password";

        togglePassword.innerHTML = isPassword
            ? '<i class="bi bi-eye-slash"></i>'
            : '<i class="bi bi-eye"></i>';

        togglePassword.setAttribute(
            "aria-label",
            isPassword
                ? "Ocultar contraseña"
                : "Mostrar contraseña"
        );
    });


    /* =========================
       LOGIN
       (validación de formato en el cliente; la autenticación real
       la hace Django al recibir el POST — por eso NO hacemos
       preventDefault cuando el formulario es válido)
    ========================= */

    const loginForm = document.getElementById("loginForm");

    loginForm.addEventListener("submit", (event) => {

        if (!loginForm.checkValidity()) {
            event.preventDefault();
            loginForm.classList.add("was-validated");
            return;
        }

        // Formulario válido: se envía normal (POST a Django).
        // No hacemos event.preventDefault() acá a propósito.
    });


    /* =========================
       GOOGLE LOGIN
    ========================= */

    const googleLogin = document.getElementById("googleLogin");

    googleLogin.addEventListener("click", () => {

        // Inicio de sesión real con Google (OAuth en Django). "Recordarme" también aplica.
        googleLogin.disabled = true;

        googleLogin.innerHTML = `
            <span class="spinner-border spinner-border-sm"></span>
            <span>Conectando con Google...</span>
        `;

        const recordar = document.getElementById("remember").checked ? "1" : "0";
        window.location.href = `/google/login/?recordar=${recordar}`;
    });


    /* =========================
       REGISTER MODAL
    ========================= */

    const registerModalElement =
        document.getElementById("registerModal");

    const registerModal =
        new bootstrap.Modal(registerModalElement);

    document.getElementById("openRegister")
        .addEventListener("click", () => {
            registerModal.show();
        });

    // Viene del botón "Registrarme" del header (login/?registro=1): abrir el registro directamente
    if (new URLSearchParams(window.location.search).has("registro")) {
        registerModal.show();
    }


    const registerForm =
        document.getElementById("registerForm");

    const registerMessage =
        document.getElementById("registerMessage");

    const registerRole = document.getElementById("registerRole");
    const registerAdminFields = document.getElementById("registerAdminFields");
    const registerRoleInfo = document.getElementById("registerRoleInfo");
    const registerSubmit = document.getElementById("registerSubmit");
    const camposAdmin = ["registerDni", "registerMatricula", "registerEnte", "registerCertificado"]
        .map((id) => document.getElementById(id));

    // Los propietarios los da de alta su administración; las administraciones pasan por la verificación
    const AVISOS_ROL = {
        propietario: 'Las cuentas de propietarios y residentes las crea la administración de tu edificio. ¿Tu edificio todavía no está en CONSORA? <a href="/registro/edificio/">Pedí el alta del edificio</a> y a cada vecino le llega su acceso.',
        proveedor: "Por ahora las cuentas de proveedor las da de alta el equipo de CONSORA. Escribinos desde la sección Contacto de la página de inicio.",
    };

    const actualizarRol = () => {
        const rol = registerRole.value;
        const esAdmin = rol === "administracion";
        registerAdminFields.classList.toggle("d-none", !esAdmin);
        camposAdmin.forEach((campo) => { campo.required = esAdmin; });
        registerRoleInfo.classList.toggle("d-none", !AVISOS_ROL[rol]);
        registerRoleInfo.innerHTML = AVISOS_ROL[rol] ? `<i class="bi bi-info-circle"></i><span>${AVISOS_ROL[rol]}</span>` : "";
        registerSubmit.disabled = Boolean(AVISOS_ROL[rol]);
        registerSubmit.querySelector("span").textContent = esAdmin ? "Enviar solicitud" : "Crear cuenta";
    };
    registerRole.addEventListener("change", actualizarRol);

    registerForm.addEventListener("submit", async (event) => {

        event.preventDefault();

        if (!registerForm.checkValidity()) {
            registerForm.classList.add("was-validated");
            showMessage(registerMessage, "Revisá los campos marcados.", "danger");
            return;
        }

        const password1 = document.getElementById("registerPassword").value;
        const password2 = document.getElementById("registerPassword2").value;

        if (password1 !== password2) {
            showMessage(registerMessage, "Las contraseñas no coinciden.", "danger");
            return;
        }
        if (registerRole.value !== "administracion") {
            return;
        }

        registerSubmit.disabled = true;
        showMessage(registerMessage, "Enviando tu solicitud...", "secondary");
        try {
            const respuesta = await fetch(registerForm.action, {
                method: "POST",
                body: new FormData(registerForm),
                headers: { "X-Requested-With": "XMLHttpRequest" },
            });
            const datos = await respuesta.json();
            if (!respuesta.ok) {
                showMessage(registerMessage, (datos.errores || ["No se pudo enviar la solicitud."]).join(" "), "danger");
                return;
            }
            registerForm.reset();
            registerForm.classList.remove("was-validated");
            actualizarRol();
            showMessage(registerMessage, datos.mensaje, "success");
        } catch (error) {
            showMessage(registerMessage, "No pudimos conectarnos. Probá de nuevo en unos minutos.", "danger");
        } finally {
            registerSubmit.disabled = Boolean(AVISOS_ROL[registerRole.value]);
        }
    });


    /* =========================
       FORGOT PASSWORD
    ========================= */

    const forgotModalElement =
        document.getElementById("forgotModal");

    const forgotModal =
        new bootstrap.Modal(forgotModalElement);

    document.getElementById("forgotPassword")
        .addEventListener("click", (event) => {

            event.preventDefault();

            forgotModal.show();
        });


    const forgotForm =
        document.getElementById("forgotForm");

    const forgotMessage =
        document.getElementById("forgotMessage");

    forgotForm.addEventListener("submit", (event) => {

        event.preventDefault();

        if (!forgotForm.checkValidity()) {
            forgotForm.classList.add("was-validated");
            return;
        }

        showMessage(
            forgotMessage,
            "Si el email existe, recibirás las instrucciones para recuperar tu cuenta.",
            "success"
        );
    });

});