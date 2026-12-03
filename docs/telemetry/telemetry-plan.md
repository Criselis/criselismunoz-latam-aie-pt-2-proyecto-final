# Plan de Telemetría — Nexova

> Respuesta técnica al RFI de dirección: qué datos capturar del sistema de inventario de material formativo y del resto del backoffice, con qué estructura, cómo protegerlos y con qué urgencia procesarlos.
>
> Entregables: este documento y [`event-schemas.json`](event-schemas.json) (JSON Schema draft-07). Los dos describen exactamente los mismos 26 eventos.
>
> Fuentes: `nexova-BRIEFING` de telemetría (métricas obligatorias), `BRIEFING.md` y el código actual del monorepo (`services/backend`, `uis/backoffice`).

## 1. Alcance y cómo usar este plan

- **Qué es:** un diseño listo para instrumentar. No incluye código. Cada evento indica dónde se emite (archivo y función), qué propiedades lleva y por qué existe.
- **Para quién:** el desarrollador que instrumente el sistema en el proyecto de captura. Si algo de este plan obliga a preguntar, es un fallo del plan.
- **Regla de oro aplicada a todo el catálogo:**
  > Capturamos `[event_type]` porque necesitamos saber `[hipótesis]`, lo que nos permite `[decisión]`.

  Si un evento no completa la frase, no está aquí (ver §8, exclusiones).
- **Clasificación:**
  - 🔒 **Obligatorio**: viene del BRIEFING (5 eventos).
  - 💡 **Oportunidad identificada**: propuesta propia (21 eventos).

### Resumen del catálogo

| | Total | Obligatorios | Oportunidades | Stream | Batch |
|---|---|---|---|---|---|
| Eventos | **26** | **5** | **21** | 7 | 19 |

Categorías cubiertas:

| Categoría | Eventos |
|---|---|
| Inventario | 9 |
| Negocio (selección e incidencias) | 6 |
| Autenticación | 5 |
| Rendimiento | 2 |
| Errores | 2 |
| Navegación | 2 |

## 2. Métricas obligatorias (BRIEFING) y prerrequisitos

Las 5 métricas del BRIEFING son el piso del plan. Usan exactamente los `event_type` del BRIEFING y llevan sus campos mínimos en `properties`:

| Campo | Valores |
|---|---|
| `office` | `valencia` / `miami` |
| `product_id` | id del ítem |
| `product_category` | `training_kit` / `certification` / `onboarding_equipment` |
| `programme_id` | slug del programa |
| `quantity` | unidades |
| `currency` | `EUR` / `USD` |

| `event_type` | Se dispara cuando… | Decisión (BRIEFING) | Entrega |
|---|---|---|---|
| `inbound_order_created` | Llega un lote de material de un proveedor | Planificar la producción según la demanda de matrículas (Elena) | batch |
| `outbound_order_created` | Se entrega un kit o certificado | Anticipar la reposición antes de una ola de matrículas (Elena) | batch |
| `stock_threshold_triggered` | El stock cruza hacia abajo su mínimo | Ajustar el umbral o acelerar la reimpresión | stream |
| `direct_stock_edit_rejected` | Se intenta fijar el stock fuera de una orden y la API lo rechaza | Reforzar formación o permisos en esa oficina (Patricia) | stream |
| `kit_cost_variance_detected` | El coste unitario de una entrada se desvía más de un 10 % del histórico | Avisar a Elena y Laura para renegociar o cambiar de proveedor | stream |

Todas se agregan **por oficina y por programa**, porque alimentarán el dashboard de L&D de Elena y el reporte semanal de Laura.

### 2.1 Prerrequisitos: lo que el modelo actual todavía no tiene

El inventario actual (`app/models.py`) modela `TrainingProgram`, `StockEntry` y `StockExit`. Para emitir las métricas obligatorias **con datos reales** le faltan estos campos. Hay que añadirlos antes de instrumentar, en el proyecto de captura.

> ⚠️ `models.py` es un archivo protegido (`AGENTS.md` §4): cambiarlo exige confirmación del equipo y una migración en Supabase.

| Entidad del BRIEFING | Tabla actual | Campo nuevo | Para qué evento |
|---|---|---|---|
| `Product` | `trainingprograms` | `category` (`training_kit` / `certification` / `onboarding_equipment`) | Todos los de inventario |
| `Product` | `trainingprograms` | `programme_id` (slug, p. ej. `ventas-b2b`) | Todos los de inventario |
| `Product` | `trainingprograms` | `min_stock` (entero ≥ 0, por defecto 0 = sin alerta) | `stock_threshold_triggered` |
| `InboundOrder` | `stockentries` | `office`, `supplier_id`, `unit_cost`, `currency` | `inbound_order_created`, `kit_cost_variance_detected` |
| `OutboundOrder` | `stockexits` | `office`, `recipient_type` (`client` / `candidate` / `consultant` / `support_agent`) | `outbound_order_created` |
| Perfil de usuario | `profiles` (TinyDB) | `office` (oficina por defecto en los formularios) | Valor inicial de `office` en las órdenes |

Reglas que se mantienen:

- **`currency` se deriva de `office`** (`valencia → EUR`, `miami → USD`) y la API rechaza combinaciones incoherentes. La telemetría **nunca convierte monedas**: los costes se agregan por moneda.
- **El stock sigue sin guardarse**: se calcula a partir de las órdenes (`_compute_stock`). `stock_before` y `stock_after` salen de ese cálculo dentro de la misma transacción que crea la orden.
- **Idioma ≠ oficina**: `ui_locale` (`es` / `en`) y `office` son dimensiones independientes. Un operador de Miami puede usar la interfaz en español.
- **`branch` ≠ `office`**: las incidencias usan `branch` (`central` / `valencia` / `miami`), mientras que el inventario solo tiene oficinas (`valencia` / `miami`). No se mezclan.

### 2.2 Cómo se detecta un "intento de modificación directa del stock"

Hoy no existe ninguna ruta para editar el stock. Por eso el evento `direct_stock_edit_rejected` se define sobre los dos caminos por los que puede llegar un intento:

1. **`POST /inventory/products` con un campo de stock en el cuerpo** (`current_stock`, `stock`, `quantity_on_hand`).
   - Hoy la API ya lo rechaza con un 400, porque `InputModel` tiene `extra="forbid"`.
   - Se instrumenta en el manejador de validación: si la ruta es de producto y el campo rechazado es de stock → se emite el evento.
2. **`PUT` o `PATCH /inventory/products/{id}` con un campo de stock.**
   - Se añade una ruta explícita que **solo rechaza** con un 409 y el mensaje "el stock solo cambia con órdenes de entrada/salida".
   - Así el intento queda registrado y no se confunde con un 405 genérico.

En ambos casos se registran el usuario (seudónimo), la oficina del perfil, la ruta plantilla y el campo intentado, **nunca** el cuerpo completo.

## 3. Flujo de inventario y puntos de instrumentación

Recorrido completo, desde que un operador autenticado entra hasta que termina una orden. Los puntos **P5, P6, P8, P9 y P10** son las métricas obligatorias; el resto son oportunidades del mismo flujo.

```text
Login ──► P1 login_succeeded / login_failed
  │
  ▼
Catálogo (/backoffice/inventory/products) ──► P2 page_viewed, page_load_recorded
  │                                            P3 api_latency_recorded (GET /inventory/products)
  ▼
Formulario de entrada o salida ──► P4 form_abandoned (si se cierra sin éxito)
  │
  ▼ POST /inventory/orders/inbound | outbound
  ├─ 400 de esquema ───────────► P7 inventory_order_validation_failed
  ├─ salida sin stock ─────────► P11 outbound_order_rejected
  ├─ entrada OK ───────────────► P5 inbound_order_created
  │                              └─► P6 kit_cost_variance_detected   (si el coste se desvía > 10 %)
  └─ salida OK ────────────────► P8 outbound_order_created
                                 ├─► P9 stock_threshold_triggered    (cruza min_stock hacia abajo)
                                 └─► P12 product_stock_depleted      (stock = 0)

Intento de fijar el stock a mano ──► P10 direct_stock_edit_rejected
Token caducado a mitad del flujo ──► P13 session_expired (had_unsaved_form = true)
Fallo del servidor en cualquier paso ─► P14 api_request_failed · fallo del navegador ─► frontend_error_captured
```

