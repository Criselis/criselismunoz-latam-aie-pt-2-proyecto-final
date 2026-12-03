# Auditoría de serialización del backend (FastAPI)

> API: `services/backend` (Nexova Talent Pipeline API). Rama: `feature/serialization-audit`.
> Fecha: 2026-12-02. **Estado: completada, los 38 endpoints en ✅.** Schemas en [`services/backend/app/schemas.py`](../services/backend/app/schemas.py).

## 1. Método

1. Se listaron todas las rutas registradas en `app.main:app`: `app/main.py` y los 7 routers de `app/routers/`.
2. Para cada ruta se revisó el decorador (`response_model`, `status_code`), el cuerpo de entrada y lo que devuelve realmente la función: modelo Pydantic, `dict` o fila ORM.
3. Para decidir la forma de salida se rastreó **quién consume cada ruta** en `uis/backoffice`: los clientes `lib/api.ts`, `lib/auth-api.ts`, `lib/inventory.ts` y `lib/incidents-analysis.ts`, y los campos que leen las páginas. Un campo que existe en el modelo pero que ninguna pantalla usa no tiene por qué salir de la API.
4. Clasificación:
   - **✅ Serializado:** `response_model` explícito y schema adecuado.
   - **⚠️ Parcial:** tiene schema, pero expone campos de más, no encaja con el consumidor o reutiliza el schema de detalle en una lista.
   - **❌ Sin serializar:** devuelve un `dict` sin tipo o una fila ORM, o no declara `response_model`.

**Almacenamiento.** Usuarios, perfiles, candidatos, notas e incidencias viven en TinyDB y se manejan como `dict`. El inventario vive en Supabase/SQLModel (`TrainingProgram`, `StockEntry`, `StockExit`). Ninguna ruta devuelve hoy la fila ORM directamente: el inventario ya la convierte a mano en un schema. El riesgo real está en los `dict` sin contrato y en los schemas que exponen campos internos.

## 2. Autenticación (revisada primero) — estado original

| Método y ruta | Propósito | Estado original | Hallazgo |
|---|---|---|---|
| `POST /users` | Registro (público) | ⚠️ `UserOut` | **Devuelve el `email`**, que el cliente acaba de enviar. Además, la entrada `UserCreate` ignora en silencio `full_name` y `linkedin_url`, que el formulario de registro sí envía: **el nombre del usuario nunca se guardaba**. |
| `POST /auth/login` | Login | ✅ `Token` | Solo `access_token` y `token_type`. No devuelve email ni contraseña. |
| `POST /auth/forgot-password` | Pedir enlace de restablecimiento | ✅ `MessageOut` | Mensaje genérico, sin email; evita la enumeración de usuarios. |
| `POST /auth/reset-password` | Restablecer con token | ✅ `MessageOut` | Solo un mensaje. |
| `POST /auth/change-password` | Cambiar contraseña (con sesión) | ✅ `MessageOut` | Solo un mensaje. |
| `GET /auth/me` | Perfil del usuario actual | ❌ `dict` sin `response_model` | Contrato implícito. Duplica `name` y `full_name`. Puede devolver el `email` (lo usa la vista de perfil). |

Ninguna ruta devolvía `hashed_password`: los routers ya construían la salida campo a campo. Pero la entrada era laxa: todos los schemas de entrada **aceptaban campos desconocidos y los ignoraban sin avisar**. Eso es lo que escondía el bug del nombre en el registro.

## 3. Inventario completo de endpoints — estado original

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

## 4. Resumen de la clasificación

| Estado | Antes | Después |
|---|---|---|
| ✅ Serializado | 15 | **38** |
| ⚠️ Parcial | 13 | 0 |
| ❌ Sin serializar | 10 | 0 |
| **Total** | **38** | **38** |

## 5. Decisiones de diseño

