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
    const registerProveedorFields = document.getElementById("registerProveedorFields");
    const camposProveedor = ["registerProvDni", "registerProvPhone", "registerServicio", "registerZona", "registerDescripcion"]
        .map((id) => document.getElementById(id));

    // Los propietarios los da de alta su administración; las administraciones y los proveedores pasan por la revisión del equipo de CONSORA
    const AVISOS_ROL = {
        propietario: 'Las cuentas de propietarios y residentes las habilita el equipo de CONSORA junto con la administración de tu edificio: cuando el edificio está dado de alta, a cada vecino le llega su acceso por mail. ¿Tu edificio todavía no está en CONSORA? <a href="/registro/edificio/">Pedí el alta del edificio</a>.',
    };

    // Aviso emergente: cierra el registro y muestra el mensaje en su propia ventana
    const avisoAltaElement = document.getElementById("avisoAltaModal");
    const avisoAlta = new bootstrap.Modal(avisoAltaElement);
    const mostrarAvisoAlta = (titulo, html) => {
        document.getElementById("avisoAltaTitulo").textContent = titulo;
        document.getElementById("avisoAltaTexto").innerHTML = html;
        registerModalElement.addEventListener("hidden.bs.modal", () => avisoAlta.show(), { once: true });
        registerModal.hide();
    };

    const actualizarRol = () => {
        const rol = registerRole.value;
        const esAdmin = rol === "administracion";
        const esProveedor = rol === "proveedor";
        registerAdminFields.classList.toggle("d-none", !esAdmin);
        camposAdmin.forEach((campo) => { campo.required = esAdmin; });
        registerProveedorFields.classList.toggle("d-none", !esProveedor);
        camposProveedor.forEach((campo) => { campo.required = esProveedor; });
        // Los campos del otro grupo no se mandan (comparten nombres como dni y telefono)
        registerAdminFields.querySelectorAll("input").forEach((campo) => { campo.disabled = !esAdmin; });
        registerProveedorFields.querySelectorAll("input, textarea").forEach((campo) => { campo.disabled = !esProveedor; });
        registerRoleInfo.classList.toggle("d-none", !AVISOS_ROL[rol]);
        registerRoleInfo.innerHTML = AVISOS_ROL[rol] ? `<i class="bi bi-info-circle"></i><span>${AVISOS_ROL[rol]}</span>` : "";
        registerSubmit.disabled = false;
        registerSubmit.querySelector("span").textContent = esAdmin || esProveedor ? "Enviar solicitud" : "Crear cuenta";
    };
    // login/?registro=proveedor (botón «Soy proveedor» de la app): el registro abre con el rol ya elegido
    if (new URLSearchParams(window.location.search).get("registro") === "proveedor") registerRole.value = "proveedor";
    registerRole.addEventListener("change", actualizarRol);
    actualizarRol();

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
        // Los propietarios no se registran solos: con el formulario completo, se avisa quién habilita la cuenta
        if (AVISOS_ROL[registerRole.value]) {
            mostrarAvisoAlta("La habilita el equipo de CONSORA", AVISOS_ROL[registerRole.value]);
            return;
        }

        registerSubmit.disabled = true;
        showMessage(registerMessage, "Enviando tu solicitud...", "secondary");
        try {
            const destino = registerRole.value === "proveedor" ? registerForm.dataset.proveedor : registerForm.action;
            const respuesta = await fetch(destino, {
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
            showMessage(registerMessage, "", "success");
            mostrarAvisoAlta("Recibimos tu solicitud", datos.mensaje);
        } catch (error) {
            showMessage(registerMessage, "No pudimos conectarnos. Probá de nuevo en unos minutos.", "danger");
        } finally {
            registerSubmit.disabled = false;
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
    // Viene de «¿Olvidaste tu contraseña?» de la plataforma (login/?olvide=1): abrir la recuperación
    if (new URLSearchParams(window.location.search).has("olvide")) {
        forgotModal.show();
    }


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

        // Pide el enlace al servidor; la respuesta es la misma exista o no la cuenta
        const boton = forgotForm.querySelector("button[type=submit]");
        boton.disabled = true;
        fetch("/recuperar/", { method: "POST", body: new FormData(forgotForm), credentials: "same-origin" })
            .then((r) => r.json())
            .then((d) => showMessage(forgotMessage, d.mensaje, "success"))
            .catch(() => showMessage(forgotMessage, "No pudimos enviar el pedido. Probá de nuevo en unos minutos.", "danger"))
            .finally(() => { boton.disabled = false; });
    });

});