"""
Prepara el servidor al arrancar en producción (Render):

1. Si la base está vacía y SEED_DEMO=true, carga los datos de ejemplo (seed_data).
2. Si está la variable BORRAR_CUENTAS, borra esas cuentas y sus solicitudes de alta (borrar_cuentas).
   Si está la variable CARGAR_DATOS, suma expensas pagadas y solicitudes de alta (cargar_datos_demo).
   Si está la variable PREPARAR_DEMO, deja los datos listos para la demo en vivo (preparar_demo).
3. Si los archivos se guardan en Cloudflare R2, sube las imágenes y documentos de ejemplo que
   vienen en el repositorio (carpeta media/) que todavía no estén en el bucket.

Se puede correr todas las veces que se quiera: no repite datos ni vuelve a subir archivos.
"""
import os
from pathlib import Path

from django.conf import settings
from django.core.files import File
from django.core.files.storage import FileSystemStorage, default_storage
from django.core.management import call_command
from django.core.management.base import BaseCommand

from web.models import Usuario


class Command(BaseCommand):
    help = 'Carga los datos de ejemplo si la base está vacía y sube a R2 los archivos de ejemplo.'

    def handle(self, *args, **options):
        if os.environ.get('SEED_DEMO', '').lower() in ('1', 'true', 'si', 'sí'):
            if Usuario.objects.exists():
                self.stdout.write('La base ya tiene datos: no se cargan los de ejemplo.')
            else:
                self.stdout.write('Base vacía: cargando los datos de ejemplo...')
                call_command('seed_data')

        # Limpieza de cuentas de prueba: BORRAR_CUENTAS=mail1,mail2 (quitar la variable después de publicar)
        borrar = [m.strip() for m in os.environ.get('BORRAR_CUENTAS', '').split(',') if m.strip()]
        if borrar:
            call_command('borrar_cuentas', *borrar)

        # Más datos de ejemplo sin tocar los que están: CARGAR_DATOS=si (quitar la variable después)
        if os.environ.get('CARGAR_DATOS', '').strip():
            call_command('cargar_datos_demo')

        # Datos listos para la demo en vivo: PREPARAR_DEMO=si (o mails separados por coma; quitar la variable después)
        demo = os.environ.get('PREPARAR_DEMO', '').strip()
        if demo:
            mails = [] if demo.lower() in ('1', 'true', 'si', 'sí') else [m.strip() for m in demo.split(',') if m.strip()]
            call_command('preparar_demo', *mails)

        if isinstance(default_storage, FileSystemStorage):
            return  # archivos en el disco local: no hay nada que subir
        raiz = Path(settings.MEDIA_ROOT)
        subidos = 0
        for archivo in sorted(p for p in raiz.rglob('*') if p.is_file()):
            ruta = archivo.relative_to(raiz).as_posix()
            if default_storage.exists(ruta):
                continue
            with archivo.open('rb') as f:
                default_storage.save(ruta, File(f, name=archivo.name))
            subidos += 1
        self.stdout.write(f'Archivos de ejemplo subidos al almacenamiento: {subidos}.')