Orden de emisión dentro de una petición de salida:
1. Commit de la orden.
2. `outbound_order_created`.
3. `stock_threshold_triggered`, si aplica.
4. `product_stock_depleted`, si aplica.

Los tres comparten el mismo `requestId`, así que en el análisis se pueden unir sin depender del orden de llegada.

## 4. Event Envelope

Todos los eventos, emitidos por el frontend o por la API, usan **el mismo sobre**. `event-schemas.json` lo valida con `additionalProperties: false`: no se acepta ningún campo fuera de esta lista.

| Campo | Tipo | Cómo se genera |
|---|---|---|
| `eventId` | string (UUID v4) | Lo genera el emisor al crear el evento. El almacenamiento deduplica por `eventId`, de modo que un reintento no cuenta doble. |
| `timestamp` | string ISO 8601 en UTC (`2026-12-02T10:15:30.123Z`) | Momento del **hecho**, no del envío. En la API: tras el commit. Al ingerir se añade `receivedAt` aparte. |
| `sessionId` | string (UUID v4) \| null | El backoffice lo crea en `sessionStorage` (`nexova_session_id`) y lo envía en la cabecera `X-Session-Id` de cada llamada. Se renueva tras un login y tras 30 min de inactividad. La API lo lee de la cabecera. `null` en scripts y procesos. |
| `userId` | string `u_` + 16 hex \| null | Seudónimo: `u_` + HMAC-SHA256(`user_uuid`, `TELEMETRY_HASH_KEY`), truncado a 16 hex. Nunca el UUID ni el email. Es estable (permite contar usuarios únicos) y solo es reversible para quien tenga la clave y la tabla de usuarios. `null` antes del login. |
| `event_type` | string `entidad_acción` | Lista cerrada en el esquema (§5). Los verbos van en participio: `created`, `changed`, `failed`, `rejected`, `triggered`, `detected`, `recorded`, `viewed`… |
| `schemaVersion` | string semver | Versión del esquema **de ese evento** (`1.0.0`). Ver §9. |
| `requestId` | string (UUID v4) | El backoffice genera uno por llamada y lo envía en `X-Request-Id`. La API lo reutiliza o crea uno si no llega, lo devuelve en la respuesta y lo escribe en sus logs. Los eventos del navegador sin llamada propia usan el de la navegación actual. Une frontend, backend y logs. |
| `source` | `backoffice` \| `api` | Quién emitió el evento. |
| `environment` | `development` \| `staging` \| `production` | Variable de entorno `NEXOVA_ENV`. Los eventos de desarrollo nunca se mezclan con los de producción. |
| `properties` | object | Carga específica, validada contra la **lista blanca** del evento (§5). |

Ejemplo completo:

```json
{
  "eventId": "6f1c2a9e-3b7d-4f0a-9c41-2d8e5b7a1f03",
  "timestamp": "2026-12-02T10:15:30.123Z",
  "sessionId": "0b8f3d2c-71aa-4e5f-8d61-9c2b4a7e6f10",
  "userId": "u_3fa85f6457174562",
  "event_type": "stock_threshold_triggered",
  "schemaVersion": "1.0.0",
  "requestId": "c2d4e6f8-1a3b-4c5d-8e9f-0a1b2c3d4e5f",
  "source": "api",
  "environment": "production",
  "properties": {
    "office": "valencia",
    "product_id": "20d40de0-2f5d-453b-ab2c-278a1c9e4b11",
    "product_category": "certification",
    "programme_id": "ventas-b2b",
    "quantity": 6,
    "currency": "EUR",
    "stock_before": 12,
    "stock_after": 6,
    "min_stock": 10,
    "trigger_order_id": "9a7b5c3d-1e2f-4a6b-8c0d-2e4f6a8b0c1d"
  }
}
```

**Regla de emisión:** el emisor construye `properties` **copiando campo a campo** desde la lista blanca, nunca volcando un objeto del dominio (`**record`, `{...order}`). El esquema rechaza cualquier propiedad extra. Aun así, la copia explícita evita que un campo nuevo del modelo se filtre sin que nadie lo decida.

## 5. Catálogo de eventos

Las 26 especificaciones siguen el mismo formato:
- dónde se emite;
- la frase hipótesis → decisión;
- stream o batch, con su justificación;
- PII;
- y la **lista blanca de propiedades**: nada fuera de ella entra en el evento.

`event-schemas.json` contiene lo mismo en forma validable. Cada definición lleva además:

| Clave | Contenido |
|---|---|
| `x-category` | Categoría |
| `x-mandatory` | Obligatorio u oportunidad |
| `x-delivery` | Stream o batch |
| `x-schema-version` | Versión del esquema |
| `x-pii` | Propiedades con datos sensibles |

Índice:

| # | `event_type` | Categoría | Tipo | Entrega |
|---|---|---|---|---|
| 1 | `inbound_order_created` | inventory | obligatorio | batch |
| 2 | `outbound_order_created` | inventory | obligatorio | batch |
| 3 | `stock_threshold_triggered` | inventory | obligatorio | stream |
| 4 | `direct_stock_edit_rejected` | inventory | obligatorio | stream |
| 5 | `kit_cost_variance_detected` | inventory | obligatorio | stream |
| 6 | `outbound_order_rejected` | inventory | oportunidad | batch |
| 7 | `inventory_order_validation_failed` | inventory | oportunidad | batch |
| 8 | `product_stock_depleted` | inventory | oportunidad | stream |
| 9 | `product_created` | inventory | oportunidad | batch |
| 10 | `candidate_record_created` | business | oportunidad | batch |
| 11 | `candidate_stage_changed` | business | oportunidad | batch |
| 12 | `incident_created` | business | oportunidad | batch |
| 13 | `incident_status_changed` | business | oportunidad | batch |
| 14 | `incidents_analysis_completed` | business | oportunidad | batch |
| 15 | `report_exported` | business | oportunidad | batch |
| 16 | `login_succeeded` | authentication | oportunidad | batch |
| 17 | `login_failed` | authentication | oportunidad | stream |
| 18 | `session_expired` | authentication | oportunidad | batch |
| 19 | `password_reset_requested` | authentication | oportunidad | batch |
| 20 | `password_reset_attempted` | authentication | oportunidad | batch |
| 21 | `api_latency_recorded` | performance | oportunidad | batch |
| 22 | `page_load_recorded` | performance | oportunidad | batch |
| 23 | `frontend_error_captured` | errors | oportunidad | stream |
| 24 | `api_request_failed` | errors | oportunidad | stream |
| 25 | `page_viewed` | navigation | oportunidad | batch |
| 26 | `form_abandoned` | navigation | oportunidad | batch |

### 5.1 Inventario

#### 1. `inbound_order_created` — 🔒 Obligatorio (BRIEFING)

Llega un lote nuevo de material (formación o incorporación) desde un proveedor.

- **Se emite en:** API · `routers/inventory.py` → `create_inbound_order`, después de `db.commit()`.
- **Justificación:** capturamos `inbound_order_created` porque necesitamos saber cuánto material se produce o compra, para qué programa y con qué coste, lo que nos permite planificar la producción de material según la demanda esperada de matrículas (Elena).
- **Entrega:** batch — La planificación de producción es semanal: un lote horario basta y abarata el pipeline.
- **PII:** ninguna.

