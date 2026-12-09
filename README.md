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

## Despliegue en Render

El archivo [`render.yaml`](render.yaml) crea la base PostgreSQL y el servicio web (Docker) en un solo paso.

1. Subir el repositorio a GitHub.
2. En https://dashboard.render.com: **New → Blueprint**, conectar GitHub y elegir este repositorio.
3. Render pide los valores marcados `sync: false`: copiarlos del `.env` (datos de la empresa, series, `NUBEFACT_RUTA`, `NUBEFACT_TOKEN`, `FACTILIZA_TOKEN`).
4. **Deploy Blueprint**. El primer arranque migra la base y carga los datos de demo (`CARGAR_DEMO=1`); la URL queda como `https://ferreteria.onrender.com` o similar.
5. Entrar a `/admin/` y **cambiar las contraseñas** de `admin`, `cajero` y `almacenero`: las de la demo son públicas.

En Render, `settings.py` toma la base de `DATABASE_URL`, acepta el dominio de `RENDER_EXTERNAL_HOSTNAME` (con HTTPS y cookies seguras) y gunicorn escucha en `PORT`. El reenvío de pendientes corre dentro del mismo contenedor (`SCHEDULER_EN_WEB=1`), porque el plan gratis no tiene procesos en segundo plano.

Límites del plan gratis: el servicio se duerme tras 15 minutos sin visitas (la primera carga tarda cerca de un minuto) y la base gratuita vence a los 30 días.

## Servicios

| Servicio | Qué hace |
|---|---|
| `db` | PostgreSQL 16 |
| `web` | Django con gunicorn; aplica migraciones al iniciar |
| `scheduler` | `reenviar_pendientes --cada 300`: reintenta comprobantes pendientes cada 5 minutos (RF-19) |

## Arquitectura

Monolito modular en Django: cada app es un módulo del negocio y todas siguen las mismas capas. La interfaz web (plantillas) y la API REST usan los mismos servicios, así que una venta hecha desde el POS y una hecha por la API pasan por exactamente las mismas reglas.

```mermaid
flowchart TD
    nav[Navegador: plantillas Django + JS] --> web[web/ vistas HTML]
    cli[Cliente de la API: JWT] --> api[API REST · DRF<br/>serializers validan la entrada]
    web --> srv
    api --> srv
    srv[services.py<br/>reglas de negocio, transacciones,<br/>select_for_update] --> orm[Modelos · ORM]
    orm --> db[(PostgreSQL 16)]
    srv --> fac[facturacion/proveedores<br/>patrón Adapter]
    fac --> nube[Nubefact]
    fac --> fz[Factiliza]
    srv --> log[LogIntegracion]
    sch[scheduler: reenviar_pendientes] --> srv
```

| Capa | Dónde | Responsabilidad |
|---|---|---|
| Presentación web | `web/` (vistas, plantillas, `static/`) | Pantallas del POS, dashboard, comprobantes; solo arma datos para la plantilla |
| API | `*/views.py`, `*/serializers.py`, `config/api_urls.py` | Autenticación JWT, permisos por rol, validación de entrada, forma del JSON |
| Servicios | `*/services.py` | Toda la lógica: stock en unidad base, kardex, costo promedio, alertas, correlativos, OC (RNF-13) |
| Datos | `*/models.py` | Restricciones en la base: stock ≥ 0, comprobante único por serie y número, una alerta abierta por producto y almacén |
| Integraciones | `facturacion/proveedores/`, `facturacion/http.py` | Un adaptador por proveedor con la misma interfaz (`emitir`, `consultar`, `anular`); timeouts, reintentos y log |

Decisiones principales:

- **Stock en unidad base.** Las presentaciones (caja ×100, rollo de 100 m) solo guardan un factor; vender 2 cajas descuenta 200 unidades.
- **Concurrencia.** `registrar_venta` corre en `transaction.atomic` y bloquea las filas de stock y de la serie con `select_for_update`: dos cajeros no venden el mismo último saco ni repiten un número de boleta.
- **Primero la venta, después SUNAT.** El comprobante se envía después del commit. Si el proveedor falla, la venta queda registrada y el comprobante en `PENDIENTE_ENVIO` hasta que el scheduler lo reenvíe (RNF-05).
- **Proveedor intercambiable.** `FACTURACION_PROVEEDOR` elige el adaptador sin tocar código (RNF-14).
- **Secretos fuera del código.** Los tokens viven en `.env`; `LogIntegracion` guarda el JSON enviado y recibido, nunca el token.

