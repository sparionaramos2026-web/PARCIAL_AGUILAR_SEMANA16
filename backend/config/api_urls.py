from django.urls import path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from catalogo.views import CategoriaViewSet, MarcaViewSet, ProductoViewSet
from compras.views import OrdenCompraViewSet, ProveedorViewSet
from dashboard.views import CriticosView, RentabilidadView, ResumenView
from facturacion.views import ComprobanteViewSet
from inventario.views import AjusteView, AlertaViewSet, AlmacenViewSet, KardexViewSet, StockViewSet, TransferenciaView
from ventas.views import ClienteViewSet, ConsultaDocumentoView, VentaViewSet

router = DefaultRouter()
router.register("productos", ProductoViewSet, basename="producto")
router.register("categorias", CategoriaViewSet)
router.register("marcas", MarcaViewSet)
router.register("almacenes", AlmacenViewSet)
router.register("stock", StockViewSet, basename="stock")
router.register("kardex", KardexViewSet, basename="kardex")
router.register("alertas", AlertaViewSet, basename="alerta")
router.register("clientes", ClienteViewSet)
router.register("ventas", VentaViewSet, basename="venta")
router.register("comprobantes", ComprobanteViewSet, basename="comprobante")
router.register("proveedores", ProveedorViewSet)
router.register("ordenes-compra", OrdenCompraViewSet, basename="orden-compra")

urlpatterns = [
    path("auth/login/", TokenObtainPairView.as_view(), name="token_obtain"),
    path("auth/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    path("stock/transferencias/", TransferenciaView.as_view()),
    path("stock/ajustes/", AjusteView.as_view()),
    path("consultas/dni/<str:numero>/", ConsultaDocumentoView.as_view(tipo="1")),
    path("consultas/ruc/<str:numero>/", ConsultaDocumentoView.as_view(tipo="6")),
    path("dashboard/resumen/", ResumenView.as_view()),
    path("dashboard/rentabilidad/", RentabilidadView.as_view()),
    path("dashboard/criticos/", CriticosView.as_view()),
] + router.urls