| Propiedad (lista blanca) | Tipo | Requerida | Descripción |
|---|---|---|---|
| `office` | enum: `valencia` · `miami` | sí | Oficina que registra la operación. Determina `currency`. |
| `product_id` | string (uuid) | sí | Id del ítem de material (`Product`). |
| `product_category` | enum: `training_kit` · `certification` · `onboarding_equipment` | sí | Categoría del ítem. |
| `programme_id` | string | sí | Slug del programa (`ventas-b2b`, `liderazgo-basico`…). |
| `quantity` | integer | sí | Unidades de la orden. |
| `currency` | enum: `EUR` · `USD` | sí | Moneda de la oficina (`EUR` Valencia, `USD` Miami). Nunca se convierte. |
| `order_id` | string (uuid) | sí | Id de la orden de entrada. |
| `supplier_id` | string | sí | Slug del proveedor (imprenta, e-learning, hardware). Nunca su razón social con datos de contacto. |
| `unit_cost` | number | sí | Coste unitario en `currency`. |
| `total_cost` | number | sí | `unit_cost × quantity`, en `currency`. |
| `stock_after` | integer | sí | Stock del ítem tras la entrada. |

#### 2. `outbound_order_created` — 🔒 Obligatorio (BRIEFING)

Se entrega un kit o certificado a un cliente, candidato, consultor o agente de soporte.

- **Se emite en:** API · `routers/inventory.py` → `create_outbound_order`, después de `db.commit()`.
- **Justificación:** capturamos `outbound_order_created` porque necesitamos saber qué programas consumen más material y a qué ritmo, lo que nos permite anticipar la reposición antes de una ola grande de matrículas (Elena).
- **Entrega:** batch — El ritmo de consumo se analiza por semanas; las urgencias las cubren `stock_threshold_triggered` y `product_stock_depleted` (stream).
- **PII:** ninguna.

| Propiedad (lista blanca) | Tipo | Requerida | Descripción |
|---|---|---|---|
| `office` | enum: `valencia` · `miami` | sí | Oficina que registra la operación. Determina `currency`. |
| `product_id` | string (uuid) | sí | Id del ítem de material (`Product`). |
| `product_category` | enum: `training_kit` · `certification` · `onboarding_equipment` | sí | Categoría del ítem. |
| `programme_id` | string | sí | Slug del programa (`ventas-b2b`, `liderazgo-basico`…). |
| `quantity` | integer | sí | Unidades de la orden. |
| `currency` | enum: `EUR` · `USD` | sí | Moneda de la oficina (`EUR` Valencia, `USD` Miami). Nunca se convierte. |
| `order_id` | string (uuid) | sí | Id de la orden de salida. |
| `recipient_type` | enum: `client` · `candidate` · `consultant` · `support_agent` | sí | Tipo de destinatario. **Nunca** su nombre ni su id personal. |
| `stock_after` | integer | sí | Stock del ítem tras la salida. |

#### 3. `stock_threshold_triggered` — 🔒 Obligatorio (BRIEFING)

El stock de un ítem cruza hacia abajo su mínimo configurado (`min_stock`).

- **Se emite en:** API · `create_outbound_order`, tras el commit: si `stock_before >= min_stock > stock_after`. Se rearma cuando una entrada lo devuelve a `>= min_stock`.
- **Justificación:** capturamos `stock_threshold_triggered` porque necesitamos saber con qué frecuencia un programa se queda sin material disponible, lo que nos permite ajustar el umbral mínimo o acelerar la reimpresión/reproducción de ese material.
- **Entrega:** stream — Hay que reponer antes de que se agote: el aviso pierde valor si llega horas tarde.
- **PII:** ninguna.

| Propiedad (lista blanca) | Tipo | Requerida | Descripción |
|---|---|---|---|
| `office` | enum: `valencia` · `miami` | sí | Oficina que registra la operación. Determina `currency`. |
| `product_id` | string (uuid) | sí | Id del ítem de material (`Product`). |
| `product_category` | enum: `training_kit` · `certification` · `onboarding_equipment` | sí | Categoría del ítem. |
| `programme_id` | string | sí | Slug del programa (`ventas-b2b`, `liderazgo-basico`…). |
| `quantity` | integer | sí | Unidades de la orden de salida que provocó el cruce. |
| `currency` | enum: `EUR` · `USD` | sí | Moneda de la oficina (`EUR` Valencia, `USD` Miami). Nunca se convierte. |
| `stock_before` | integer | sí | Stock antes de la orden. |
| `stock_after` | integer | sí | Stock después de la orden. |
| `min_stock` | integer | sí | Umbral mínimo configurado para el ítem. |
| `trigger_order_id` | string (uuid) | sí | Orden de salida que provocó el cruce. |

#### 4. `direct_stock_edit_rejected` — 🔒 Obligatorio (BRIEFING)

Un usuario intenta fijar el stock directamente (fuera de una orden) y la API lo rechaza.

- **Se emite en:** API · (a) `POST /inventory/products` con un campo de stock en el cuerpo (hoy: 400 por `extra="forbid"`); (b) `PUT/PATCH /inventory/products/{id}` con un campo de stock (ruta nueva que solo rechaza, 409). Se detecta antes de la validación genérica.
- **Justificación:** capturamos `direct_stock_edit_rejected` porque necesitamos saber si el personal intenta saltarse el control de trazabilidad del material, lo que nos permite reforzar la capacitación o los permisos en la oficina donde ocurre con más frecuencia (Patricia).
- **Entrega:** stream — Es un control de auditoría: una ráfaga (≥3 en 10 min del mismo usuario) debe avisarse en el momento, no al día siguiente.
- **PII:** ninguna.

| Propiedad (lista blanca) | Tipo | Requerida | Descripción |
|---|---|---|---|
| `office` | enum: `valencia` · `miami` | sí | Oficina que registra la operación. Determina `currency`. |
| `product_id` | string (uuid) \| null | sí | Id del ítem de material (`Product`). `null` si el intento ocurre al crear el producto. |
| `product_category` | enum: `training_kit` · `certification` · `onboarding_equipment` \| null | sí | Categoría del ítem. |
| `programme_id` | string \| null | sí | Slug del programa (`ventas-b2b`, `liderazgo-basico`…). |
| `quantity` | integer | sí | Valor de stock que se intentó fijar (0 si no era numérico). |
| `currency` | enum: `EUR` · `USD` | sí | Moneda de la oficina (`EUR` Valencia, `USD` Miami). Nunca se convierte. |
| `attempted_field` | enum: `current_stock` · `stock` · `quantity_on_hand` | sí | Campo de stock que llegó en el cuerpo. |
| `http_method` | enum: `GET` · `POST` · `PUT` · `PATCH` · `DELETE` | sí | Método HTTP del intento. |
| `endpoint` | string | sí | Ruta **plantilla** (`/inventory/products/{id}`), nunca la URL con ids. |
| `rejection_status` | enum: `400` · `409` | sí | Código HTTP devuelto. |

#### 5. `kit_cost_variance_detected` — 🔒 Obligatorio (BRIEFING)

El coste unitario de una orden de entrada se desvía más del umbral (10 %) respecto al histórico del mismo material y proveedor.

- **Se emite en:** API · `create_inbound_order`, tras el commit: compara `unit_cost` con la media de las últimas 5 entradas del mismo `product_id` + `supplier_id` + `currency`. Sin histórico (menos de 2 órdenes) no se emite.
- **Justificación:** capturamos `kit_cost_variance_detected` porque necesitamos saber cuándo un proveedor sube precios de forma anómala, lo que nos permite avisar a Elena y a Laura para renegociar o buscar un proveedor alternativo.
- **Entrega:** stream — Detectarlo al recibir el lote permite reclamar al proveedor antes de pagar la factura.
- **PII:** ninguna.

