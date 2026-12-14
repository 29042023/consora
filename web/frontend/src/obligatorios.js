/*
 * Campos obligatorios en todos los formularios.
 * Al enviar un formulario, todo campo visible que esté vacío bloquea el envío,
 * salvo que su etiqueta o su texto de ejemplo digan "opcional" (o tenga data-opcional).
 * Se usa en el panel clásico (Django) y en la app de React.
 */
(function () {
    if (window.__consoraObligatorios) return;
    window.__consoraObligatorios = true;

    var SIN_VALIDAR = ['hidden', 'checkbox', 'radio', 'submit', 'button', 'reset', 'image', 'search', 'range', 'color'];

    function etiqueta(campo) {
        if (campo.id) {
            var porId = campo.form && campo.form.querySelector('label[for="' + campo.id + '"]');
            if (porId) return porId.textContent;
        }
        var envolvente = campo.closest('label');
        if (envolvente) return envolvente.textContent;
        // La etiqueta suele estar antes del campo, en el mismo bloque o en el bloque que lo contiene
        var nodo = campo;
        for (var nivel = 0; nivel < 4 && nodo && nodo !== campo.form; nivel++) {
            var previo = nodo.previousElementSibling;
            while (previo) {
                if (previo.tagName === 'LABEL' || previo.classList.contains('form-label')) return previo.textContent;
                if (previo.matches('input, select, textarea') || previo.querySelector('input, select, textarea')) break;
                previo = previo.previousElementSibling;
            }
            nodo = nodo.parentElement;
        }
        return '';
    }

    function esOpcional(campo) {
        if (campo.closest('[data-opcional]')) return true;
        var textos = [etiqueta(campo), campo.placeholder || '', campo.getAttribute('aria-label') || ''];
        return textos.some(function (t) { return /opcional/i.test(t); });
    }

    function vacio(campo) {
        if (campo.type === 'file') return !campo.files || campo.files.length === 0;
        return String(campo.value || '').trim() === '';
    }

    function visible(campo) {
        return campo.getClientRects().length > 0;
    }

    function limpiar(e) {
        var campo = e.target;
        if (campo && campo.classList && campo.classList.contains('falta-completar')) {
            campo.classList.remove('falta-completar', 'is-invalid');
            campo.setCustomValidity('');
        }
    }
    document.addEventListener('input', limpiar, true);
    document.addEventListener('change', limpiar, true);

    function camposFaltantes(campos) {
        return Array.prototype.filter.call(campos, function (campo) {
            if (!campo.matches || !campo.matches('input, select, textarea')) return false;
            if (campo.tagName === 'INPUT' && SIN_VALIDAR.indexOf(campo.type) !== -1) return false;
            if (campo.disabled || campo.readOnly || !visible(campo)) return false;
            return vacio(campo) && !esOpcional(campo);
        });
    }

    function marcar(e, faltan) {
        e.preventDefault();
        e.stopImmediatePropagation();
        faltan.forEach(function (campo) { campo.classList.add('falta-completar', 'is-invalid'); });
        var primero = faltan[0];
        primero.setCustomValidity(faltan.length > 1
            ? 'Completá este campo. Faltan ' + faltan.length + ' campos obligatorios.'
            : 'Completá este campo obligatorio.');
        primero.focus();
        primero.reportValidity();
    }

    // Formularios de verdad (<form>)
    document.addEventListener('submit', function (e) {
        var form = e.target;
        if (!(form instanceof HTMLFormElement)) return;
        if ((form.getAttribute('method') || '').toLowerCase() === 'get') return;
        if (form.hasAttribute('data-sin-validar')) return;
        if (e.submitter && e.submitter.formNoValidate) return;
        var faltan = camposFaltantes(form.elements);
        if (faltan.length) marcar(e, faltan);
    }, true);

    // Ventanas y bloques que guardan con un botón (sin <form>): se valida el botón principal
    document.addEventListener('click', function (e) {
        var boton = e.target.closest && e.target.closest('button, .btn');
        if (!boton || boton.disabled || boton.closest('form')) return;
        if (boton.hasAttribute('data-sin-validar')) return;
        var clase = ' ' + boton.className + ' ';
        var principal = boton.hasAttribute('data-validar') || /\sbtn-(primary|success|danger|warning)\s/.test(clase);
        if (!principal) return;
        var contenedor = boton.closest('[data-formulario], .modal-content');
        if (!contenedor) return;
        var faltan = camposFaltantes(contenedor.querySelectorAll('input, select, textarea'));
        if (faltan.length) marcar(e, faltan);
    }, true);
})();