## API REST

Base: `http://localhost:8000/api/v1/` · documentación interactiva en `/api/docs/` (Swagger) · esquema OpenAPI en `/api/schema/`.

### Autenticación

```http
POST /api/v1/auth/login/
Content-Type: application/json

{"username": "cajero", "password": "cajero123"}
```

```json
{"refresh": "eyJhbGciOiJIUzI1NiIs…", "access": "eyJhbGciOiJIUzI1NiIs…"}
```

Las demás llamadas llevan `Authorization: Bearer <access>`. El token de acceso dura 8 horas; se renueva con `POST /api/v1/auth/refresh/` enviando `{"refresh": "…"}`. Las pantallas web usan la sesión de Django, que la API también acepta.

### Métodos

Roles: **A** = ADMIN, **C** = CAJERO, **AL** = ALMACENERO.

| Método | Ruta | Roles | Qué hace |
|---|---|---|---|
| POST | `/auth/login/` | público | Obtiene `access` y `refresh` |
| POST | `/auth/refresh/` | público | Renueva el `access` |
| GET | `/productos/buscar/?q=&almacen=` | A, C, AL | Búsqueda del POS: presentaciones, precio y stock por almacén (sin costos) |
| GET, POST | `/productos/` | A | Lista (`?q=`, `?categoria=`, `?critico=true`) y crea productos |
| GET, PUT, PATCH, DELETE | `/productos/{id}/` | A | Detalle, edición y baja |
| GET, POST, PUT | `/productos/{id}/presentaciones/` | A | Presentaciones del producto (unidad, caja, rollo…) |
| GET, POST, PUT, DELETE | `/categorias/`, `/marcas/`, `/proveedores/` | A | Catálogos |
| GET | `/almacenes/` | A, C, AL | Lista de almacenes (crear y editar: A) |
| GET, PATCH | `/stock/` · `/stock/{id}/` | A, AL | Stock por producto y almacén (`?almacen=`, `?producto=`); edita mínimo y máximo |
| POST | `/stock/transferencias/` | A, AL | Mueve stock entre almacenes |
| POST | `/stock/ajustes/` | A, AL | Ajuste por inventario físico, merma o rotura |
| GET | `/kardex/?producto=&almacen=&desde=&hasta=` | A, AL | Movimientos con saldo y costo |
| GET | `/kardex/exportar/` | A, AL | El mismo kardex en CSV |
| GET | `/alertas/?estado=&almacen=` | A, AL | Alertas de stock mínimo |
| POST | `/alertas/{id}/generar-oc/` | A, C, AL | Crea la orden de compra desde la alerta |
| GET, POST | `/clientes/` | A, C | Clientes (`?tipo_documento=`, `?numero_documento=`) |
| GET | `/consultas/dni/{numero}/` · `/consultas/ruc/{numero}/` | A, C | Nombre o razón social desde Factiliza (primero busca en la base) |
| GET | `/ventas/?almacen=&estado=` · `/ventas/{id}/` | A, C | Ventas con su detalle |
| POST | `/ventas/` | A, C | Registra la venta y emite boleta o factura |
| POST | `/ventas/{id}/anular/` | A | Anula la venta, da de baja el comprobante y devuelve el stock |
| GET | `/comprobantes/?estado=&tipo=` · `/comprobantes/{id}/` | A, C | Comprobantes con estado SUNAT, enlaces y QR |
| POST | `/comprobantes/{id}/reenviar/` | A | Reenvía un pendiente |
| POST | `/comprobantes/{id}/consultar/` | A | Consulta el estado en el proveedor |
| GET | `/comprobantes/{id}/qr/` | A, C | QR en SVG |
| GET, POST | `/ordenes-compra/?estado=&proveedor=&almacen=` | A, AL | Órdenes de compra |
| GET, PUT, PATCH | `/ordenes-compra/{id}/` | A, AL | Detalle; solo se edita en borrador |
| POST | `/ordenes-compra/{id}/enviar/` | A | Marca la orden como enviada |
| POST | `/ordenes-compra/{id}/recibir/` | A, AL | Ingresa la mercadería al kardex y recalcula el costo promedio |
| POST | `/ordenes-compra/{id}/anular/` | A, AL | Anula la orden |
| GET | `/ordenes-compra/{id}/pdf/` | A, AL | Orden en PDF |
| GET | `/dashboard/resumen/?desde=&hasta=&almacen=` | A | Ventas, margen, ticket promedio, ventas por día, top de rotación |
| GET | `/dashboard/rentabilidad/` | A | Margen por producto y por categoría |
| GET | `/dashboard/criticos/` | A | Productos bajo su stock mínimo |