| Propiedad (lista blanca) | Tipo | Requerida | Descripción |
|---|---|---|---|
| `office` | enum: `valencia` · `miami` | sí | Oficina que registra la operación. Determina `currency`. |
| `product_id` | string (uuid) | sí | Id del ítem de material (`Product`). |
| `product_category` | enum: `training_kit` · `certification` · `onboarding_equipment` | sí | Categoría del ítem. |
| `programme_id` | string | sí | Slug del programa (`ventas-b2b`, `liderazgo-basico`…). |
| `quantity` | integer | sí | Unidades de la orden. |
| `currency` | enum: `EUR` · `USD` | sí | Moneda de la oficina (`EUR` Valencia, `USD` Miami). Nunca se convierte. |
| `order_id` | string (uuid) | sí | Orden de entrada que disparó la alerta. |
| `supplier_id` | string | sí | Slug del proveedor. |
| `unit_cost` | number | sí | Coste unitario de esta orden. |
| `baseline_unit_cost` | number | sí | Media de las últimas entradas comparables. |
| `variance_pct` | number | sí | `(unit_cost − baseline) / baseline × 100`. Positivo = subida. |
| `threshold_pct` | number | sí | Umbral aplicado (10 por defecto). |
| `baseline_sample_size` | integer | sí | Órdenes usadas para la media. |

#### 6. `outbound_order_rejected` — 💡 Oportunidad identificada

La API rechaza una salida por falta de stock, producto inactivo o inexistente.

- **Se emite en:** API · `create_outbound_order` en `_raise_if_insufficient_stock` y en las ramas 404.
- **Justificación:** capturamos `outbound_order_rejected` porque necesitamos saber cuánta demanda real queda sin atender por falta de material, lo que nos permite dimensionar los lotes de reimpresión con la demanda rechazada, no solo con la entregada.
- **Entrega:** batch — Alimenta la planificación semanal; la urgencia de reponer ya la cubre `stock_threshold_triggered`.
- **PII:** ninguna.

| Propiedad (lista blanca) | Tipo | Requerida | Descripción |
|---|---|---|---|
| `office` | enum: `valencia` · `miami` | sí | Oficina que intentó la entrega. |
| `product_id` | string (uuid) | sí | Ítem solicitado. |
| `product_category` | enum: `training_kit` · `certification` · `onboarding_equipment` \| null | sí | `null` si el producto no existe. |
| `programme_id` | string \| null | sí | `null` si el producto no existe. |
| `quantity` | integer | sí | Unidades solicitadas. |
| `currency` | enum: `EUR` · `USD` | sí | Moneda de la oficina. |
| `available_stock` | integer \| null | sí | Stock disponible en el momento del rechazo. |
| `reason` | enum: `insufficient_stock` · `product_inactive` · `product_not_found` | sí | Motivo del rechazo. |

#### 7. `inventory_order_validation_failed` — 💡 Oportunidad identificada

Una orden de entrada o salida no supera la validación de esquema (400).

- **Se emite en:** API · `validation_exception_handler` (`app/main.py`) cuando la ruta es `/inventory/orders/*`.
- **Justificación:** capturamos `inventory_order_validation_failed` porque necesitamos saber qué productos y campos acumulan más errores al registrar órdenes, lo que nos permite corregir el formulario (valores por defecto, ayudas) o formar al equipo en el material concreto.
- **Entrega:** batch — Es una mejora de UX que se revisa por sprints; no requiere reacción inmediata.
- **PII:** ninguna.

| Propiedad (lista blanca) | Tipo | Requerida | Descripción |
|---|---|---|---|
| `order_direction` | enum: `inbound` · `outbound` | sí | Tipo de orden. |
| `office` | enum: `valencia` · `miami` \| null | sí | `null` si el propio campo es el que falló. |
| `product_id` | string (uuid) \| null | sí | `null` si falta o no es un UUID válido. |
| `failed_fields` | array de enum: `product_id` · `quantity` · `office` · `unit_cost` · `supplier_id` · `recipient_type` · `reason` · `notes` · `unknown_field` | sí | Campos que fallaron. **Solo nombres, nunca valores.** |
| `error_types` | array de string | sí | Tipos de error de Pydantic (`missing`, `greater_than`, `extra_forbidden`…). |

#### 8. `product_stock_depleted` — 💡 Oportunidad identificada

Una salida deja el stock de un ítem exactamente en 0.

- **Se emite en:** API · `create_outbound_order`, tras el commit, si `stock_after == 0`.
- **Justificación:** capturamos `product_stock_depleted` porque necesitamos saber cuántas veces un programa se queda literalmente sin material (no solo por debajo del mínimo), lo que nos permite priorizar la reposición urgente de ese ítem y avisar a los consultores que lo usan.
- **Entrega:** stream — Con stock 0 la siguiente entrega fallará: hay que actuar en minutos.
- **PII:** ninguna.

| Propiedad (lista blanca) | Tipo | Requerida | Descripción |
|---|---|---|---|
| `office` | enum: `valencia` · `miami` | sí | Oficina que registra la operación. Determina `currency`. |
| `product_id` | string (uuid) | sí | Id del ítem de material (`Product`). |
| `product_category` | enum: `training_kit` · `certification` · `onboarding_equipment` | sí | Categoría del ítem. |
| `programme_id` | string | sí | Slug del programa (`ventas-b2b`, `liderazgo-basico`…). |
| `quantity` | integer | sí | Unidades de la salida que agotó el stock. |
| `currency` | enum: `EUR` · `USD` | sí | Moneda de la oficina (`EUR` Valencia, `USD` Miami). Nunca se convierte. |
| `trigger_order_id` | string (uuid) | sí | Orden de salida que agotó el stock. |

#### 9. `product_created` — 💡 Oportunidad identificada

Se da de alta un ítem de material nuevo en el catálogo.

- **Se emite en:** API · `routers/inventory.py` → `create_product`, después de `db.commit()`.
- **Justificación:** capturamos `product_created` porque necesitamos saber a qué ritmo crece el catálogo por programa y categoría, lo que nos permite decidir si un programa necesita un responsable de material propio.
- **Entrega:** batch — Evento de baja frecuencia que se revisa mensualmente.
- **PII:** ninguna.

| Propiedad (lista blanca) | Tipo | Requerida | Descripción |
|---|---|---|---|
| `product_id` | string (uuid) | sí | Id del ítem creado. |
| `product_category` | enum: `training_kit` · `certification` · `onboarding_equipment` | sí | Categoría. |
| `programme_id` | string | sí | Programa. |
| `min_stock` | integer | sí | Umbral mínimo configurado al crearlo. |
| `is_active` | boolean | sí | Si nace activo. |

### 5.2 Negocio (selección e incidencias)

#### 10. `candidate_record_created` — 💡 Oportunidad identificada

Se registra un candidato nuevo en el pipeline.

- **Se emite en:** API · `routers/records.py` → `create_record`, tras la inserción.
- **Justificación:** capturamos `candidate_record_created` porque necesitamos saber cuántos candidatos entran por semana y con qué experiencia, lo que nos permite ajustar la capacidad de los headhunters a la entrada real de candidatos.
- **Entrega:** batch — El volumen semanal es el dato relevante; no hay acción inmediata por candidato.
- **PII:** ninguna.

| Propiedad (lista blanca) | Tipo | Requerida | Descripción |
|---|---|---|---|
| `record_id` | string (uuid) | sí | Id interno del registro (seudónimo, no identifica sin acceso a la BD). |
| `experience_band` | enum: `0-2` · `3-5` · `6-10` · `11+` | sí | Años de experiencia **en tramo**, no exactos. |
| `initial_stage` | enum: `pending` · `review` · `personal_interview` · `technical_interview` · `offer_presented` | sí | Etapa inicial. |

#### 11. `candidate_stage_changed` — 💡 Oportunidad identificada

Un candidato cambia de etapa o de estado en el pipeline.

- **Se emite en:** API · `routers/records.py` → `update_record` / `patch_record`, si cambia `stage` o `status`.
- **Justificación:** capturamos `candidate_stage_changed` porque necesitamos saber en qué etapa se atascan los procesos de selección y cuánto tiempo pasan en cada una, lo que nos permite reasignar entrevistadores a la etapa cuello de botella.
- **Entrega:** batch — El análisis de embudo es semanal.
- **PII:** ninguna.

