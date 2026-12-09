# Ferretería: inventario multi-almacén y facturación electrónica

Punto de venta con conversión de unidades (unidad, caja, rollo…), kardex por almacén con costo promedio ponderado, alertas de stock mínimo, órdenes de compra desde la alerta y boletas/facturas electrónicas con Nubefact (o Factiliza).

Stack: Django 5.2 LTS + Django REST Framework 3.16, PostgreSQL 16, plantillas de Django (sin framework JS), Docker Compose.

## Instalación

Requisitos: Docker Desktop.

```bash
cp .env.example .env        # completar tokens de Nubefact y Factiliza
docker compose up -d --build
docker compose exec web python manage.py cargar_demo
```

Abrir http://localhost:8000.

| Usuario | Contraseña | Ve |
|---|---|---|
| admin | admin123 | todo, más Administración de Django |
| cajero | cajero123 | Punto de venta y Comprobantes |
| almacenero | almacen123 | Alertas, Órdenes de compra, Kardex, Productos |

- API: http://localhost:8000/api/v1/ (JWT en `/api/v1/auth/login/`)
- Swagger: http://localhost:8000/api/docs/
- Administración (CRUD de productos, presentaciones, stock mínimo/máximo, proveedores): http://localhost:8000/admin/

Si algo falla durante la demo: `docker compose exec web python manage.py resetear_demo`.

## Servicios

| Servicio | Qué hace |
|---|---|
| `db` | PostgreSQL 16 |
| `web` | Django con gunicorn; aplica migraciones al iniciar |
| `scheduler` | `reenviar_pendientes --cada 300`: reintenta comprobantes pendientes cada 5 minutos (RF-19) |

## Facturación electrónica

- `FACTURACION_PROVEEDOR=nubefact` o `factiliza` cambia el proveedor sin tocar código (RNF-14).
- `SERIE_BOLETA` / `SERIE_FACTURA` deben ser series habilitadas en la cuenta. `SERIE_*_ULTIMO` es el último número ya emitido en el proveedor; la serie local continúa desde ahí.
- La venta se guarda primero y el comprobante se envía después del commit. Si el proveedor no responde, el comprobante queda `PENDIENTE_ENVIO`, la venta y la alerta funcionan igual, y se reintenta con el botón **Reenviar** o con el scheduler (RNF-05).
- Cada llamada queda en `LogIntegracion` con el JSON enviado y la respuesta; los tokens nunca se guardan ni llegan al navegador.

## Guion de la demo (10 min)

1. Ingresar como `admin` (o `cajero`) → Punto de venta.
2. Buscar "clavo" y alternar Unidad / Caja x100: el stock de cada almacén se muestra en la presentación elegida y la caja cuesta S/ 8.00, no 100 × 0.10.
3. Buscar "cemento", agregar 3 bolsas, boleta con DNI (autocompleta con Factiliza) o vacío para "clientes varios", cobrar con F2.
4. El modal muestra el comprobante con su estado SUNAT, el PDF y el QR.
5. Aparece el aviso naranja "Cemento Portland… bajo el mínimo en Almacén Central (9 / 10)" → **Generar orden de compra**.
6. La orden OC-000001 sale con el proveedor preferido y 41 bolsas (50 − 9). Enviar al proveedor y descargar el PDF.
7. Kardex → filtrar cemento: salida por venta de 3 bolsas, saldo 9.
8. Dashboard: el cemento aparece en Productos críticos; margen del día.
9. (Opcional) Recibir la orden: entrada al kardex, nuevo costo promedio, alerta atendida, stock 50.

## Pruebas

```bash
docker compose run --rm --entrypoint pytest web --cov=inventario --cov=ventas --cov=facturacion --cov=compras --cov=dashboard --cov=catalogo
```

Incluyen: venta de 2 cajas ×100 descuenta 200 unidades; stock insuficiente no guarda nada; dos ventas simultáneas del último stock (solo una pasa); alerta única al llegar al mínimo; OC con proveedor preferido y cantidad sugerida; recepción con costo promedio; totales 29.50 × 3 = 75.00 + 13.50 = 88.50; JSON de Nubefact igual al de la especificación (sin internet, con respx); timeout deja `PENDIENTE_ENVIO`; correlativo sin repetir con ventas simultáneas.

## Estructura

```
backend/
  config/        settings, urls, api_urls
  usuarios/      Usuario con rol y permisos por rol
  catalogo/      Producto, Presentacion, Categoria, Marca
  inventario/    Almacen, StockAlmacen, MovimientoKardex, AlertaStock; services.py; cargar_demo
  ventas/        Cliente, Venta, DetalleVenta; registrar_venta
  facturacion/   Serie, Comprobante, LogIntegracion; proveedores/ (Nubefact, Factiliza); consultas DNI/RUC
  compras/       Proveedor, OrdenCompra; generar_oc_desde_alerta, recibir_orden; PDF
  dashboard/     resumen, rentabilidad, rotación, críticos
  web/           plantillas y vistas de las pantallas (POS, dashboard, alertas, compras, kardex, productos, comprobantes)
  tests/
```

La lógica de negocio vive en los `services.py`; vistas y serializers no calculan stock (RNF-13).