Las listas vienen paginadas con `?limit=&offset=` (100 por defecto):

```json
{"count": 174, "next": "http://localhost:8000/api/v1/ventas/?limit=100&offset=100", "previous": null, "results": [ … ]}
```

### Ejemplo: venta con alerta de stock mínimo

```http
POST /api/v1/ventas/
Authorization: Bearer <access>
Content-Type: application/json

{
  "almacen_id": 1,
  "tipo_comprobante": "03",
  "cliente": {"tipo_documento": "1", "numero_documento": "12345678"},
  "items": [{"presentacion_id": 1, "cantidad": "3"}]
}
```

- `tipo_comprobante`: `"03"` boleta, `"01"` factura.
- `cliente.tipo_documento`: `"1"` DNI, `"6"` RUC, `"-"` clientes varios (sin número).
- `cantidad` va en la presentación elegida; el servidor la convierte a la unidad base.

Respuesta `201 Created` (el comprobante está resumido; trae además serie, número, cliente, enlaces XML y CDR, cadena del QR e intentos):

```json
{
  "venta_id": 2,
  "total": "88.50",
  "op_gravada": "75.00",
  "igv": "13.50",
  "comprobante": {
    "id": 1,
    "codigo": "B001-00000001",
    "tipo": "03",
    "estado": "ACEPTADO",
    "aceptada_por_sunat": true,
    "sunat_codigo": "0",
    "sunat_descripcion": "La Boleta numero B001-1, ha sido aceptada",
    "sunat_observaciones": "",
    "hash": "xGkB3nM0q1wq9t3m7rWbYH0aJ9E=",
    "enlace": "https://www.nubefact.com/cpe/…",
    "enlace_pdf": "https://www.nubefact.com/cpe/….pdf",
    "ver": "/comprobantes/1/",
    "qr": "data:image/svg+xml;base64,PHN2Zy…",
    "monto_letras": "SON OCHENTA Y OCHO CON 50/100 SOLES"
  },
  "alertas": [{
    "id": 1,
    "producto": "Cemento Portland Tipo I 42.5 kg",
    "almacen": "Almacén Central",
    "stock_actual": "9",
    "stock_minimo": "10",
    "cantidad_sugerida": "41",
    "presentacion_compra": "Bolsa"
  }]
}
```

`alertas` trae los productos que esta venta dejó en su mínimo. Con ese `id` se genera la orden:

```http
POST /api/v1/alertas/1/generar-oc/
```

```json
{"orden_id": 1, "codigo": "OC-000001", "pdf": "/api/v1/ordenes-compra/1/pdf/"}
```

Repetir la llamada devuelve la misma orden: una alerta nunca genera dos órdenes.

## Errores y validaciones

Todas las respuestas de error son JSON. Hay dos formas:

- **Error de negocio o de permiso:** un solo mensaje en `detail`, escrito para mostrarse al usuario tal cual.
- **Error de validación de campos:** un objeto con cada campo y su lista de mensajes (formato de DRF), para marcar el campo en el formulario.