| Propiedad (lista blanca) | Tipo | Requerida | Descripción |
|---|---|---|---|
| `record_id` | string (uuid) | sí | Id interno del registro. |
| `from_stage` | enum: `pending` · `review` · `personal_interview` · `technical_interview` · `offer_presented` | sí | Etapa anterior. |
| `to_stage` | enum: `pending` · `review` · `personal_interview` · `technical_interview` · `offer_presented` | sí | Etapa nueva. |
| `from_status` | enum: `received` · `in_progress` · `selected` · `discarded` | sí | Estado anterior. |
| `to_status` | enum: `received` · `in_progress` · `selected` · `discarded` | sí | Estado nuevo. |
| `days_in_previous_stage` | number | sí | Días desde el último cambio (`updated_at`). |

#### 12. `incident_created` — 💡 Oportunidad identificada

Se registra una incidencia nueva.

- **Se emite en:** API · `routers/incidents.py` → `create_incident`, tras la inserción.
- **Justificación:** capturamos `incident_created` porque necesitamos saber qué categorías, orígenes y sedes generan más incidencias, lo que nos permite decidir dónde reforzar soporte o procesos (p. ej. el equipo outsourced de Roberto).
- **Entrega:** batch — El triaje ocurre dentro de la app; la telemetría sirve para tendencias semanales.
- **PII:** ninguna.

| Propiedad (lista blanca) | Tipo | Requerida | Descripción |
|---|---|---|---|
| `incident_id` | string (uuid) | sí | Id de la incidencia. |
| `category` | enum: `recruitment_operations` · `corporate_training` · `customer_support` · `sales_business_development` · `marketing_communications` · `human_resources` · `technology_infrastructure` · `executive_management` | sí | Categoría. |
| `origin` | enum: `customer` · `branch` · `internal` | sí | Origen. |
| `branch` | enum: `central` · `valencia` · `miami` | sí | Sede de la incidencia (incluye `central`, que no es una oficina de inventario). |

#### 13. `incident_status_changed` — 💡 Oportunidad identificada

Una incidencia transiciona de estado.

- **Se emite en:** API · `routers/incidents.py` → `transition_incident_status` y `update/patch_incident` si cambia `status`.
- **Justificación:** capturamos `incident_status_changed` porque necesitamos saber cuánto tardan en resolverse las incidencias por categoría y sede, lo que nos permite fijar objetivos de tiempo de resolución (SLA) realistas por categoría.
- **Entrega:** batch — Los SLA se revisan semanalmente.
- **PII:** ninguna.

| Propiedad (lista blanca) | Tipo | Requerida | Descripción |
|---|---|---|---|
| `incident_id` | string (uuid) | sí | Id de la incidencia. |
| `category` | enum: `recruitment_operations` · `corporate_training` · `customer_support` · `sales_business_development` · `marketing_communications` · `human_resources` · `technology_infrastructure` · `executive_management` | sí | Categoría. |
| `branch` | enum: `central` · `valencia` · `miami` | sí | Sede. |
| `from_status` | enum: `open` · `in_progress` · `resolved` · `discarded` | sí | Estado anterior. |
| `to_status` | enum: `open` · `in_progress` · `resolved` · `discarded` | sí | Estado nuevo. |
| `hours_since_created` | number | sí | Horas desde `created_at`. |

#### 14. `incidents_analysis_completed` — 💡 Oportunidad identificada

Termina un análisis de CSV de tickets en `POST /api/incidents/analyze` (con éxito o rechazado).

- **Se emite en:** API · `routers/incidents_analysis.py` → `analyze`, al devolver respuesta.
- **Justificación:** capturamos `incidents_analysis_completed` porque necesitamos saber con qué frecuencia y calidad de datos se analizan los tickets exportados, lo que nos permite decidir si automatizar la exportación desde el sistema de tickets o mejorar su validación.
- **Entrega:** batch — Uso esporádico; se revisa mensualmente.
- **PII:** ninguna.

| Propiedad (lista blanca) | Tipo | Requerida | Descripción |
|---|---|---|---|
| `outcome` | enum: `success` · `rejected` | sí | Resultado. |
| `rows_total` | integer | sí | Filas leídas. |
| `rows_valid` | integer | sí | Filas válidas. |
| `rows_invalid` | integer | sí | Filas inválidas. |
| `file_size_kb` | number | sí | Tamaño del CSV. |
| `duration_ms` | number | sí | Tiempo de procesamiento. |

#### 15. `report_exported` — 💡 Oportunidad identificada

Se descarga un informe (hoy: CSV del último análisis de incidencias).

- **Se emite en:** API · `routers/incidents_analysis.py` → `export_last_analysis` (200).
- **Justificación:** capturamos `report_exported` porque necesitamos saber si los informes generados se usan fuera de la aplicación, lo que nos permite priorizar (o retirar) exportaciones y llevar esos datos al reporte semanal de Laura.
- **Entrega:** batch — Baja frecuencia; revisión mensual.
- **PII:** ninguna.

| Propiedad (lista blanca) | Tipo | Requerida | Descripción |
|---|---|---|---|
| `report_type` | enum: `incidents_analysis_csv` | sí | Informe descargado. |
| `rows_exported` | integer | sí | Filas del fichero. |

### 5.3 Autenticación

#### 16. `login_succeeded` — 💡 Oportunidad identificada

Un usuario inicia sesión con éxito.

- **Se emite en:** API · `routers/auth.py` → `login`, antes de devolver el token.
- **Justificación:** capturamos `login_succeeded` porque necesitamos saber cuántos operadores usan el backoffice cada día y desde qué idioma de interfaz, lo que nos permite dimensionar formación y soporte del backoffice por equipo.
- **Entrega:** batch — Métrica de adopción diaria.
- **PII:** ninguna.

| Propiedad (lista blanca) | Tipo | Requerida | Descripción |
|---|---|---|---|
| `method` | enum: `password` | sí | Método de autenticación. |
| `ui_locale` | enum: `es` · `en` \| null | sí | Idioma de la interfaz (dimensión independiente de la oficina). |

#### 17. `login_failed` — 💡 Oportunidad identificada

Un intento de login falla.

- **Se emite en:** API · `routers/auth.py` → `login`, en cada una de las tres ramas 401.
- **Justificación:** capturamos `login_failed` porque necesitamos saber cuántos intentos fallidos hay al día y si alguno es un ataque de fuerza bruta, lo que nos permite bloquear temporalmente la cuenta o la oficina atacada y forzar cambio de contraseña.
- **Entrega:** stream — Un ataque de fuerza bruta se frena en minutos; un lote diario llega tarde.
- **PII:** `target_account_hash` (seudonimizado)

| Propiedad (lista blanca) | Tipo | Requerida | Descripción |
|---|---|---|---|
| `reason` | enum: `unknown_account` · `wrong_password` · `inactive_account` | sí | Motivo interno (la respuesta HTTP sigue siendo genérica para no revelar si la cuenta existe). |
| `target_account_hash` | string | sí | HMAC-SHA256 truncado del email normalizado. Permite contar intentos por cuenta **sin** guardar el email. |
| `ui_locale` | enum: `es` · `en` \| null | sí | Idioma de la interfaz. |

#### 18. `session_expired` — 💡 Oportunidad identificada

El backoffice recibe un 401 en una sesión que estaba abierta y fuerza el logout.

- **Se emite en:** Backoffice · el manejador de 401 de `lib/api.ts`, `lib/auth-api.ts` y `lib/inventory.ts` (unificado en un `onUnauthorized`).
- **Justificación:** capturamos `session_expired` porque necesitamos saber si la duración del token (60 min) corta el trabajo de los operadores a mitad de una tarea, lo que nos permite ajustar `NEXOVA_ACCESS_TOKEN_EXPIRE_MINUTES` o introducir refresh tokens.
- **Entrega:** batch — El ajuste de configuración se decide con datos de semanas.
- **PII:** ninguna.

