# CONSORA

Plataforma de gestión de consorcios: administraciones, propietarios, asistentes y proveedores en un mismo lugar.
Proyecto de tesis.

| Carpeta | Contenido |
|---|---|
| `web/consora` | Backend en **Django 5** + **Django REST Framework** (API JSON) y base **MySQL/MariaDB** |
| `web/frontend` | Interfaz web en **React 18** (Vite, React Router, Bootstrap 5) |
| `mobile` | Aplicación **Android** en **Kotlin** con base local **SQLite** |

## Web

Requisitos: Python 3.11, MySQL o MariaDB, Node.js 20 o superior.

```bash
cd web
python -m venv venv
venv\Scripts\activate            # en Linux/Mac: source venv/bin/activate
pip install -r requirements.txt

cd consora
copy .env.example .env           # completar SECRET_KEY y DB_PASSWORD (ver comentarios del archivo)
```

Crear la base vacía `consora_db` en MySQL y después:

```bash
python manage.py migrate
python manage.py seed_data       # carga los datos de ejemplo
```

Compilar la interfaz en React (Django la sirve en `/app/`):

```bash
cd ../frontend
npm install
npm run build
```

Levantar el servidor y entrar a **http://127.0.0.1:8000/app/**:

```bash
cd ../consora
python manage.py runserver
```

Para trabajar en la interfaz con recarga automática: `npm run dev` en `web/frontend` y abrir **http://127.0.0.1:5173/app/** (con Django corriendo).

### Usuarios de ejemplo

Todos con la contraseña `consora123`:

| Rol | Email |
|---|---|
| Administrador del sistema | `soporte@consora.com.ar` |
| Administración | `tomasfrancorusso@gmail.com` |
| Propietario | `carlos.perez@mail.com` · `ana.fernandez@mail.com` |
| Asistente | `valentina.lopez@consora.com.ar` |
| Proveedor | `cimeco.adm@gmail.com` · `info@ascensur.com.ar` |

### Google Meet (opcional)

Para que las reuniones virtuales se creen solas en Google Calendar con su link de Meet, cargar en `.env`
las credenciales OAuth (`GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`) de un cliente "Aplicación web" de Google Cloud,
con la URI de redirección `http://127.0.0.1:8000/google/callback/`. Sin ellas, el link se carga a mano.

## Publicación en la nube (Vercel + Render)

La interfaz en React se publica en **Vercel** y el backend Django (API, páginas clásicas y base de datos) en **Render**.
Vercel sirve `/app/` y reenvía el resto de las rutas (`/api`, `/login`, `/static`, `/media`...) a Render, así el
navegador ve un solo dominio y la sesión funciona igual que en la PC.

1. **Cloudflare R2** (archivos subidos): crear un bucket y un token de API con permiso de lectura y escritura sobre él.
   Anotar el nombre del bucket, el Account ID, el Access Key ID y el Secret Access Key.
2. **Render**: *New → Blueprint* y elegir este repositorio. Render lee `render.yaml` y crea el servicio
   `consora-web` y la base PostgreSQL `consora-db`. Completar las variables que pide:
   - `ALLOWED_HOSTS`: el dominio de Vercel, por ejemplo `consora.vercel.app`.
   - `CSRF_TRUSTED_ORIGINS`: `https://consora.vercel.app`.
   - `R2_BUCKET`, `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`.
   - `GOOGLE_*` (opcional) con `GOOGLE_REDIRECT_URI=https://consora.vercel.app/google/callback/`.
   - `BREVO_API_KEY` y `DEFAULT_FROM_EMAIL` para los mails. El plan gratuito de Render bloquea el SMTP, así que se
     mandan por la API HTTPS de Brevo: crear una cuenta gratis, verificar el remitente (Senders) y generar una clave
     de API con acceso restringido a «Emails transaccionales». `DEFAULT_FROM_EMAIL` es el remitente verificado, por
     ejemplo `CONSORA <tu@mail.com>`. Sin estas variables los mails no salen; en la PC se ven en la consola.

   Al arrancar se aplican las migraciones, se cargan los datos de ejemplo (`SEED_DEMO=true`, solo si la base
   está vacía) y se suben a R2 las imágenes y documentos de ejemplo. Para la demostración se pueden usar los
   planes gratuitos (ver el comentario al principio de `render.yaml`).

   Para borrar cuentas de prueba (por ejemplo, para repetir un registro con el mismo mail), cargar la variable
   `BORRAR_CUENTAS` con los mails separados por coma y volver a publicar: el comando `borrar_cuentas` las borra
   junto con sus solicitudes de alta y lo informa en los logs. Después quitar la variable. Nunca borra al
   administrador del sistema ni una cuenta con edificios, contratos o facturas a su cargo. En la PC:
   `python manage.py borrar_cuentas mail1@ejemplo.com mail2@ejemplo.com`.
3. **Vercel**: *Add New → Project*, elegir el repositorio y poner **Root Directory** `web/frontend`.
   Si el servicio de Render no quedó en `https://<tu-servicio>.onrender.com`, cambiar esa dirección en
   `web/frontend/vercel.json`.
4. Entrar a `https://<tu-proyecto>.vercel.app/app/` con un usuario de ejemplo.

En la PC no cambia nada: sin `DATABASE_URL` se usa MySQL y sin `R2_BUCKET` los archivos quedan en `media/`.

## Mobile

Abrir la carpeta `mobile` en Android Studio y ejecutar en un emulador o dispositivo con Android 8.0 o superior.
La app trae sus propios datos de ejemplo (mismos usuarios y contraseña que la web).

## Seguridad

El archivo `.env` (clave secreta, contraseña de la base y credenciales de Google) **no se sube** al repositorio:
cada instalación usa el suyo a partir de `.env.example`.
