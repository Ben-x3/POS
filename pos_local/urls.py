from django.contrib import admin
from django.urls import path
from inventario import views

urlpatterns = [
    path('admin/', admin.site.urls),

    # POS principal
    path('', views.venta_rapida, name='venta_rapida'),
    path('agregar/', views.agregar_item, name='agregar_item'),
    path('quitar/<int:idx>/', views.quitar_item, name='quitar_item'),
    path('cobrar/', views.cobrar, name='cobrar'),

    # Historial / Cierre / Búsqueda
    path('ventas/', views.ventas_listado, name='ventas_listado'),
    path('cierre/', views.cierre_caja, name='cierre_caja'),
    path('buscar/', views.buscar_productos, name='buscar_productos'),

    # NUEVO: detalle de una venta
    path('ventas/<int:venta_id>/', views.venta_detalle, name='venta_detalle'),
]