| Propiedad (lista blanca) | Tipo | Requerida | Descripción |
|---|---|---|---|
| `route_template` | string | sí | Pantalla donde caducó (plantilla, sin ids). |
| `session_age_min` | number | sí | Minutos desde el login. |
| `had_unsaved_form` | boolean | sí | Si había un formulario abierto con cambios (trabajo perdido). |

#### 19. `password_reset_requested` — 💡 Oportunidad identificada

Alguien solicita restablecer la contraseña.

- **Se emite en:** API · `routers/auth.py` → `forgot_password`.
- **Justificación:** capturamos `password_reset_requested` porque necesitamos saber cuántos usuarios olvidan su contraseña (fricción de acceso), lo que nos permite decidir si añadir SSO o mejorar la política de contraseñas.
- **Entrega:** batch — Tendencia mensual.
- **PII:** ninguna.

| Propiedad (lista blanca) | Tipo | Requerida | Descripción |
|---|---|---|---|
| `account_exists` | boolean | sí | Uso interno; la respuesta al usuario no lo revela. |
| `email_sent` | boolean | sí | Si el proveedor de email aceptó el envío. |

#### 20. `password_reset_attempted` — 💡 Oportunidad identificada

Se usa un enlace de restablecimiento (con éxito o no).

- **Se emite en:** API · `routers/auth.py` → `reset_password`, en el éxito y en cada rama 400.
- **Justificación:** capturamos `password_reset_attempted` porque necesitamos saber si los enlaces de restablecimiento caducan antes de que el usuario los use, lo que nos permite ajustar la caducidad del token de restablecimiento o el texto del email.
- **Entrega:** batch — Tendencia mensual.
- **PII:** ninguna.

| Propiedad (lista blanca) | Tipo | Requerida | Descripción |
|---|---|---|---|
| `outcome` | enum: `success` · `token_invalid` · `token_expired` · `token_used` · `weak_password` | sí | Resultado. |
| `minutes_since_request` | number \| null | sí | Minutos desde la solicitud; `null` si el token no es válido. |

### 5.4 Rendimiento

#### 21. `api_latency_recorded` — 💡 Oportunidad identificada

Duración de una petición a la API (muestreada).

- **Se emite en:** API · `timing_middleware` (`app/main.py`), que ya mide cada petición y la escribe en `Server-Timing`.
- **Justificación:** capturamos `api_latency_recorded` porque necesitamos saber qué endpoints son lentos para los operadores y si la caché está funcionando, lo que nos permite priorizar optimizaciones (índices, caché, paginación) con datos de p95 por endpoint.
- **Entrega:** batch — Se agrega en p50/p95 por hora; las caídas se detectan con `api_request_failed` (stream).
- **PII:** ninguna.

| Propiedad (lista blanca) | Tipo | Requerida | Descripción |
|---|---|---|---|
| `http_method` | enum: `GET` · `POST` · `PUT` · `PATCH` · `DELETE` | sí | Método. |
| `route_template` | string | sí | Ruta plantilla (`/records/{record_id}`). |
| `status_code` | integer | sí | Código HTTP. |
| `duration_ms` | number | sí | Duración en el servidor. |
| `cache_status` | enum: `HIT` · `MISS` · `none` | sí | Valor de `X-Cache` (`none` si el endpoint no se cachea). |
| `sample_rate` | number | sí | Fracción muestreada (para reescalar conteos). |

#### 22. `page_load_recorded` — 💡 Oportunidad identificada

Métricas Web Vitals de la carga de una pantalla del backoffice.

- **Se emite en:** Backoffice · `useReportWebVitals` (Next.js) en el layout raíz; un evento por carga completa.
- **Justificación:** capturamos `page_load_recorded` porque necesitamos saber qué pantallas cargan lento en los equipos reales de las oficinas, lo que nos permite decidir qué pantallas optimizar (lazy loading, paginación) con datos de campo y no solo de Lighthouse.
- **Entrega:** batch — Se analiza por percentiles diarios.
- **PII:** ninguna.

| Propiedad (lista blanca) | Tipo | Requerida | Descripción |
|---|---|---|---|
| `route_template` | string | sí | Pantalla. |
| `lcp_ms` | number \| null | sí | Largest Contentful Paint. |
| `inp_ms` | number \| null | sí | Interaction to Next Paint. |
| `cls` | number \| null | sí | Cumulative Layout Shift. |
| `ttfb_ms` | number \| null | sí | Time To First Byte. |
| `navigation_type` | enum: `navigate` · `reload` · `back_forward` · `prerender` | sí | Tipo de navegación. |

### 5.5 Errores

#### 23. `frontend_error_captured` — 💡 Oportunidad identificada

Error de JavaScript no capturado, promesa rechazada sin manejar o error de render de React.

- **Se emite en:** Backoffice · `window.onerror`, `unhandledrejection` y `app/error.tsx` (error boundary de Next).
- **Justificación:** capturamos `frontend_error_captured` porque necesitamos saber qué errores rompen pantallas en producción antes de que alguien los reporte, lo que nos permite abrir una incidencia técnica y priorizar el arreglo según cuántas sesiones afecta.
- **Entrega:** stream — Un error nuevo tras un despliegue debe verse en minutos para poder revertir.
- **PII:** `message_sanitized` (saneado)

| Propiedad (lista blanca) | Tipo | Requerida | Descripción |
|---|---|---|---|
| `route_template` | string | sí | Pantalla. |
| `error_kind` | enum: `uncaught_error` · `unhandled_rejection` · `render_error` | sí | Origen del error. |
| `message_sanitized` | string | sí | Mensaje saneado (sin emails, números largos ni query strings). Ver §6. |
| `fingerprint` | string | sí | Hash del mensaje saneado + primer frame del stack, para agrupar. |
| `app_version` | string | sí | Versión del build (commit corto). |

#### 24. `api_request_failed` — 💡 Oportunidad identificada

La API responde con un 5xx.

- **Se emite en:** API · `timing_middleware`, cuando `status_code >= 500` o hay una excepción no controlada.
- **Justificación:** capturamos `api_request_failed` porque necesitamos saber si la API está fallando y en qué endpoint, lo que nos permite activar la respuesta a incidencias (revisar logs con `requestId`, revertir despliegue).
- **Entrega:** stream — Un fallo de servidor bloquea a los operadores: hay que saberlo en el momento.
- **PII:** ninguna.

| Propiedad (lista blanca) | Tipo | Requerida | Descripción |
|---|---|---|---|
| `http_method` | enum: `GET` · `POST` · `PUT` · `PATCH` · `DELETE` | sí | Método. |
| `route_template` | string | sí | Ruta plantilla. |
| `status_code` | integer | sí | Código HTTP. |
| `error_class` | string | sí | Clase de la excepción (`OperationalError`…). Nunca el mensaje completo. |
| `duration_ms` | number | sí | Duración hasta el fallo. |

### 5.6 Navegación

#### 25. `page_viewed` — 💡 Oportunidad identificada

Un operador entra en una pantalla del backoffice.

- **Se emite en:** Backoffice · hook `usePageView` en el layout raíz, al cambiar `usePathname()` (no al cambiar filtros en la query).
- **Justificación:** capturamos `page_viewed` porque necesitamos saber qué secciones usan más los operadores y por dónde llegan a ellas, lo que nos permite priorizar el desarrollo de las secciones más usadas y simplificar la navegación.
- **Entrega:** batch — El uso por sección se analiza semanalmente.
- **PII:** ninguna.

| Propiedad (lista blanca) | Tipo | Requerida | Descripción |
|---|---|---|---|
| `route_template` | string | sí | Ruta plantilla (`/candidates/[id]`). |
| `section` | enum: `pipeline` · `candidate_detail` · `incidents` · `incidents_analysis` · `inventory_products` · `inventory_orders` · `inventory_inbound` · `inventory_outbound` · `account` · `auth` | sí | Sección funcional. |
| `referrer_section` | enum: `pipeline` · `candidate_detail` · `incidents` · `incidents_analysis` · `inventory_products` · `inventory_orders` · `inventory_inbound` · `inventory_outbound` · `account` · `auth` \| null | sí | Sección anterior en la misma sesión; `null` en la primera. |
| `ui_locale` | enum: `es` · `en` | sí | Idioma de la interfaz. |