| Código | Cuándo |
|---|---|
| `400 Bad Request` | Campos inválidos o una regla de negocio no se cumple |
| `401 Unauthorized` | Sin token, token vencido o credenciales incorrectas |
| `403 Forbidden` | El rol del usuario no tiene acceso |
| `404 Not Found` | El registro no existe |
| `409 Conflict` | Stock insuficiente: la venta no se guarda |
| `503 Service Unavailable` | Factiliza o el proveedor de facturación no responde |

Las respuestas siguientes salieron de la API real (entorno de pruebas).

**Validación de campos** · `POST /ventas/` con tipo de comprobante y cantidad inválidos → `400`

```json
{
  "tipo_comprobante": ["\"07\" no es una elección válida."],
  "items": [{"cantidad": ["Asegúrese de que este valor es mayor o igual a 0.0001."]}]
}
```

**Campos obligatorios** · `POST /stock/transferencias/` sin destino ni cantidad → `400`

```json
{"destino": ["Este campo es requerido."], "cantidad": ["Este campo es requerido."]}
```

**Varios campos a la vez** · `POST /productos/` con código repetido y nombre vacío → `400`

```json
{
  "codigo": ["Ya existe producto con este codigo."],
  "nombre": ["Este campo no puede estar en blanco."],
  "categoria": ["Este campo es requerido."],
  "unidad_base": ["Este campo es requerido."]
}
```

**Reglas de negocio** → `400`

| Llamada | Respuesta |
|---|---|
| `POST /ventas/` sin productos | `{"detail": "La venta no tiene productos."}` |
| `POST /ventas/` factura con DNI | `{"detail": "La factura necesita un RUC válido de 11 dígitos."}` |
| `POST /ventas/` con una presentación que no existe | `{"detail": "Una de las presentaciones no existe."}` |
| `POST /ventas/{id}/anular/` sin motivo | `{"detail": "Indique el motivo de la anulación."}` |
| `GET /consultas/dni/1234/` | `{"detail": "El DNI debe tener 8 dígitos."}` |
| `POST /stock/transferencias/` al mismo almacén | `{"detail": "El almacén de origen y destino deben ser distintos."}` |
| `POST /stock/ajustes/` que dejaría stock negativo | `{"detail": "Stock insuficiente en Almacén Central para Cemento Portland Tipo I 42.5 kg"}` |
| `PUT /ordenes-compra/{id}/` de una orden ya enviada | `["Solo se edita una orden en borrador."]` |

**Stock insuficiente** · `POST /ventas/` pidiendo 500 bolsas → `409`. No se guarda nada: ni la venta, ni el kardex, ni el número de boleta.

```json
{"detail": "Stock insuficiente en Almacén Central para Cemento Portland Tipo I 42.5 kg (disponible: 12 unidad)."}
```

**Autenticación y permisos**

```json
// 401 · POST /auth/login/ con contraseña incorrecta
{"detail": "No active account found with the given credentials"}

// 401 · cualquier llamada sin token
{"detail": "Las credenciales de autenticación no se proveyeron."}

// 403 · un cajero pide /dashboard/resumen/
{"detail": "Usted no tiene permiso para realizar esta acción."}

// 404 · GET /ventas/999999/
{"detail": "No Venta matches the given query."}
```

**Servicios externos** → `503`

```json
// GET /consultas/dni/{numero}/ cuando Factiliza no responde
{"detail": "Factiliza no responde. Escriba los datos a mano."}

// POST /comprobantes/{id}/consultar/ o /reenviar/ cuando el proveedor no responde
{"detail": "El proveedor no responde (…)."}
```

`POST /ventas/` nunca devuelve `503`: si Nubefact no responde, la venta se guarda igual (`201`) y el comprobante viene con `"estado": "PENDIENTE_ENVIO"` y `"sunat_descripcion": "Proveedor sin respuesta (…). Se reintentará."`. Si SUNAT lo rechaza, viene con `"estado": "RECHAZADO"` y el motivo en `sunat_descripcion`.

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
8. Dashboard → pestaña Tablas: el cemento aparece en Bajo el mínimo; en Gráficos, la venta y el margen del día.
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
