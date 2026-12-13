"""
URL configuration for consora project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.conf import settings
from django.contrib import admin
from django.urls import path, include, re_path
from django.views.static import serve

from web import estado, seguridad

# Error del servidor: si fue la base de datos, se muestra la pantalla de mantenimiento
handler500 = estado.error_500

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('web.urls')),
    # Documentos: solo con sesión y si el usuario tiene relación con el archivo
    path('archivos/<path:ruta>', seguridad.archivo, name='archivo'),
]

# En desarrollo Django sirve las imágenes subidas (fotos de perfil, consorcios, publicaciones).
# La carpeta docs/ no se sirve directo: los documentos salen solo por /archivos/.
if settings.DEBUG:
    urlpatterns += [re_path(r'^media/(?P<path>img/.*)$', serve, {'document_root': settings.MEDIA_ROOT})]