#### 26. `form_abandoned` — 💡 Oportunidad identificada

Se abre un formulario, se toca al menos un campo y se cierra sin enviarlo con éxito.

- **Se emite en:** Backoffice · hook `useFormTelemetry(formId)` en los formularios de alta; se emite al cerrar el modal o salir de la página con `touched > 0` y sin éxito.
- **Justificación:** capturamos `form_abandoned` porque necesitamos saber qué flujos se abandonan a mitad y en qué campo, lo que nos permite simplificar ese formulario (menos campos obligatorios, mejores valores por defecto).
- **Entrega:** batch — Es un análisis de UX por sprint.
- **PII:** ninguna.

| Propiedad (lista blanca) | Tipo | Requerida | Descripción |
|---|---|---|---|
| `form_id` | enum: `candidate_create` · `incident_create` · `inbound_order` · `outbound_order` · `profile_update` · `change_password` | sí | Formulario. |
| `fields_touched` | integer | sí | Número de campos modificados. |
| `last_field` | string | sí | **Nombre** del último campo tocado (nunca su valor). |
| `seconds_open` | number | sí | Tiempo con el formulario abierto. |
| `had_validation_error` | boolean | sí | Si llegó a ver un error de validación. |

## 6. Datos sensibles (PII) y saneamiento

Nexova maneja datos de candidatos, clientes y consultores. Principio: **la telemetría describe operaciones, no personas**.

| Dato | Tratamiento | Dónde se aplica |
|---|---|---|
| Nombres de candidatos, clientes y consultores | **Nunca se capturan** (BRIEFING). Las salidas llevan `recipient_type`, no el destinatario. | Lista blanca de cada evento |
| Email | Nunca en claro. En `login_failed` solo `target_account_hash` = HMAC-SHA256(email en minúsculas y sin espacios, `TELEMETRY_HASH_KEY`), truncado a 16 hex. | API, antes de emitir |
| Id de usuario | `userId` seudonimizado con HMAC (§4). El `user_uuid` real sigue en la orden de inventario, que es la trazabilidad de negocio, pero no en la telemetría. | Envelope |
| Ids de candidato e incidencia | Se emite el UUID interno. Es un seudónimo: sin acceso a la BD no identifica a nadie. | Eventos de negocio |
| Experiencia del candidato | En tramos (`0-2`, `3-5`, `6-10`, `11+`), no en años exactos. Combinada con el puesto podría reidentificar a alguien. | `candidate_record_created` |
| URLs | Siempre la **ruta plantilla** (`/candidates/[id]`), sin ids ni query strings. Los filtros del tracker incluyen búsquedas por nombre. | Frontend y middleware |
| Mensajes de error del navegador | Se sanean antes de emitir (ver abajo). | `frontend_error_captured` |
| Mensajes de excepción de la API | Solo la clase (`error_class`), nunca el mensaje, que puede contener SQL o datos. | `api_request_failed` |
| Texto libre (notas, títulos y descripciones de incidencias, motivos de salida, búsquedas) | **No se captura.** | Exclusiones §8 |
| Dirección IP y user agent completo | No se guardan (ver §8). | Ingesta |

**Saneamiento de `message_sanitized`**, en este orden:
1. Quitar todo desde `?` o `#` en cualquier URL.
2. Sustituir emails (`\S+@\S+`) por `[email]`.
3. Sustituir secuencias de 6 o más dígitos por `[num]` (teléfonos, ids).
4. Sustituir UUIDs por `[id]`.
5. Sustituir tokens JWT (`eyJ…`) por `[token]`.
6. Truncar a 300 caracteres.

El `fingerprint` se calcula **después** del saneamiento, para que el mismo error con distintos datos se agrupe en un solo bucket.

**Clave `TELEMETRY_HASH_KEY`**:
- es nueva y va solo en `.env`;
- se documentará en `.env.example` cuando se instrumente;
- se rota una vez al año (al rotarla, los seudónimos cambian: es el mecanismo de "olvido" a largo plazo);
- y nunca se envía al navegador.

Por eso **el seudónimo lo calcula siempre la API**: el backoffice envía sus eventos a un endpoint de ingesta de la API, que rellena `userId` a partir del token.

## 7. Estrategia de entrega

### 7.1 Stream vs batch

El criterio es la urgencia de la decisión que alimenta el evento, no la preferencia técnica:
- **stream** (a la cola de eventos en segundos) si esperar horas hace perder la decisión;
- **batch** (lote cada hora, agregado a diario o semanalmente en informes) si la decisión es de planificación.

| Entrega | Eventos | Por qué |
|---|---|---|
| **Stream (7)** | `stock_threshold_triggered`, `product_stock_depleted` | Hay que reponer antes de que fallen entregas reales. |
| | `kit_cost_variance_detected` | Hay que reclamar al proveedor antes de pagar la factura. |
| | `direct_stock_edit_rejected` | Auditoría: una ráfaga indica un intento deliberado de saltarse la trazabilidad. |
| | `login_failed` | La fuerza bruta se frena en minutos. |
| | `api_request_failed`, `frontend_error_captured` | Un fallo tras un despliegue se revierte en minutos o bloquea a los operadores. |
| **Batch (19)** | `inbound_order_created`, `outbound_order_created`, `outbound_order_rejected`, `product_created` | La planificación de producción y reposición de Elena es semanal. Las urgencias ya las cubren los eventos stream. |
| | `inventory_order_validation_failed`, `form_abandoned`, `page_viewed`, `page_load_recorded` | Mejoras de UX que se priorizan por sprint. |
| | `api_latency_recorded` | Se agrega en p50/p95 por hora. Las caídas se ven con `api_request_failed`. |
| | Autenticación (`login_succeeded`, `session_expired`, `password_reset_*`) | Ajustes de configuración y adopción, con datos de semanas. |
| | Negocio (candidatos, incidencias, análisis, exportaciones) | Embudos y SLA semanales para el reporte de Laura. |

Reglas de alerta sobre el stream (las implementa el proyecto de almacenamiento):

| Evento | Regla | Avisar a |
|---|---|---|
| `stock_threshold_triggered`, `product_stock_depleted` | Cada evento | Elena |
| `kit_cost_variance_detected` | Cada evento | Elena y Laura |
| `direct_stock_edit_rejected` | 3 o más del mismo `userId` en 10 min | Patricia |
| `login_failed` | 5 o más del mismo `target_account_hash` en 15 min, o 30 o más en total en 15 min | Tecnología |
| `api_request_failed` | Más del 2 % de las peticiones en 5 min | Tecnología |
| `frontend_error_captured` | `fingerprint` nuevo tras un despliegue | Tecnología |

### 7.2 Transporte

- **API:**
  - Los eventos se emiten **después del commit**, con un emisor no bloqueante: una tarea en segundo plano de FastAPI que escribe en la cola o el almacén.
  - Si la telemetría falla, **la operación de negocio no falla**: el error se registra en el log con el `requestId`.
- **Backoffice:**
  - Cola en memoria; se vacía cada 10 s o al llegar a 20 eventos.
  - Al ocultarse la pestaña (`visibilitychange → hidden`) se vacía con `navigator.sendBeacon` hacia `POST /telemetry/events` de la API.
  - Los eventos stream del navegador (`frontend_error_captured`) se envían sin esperar al lote.

### 7.3 Throttle, debounce y muestreo

