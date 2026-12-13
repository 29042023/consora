// Alta de edificio: filas de unidades, generador por pisos y letras, y aviso de unidades o mails repetidos
document.addEventListener("DOMContentLoaded", () => {
    const cuerpo = document.getElementById("filasUnidades");
    if (!cuerpo) return;
    const modelo = document.getElementById("filaModelo");
    const miUnidad = document.getElementById("solicitante_unidad");
    const aviso = document.getElementById("avisoRepetidas");
    const resumen = document.getElementById("resumenUnidades");
    const clave = (t) => t.toLowerCase().replace(/[\s°º.\-_/]/g, "");

    const agregar = (nombre = "", mail = "") => {
        const fila = modelo.content.firstElementChild.cloneNode(true);
        fila.querySelector('[name="unidad_nombre"]').value = nombre;
        fila.querySelector('[name="unidad_mail"]').value = mail;
        cuerpo.appendChild(fila);
        return fila;
    };

    const revisar = () => {
        const filas = [...cuerpo.querySelectorAll("tr")];
        const nombres = {}, mails = {}, problemas = [];
        filas.forEach((f) => {
            const n = f.querySelector('[name="unidad_nombre"]'), m = f.querySelector('[name="unidad_mail"]');
            n.classList.remove("is-invalid"); m.classList.remove("is-invalid");
            const kn = clave(n.value), km = m.value.trim().toLowerCase();
            if (kn) { (nombres[kn] = nombres[kn] || []).push(n); }
            if (km) { (mails[km] = mails[km] || []).push(m); }
        });
        Object.values(nombres).filter((l) => l.length > 1).forEach((l) => {
            l.forEach((i) => i.classList.add("is-invalid")); problemas.push(`La unidad «${l[0].value}» está repetida.`);
        });
        Object.entries(mails).filter(([, l]) => l.length > 1).forEach(([mail, l]) => {
            l.forEach((i) => i.classList.add("is-invalid")); problemas.push(`El mail ${mail} está en más de una unidad.`);
        });
        aviso.classList.toggle("d-none", problemas.length === 0);
        aviso.textContent = problemas.join(" ");
        const conDatos = filas.filter((f) => f.querySelector('[name="unidad_nombre"]').value.trim());
        resumen.textContent = `${conDatos.length} unidad${conDatos.length === 1 ? "" : "es"}`;
        // "Tu unidad" se elige entre las cargadas
        const actual = miUnidad.value || miUnidad.dataset.valor;
        miUnidad.innerHTML = '<option value="">Elegí tu unidad...</option>' + conDatos
            .map((f) => f.querySelector('[name="unidad_nombre"]').value.trim())
            .map((n) => `<option${clave(n) === clave(actual || "") ? " selected" : ""}>${n.replace(/</g, "&lt;")}</option>`).join("");
        return problemas.length === 0;
    };

    if (!cuerpo.children.length) { for (let i = 0; i < 4; i++) agregar(); }
    document.getElementById("btnAgregar").addEventListener("click", () => { agregar().querySelector("input").focus(); revisar(); });
    cuerpo.addEventListener("click", (e) => {
        const b = e.target.closest(".btn-quitar");
        if (b && cuerpo.children.length > 1) { b.closest("tr").remove(); revisar(); }
    });
    cuerpo.addEventListener("input", revisar);
    document.getElementById("btnGenerar").addEventListener("click", () => {
        const desde = parseInt(document.getElementById("genDesde").value, 10);
        const hasta = parseInt(document.getElementById("genHasta").value, 10);
        const letras = document.getElementById("genLetras").value.split(",").map((l) => l.trim().toUpperCase()).filter(Boolean);
        if (isNaN(desde) || isNaN(hasta) || hasta < desde || !letras.length || (hasta - desde + 1) * letras.length > 400) return;
        // Se quitan las filas vacías y se agregan las que falten, sin repetir
        [...cuerpo.querySelectorAll("tr")].forEach((f) => {
            if (!f.querySelector('[name="unidad_nombre"]').value.trim() && !f.querySelector('[name="unidad_mail"]').value.trim()) f.remove();
        });
        const ya = new Set([...cuerpo.querySelectorAll('[name="unidad_nombre"]')].map((i) => clave(i.value)));
        for (let p = desde; p <= hasta; p++) {
            letras.forEach((l) => {
                const nombre = p === 0 ? `PB ${l}` : `${p}° ${l}`;
                if (!ya.has(clave(nombre))) agregar(nombre);
            });
        }
        revisar();
    });
    document.getElementById("formEdificio").addEventListener("submit", (e) => {
        if (!revisar()) { e.preventDefault(); aviso.scrollIntoView({ behavior: "smooth", block: "center" }); }
    });
    revisar();
});
