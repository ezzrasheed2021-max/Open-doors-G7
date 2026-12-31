
from django.contrib import admin
from django.urls import path, include

from django.conf import settings
from django.conf.urls.static import static


urlpatterns = [
    # لوحة إدارة Django
    path('admin/', admin.site.urls),

    # واجهات API
    path('api/accounts/', include('accounts.urls')),
]


# =====================================
# عرض ملفات الصور وPDF أثناء التطوير
# =====================================

if settings.DEBUG:
    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT
    )