| Evento | Frecuencia esperada | Estrategia |
|---|---|---|
| `api_latency_recorded` | Cada petición (cientos por hora y operador) | **Muestreo**: 10 % de las respuestas 2xx/3xx, 100 % de las lentas (> 1.000 ms) y de los 4xx. `/health` y `OPTIONS` se excluyen. `sample_rate` permite reescalar los conteos. |
| `page_viewed` | Cada navegación | **Debounce** de 2 s por `route_template`: evita duplicados por el doble montaje de React en desarrollo y por redirecciones. Solo cuenta un cambio de `pathname`, no los filtros (`router.replace` con query). |
| `page_load_recorded` | Una por carga | Uno por carga completa; las navegaciones internas no lo repiten. |
| `frontend_error_captured` | Puede dispararse en bucle | **Deduplicación** por `fingerprint`: como máximo 1 por minuto y por sesión, y un tope de 20 por sesión. |
| `form_abandoned` | Una por apertura | Como máximo uno por apertura de formulario, y solo si se tocó algún campo (`fields_touched ≥ 1`). |
| `login_failed` | Variable (ataques) | **Sin muestreo**: un ataque necesita todos los intentos. Si el ritmo supera 50 eventos por segundo, la ingesta agrega por `target_account_hash` y por segundo, en lugar de guardar cada evento. |
| `stock_threshold_triggered` | Baja | **Disparo por flanco**: solo al cruzar el umbral hacia abajo. No se repite mientras el stock siga por debajo; se rearma cuando una entrada lo devuelve a `≥ min_stock`. |
| `direct_stock_edit_rejected` | Baja | Sin muestreo (es auditoría). Los reintentos con el mismo `requestId` se deduplican. |
| Resto | Baja (ligados a una escritura) | Uno por operación. |

## 8. Riesgos y exclusiones

### 8.1 Eventos considerados y descartados

| Candidato | Por qué se descarta |
|---|---|
| `cache_lookup_recorded` (un evento por HIT o MISS) | Duplicaría `api_latency_recorded`, que ya lleva `cache_status`. Sería un evento por petición sin una decisión nueva. |
| `product_list_viewed` / `orders_list_viewed` | `page_viewed` con `section` ya responde qué se consulta. |
| `search_performed` (con el texto buscado) | Las búsquedas del tracker son nombres y emails de candidatos (PII). Sin el texto, solo diría "se buscó", y eso no habilita ninguna decisión. |
| `note_added` con contenido | El contenido de las notas son valoraciones de candidatos. Aunque sea sin contenido, por ahora no hay ninguna decisión que dependa del número de notas. Se reevaluará si L&D lo pide. |
| `user_logged_out` | El backoffice no tiene sesión en servidor: el logout solo borra el token del navegador. Lo que importa operativamente (`session_expired`, `login_succeeded`) ya está cubierto. |
| `button_clicked` / mapas de calor | Sin hipótesis concreta. Mucho volumen y coste de almacenamiento sin una decisión asociada. |
| `product_price_changed` | No hay endpoint para editar productos. Se diseñará cuando exista. |
| `db_query_recorded` (tiempo de cada consulta) | Volumen muy alto. Las consultas lentas se diagnostican con `requestId` y logs cuando `api_latency_recorded` señala el endpoint. |
| `email_delivered` (Resend) | Depende de los webhooks del proveedor. `password_reset_requested.email_sent` cubre la parte que controlamos. |

### 8.2 Datos que no se capturan (privacidad o coste)

- **Texto libre**: notas, títulos y descripciones de incidencias, motivos de salida (`reason`), `notes` de las órdenes y búsquedas. Pueden contener datos personales y no se pueden sanear de forma fiable.
- **Datos de contacto**: nombres, emails, teléfonos, LinkedIn y URLs de CV de candidatos; destinatarios de las entregas.
- **Dirección IP y user agent completo**: un dato personal en la UE (Valencia, RGPD). La detección de fuerza bruta usa `target_account_hash`. Si hiciera falta por IP, se haría en el proxy con retención corta, no en la telemetría.
- **Grabación de sesiones, pulsaciones de teclado y movimiento del ratón**: desproporcionado para el objetivo, y capturaría PII de los formularios.
- **Valores de los campos de formulario**: `form_abandoned` e `inventory_order_validation_failed` llevan **nombres** de campos, nunca valores.

### 8.3 Riesgos

| Riesgo | Mitigación |
|---|---|
| Las métricas obligatorias dependen de campos que el modelo no tiene todavía (§2.1) | Migración previa a la instrumentación, con confirmación del equipo (`models.py` protegido). Sin ella, los eventos de inventario no pueden cumplir el BRIEFING. |
| Reidentificación por combinación de dimensiones (oficina pequeña + programa + hora) | Los informes agregan con un mínimo de 5 eventos por celda. El seudónimo `userId` no se cruza con la tabla de usuarios fuera del equipo de datos. |
| Pérdida de eventos del navegador (bloqueadores de anuncios, cierre de pestaña) | El endpoint de ingesta es propio (`/telemetry/events`, mismo dominio) y se usa `sendBeacon`. Las métricas de negocio críticas se emiten **desde la API**, no desde el navegador. |
| Desfase de relojes entre cliente y servidor | `timestamp` es el del emisor y `receivedAt` el del servidor. Los informes de negocio usan los eventos de la API, cuyo reloj controlamos. |
| La telemetría ralentiza o rompe operaciones de negocio | Emisión asíncrona después del commit. Un fallo de telemetría nunca devuelve error al usuario. |
| La API escala a varios procesos | Los eventos no dependen de memoria local: el disparo por flanco del umbral se calcula con `stock_before` y `stock_after` de la propia transacción, no con estado en memoria. |
| El esquema evoluciona y rompe consumidores | Versionado semántico por evento (§9). Los consumidores validan contra `event-schemas.json`. |
| Volumen y coste de `api_latency_recorded` | Muestreo del 10 % (§7.3), con `sample_rate` para reescalar los conteos. |

## 9. Versionado y gobierno del esquema

| Tipo de cambio | Versión | Ejemplo |
|---|---|---|
| Añadir una propiedad **opcional** | **minor** (`1.1.0`) | Se amplía la lista blanca en el esquema y en este documento. |
| Cambio incompatible: renombrar, cambiar tipo o hacer requerida una propiedad | **major** (`2.0.0`) | Se emite la versión nueva y la antigua en paralelo durante una semana. |
| Corrección de documentación sin cambios de contrato | **patch** | — |

- **Fuente única:** `event-schemas.json`. Cualquier PR que añada o cambie un evento actualiza a la vez el esquema, este plan y un test que valide un evento de ejemplo contra el esquema.
- **Responsable de aprobar eventos nuevos:** quien lidere el dato (hoy, el equipo de tecnología con Elena para L&D). Un evento sin hipótesis y decisión no se aprueba.

## 10. Checklist para quien instrumente

1. **Migración del modelo** (§2.1), con confirmación del equipo, y `office` en el perfil de usuario.
2. **Middleware de correlación** en la API:
   - leer o generar `X-Request-Id` y devolverlo;
   - leer `X-Session-Id`;
   - extender el `timing_middleware` que ya existe para `api_latency_recorded` y `api_request_failed`.
3. **Módulo `app/telemetry.py`**:
   - `emit(event_type, properties, request)`, que construye el sobre, seudonimiza `userId` y valida contra `event-schemas.json`;
   - envío asíncrono;
   - en tests, un emisor en memoria para comprobar qué se emitió.
4. **Instrumentar los 5 obligatorios** en `routers/inventory.py`, incluida la ruta de rechazo de edición directa (§2.2), y después el resto de eventos de la API.
5. **Backoffice**:
   - unificar los tres clientes HTTP (`lib/api.ts`, `lib/auth-api.ts`, `lib/inventory.ts`) para enviar `X-Request-Id` y `X-Session-Id` y tener un único manejador de 401;
   - crear la cola de eventos con `sendBeacon`;
   - crear los hooks `usePageView` y `useFormTelemetry`;
   - añadir `useReportWebVitals` y `app/error.tsx`.
6. **Endpoint `POST /telemetry/events`**: autenticado, valida contra el esquema y aplica la lista blanca.
7. **Tests**: un test por evento obligatorio que compruebe que se emite con las propiedades correctas, y uno que valide todos los ejemplos contra `event-schemas.json`.
