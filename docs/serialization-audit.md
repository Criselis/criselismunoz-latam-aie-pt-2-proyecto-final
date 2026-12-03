# Auditoría de serialización del backend (FastAPI)

> API: `services/backend` (Nexova Talent Pipeline API). Rama: `feature/serialization-audit`.
> Fecha: 2026-12-02. Schemas en [`services/backend/app/schemas.py`](../services/backend/app/schemas.py).

## 1. Método

1. Se listaron todas las rutas registradas en `app.main:app`: `app/main.py` y los 7 routers de `app/routers/`.
2. Para cada ruta se revisó el decorador (`response_model`, `status_code`), el cuerpo de entrada y lo que devuelve realmente la función: modelo Pydantic, `dict` o fila ORM.
3. Para decidir la forma de salida se rastreó **quién consume cada ruta** en `uis/backoffice`: los clientes `lib/api.ts`, `lib/auth-api.ts`, `lib/inventory.ts` y `lib/incidents-analysis.ts`, y los campos que leen las páginas. Un campo que existe en el modelo pero que ninguna pantalla usa no tiene por qué salir de la API.
4. Clasificación:
   - **✅ Serializado:** `response_model` explícito y schema adecuado.
   - **⚠️ Parcial:** tiene schema, pero expone campos de más, no encaja con el consumidor o reutiliza el schema de detalle en una lista.
   - **❌ Sin serializar:** devuelve un `dict` sin tipo o una fila ORM, o no declara `response_model`.

**Almacenamiento.** Usuarios, perfiles, candidatos, notas e incidencias viven en TinyDB y se manejan como `dict`. El inventario vive en Supabase/SQLModel (`TrainingProgram`, `StockEntry`, `StockExit`). Ninguna ruta devuelve hoy la fila ORM directamente: el inventario ya la convierte a mano en un schema. El riesgo real está en los `dict` sin contrato y en los schemas que exponen campos internos.

## 2. Autenticación (revisada primero)

| Método y ruta | Propósito | Estado original | Hallazgo |
|---|---|---|---|
| `POST /users` | Registro (público) | ⚠️ `UserOut` | **Devuelve el `email`**, que el cliente acaba de enviar. Además, la entrada `UserCreate` ignora en silencio `full_name` y `linkedin_url`, que el formulario de registro sí envía: **el nombre del usuario nunca se guardaba**. |
| `POST /auth/login` | Login | ✅ `Token` | Solo `access_token` y `token_type`. No devuelve email ni contraseña. |
| `POST /auth/forgot-password` | Pedir enlace de restablecimiento | ✅ `MessageOut` | Mensaje genérico, sin email; evita la enumeración de usuarios. |
| `POST /auth/reset-password` | Restablecer con token | ✅ `MessageOut` | Solo un mensaje. |
| `POST /auth/change-password` | Cambiar contraseña (con sesión) | ✅ `MessageOut` | Solo un mensaje. |
| `GET /auth/me` | Perfil del usuario actual | ❌ `dict` sin `response_model` | Contrato implícito. Duplica `name` y `full_name`. Puede devolver el `email` (lo usa la vista de perfil). |

Ninguna ruta devolvía `hashed_password`: los routers ya construían la salida campo a campo. Pero la entrada era laxa: todos los schemas de entrada **aceptaban campos desconocidos y los ignoraban sin avisar**. Eso es lo que escondía el bug del nombre en el registro.

## 3. Inventario completo de endpoints

### Usuarios y perfiles

| Método y ruta | Consumidor | Estado original | Qué cambiar y por qué |
|---|---|---|---|
| `GET /users` | Ninguna pantalla (uso administrativo) | ⚠️ `list[UserOut]` | Una lista no necesita `created_at`. Usar un schema de lista propio: `id`, `email`, `role`, `is_active`. |
| `GET /users/{user_id}` | Uso administrativo | ✅ `UserOut` | Sin credenciales. Se mantiene. |
| `PUT /users/{user_id}` | Uso administrativo | ✅ `UserOut` (entrada `UserUpdate`) | La entrada debe rechazar campos desconocidos. |
| `DELETE /users/{user_id}` | Uso administrativo | ❌ sin `response_model` | Devuelve 204 sin cuerpo: declarar `response_model=None` de forma explícita. |
| `GET /profiles/me` | — | ⚠️ `ProfileOut` | Expone `id` del perfil y `user_id` (clave foránea interna). |
| `PUT /profiles/me` | Vista de perfil | ⚠️ `ProfileOut` | Mismo problema. Además la página hace `{...prev, ...updated}`: **el `id` del perfil sobrescribía el `id` del usuario** en el estado del frontend. Devolver solo `name`, `phone`, `address` y `updated_at`. |

### Candidatos (`/records`) y notas

