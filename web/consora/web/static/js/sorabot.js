/* =====================================================
   CONSORA - SORA-BOT
   Asistente guiado: responde según quién lo usa (visitante o rol)
   y la pantalla en la que está, con botones que llevan a cada sección.
   Respuestas predefinidas y palabras clave: no usa servidor ni IA.
===================================================== */

(() => {

    if (window.SoraBot) return;

    // =================================================
    // AVATAR (SVG): un edificio sonriente con antena
    // =================================================

    const avatar = (clase = "") => `
        <svg class="sb-avatar ${clase}" viewBox="0 0 120 120" aria-hidden="true">
            <g class="sb-bob">
                <line x1="60" y1="14" x2="60" y2="28" stroke="#10284f" stroke-width="4" stroke-linecap="round"/>
                <circle class="sb-luz" cx="60" cy="12" r="6" fill="#0f9ea6"/>
                <g class="sb-brazo">
                    <path d="M100 82 C108 74 111 64 110 54" stroke="#1d4ed8" stroke-width="9" stroke-linecap="round" fill="none"/>
                    <circle cx="110" cy="50" r="7" fill="#ffffff" stroke="#1d4ed8" stroke-width="3"/>
                </g>
                <rect x="22" y="28" width="76" height="84" rx="16" fill="#2563eb"/>
                <rect x="22" y="28" width="76" height="20" rx="10" fill="#1d4ed8"/>
                <rect x="31" y="52" width="58" height="34" rx="12" fill="#ffffff"/>
                <g class="sb-ojos">
                    <ellipse cx="48" cy="67" rx="5" ry="6" fill="#10284f"/>
                    <ellipse cx="72" cy="67" rx="5" ry="6" fill="#10284f"/>
                    <circle cx="49.6" cy="65" r="1.6" fill="#ffffff"/>
                    <circle cx="73.6" cy="65" r="1.6" fill="#ffffff"/>
                </g>
                <path d="M51 77 Q60 84 69 77" stroke="#10284f" stroke-width="3" stroke-linecap="round" fill="none"/>
                <circle cx="38" cy="77" r="3.4" fill="#f472b6" opacity=".35"/>
                <circle cx="82" cy="77" r="3.4" fill="#f472b6" opacity=".35"/>
                <rect x="33" y="92" width="12" height="9" rx="2.5" fill="#93c5fd"/>
                <rect x="75" y="92" width="12" height="9" rx="2.5" fill="#93c5fd"/>
                <rect x="52" y="92" width="16" height="20" rx="3" fill="#0f9ea6"/>
            </g>
        </svg>
    `;


    // =================================================
    // ROLES
    // =================================================

    // visitante | propietario | admin | asistente | proveedor | sistema
    const rolDe = (u) => {
        if (!u) return "visitante";
        if (u.es_sistema) return "sistema";
        if (u.es_admin) return "admin";
        if (u.es_asistente) return "asistente";
        if (u.es_proveedor) return "proveedor";
        return "propietario";
    };

    const NOMBRE_ROL = {
        visitante: "visitante",
        propietario: "propietario",
        admin: "administración",
        asistente: "asistente",
        proveedor: "proveedor",
        sistema: "administrador del sistema"
    };


    // =================================================
    // TEMAS
    // Cada tema tiene palabras clave y, por rol, sus mensajes (m),
    // sus botones (a) y el texto de la sugerencia (p).
    // Un botón lleva a una pantalla de la plataforma (ruta), a una
    // sección de la página de inicio (ancla) o a otra dirección (href).
    // =================================================

    const TEMAS = {

        pagos: {
            claves: ["pag", "factura", "expensa", "deuda", "mercado pago", "transferencia", "comprobante", "cbu", "alias", "liquidacion", "recargo", "venc", "cobr", "abonar", "plata", "debo"],
            por: {
                visitante: {
                    p: "¿Cómo se pagan las expensas?",
                    m: ["En CONSORA cada propietario paga su expensa desde la sección <b>Expensas</b>: con <b>Mercado Pago</b> o informando una <b>transferencia</b> con su comprobante.",
                        "Para eso tenés que ingresar con tu cuenta."],
                    a: [{ texto: "Iniciar sesión", href: "/login/" }]
                },
                propietario: {
                    p: "¿Cómo pago mis expensas?",
                    m: ["Las expensas se pagan desde <b>Expensas</b>. Tocá <b>Pagar expensa</b> y elegí:",
                        "• <b>Mercado Pago</b>: dinero en cuenta, débito o crédito; se acredita solo.<br>• <b>Transferencia bancaria</b>: transferí a la cuenta del consorcio (el CBU y el alias se copian con un toque), adjuntá el comprobante y tocá <b>Informar pago</b>.",
                        "Las facturas y los gastos del edificio los ves en <b>Mi edificio</b>, en modo lectura."],
                    a: [{ texto: "Ir a Expensas", ruta: "/expensas" }, { texto: "Mi edificio", ruta: "/consorcios" }]
                },
                admin: {
                    p: "¿Dónde pago las facturas?",
                    m: ["Depende de qué quieras pagar o cobrar:",
                        "• <b>Facturas y deudas del edificio</b> (servicios, proveedores, cuotas): entrá a <b>Edificios</b>, abrí la <b>Facturación</b> del edificio y tocá <b>Registrar pago</b>. Si subís el comprobante, CONSORA lo lee y completa el formulario.<br>• <b>Cobrar las expensas</b>: en <b>Expensas y cobranza</b> armás la liquidación y aprobás las transferencias que informan los vecinos.<br>• <b>Todo lo pagado</b>: en <b>Facturas procesadas</b>."],
                    a: [{ texto: "Ir a Edificios", ruta: "/consorcios" }, { texto: "Expensas y cobranza", ruta: "/expensas" }, { texto: "Facturas procesadas", ruta: "/facturas" }]
                },
                asistente: {
                    p: "¿Dónde registro un pago?",
                    m: ["• <b>Facturas y deudas del edificio</b>: en <b>Edificios habilitados</b>, abrí la <b>Facturación</b> del edificio y tocá <b>Registrar pago</b>. Si subís el comprobante, CONSORA completa los datos.<br>• <b>Cobranza de expensas</b>: en <b>Expensas y cobranza</b> ves quién pagó y aprobás las transferencias."],
                    a: [{ texto: "Edificios habilitados", ruta: "/consorcios" }, { texto: "Expensas y cobranza", ruta: "/expensas" }]
                },
                proveedor: {
                    p: "¿Cómo veo lo que me pagaron?",
                    m: ["Los pagos de cada trabajo los registra la administración del edificio. En <b>Mis contratos</b> ves cada contrato con sus cuotas y el avance de los pagos."],
                    a: [{ texto: "Ir a Mis contratos", ruta: "/contratos" }]
                },
                sistema: {
                    p: "¿Dónde están los precios?",
                    m: ["Las administraciones pagan su suscripción desde <b>Mi cuenta</b>. Los precios de los planes se manejan en <b>Planes y precios</b>."],
                    a: [{ texto: "Planes y precios", ruta: "/planes" }]
                }
            }
        },

        suscripcion: {
            claves: ["suscripcion", "plan", "precio", "cuanto sale", "cuanto cuesta", "costo", "abono", "pagar consora", " oro", " base"],
            por: {
                visitante: {
                    p: "¿Cuánto cuesta?",
                    m: ["La administración paga una suscripción mensual (más IVA):",
                        "• <b>Plan Base</b>: $ 35.000<br>• <b>Plan Oro</b>: $ 55.000, con contacto directo y prioridad en el Marketplace<br>• <b>Por edificio</b>: $ 85.000, que se reparte en las expensas de ese edificio<br>• <b>Asistente adicional</b>: $ 8.000",
                        "Para los propietarios y residentes, usar CONSORA no tiene costo aparte."],
                    a: [{ texto: "Ver planes", ancla: "planes" }]
                },
                admin: {
                    p: "¿Cómo pago la suscripción?",
                    m: ["En <b>Mi cuenta</b>, la tarjeta <b>Facturación</b> muestra el detalle del mes (plan, edificios, asistentes e IVA), el total y el vencimiento. Tocá <b>Pagar con Mercado Pago</b>."],
                    a: [{ texto: "Ir a Mi cuenta", ruta: "/cuenta" }]
                },
                sistema: {
                    p: "¿Cómo cambio un precio?",
                    m: ["En <b>Planes y precios</b> cargás los precios nuevos y tocás <b>Programar desde el</b>. Rigen desde el primer día del mes siguiente y a cada cuenta le llega el aviso."],
                    a: [{ texto: "Planes y precios", ruta: "/planes" }]
                }
            },
            otro: "La suscripción de CONSORA la paga la administración. Para los propietarios no tiene un costo aparte: la parte de cada edificio se suma a sus expensas."
        },

        reclamos: {
            claves: ["reclamo", "queja", "rotura", "roto", " gas ", "perdida", "ascensor", "ruido", "problema", "filtracion", "humedad", "luz", "emergencia", "denuncia"],
            por: {
                propietario: {
                    p: "¿Cómo hago un reclamo?",
                    m: ["Entrá a <b>Reclamos</b>, tocá el tipo de problema (gas, agua, ascensor, ruidos…), indicá dónde ocurre y contá qué pasa. Tocá <b>Enviar aviso al administrador</b>.",
                        "La prioridad se asigna sola y en <b>Mis reclamos</b> seguís el estado. Si hay riesgo para las personas, además llamá a emergencias."],
                    a: [{ texto: "Ir a Reclamos", ruta: "/reclamos" }]
                },
                admin: {
                    p: "¿Dónde veo los reclamos?",
                    m: ["Los reclamos llegan a <b>Notificaciones</b>, ordenados por prioridad (rojo, naranja y amarillo). Tocá <b>Tomar</b> para pasarlo a En curso y <b>Resolver</b> para responderle al vecino."],
                    a: [{ texto: "Ir a Notificaciones", ruta: "/notificaciones" }]
                },
                asistente: {
                    p: "¿Dónde veo los reclamos?",
                    m: ["En <b>Reclamos de vecinos</b> están los reclamos de tus edificios, por prioridad. Los tomás y los resolvés con una respuesta para el vecino."],
                    a: [{ texto: "Reclamos de vecinos", ruta: "/notificaciones" }]
                }
            },
            otro: "Los reclamos los envían los propietarios y los atiende la administración del edificio."
        },

        reservas: {
            claves: ["reserv", " sum ", "pileta", "parrilla", "quincho", "gimnasio", "espacio comun", "espacios comunes", "turno", "salon"],
            por: {
                propietario: {
                    p: "¿Cómo reservo el SUM?",
                    m: ["En <b>Reservas</b> elegí el espacio, el día (hoy y los 13 siguientes) y un turno libre (en verde). Indicá los invitados y confirmá.",
                        "Si el espacio tiene costo, se suma a tus expensas del mes siguiente. Podés cancelar desde <b>Mis próximas reservas</b>."],
                    a: [{ texto: "Ir a Reservas", ruta: "/reservas" }]
                },
                "admin,asistente": {
                    p: "¿Cómo habilito un espacio?",
                    m: ["En <b>Reservas</b> tocá <b>Nuevo espacio</b>: tipo, horario, duración del turno, capacidad, reservas por vecino, costo y normas. También ves quién reservó y podés pausar o cancelar."],
                    a: [{ texto: "Ir a Reservas", ruta: "/reservas" }]
                }
            },
            otro: "Las reservas de espacios comunes son para los propietarios y residentes del edificio."
        },

        votaciones: {
            claves: ["vot", "encuesta", "eleccion", "decidir", "asamblea"],
            por: {
                propietario: {
                    p: "¿Dónde voto?",
                    m: ["En <b>Votaciones</b> abrí una votación abierta, leé el detalle y los documentos, elegí tu opción y tocá <b>Votar</b>. Los resultados se actualizan en el momento."],
                    a: [{ texto: "Ir a Votaciones", ruta: "/votaciones" }]
                },
                "admin,asistente": {
                    p: "¿Cómo creo una votación?",
                    m: ["En <b>Votaciones</b> tocá <b>Nueva votación</b>. Puede ser <b>común</b> (Sí, No, Abstención) o de <b>contratación</b>, donde invitás proveedores para que manden su propuesta en PDF.",
                        "Los propietarios reciben el aviso y vos seguís los resultados en vivo."],
                    a: [{ texto: "Ir a Votaciones", ruta: "/votaciones" }]
                },
                proveedor: {
                    p: "¿Cómo participo de una votación?",
                    m: ["Las invitaciones a votaciones de contratación te llegan por el <b>Chat</b> como una tarjeta: la aceptás adjuntando tu propuesta en PDF, o la rechazás."],
                    a: [{ texto: "Ir al Chat", ruta: "/chat" }]
                }
            }
        },

        reuniones: {
            claves: ["reunion", "meet", "videollamada", "zoom", "juntar", "virtual", "presencial"],
            por: {
                propietario: {
                    p: "¿Dónde veo las reuniones?",
                    m: ["En <b>Reuniones</b> están las reuniones de tu edificio, presenciales o por Google Meet, con su enlace, los documentos y la confirmación de asistencia."],
                    a: [{ texto: "Ir a Reuniones", ruta: "/reuniones" }]
                },
                admin: {
                    p: "¿Cómo armo una reunión por Meet?",
                    m: ["En <b>Reuniones</b> tocá <b>Nueva reunión</b> y elegí virtual o presencial. Si vinculaste tu cuenta de Google en <b>Mi cuenta</b>, el enlace de Meet se crea solo y los participantes reciben la invitación."],
                    a: [{ texto: "Ir a Reuniones", ruta: "/reuniones" }, { texto: "Vincular Google", ruta: "/cuenta" }]
                },
                asistente: {
                    p: "¿Cómo armo una reunión por Meet?",
                    m: ["En <b>Reuniones</b> tocá <b>Nueva reunión</b>. Las virtuales se crean con la cuenta de Google de tu administración, así que no necesitás vincular la tuya."],
                    a: [{ texto: "Ir a Reuniones", ruta: "/reuniones" }]
                },
                proveedor: {
                    p: "¿Cómo entro a una reunión?",
                    m: ["Las invitaciones a reuniones te llegan por el <b>Chat</b>. Al aceptarla vas a ver el enlace en <b>Reuniones</b>."],
                    a: [{ texto: "Ir a Reuniones", ruta: "/reuniones" }, { texto: "Ir al Chat", ruta: "/chat" }]
                },
                sistema: {
                    p: "Reuniones",
                    m: ["Las reuniones las organizan las administraciones de cada edificio; el administrador del sistema no participa."]
                }
            }
        },

        chat: {
            claves: ["chat", "mensaje", "escrib", "hablar con", "contactar", "comunicar", "companero", "equipo"],
            por: {
                propietario: {
                    p: "¿Cómo le escribo a la administración?",
                    m: ["Desde el <b>Chat</b> le escribís a la administración y a tus vecinos. Podés mandar archivos (PDF, Word, Excel e imágenes de hasta 15 MB)."],
                    a: [{ texto: "Ir al Chat", ruta: "/chat" }]
                },
                admin: {
                    p: "¿Cómo le escribo a mi equipo?",
                    m: ["En el <b>Chat</b> conversás con propietarios, proveedores y tu equipo. Arriba, el panel <b>Tu equipo</b> lista a tus asistentes para escribirles con un toque."],
                    a: [{ texto: "Ir al Chat", ruta: "/chat" }]
                },
                asistente: {
                    p: "¿Cómo le escribo a mis compañeros?",
                    m: ["En el <b>Chat</b>, el panel <b>Tu equipo</b> muestra a tu administración y a los demás asistentes. Tocá a cualquiera para abrir la conversación."],
                    a: [{ texto: "Ir al Chat", ruta: "/chat" }]
                },
                "proveedor,sistema": {
                    p: "¿Dónde está el chat?",
                    m: ["En el <b>Chat</b> ves tus conversaciones y las invitaciones que te mandan."],
                    a: [{ texto: "Ir al Chat", ruta: "/chat" }]
                }
            }
        },

        cartelera: {
            claves: ["cartelera", "comunicado", "anuncio", "compra y venta", "perdid", "publicar", "aviso a los vecinos"],
            por: {
                propietario: {
                    p: "¿Cómo publico un aviso?",
                    m: ["En la <b>Cartelera</b> están los comunicados de la administración y los avisos de los vecinos (compra y venta, perdidos, eventos). Podés publicar el tuyo y marcar <b>Me sirve</b> en los demás."],
                    a: [{ texto: "Ir a la Cartelera", ruta: "/cartelera" }]
                },
                "admin,asistente": {
                    p: "¿Cómo publico un comunicado?",
                    m: ["En la <b>Cartelera</b> publicás comunicados, los fijás arriba y aprobás los avisos de los vecinos."],
                    a: [{ texto: "Ir a la Cartelera", ruta: "/cartelera" }]
                }
            },
            otro: "La cartelera es de cada edificio, para la administración y los vecinos."
        },

        documentos: {
            claves: ["document", "reglamento", " acta", "seguro", "poliza", "plano", "certificado", "archivo"],
            por: {
                propietario: {
                    p: "¿Dónde está el reglamento?",
                    m: ["En <b>Documentación</b> están el reglamento, las actas, la póliza del seguro, los planos y los demás archivos del edificio. Usá los filtros o el buscador."],
                    a: [{ texto: "Ir a Documentación", ruta: "/documentacion" }]
                },
                "admin,asistente": {
                    p: "¿Cómo subo un documento?",
                    m: ["En <b>Documentación</b> tocá <b>Subir documento</b>, elegí el tipo, el edificio, el archivo y, si vence, la fecha. Indicá si lo ven los propietarios."],
                    a: [{ texto: "Ir a Documentación", ruta: "/documentacion" }]
                }
            }
        },

        edificio: {
            claves: ["edificio", "consorcio", "unidad", "departamento", "coeficiente"],
            por: {
                visitante: {
                    p: "Quiero sumar mi edificio",
                    m: ["Si tu edificio todavía no usa CONSORA, cualquier vecino puede pedir el alta: cargás los datos del edificio, la cuenta del consorcio y las unidades con el correo de cada propietario.",
                        "El equipo de CONSORA revisa la solicitud y a cada propietario le llega un enlace para crear su cuenta."],
                    a: [{ texto: "Sumá tu edificio", href: "/registro/edificio/" }]
                },
                propietario: {
                    p: "¿Dónde veo mi edificio?",
                    m: ["En <b>Mi edificio</b> tenés la facturación, las votaciones, las reuniones, los contratos y el historial."],
                    a: [{ texto: "Mi edificio", ruta: "/consorcios" }]
                },
                admin: {
                    p: "¿Dónde están mis edificios?",
                    m: ["En <b>Edificios</b> se listan tus consorcios con sus deudas y reclamos abiertos. Desde cada tarjeta entrás a Facturación, Contratos, Votaciones, Reuniones, Historial y Reclamos."],
                    a: [{ texto: "Ir a Edificios", ruta: "/consorcios" }]
                },
                asistente: {
                    p: "¿Qué edificios manejo?",
                    m: ["En <b>Edificios habilitados</b> están los consorcios que tu administración te asignó."],
                    a: [{ texto: "Edificios habilitados", ruta: "/consorcios" }]
                }
            }
        },

        administracion: {
            claves: ["renova", "remocion", "remover", "cambiar de administracion", "cambiar la administracion", "contrato de administracion", "administrador del edificio"],
            por: {
                propietario: {
                    p: "¿Cómo cambio de administración?",
                    m: ["En <b>Administración del edificio</b> ves el contrato con la administración y sus etapas. Antes de vencer se abre una votación de renovación con las propuestas.",
                        "Si la administración no cumple, tocá <b>Pedir remoción</b>: si adhiere el 20 % de los propietarios, se abre una votación."],
                    a: [{ texto: "Administración del edificio", ruta: "/administracion" }]
                },
                admin: {
                    p: "¿Cómo veo mis contratos de administración?",
                    m: ["En <b>Contratos de administración</b> ves el contrato con cada edificio, su vencimiento, la renovación y, si lo hay, el pedido de remoción."],
                    a: [{ texto: "Contratos de administración", ruta: "/administracion" }]
                }
            }
        },

        proveedores: {
            claves: ["proveedor", "contratar", "plomero", "electricista", "gasista", "pintor", "marketplace", "presupuesto", "servicio"],
            por: {
                visitante: {
                    p: "Soy proveedor",
                    m: ["Si ofrecés un servicio para edificios, registrate como <b>proveedor</b>: cargás el servicio, tu zona y tus trabajos. El equipo de CONSORA revisa los datos y tu perfil aparece en el Marketplace."],
                    a: [{ texto: "Registrarme", href: "/login/?registro=1" }, { texto: "Ver más", ancla: "proveedores" }]
                },
                propietario: {
                    p: "¿Cómo se contrata un proveedor?",
                    m: ["Los proveedores los busca la administración en el Marketplace. Cuando propone uno, se abre una <b>votación de contratación</b> y los propietarios deciden. Ahí ves el presupuesto y votás."],
                    a: [{ texto: "Ir a Votaciones", ruta: "/votaciones" }]
                },
                "admin,asistente,sistema": {
                    p: "¿Dónde busco un proveedor?",
                    m: ["En el <b>Marketplace</b> están los proveedores con su servicio, zona, fotos y reseñas. La contratación se hace por una votación de contratación entre los propietarios."],
                    a: [{ texto: "Ir al Marketplace", ruta: "/marketplace" }]
                },
                proveedor: {
                    p: "¿Cómo mejoro mi perfil?",
                    m: ["En <b>Mi perfil del Marketplace</b> completás la descripción, tu web y fotos de trabajos. Las administraciones que te contrataron pueden dejarte una reseña."],
                    a: [{ texto: "Mi perfil", ruta: (u) => `/marketplace/proveedor/${u.id}` }]
                }
            }
        },

        contratos: {
            claves: ["contrato", "cuota", "trabajo", "obra", "terminado"],
            por: {
                admin: {
                    p: "¿Dónde veo los contratos?",
                    m: ["En <b>Contratos y cuotas</b> están los contratos con proveedores y el avance de los pagos. En <b>Trabajos en proceso y terminados</b> seguís cada trabajo."],
                    a: [{ texto: "Contratos y cuotas", ruta: "/contratos" }, { texto: "Trabajos", ruta: "/trabajos" }]
                },
                "asistente,propietario": {
                    p: "¿Dónde veo los contratos?",
                    m: ["En <b>Contratos</b> están los contratos con proveedores de tu edificio y el avance de sus pagos."],
                    a: [{ texto: "Ir a Contratos", ruta: "/contratos" }]
                },
                proveedor: {
                    p: "¿Cómo marco un trabajo terminado?",
                    m: ["En <b>Mis trabajos</b> marcás un trabajo como terminado con la fecha. En <b>Mis contratos</b> ves las cuotas y los pagos."],
                    a: [{ texto: "Mis trabajos", ruta: "/trabajos" }, { texto: "Mis contratos", ruta: "/contratos" }]
                }
            }
        },

        asistentes: {
            claves: ["asistente", "empleado", "colaborador", "sumar a alguien", "invitacion"],
            por: {
                visitante: {
                    p: "¿Qué hacen los asistentes?",
                    m: ["La administración puede sumar <b>asistentes</b> a su equipo y elegir qué edificios gestiona cada uno: registran pagos, atienden reclamos, crean votaciones y reuniones."],
                    a: [{ texto: "Ver más", ancla: "asistentes" }]
                },
                admin: {
                    p: "¿Cómo sumo un asistente?",
                    m: ["En <b>Asistentes</b> tocá <b>Agregar asistente</b>: nombre, correo, teléfono y edificios. Le llega un correo con un enlace para elegir su contraseña (vale 7 días).",
                        "Mientras no lo use, podés <b>Reenviar invitación</b> o <b>Copiar enlace</b>."],
                    a: [{ texto: "Ir a Asistentes", ruta: "/asistentes" }]
                },
                asistente: {
                    p: "¿Qué puedo hacer como asistente?",
                    m: ["En tus <b>Edificios habilitados</b> registrás pagos, gestionás expensas, reclamos, reservas, votaciones y reuniones. Las tareas que te asigna la administración te llegan por la campana y por correo."],
                    a: [{ texto: "Ir al inicio", ruta: "/" }]
                }
            },
            otro: "Los asistentes los suma la administración desde su cuenta."
        },

        resumen: {
            claves: ["resumen", "informe", "reporte", "estadistica", "balance", "como estuvo el mes"],
            por: {
                "admin,asistente": {
                    p: "¿Cómo veo el resumen del mes?",
                    m: ["En <b>Resumen</b> ves el mes de tus edificios: gastos, deudas, reclamos, contratos, participación y reservas. Con <b>Descargar PDF</b> lo compartís."],
                    a: [{ texto: "Ir al Resumen", ruta: "/resumen" }]
                }
            },
            otro: "El resumen del mes es una herramienta de la administración."
        },

        agenda: {
            claves: ["agenda", "calendario", "evento", "historial", "actividad"],
            por: {
                "propietario,admin,asistente": {
                    p: "¿Dónde veo la agenda?",
                    m: ["La <b>Agenda</b> muestra reuniones, visitas de proveedores y vencimientos. El <b>Historial</b> guarda los hechos importantes de cada edificio."],
                    a: [{ texto: "Ir a la Agenda", ruta: "/agenda" }, { texto: "Historial", ruta: "/historial" }]
                }
            }
        },

        cuenta: {
            claves: ["mi cuenta", "perfil", "contrasena", "clave", "foto", "google", "vincular", "mis datos", "modo oscuro", "tema oscuro", "oscuro"],
            por: {
                visitante: {
                    p: "Olvidé mi contraseña",
                    m: ["En la pantalla de ingreso tocá <b>¿Olvidaste tu contraseña?</b> e ingresá tu correo: te llegan las instrucciones para crear una nueva."],
                    a: [{ texto: "Ir al ingreso", href: "/login/" }]
                },
                "propietario,admin,asistente,proveedor,sistema": {
                    p: "¿Cómo cambio mis datos?",
                    m: ["En <b>Mi cuenta</b> cambiás tus datos, tu foto y tu contraseña, y vinculás tu cuenta de Google.",
                        "El modo oscuro se activa con el botón de la <b>luna</b>, arriba a la derecha."],
                    a: [{ texto: "Ir a Mi cuenta", ruta: "/cuenta" }]
                }
            }
        },

        fondo: {
            claves: ["fondo de reserva", "fondo", "cuenta del consorcio", "gastos fijos", "sueldo"],
            por: {
                propietario: {
                    p: "¿Cómo veo el fondo de reserva?",
                    m: ["En <b>Expensas</b>, debajo del historial, la tarjeta <b>Fondo de reserva del edificio</b> muestra el saldo y sus movimientos."],
                    a: [{ texto: "Ir a Expensas", ruta: "/expensas" }]
                },
                "admin,asistente": {
                    p: "¿Dónde configuro el fondo de reserva?",
                    m: ["En <b>Expensas y cobranza</b> están las tarjetas <b>Cuenta del consorcio</b>, <b>Gastos fijos del edificio</b> y <b>Fondo de reserva</b>. Cambiar la cuenta del consorcio requiere una votación de los propietarios."],
                    a: [{ texto: "Expensas y cobranza", ruta: "/expensas" }]
                }
            }
        },

        solicitudes: {
            claves: ["solicitud", "aprobar", " alta", "matricula", "rechazar"],
            por: {
                sistema: {
                    p: "¿Dónde apruebo las altas?",
                    m: ["En <b>Solicitudes de alta</b> están las administraciones, los proveedores y los edificios que pidieron sumarse. Revisás los datos y tocás <b>Aprobar</b> o <b>Rechazar</b> con el motivo."],
                    a: [{ texto: "Solicitudes de alta", ruta: "/solicitudes" }]
                },
                visitante: {
                    p: "Soy administración",
                    m: ["Las administraciones se registran desde <b>Registrarme</b> con su matrícula y el certificado. El equipo de CONSORA los verifica y te llega un correo para completar la cuenta."],
                    a: [{ texto: "Registrarme", href: "/login/?registro=1" }]
                }
            },
            otro: "Las solicitudes de alta las revisa el equipo de CONSORA."
        },

        registro: {
            claves: ["registr", "crear una cuenta", "crear cuenta", "cuenta nueva", "sumarme", "unirme", "empezar"],
            por: {
                visitante: {
                    p: "¿Cómo creo una cuenta?",
                    m: ["Depende de quién seas:",
                        "• <b>Administración</b>: te registrás con tu matrícula y la verificamos.<br>• <b>Proveedor</b>: te registrás con tu servicio y tu zona.<br>• <b>Propietario</b>: te da de alta tu administración; si tu edificio no está en CONSORA, pedí el alta del edificio."],
                    a: [{ texto: "Registrarme", href: "/login/?registro=1" }, { texto: "Sumá tu edificio", href: "/registro/edificio/" }]
                }
            },
            otro: "Ya tenés una cuenta: estás usando CONSORA con tu sesión iniciada."
        },

        ingresar: {
            claves: ["ingres", "iniciar sesion", "login", "entrar", "loguear"],
            por: {
                visitante: {
                    p: "¿Cómo ingreso?",
                    m: ["Tocá <b>Iniciar sesión</b> y escribí tu correo y tu contraseña, o usá <b>Continuar con Google</b> si tu correo de Google es el mismo de CONSORA."],
                    a: [{ texto: "Iniciar sesión", href: "/login/" }]
                }
            },
            otro: "Ya ingresaste. Si querés salir, tocá tu nombre arriba a la derecha."
        },

        que_es: {
            claves: ["que es", "consora", "para que sirve", "como funciona", "funcionalidad"],
            por: {
                visitante: {
                    p: "¿Qué es CONSORA?",
                    m: ["CONSORA es una plataforma para gestionar consorcios: expensas, reclamos, proveedores, votaciones, reuniones por Google Meet, cartelera, reservas y documentación, en la web y en Android."],
                    a: [{ texto: "Ver funcionalidades", ancla: "funcionalidades" }, { texto: "Cómo funciona", ancla: "como-funciona" }]
                }
            },
            otro: "CONSORA reúne la gestión del consorcio en un solo lugar. El <b>Manual de usuario</b> explica cada sección."
        },

        app: {
            claves: ["android", "celular", "telefono", "apk", "aplicacion", "movil", "mobile"],
            por: {
                visitante: {
                    p: "¿Hay aplicación?",
                    m: ["Sí: CONSORA tiene aplicación para Android con las funciones principales: consorcios, cartelera, votaciones, reuniones, chat, reservas y facturas."],
                    a: [{ texto: "Ver la aplicación", ancla: "app" }]
                }
            },
            otro: "CONSORA tiene aplicación para Android: ingresás con el mismo correo y contraseña."
        },

        seguridad: {
            claves: ["segur", "privacidad", "datos personales", "quien ve"],
            por: {
                visitante: {
                    p: "¿Mis datos están seguros?",
                    m: ["Cada persona ve solo lo de su consorcio y según su rol. Los archivos no tienen enlaces públicos: se abren con sesión iniciada y permiso."],
                    a: [{ texto: "Ver seguridad", ancla: "seguridad" }]
                }
            }
        },

        manual: {
            claves: ["manual", "guia", "tutorial", "como se usa", "instrucciones"],
            por: {
                visitante: {
                    p: "Ver el manual",
                    m: ["El <b>Manual de usuario</b> explica paso a paso cada sección, para cada rol."],
                    a: [{ texto: "Abrir el manual", href: "/static/manual/index.html" }]
                },
                "propietario,admin,asistente,proveedor,sistema": {
                    p: "Ver el manual",
                    m: ["El <b>Manual de usuario</b> explica paso a paso cada sección de tu rol."],
                    a: [{ texto: "Abrir el manual", ruta: "/manual" }]
                }
            }
        },

        consultas: {
            claves: ["persona", "humano", "soporte", "ayuda", "contacto", "consulta", "equipo de consora", "hablar"],
            por: {
                visitante: {
                    p: "Hablar con una persona",
                    m: ["Escribinos desde el formulario de contacto, abajo de todo: el equipo de CONSORA te responde por correo."],
                    a: [{ texto: "Ir al contacto", ancla: "contacto" }]
                },
                "propietario,admin,asistente,proveedor": {
                    p: "Hablar con el equipo de CONSORA",
                    m: ["En <b>Consultas a CONSORA</b> le escribís al equipo con un asunto y tu consulta; la respuesta te llega a la plataforma y por correo.",
                        "Para algo de tu edificio, escribile a tu administración por el <b>Chat</b>."],
                    a: [{ texto: "Consultas a CONSORA", ruta: "/consultas" }]
                },
                sistema: {
                    p: "¿Dónde respondo las consultas?",
                    m: ["En <b>Consultas</b> están las de los usuarios y las del formulario del sitio. Escribís la respuesta y tocás <b>Responder</b>."],
                    a: [{ texto: "Ir a Consultas", ruta: "/consultas" }]
                }
            }
        },

        avisos: {
            claves: ["notificacion", "campana", "novedad"],
            por: {
                "propietario,admin,asistente,proveedor,sistema": {
                    p: "¿Dónde veo mis avisos?",
                    m: ["La <b>campana</b> de la barra superior junta tus avisos: los que no leíste tienen un punto rojo. Tocá uno para ir a esa sección."]
                }
            }
        }
    };

    const SOCIALES = [
        { id: "gracias", claves: ["gracias", "genial", "buenisimo", "perfecto", "joya", "barbaro", "dale"] },
        { id: "saludo", claves: ["hola", "buenas", "buen dia", "que tal", "como estas"] }
    ];

    // Sugerencias del inicio, por rol
    const INICIO = {
        visitante: ["que_es", "edificio", "registro", "suscripcion", "proveedores", "consultas"],
        propietario: ["pagos", "reclamos", "reservas", "votaciones", "documentos", "consultas"],
        admin: ["pagos", "asistentes", "votaciones", "reuniones", "reclamos", "resumen"],
        asistente: ["pagos", "reclamos", "votaciones", "reuniones", "chat", "asistentes"],
        proveedor: ["proveedores", "contratos", "votaciones", "pagos", "consultas"],
        sistema: ["solicitudes", "consultas", "suscripcion", "proveedores", "manual"]
    };

    // Pantalla actual -> nombre y temas relacionados
    const PANTALLAS = [
        { ruta: "/expensas", nombre: "Expensas", temas: ["pagos", "fondo"] },
        { ruta: "/consorcios", nombre: "Edificios", temas: ["pagos", "edificio", "contratos"] },
        { ruta: "/facturas", nombre: "Facturas procesadas", temas: ["pagos"] },
        { ruta: "/reclamos", nombre: "Reclamos", temas: ["reclamos"] },
        { ruta: "/notificaciones", nombre: "Reclamos y notificaciones", temas: ["reclamos", "avisos"] },
        { ruta: "/reservas", nombre: "Reservas", temas: ["reservas"] },
        { ruta: "/votaciones", nombre: "Votaciones", temas: ["votaciones"] },
        { ruta: "/reuniones", nombre: "Reuniones", temas: ["reuniones"] },
        { ruta: "/chat", nombre: "Chat", temas: ["chat"] },
        { ruta: "/cartelera", nombre: "Cartelera", temas: ["cartelera"] },
        { ruta: "/documentacion", nombre: "Documentación", temas: ["documentos"] },
        { ruta: "/administracion", nombre: "Administración del edificio", temas: ["administracion"] },
        { ruta: "/marketplace", nombre: "Marketplace", temas: ["proveedores"] },
        { ruta: "/contratos", nombre: "Contratos", temas: ["contratos"] },
        { ruta: "/trabajos", nombre: "Trabajos", temas: ["contratos"] },
        { ruta: "/asistentes", nombre: "Asistentes", temas: ["asistentes"] },
        { ruta: "/resumen", nombre: "Resumen", temas: ["resumen"] },
        { ruta: "/agenda", nombre: "Agenda", temas: ["agenda"] },
        { ruta: "/historial", nombre: "Historial", temas: ["agenda"] },
        { ruta: "/cuenta", nombre: "Mi cuenta", temas: ["cuenta", "suscripcion"] },
        { ruta: "/solicitudes", nombre: "Solicitudes de alta", temas: ["solicitudes"] },
        { ruta: "/planes", nombre: "Planes y precios", temas: ["suscripcion"] },
        { ruta: "/consultas", nombre: "Consultas", temas: ["consultas"] },
        { ruta: "/login", nombre: "el ingreso", temas: ["ingresar", "registro", "cuenta"] }
    ];


    // =================================================
    // BÚSQUEDA
    // =================================================

    const normalizar = (t) => t.toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[¿?¡!.,;:]/g, " ");

    const bloque = (id, rol) => {
        const tema = TEMAS[id];
        if (!tema) return null;
        for (const roles in tema.por) {
            if (roles.split(",").includes(rol)) return tema.por[roles];
        }
        return null;
    };

    const buscar = (texto) => {
        const t = " " + normalizar(texto) + " ";
        for (const s of SOCIALES) {
            if (t.trim().split(/\s+/).length <= 4 && s.claves.some((c) => t.includes(c))) return s.id;
        }
        let mejor = null, puntos = 0;
        for (const id in TEMAS) {
            let p = 0;
            for (const c of TEMAS[id].claves) {
                if (t.includes(c)) p += c.includes(" ") ? 3 : (c.length > 4 ? 2 : 1);
            }
            if (p > puntos) { mejor = id; puntos = p; }
        }
        return mejor || "noEntiendo";
    };

    const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));


    // =================================================
    // ESTADO
    // =================================================

    const ctx = { usuario: null, rol: "visitante", ruta: location.pathname, ir: null, enApp: false, listo: false };

    const pantalla = () => {
        const r = ctx.enApp ? ctx.ruta : null;
        if (!r || r === "/") return null;
        return PANTALLAS.find((p) => r === p.ruta || r.startsWith(p.ruta + "/")) || null;
    };

    const navegar = (accion) => {
        if (accion.ancla) {
            const destino = document.getElementById(accion.ancla);
            if (destino) destino.scrollIntoView({ behavior: "smooth" });
            else location.href = "/#" + accion.ancla;
            return;
        }
        if (accion.href) { location.href = accion.href; return; }
        let ruta = typeof accion.ruta === "function" ? accion.ruta(ctx.usuario || {}) : accion.ruta;
        if (!ctx.usuario) { location.href = "/login/"; return; }
        if (ctx.enApp && ctx.ir) ctx.ir(ruta);
        else location.href = "/app" + (ruta === "/" ? "/" : ruta);
    };


    // =================================================
    // INTERFAZ
    // =================================================

    const crearInterfaz = () => {
        const raiz = document.createElement("div");
        raiz.className = "sorabot";
        raiz.innerHTML = `
            <div class="sb-teaser" role="status">
                <button type="button" class="sb-teaser-close" aria-label="Cerrar mensaje">&times;</button>
                <strong>¡Hola! Soy Sora-bot 👋</strong>
                <span>¿Te ayudo a encontrar algo en CONSORA?</span>
            </div>
            <section class="sb-panel" role="dialog" aria-label="Chat con Sora-bot" aria-hidden="true">
                <header class="sb-header">
                    <div class="sb-header-avatar">${avatar()}</div>
                    <div class="sb-header-text">
                        <strong>Sora-bot</strong>
                        <span><i class="sb-online"></i> <span class="sb-sub">Asistente virtual de CONSORA</span></span>
                    </div>
                    <button type="button" class="sb-reiniciar" aria-label="Volver a empezar" title="Volver a empezar"><i class="bi bi-arrow-counterclockwise"></i></button>
                    <button type="button" class="sb-close" aria-label="Cerrar chat"><i class="bi bi-x-lg"></i></button>
                </header>
                <div class="sb-messages" aria-live="polite"></div>
                <form class="sb-input" autocomplete="off">
                    <input type="text" placeholder="Escribí tu pregunta..." aria-label="Escribí tu pregunta" maxlength="200">
                    <button type="submit" aria-label="Enviar"><i class="bi bi-send-fill"></i></button>
                </form>
                <p class="sb-disclaimer">Asistente automático · Para algo puntual, escribile al equipo de CONSORA.</p>
            </section>
            <button type="button" class="sb-launcher" aria-label="Abrir chat con Sora-bot" aria-expanded="false">
                <span class="sb-launcher-avatar">${avatar("sb-saluda")}</span>
                <span class="sb-launcher-close"><i class="bi bi-x-lg"></i></span>
                <span class="sb-badge">1</span>
            </button>
        `;
        document.body.appendChild(raiz);
        return raiz;
    };

    let ui = null;

    const iniciarUI = () => {
        const raiz = crearInterfaz();
        const launcher = raiz.querySelector(".sb-launcher");
        const panel = raiz.querySelector(".sb-panel");
        const mensajes = raiz.querySelector(".sb-messages");
        const form = raiz.querySelector(".sb-input");
        const input = form.querySelector("input");
        const teaser = raiz.querySelector(".sb-teaser");
        const reducir = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        let iniciado = false, ocupado = false, claveCtx = "";

        const abajo = () => { mensajes.scrollTop = mensajes.scrollHeight; };
        const esperar = (ms) => new Promise((r) => setTimeout(r, reducir ? 0 : ms));

        const msgBot = (html) => {
            const fila = document.createElement("div");
            fila.className = "sb-row sb-row-bot";
            fila.innerHTML = `<div class="sb-mini">${avatar()}</div><div class="sb-bubble">${html}</div>`;
            mensajes.appendChild(fila); abajo();
        };
        const msgUsuario = (texto) => {
            const fila = document.createElement("div");
            fila.className = "sb-row sb-row-user";
            const b = document.createElement("div");
            b.className = "sb-bubble"; b.textContent = texto;
            fila.appendChild(b); mensajes.appendChild(fila); abajo();
        };
        const escribiendo = () => {
            const fila = document.createElement("div");
            fila.className = "sb-row sb-row-bot sb-typing";
            fila.innerHTML = `<div class="sb-mini">${avatar()}</div><div class="sb-bubble"><span></span><span></span><span></span></div>`;
            mensajes.appendChild(fila); abajo();
            return fila;
        };
        const limpiarOpciones = () => mensajes.querySelectorAll(".sb-options").forEach((o) => o.remove());

        const opciones = (acciones, temas) => {
            const cont = document.createElement("div");
            cont.className = "sb-options";
            (acciones || []).forEach((acc) => {
                const b = document.createElement("button");
                b.type = "button"; b.className = "sb-action";
                b.innerHTML = `${esc(acc.texto)} <i class="bi bi-arrow-right"></i>`;
                b.addEventListener("click", () => {
                    if (!acc.ancla && window.matchMedia("(max-width: 576px)").matches) cerrar(false);
                    if (acc.ancla) cerrar(false);
                    navegar(acc);
                });
                cont.appendChild(b);
            });
            const vistos = new Set();
            (temas || []).forEach((id) => {
                if (vistos.has(id)) return; vistos.add(id);
                const bl = id === "inicio" ? { p: "Volver al inicio" } : bloque(id, ctx.rol);
                if (!bl) return;
                const b = document.createElement("button");
                b.type = "button"; b.className = "sb-chip"; b.textContent = bl.p;
                b.addEventListener("click", () => { msgUsuario(bl.p); responder(id); });
                cont.appendChild(b);
            });
            if (cont.children.length) { mensajes.appendChild(cont); abajo(); }
        };

        const decir = async (lista) => {
            for (const html of lista) {
                const e = escribiendo();
                await esperar(450 + Math.min(html.length * 6, 650));
                e.remove(); msgBot(html);
            }
        };

        const relacionados = (id) => {
            const base = INICIO[ctx.rol] || [];
            return base.filter((x) => x !== id).slice(0, 3).concat(["inicio"]);
        };

        const saludo = async () => {
            const nombre = ctx.usuario && ctx.usuario.nombre ? esc(ctx.usuario.nombre.split(" ")[0]) : "";
            const pan = pantalla();
            const lista = [nombre
                ? `¡Hola, ${nombre}! 👋 Soy <b>Sora-bot</b>, el asistente virtual de CONSORA.`
                : "¡Hola! 👋 Soy <b>Sora-bot</b>, el asistente virtual de CONSORA."];
            if (ctx.usuario && ctx.rol !== "visitante") {
                lista.push(pan
                    ? `Estás en <b>${pan.nombre}</b>. Te ayudo con lo que puede hacer tu cuenta de <b>${NOMBRE_ROL[ctx.rol]}</b>: preguntame o tocá una opción.`
                    : `Te ayudo con lo que puede hacer tu cuenta de <b>${NOMBRE_ROL[ctx.rol]}</b>: preguntame o tocá una opción.`);
            } else {
                lista.push("¿En qué te puedo ayudar?");
            }
            await decir(lista);
            const temas = (pan ? pan.temas : []).concat(INICIO[ctx.rol] || []);
            opciones(ctx.usuario && !ctx.enApp ? [{ texto: "Ir a mi panel", ruta: "/" }] : [], temas.slice(0, 6));
        };

        const responder = async (id) => {
            if (ocupado) return;
            ocupado = true; limpiarOpciones();
            try {
                if (id === "inicio") {
                    await decir(["¿En qué más te puedo ayudar?"]);
                    const pan = pantalla();
                    opciones([], (pan ? pan.temas : []).concat(INICIO[ctx.rol] || []).slice(0, 6));
                } else if (id === "saludo") {
                    await saludo();
                } else if (id === "gracias") {
                    await decir(["¡De nada! 😊 Cualquier cosa, acá estoy."]);
                    opciones([], (INICIO[ctx.rol] || []).slice(0, 3));
                } else if (id === "noEntiendo") {
                    await decir(["Mmm, no estoy seguro de haberte entendido 🤔", "Probá con otras palabras o elegí una de estas opciones:"]);
                    opciones([], (INICIO[ctx.rol] || []).concat(["manual"]));
                } else {
                    const bl = bloque(id, ctx.rol);
                    if (bl) {
                        await decir(bl.m);
                        opciones(bl.a, relacionados(id));
                    } else {
                        const tema = TEMAS[id];
                        const texto = tema.otro || `Eso no está disponible para tu cuenta de <b>${NOMBRE_ROL[ctx.rol]}</b>.`;
                        await decir([ctx.rol === "visitante" ? texto + " Para usarlo, ingresá con tu cuenta." : texto]);
                        opciones(ctx.rol === "visitante" ? [{ texto: "Iniciar sesión", href: "/login/" }] : [], (INICIO[ctx.rol] || []).slice(0, 3).concat(["inicio"]));
                    }
                }
            } finally {
                ocupado = false;
            }
        };

        const abrir = () => {
            raiz.classList.add("is-open");
            panel.setAttribute("aria-hidden", "false");
            launcher.setAttribute("aria-expanded", "true");
            launcher.setAttribute("aria-label", "Cerrar chat con Sora-bot");
            ocultarTeaser();
            const clave = ctx.rol + "|" + (pantalla() ? pantalla().ruta : "");
            if (!iniciado || clave !== claveCtx) {
                if (iniciado) mensajes.innerHTML = "";
                iniciado = true; claveCtx = clave;
                responder("saludo");
            } else {
                requestAnimationFrame(abajo);
            }
            if (window.matchMedia("(min-width: 577px)").matches) setTimeout(() => input.focus(), 250);
        };
        const cerrar = (foco = true) => {
            raiz.classList.remove("is-open");
            panel.setAttribute("aria-hidden", "true");
            launcher.setAttribute("aria-expanded", "false");
            launcher.setAttribute("aria-label", "Abrir chat con Sora-bot");
            if (foco) launcher.focus();
        };

        launcher.addEventListener("click", () => (raiz.classList.contains("is-open") ? cerrar() : abrir()));
        raiz.querySelector(".sb-close").addEventListener("click", () => cerrar());
        raiz.querySelector(".sb-reiniciar").addEventListener("click", () => {
            if (ocupado) return;
            mensajes.innerHTML = ""; claveCtx = ctx.rol + "|" + (pantalla() ? pantalla().ruta : "");
            responder("saludo");
        });
        document.addEventListener("keydown", (e) => {
            if (e.key === "Escape" && raiz.classList.contains("is-open")) cerrar();
        });

        form.addEventListener("submit", (e) => {
            e.preventDefault();
            const texto = input.value.trim();
            if (!texto || ocupado) return;
            input.value = "";
            msgUsuario(texto);
            responder(buscar(texto));
        });

        function ocultarTeaser() {
            teaser.classList.remove("is-visible");
            raiz.classList.add("sb-seen");
            try { sessionStorage.setItem("sorabot-visto", "1"); } catch (e) { /* sin almacenamiento */ }
        }
        teaser.querySelector(".sb-teaser-close").addEventListener("click", (e) => { e.stopPropagation(); ocultarTeaser(); });
        teaser.addEventListener("click", () => abrir());

        let visto = false;
        try { visto = sessionStorage.getItem("sorabot-visto") === "1"; } catch (e) { /* sin almacenamiento */ }
        if (visto) raiz.classList.add("sb-seen");
        else setTimeout(() => { if (!raiz.classList.contains("is-open")) teaser.classList.add("is-visible"); }, 3500);

        return { raiz };
    };


    // =================================================
    // CONEXIÓN CON LA PÁGINA
    // En la plataforma (React) la app le pasa el usuario, la ruta y cómo
    // navegar; en las páginas de Django el bot pregunta quién está logueado.
    // =================================================

    const aplicar = (datos) => {
        if (!datos) return;
        if ("usuario" in datos) { ctx.usuario = datos.usuario || null; ctx.rol = rolDe(ctx.usuario); }
        if (datos.ruta) ctx.ruta = datos.ruta;
        if (datos.ir) ctx.ir = datos.ir;
        ctx.enApp = true;
        if (!ui) ui = iniciarUI();
    };

    // respuesta(texto, rol): qué contestaría el bot, para las pruebas automáticas
    const respuesta = (texto, rol) => {
        const id = buscar(texto);
        const bl = bloque(id, rol);
        return { tema: id, mensajes: bl ? bl.m : [], botones: bl && bl.a ? bl.a.map((a) => a.texto) : [] };
    };

    window.SoraBot = { contexto: aplicar, buscar, respuesta };

    const arrancar = () => {
        const script = document.querySelector("script[data-sorabot]");
        if (script && script.dataset.sorabot === "app") {
            // La app avisa cuando sabe quién está logueado
            if (window.__soraCtx) aplicar(window.__soraCtx);
            return;
        }
        fetch("/api/yo/", { credentials: "same-origin", headers: { Accept: "application/json" } })
            .then((r) => (r.ok ? r.json() : null))
            .catch(() => null)
            .then((u) => {
                ctx.usuario = u && u.id ? u : null;
                ctx.rol = rolDe(ctx.usuario);
                ctx.enApp = false;
                ui = iniciarUI();
            });
    };

    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", arrancar);
    else arrancar();

})();