- **Entrada y salida nunca comparten schema.** Todos los schemas de entrada heredan de `InputModel` (`extra="forbid"`). Un campo no previsto devuelve 400 con el nombre del campo, en lugar de ignorarse en silencio.
- **Schemas explícitos, sin `from_attributes`.** Los datos llegan como `dict` (TinyDB) o como filas SQLModel con nombres distintos (`training_program_id` → `product_id`). Cada schema nombra sus campos, de modo que este documento dice exactamente qué sale de la API.
- **Listas con schema propio** cuando la pantalla usa menos campos que el detalle (`RecordListItem`, `ProductListItem`, `UserListItem`). Las incidencias comparten schema porque la tabla usa los mismos campos.
- **Relaciones:**
  - El producto de una orden se devuelve aplanado (`product_id` + `product_name`).
  - El autor de una orden se aplana a su nombre (`created_by`), sin exponer su id.
  - Una nota no repite `record_id`, que ya va en la URL.
- **Rutas sin cuerpo (204) y descargas:** `response_model=None` declarado explícitamente, para que la ausencia de schema sea una decisión visible y no un olvido.

## 6. Cambios aplicados: contrato final por endpoint

Todos los endpoints declaran `response_model` en su decorador. Los que devuelven 204 o un fichero lo declaran como `None` a propósito. Campos de salida exactos:

### Autenticación y usuarios

| Método y ruta | Antes → después | Entrada | Salida (campos) |
|---|---|---|---|
| `POST /users` (registro) | ⚠️ → ✅ | `UserCreate`: `email`, `password`, `name` (alias `full_name`), `phone`, `address` | `UserCreatedOut`: `id`, `role`, `is_active`, `created_at`. **Sin email.** |
| `POST /auth/login` | ✅ → ✅ | `LoginRequest`: `email`, `password` | `Token`: `access_token`, `token_type` |
| `POST /auth/forgot-password` | ✅ → ✅ | `ForgotPasswordRequest`: `email` | `MessageOut`: `message` |
| `POST /auth/reset-password` | ✅ → ✅ | `ResetPasswordRequest`: `token`, `new_password` | `MessageOut` |
| `POST /auth/change-password` | ✅ → ✅ | `ChangePasswordRequest`: `current_password`, `new_password` | `MessageOut` |
| `GET /auth/me` | ❌ → ✅ | — | `MeOut`: `id`, `email` (el propio, lo usa la vista de perfil), `role`, `name`, `phone`, `address`, `created_at`, `updated_at`. Se elimina el duplicado `full_name`. |
| `GET /users` | ⚠️ → ✅ | — | `UserListItem`: `id`, `email`, `role`, `is_active` |
| `GET /users/{id}` | ✅ → ✅ | — | `UserOut`: `id`, `email`, `is_active`, `role`, `created_at` |
| `PUT /users/{id}` | ✅ → ✅ | `UserUpdate`: `email`, `password`, `role` (solo admin) | `UserOut` |
| `DELETE /users/{id}` | ❌ → ✅ | — | 204 sin cuerpo (`response_model=None`) |
| `GET /profiles/me` | ⚠️ → ✅ | — | `ProfileOut`: `name`, `phone`, `address`, `updated_at` |
| `PUT /profiles/me` | ⚠️ → ✅ | `ProfileUpdate`: `name`, `phone`, `address` | `ProfileOut` |

### Candidatos y notas

| Método y ruta | Antes → después | Entrada | Salida (campos) |
|---|---|---|---|
| `GET /records` | ⚠️ → ✅ | — | `RecordListItem`: `id`, `full_name`, `email`, `position`, `experience_years`, `status`, `stage`, `notes_count` (8 de 14 campos) |
| `GET /records/{id}` | ⚠️ → ✅ | — | `RecordOut`: lo anterior más `phone`, `linkedin_url`, `cv_url`, `applied_at` y `updated_at`. **Sin `user_uuid`.** |
| `POST /records` | ⚠️ → ✅ | `RecordCreate`: `full_name`, `email`, `phone`, `position`, `linkedin_url`, `cv_url`, `experience_years` | `RecordOut` |
| `PUT` y `PATCH /records/{id}` | ⚠️ → ✅ | `RecordUpdate`: campos de `RecordCreate` más `status` y `stage`, todos opcionales | `RecordOut` |
| `DELETE /records/{id}` | ❌ → ✅ | — | 204 (`response_model=None`) |
| `GET /records/{id}/notes` | ❌ → ✅ | — | `list[NoteOut]`: `id`, `content`, `created_at` |
| `POST /records/{id}/notes` | ❌ → ✅ | `NoteCreate`: `content` (obligatorio, recortado, máx. 5000) | `NoteOut` |
| `DELETE /records/{id}/notes/{note_id}` | ❌ → ✅ | — | 204 (`response_model=None`) |

