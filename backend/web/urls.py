from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("login/", auth_views.LoginView.as_view(template_name="web/login.html", redirect_authenticated_user=True), name="login"),
    path("salir/", auth_views.LogoutView.as_view(), name="logout"),
    path("pos/", views.pos, name="pos"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("alertas/", views.alertas, name="alertas"),
    path("alertas/<int:pk>/generar-oc/", views.generar_oc, name="generar_oc"),
    path("compras/", views.compras_lista, name="compras"),
    path("compras/<int:pk>/", views.compra, name="compra"),
    path("compras/<int:pk>/pdf/", views.compra_pdf, name="compra_pdf"),
    path("kardex/", views.kardex, name="kardex"),
    path("productos/", views.productos, name="productos"),
    path("comprobantes/", views.comprobantes, name="comprobantes"),
    path("comprobantes/<int:pk>/", views.comprobante, name="comprobante"),
    path("configuracion/", views.configuracion, name="configuracion"),
]