| Método y ruta | Consumidor | Estado original | Qué cambiar y por qué |
|---|---|---|---|
| `GET /records` | Tracker (lista) | ⚠️ `list[RecordOut]` | La lista usa 8 campos (`id`, `full_name`, `email`, `position`, `experience_years`, `status`, `stage`, `notes_count`) y recibía 14, incluido `user_uuid` (id interno de quien lo creó). Crear `RecordListItem`. |
| `GET /records/{id}` | Ficha del candidato | ⚠️ `RecordOut` | Quitar `user_uuid`: ninguna pantalla lo usa y es un identificador interno. |
| `POST /records` | Alta de candidato | ⚠️ `RecordOut` | Igual que el detalle. La entrada debe rechazar campos desconocidos. |
| `PUT /records/{id}` | Edición completa | ⚠️ `RecordOut` | Igual que el detalle. |
| `PATCH /records/{id}` | Cambio de estado/etapa | ⚠️ `RecordOut` | Igual que el detalle. |
| `DELETE /records/{id}` | Ficha | ❌ sin `response_model` | 204: `response_model=None` explícito. |
| `GET /records/{id}/notes` | Ficha (notas) | ❌ `list[dict]` | Sin contrato. Repite `record_id`, que ya va en la URL. Usar `list[NoteOut]` con `id`, `content` y `created_at`. |
| `POST /records/{id}/notes` | Ficha (notas) | ❌ entrada `dict` y salida `dict` | El cuerpo se recibe como `dict` y se valida a mano. Usar `NoteCreate` (texto obligatorio, sin espacios sobrantes) y `NoteOut`. |
| `DELETE /records/{id}/notes/{note_id}` | Ficha (notas) | ❌ sin `response_model` | 204: `response_model=None` explícito. |

### Incidencias

| Método y ruta | Consumidor | Estado original | Qué cambiar y por qué |
|---|---|---|---|
| `GET /api/incidents` | Gestor de incidencias (tabla) | ✅ `list[IncidentOut]` | La tabla usa título, descripción, categoría, estado, origen, sede y fecha. El schema coincide con lo que lee la pantalla, así que se comparte con el detalle. |
| `GET /api/incidents/summary` | Tarjetas de métricas | ✅ `IncidentsMetrics` | Solo agregados. |
| `GET /api/incidents/{id}` | Detalle | ✅ `IncidentOut` | — |
| `POST /api/incidents` | Alta | ✅ `IncidentOut` (entrada `IncidentCreate`) | La entrada debe rechazar campos desconocidos: hoy se podría enviar `status` o `id` y se ignorarían sin avisar. |
| `PATCH /api/incidents/{id}/status` | Selector de estado | ✅ `IncidentOut` | — |
| `PUT` y `PATCH /api/incidents/{id}` | Edición | ✅ `IncidentOut` | — |
| `DELETE /api/incidents/{id}` | Tabla | ❌ sin `response_model` | 204: `response_model=None` explícito. |
| `POST /api/incidents/analyze` | Análisis de tickets | ❌ `dict` sin `response_model` | Contrato implícito. Definir el schema anidado del resultado: totales, desglose de inválidos, categorías, estados y satisfacción. No contiene emails, por diseño del módulo compartido. |
| `GET /api/incidents/results/export` | Botón "Exportar CSV" | ❌ sin `response_model` | Devuelve un fichero CSV, no JSON: declarar `response_model=None` y `response_class=Response`, y documentar el `text/csv` en OpenAPI. |

### Inventario (Supabase/SQLModel)

| Método y ruta | Consumidor | Estado original | Qué cambiar y por qué |
|---|---|---|---|
| `GET /inventory/products` | Catálogo y selectores de órdenes | ⚠️ `list[ProductOut]` | La lista no usa `created_at`. Crear `ProductListItem`. |
| `GET /inventory/products/{id}` | Detalle | ✅ `ProductOut` | — |
| `POST /inventory/products` | Alta | ✅ `ProductOut` | La entrada debe rechazar campos desconocidos. Por ejemplo, `current_stock`: el stock solo cambia mediante órdenes, y hoy se ignoraba sin avisar. |
| `POST /inventory/orders/inbound` | Orden de entrada | ⚠️ `InboundOrderOut` | Devuelve `user_uuid`, el id interno de quien crea la orden, que es el propio cliente. Quitarlo de la confirmación. |
| `POST /inventory/orders/outbound` | Orden de salida | ⚠️ `OutboundOrderOut` | Igual que la de entrada. |
| `GET /inventory/orders` | Historial de órdenes | ⚠️ `list[OrderOut]` | La tabla muestra `user_uuid.slice(0, 8)...`: un id interno truncado que no le dice nada a quien lo lee. **Aplanar la relación** con el usuario a `created_by` (nombre del perfil). El producto ya va aplanado (`product_id` + `product_name`). |

### Otros

| Método y ruta | Consumidor | Estado original | Qué cambiar y por qué |
|---|---|---|---|
| `GET /health` | Docker / monitorización | ❌ `dict` sin `response_model` | Definir `HealthOut`. |

## 4. Resumen de la clasificación original

| Estado | Endpoints |
|---|---|
| ✅ Serializado | 15 |
| ⚠️ Parcial | 13 |
| ❌ Sin serializar | 10 |
| **Total** | **38** |

## 5. Decisiones de diseño

- **Entrada y salida nunca comparten schema.** Todos los schemas de entrada heredan de `InputModel` (`extra="forbid"`). Un campo no previsto devuelve 400 con el nombre del campo, en lugar de ignorarse en silencio.
- **Schemas explícitos, sin `from_attributes`.** Los datos llegan como `dict` (TinyDB) o como filas SQLModel con nombres distintos (`training_program_id` → `product_id`). Cada schema nombra sus campos, de modo que este documento dice exactamente qué sale de la API.
- **Listas con schema propio** cuando la pantalla usa menos campos que el detalle (`RecordListItem`, `ProductListItem`, `UserListItem`). Las incidencias comparten schema porque la tabla usa los mismos campos.
- **Relaciones:**
  - El producto de una orden se devuelve aplanado (`product_id` + `product_name`).
  - El autor de una orden se aplana a su nombre (`created_by`), sin exponer su id.
  - Una nota no repite `record_id`, que ya va en la URL.
- **Rutas sin cuerpo (204) y descargas:** `response_model=None` declarado explícitamente, para que la ausencia de schema sea una decisión visible y no un olvido.