### Incidencias

| Método y ruta | Antes → después | Entrada | Salida (campos) |
|---|---|---|---|
| `GET /api/incidents` | ✅ → ✅ | — | `IncidentOut`: `id`, `title`, `description`, `category`, `status`, `origin`, `branch`, `created_at`, `updated_at` |
| `GET /api/incidents/summary` | ✅ → ✅ | — | `IncidentsMetrics`: `total`, `by_status`, `by_category`, `by_origin`, `by_branch` |
| `GET /api/incidents/{id}` | ✅ → ✅ | — | `IncidentOut` |
| `POST /api/incidents` | ✅ → ✅ | `IncidentCreate`: `title`, `description`, `category`, `origin`, `branch` (estricto) | `IncidentOut` |
| `PATCH /api/incidents/{id}/status` | ✅ → ✅ | `IncidentStatusTransition`: `status` | `IncidentOut` |
| `PUT` y `PATCH /api/incidents/{id}` | ✅ → ✅ | `IncidentUpdate` (estricto) | `IncidentOut` |
| `DELETE /api/incidents/{id}` | ❌ → ✅ | — | 204 (`response_model=None`) |
| `POST /api/incidents/analyze` | ❌ → ✅ | fichero CSV (`multipart/form-data`) | `IncidentsAnalysisOut`: `source_file`, `total_records`, `valid_records`, `invalid_records`, `invalid_breakdown[rule, label, count]`, `by_category[category, count, percentage]`, `by_status[status, count, percentage]`, `satisfaction{closed_tickets, scored_tickets, average_score, distribution[score, label, count]}`. Solo agregados: ningún ticket ni email. |
| `GET /api/incidents/results/export` | ❌ → ✅ | — | Fichero `text/csv` (`response_model=None`, `response_class=Response`, documentado en OpenAPI) |

### Inventario

| Método y ruta | Antes → después | Entrada | Salida (campos) |
|---|---|---|---|
| `GET /inventory/products` | ⚠️ → ✅ | — | `ProductListItem`: `id`, `name`, `sku`, `description`, `duration_hours`, `price`, `max_participants`, `is_active`, `current_stock`, `updated_at` |
| `GET /inventory/products/{id}` | ✅ → ✅ | — | `ProductOut`: lo anterior más `created_at` |
| `POST /inventory/products` | ✅ → ✅ | `ProductCreate` (estricto: `current_stock` no se puede escribir) | `ProductOut` |
| `POST /inventory/orders/inbound` | ⚠️ → ✅ | `InboundOrderCreate`: `product_id`, `quantity`, `notes` | `InboundOrderOut`: `id`, `product_id`, `quantity`, `created_at`, `notes`. **Sin `user_uuid`.** |
| `POST /inventory/orders/outbound` | ⚠️ → ✅ | `OutboundOrderCreate`: `product_id`, `quantity`, `reason`, `notes` | `OutboundOrderOut`: igual, más `reason` |
| `GET /inventory/orders` | ⚠️ → ✅ | — | `OrderOut`: `id`, `order_type`, `product_id`, `product_name`, `quantity`, `reason`, `created_at`, **`created_by`** (nombre del autor), `notes` |
| `GET /health` | ❌ → ✅ | — | `HealthOut`: `status`, `service` |

### Relaciones: decisión por caso

| Relación | Decisión | Por qué |
|---|---|---|
| Orden → producto (`training_program_id`) | **Proyección plana:** `product_id` + `product_name` | La tabla muestra el nombre, y el id hace falta para filtrar. El objeto completo (precio, plazas…) sobra en cada fila. |
| Orden → usuario que la registró (`user_uuid`) | **Proyección plana:** `created_by` (nombre del perfil) | Antes la pantalla mostraba los 8 primeros caracteres del UUID, que no identifican a nadie. El id del usuario es interno y vive en otra base de datos (TinyDB). |
| Candidato → usuario creador (`user_uuid`) | **Se omite** | Ninguna pantalla lo usa. |
| Nota → candidato (`record_id`) | **Se omite** | Ya va en la URL (`/records/{record_id}/notes`). |
| Perfil → usuario (`user_id`) | **Se omite** | `/profiles/me` es siempre el del usuario autenticado. |

Las proyecciones `created_by` y `product_name` se resuelven **una vez por usuario o producto** dentro de cada petición (caché local), no una vez por fila.

### Cambios en el frontend (`uis/backoffice`)

- `lib/auth-api.ts`: el registro envía solo los campos que admite `UserCreate` y, después del login, lee los datos del usuario de `/auth/me`, porque el registro ya no los devuelve.
- `lib/types.ts`, `lib/api.ts` y `app/tracker/page.tsx`: tipo `RecordListItem` para la lista.
- `app/backoffice/inventory/orders/page.tsx`: la columna "Registrado por" muestra `created_by`.

## 7. Verificación

- **Tests existentes:** los 83 tests de `services/backend/tests` siguen pasando. En `test_register.py` hubo que actualizar 3 aserciones que comprobaban el email en la respuesta del registro: es el cambio de contrato que pide la tarea, no una regresión. La normalización del email a minúsculas se comprueba ahora con un login.
- **Tests nuevos:** [`tests/test_serialization.py`](../services/backend/tests/test_serialization.py) y 3 casos más en `test_register.py`, **98 tests en total, todos en verde**. Comprueban:
  - que toda ruta declara `response_model`;
  - que ningún schema de salida tiene `password`, `hashed_password` ni `user_uuid`;
  - el conjunto exacto de campos de `/auth/me`, `/users`, `/profiles/me`, `/records` (lista y detalle), notas, inventario y `/health`;
  - que los campos desconocidos y el contenido vacío se rechazan con 400.
- **Prueba manual en `/docs` (Swagger):**
  - `POST /users` devuelve `id`, `role`, `is_active` y `created_at`, sin email ([captura](serialization-evidence/01-docs-post-users.jpg));
  - `POST /auth/login` devuelve solo `access_token` y `token_type`;
  - `GET /health` devuelve `HealthOut` ([captura](serialization-evidence/02-docs-get-health.jpg));
  - `POST /users` con `"role": "admin"` responde 400, `Extra inputs are not permitted` ([captura](serialization-evidence/03-docs-post-users-campo-extra-400.jpg)).
- **Prueba en el backoffice** (API y backoffice en local):
  - el registro desde el formulario guarda ahora el nombre (aparece en la cabecera);
  - el tracker lista con el schema reducido;
  - las notas se crean y se listan;
  - el historial de órdenes muestra el autor por su nombre ([captura](serialization-evidence/04-backoffice-ordenes-created-by.jpg)).

## 8. Hallazgos fuera de alcance

- **Authorize de Swagger no funciona:** `OAuth2PasswordBearer(tokenUrl="/auth/login")` hace que Swagger envíe un formulario, pero `/auth/login` espera JSON. Para probar rutas protegidas desde `/docs` habría que añadir un endpoint de token con formulario o usar `HTTPBearer`.
- **Código 400 no documentado:** el manejador global de validación devuelve 400, pero OpenAPI anuncia 422 en cada ruta.
- **`linkedin_url` en el registro:** el formulario lo pide, pero el perfil no tiene esa columna. Antes se descartaba en silencio; ahora el frontend no lo envía. Habría que decidir si se añade al perfil o se quita del formulario.
- **N+1 en `GET /inventory/products`:** el stock se calcula con dos consultas por producto. Es una optimización de consultas, no de serialización.
