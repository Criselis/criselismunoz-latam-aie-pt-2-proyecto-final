# Progress — Estado del desarrollo

> Actualiza este archivo en cada PR: lo hecho, lo que está en curso y los problemas conocidos.
> Última actualización: 2026-12-02. `main` tiene todo hasta el PR #6 (caché); **en curso:** `feature/telemetry-plan` (plan de telemetría, pendiente de PR).

## Hitos completados (todos integrados en `main`)

| Hito / proyecto | Rama | Resultado |
|---|---|---|
| Hito 0 — Elección de empresa | `main` | `CONTEXT.md`, `company-choice.md` |
| Hito 1 — Web y formulario | `main` | Landing y formulario de aplicación con validación |
| Hito 2 — Programación (TS) | `feature/domain-models` | Modelos y utilidades en `src/` |
| Hito 3 — Talent Pipeline Tracker | `feature/hito3` | Lista con filtros, detalle, CRUD y notas internas |
| Auth backend (FastAPI + JWT) | `feature/Auth` | Registro, login y rutas protegidas |
| Auth frontend | `feature/Frontend` | Login/registro, guard y manejo de 401 |
| Restablecer contraseña | `feature/password-reset` | Forgot/reset/change con email (Resend) |
| Gestor de incidencias | `feature/GestorIncidencias` | API `/api/incidents` y página `/incidents` (rutas del cliente corregidas en `feature/contenedorizacion`) |
| Manejo de errores y tests | `feature/error-handling-audit` | `lib/errors.ts`, 58 tests pytest y 232 Jest |
| Hito 5 — Backend ORM con doble BD | `feature/Mile05-back` | SQLModel + Supabase, módulo `/inventory` |
| Hito 5 — Backoffice de inventario | `feature/mile05-front` | Productos y órdenes de entrada/salida |
| Contenerización | `feature/contenedorizacion` (PR #2) | Docker Compose. Rechazado y corregido (comunicación por nombre de servicio); probado en local con `docker compose up`; pendiente del VPS y del reenvío |
| Hito 4 — AI-driven Engineering | `feature/agent-memory-bank` | `BRIEFING.md`, `memory-bank/`, `AGENTS.md`, `.agents/rules` y `.agents/skills` |
| Propuesta de arquitectura del backend | `feature/backend-architecture-proposal` | `docs/ARCHITECTURE_PROPOSAL.md` |
| Analizador de incidencias | `feature/incidents-analyzer` (PR #3) | `scripts/analyze.py`, `POST /api/incidents/analyze`, exportación CSV y página `/incidents/analysis` |
| Migración del sitio público | `feature/website-landing` | Landing y formulario en `uis/website` |
| Auditoría de rendimiento frontend | `feature/frontend-performance-audit` | `AUDIT.md`, `REPORT.md` y `audit/` |
| Auditoría de serialización del backend | `feature/serialization-audit` (PR #4) | `docs/serialization-audit.md`; los 38 endpoints con `response_model` |
| Optimización: caché | `feature/caching-optimisation` (PR #6) | `CACHING_REPORT.md`, `app/cache.py`, middleware de tiempos, seeder de carga y benchmark |
| Plan de telemetría (en curso) | `feature/telemetry-plan` | `docs/telemetry/telemetry-plan.md` y `event-schemas.json` (26 eventos) |

## Detalle de los últimos proyectos

- **Propuesta de arquitectura del backend** (`feature/backend-architecture-proposal`): `docs/ARCHITECTURE_PROPOSAL.md`. Propone una arquitectura en capas organizada por dominios (`domains/<dominio>/` con router, service, repository, schemas y models), rutas bajo `/api/v1`, `CORS_ORIGINS` por entorno y una migración dominio a dominio. Pendiente de revisión: si se acepta, registrar las decisiones en `techContext.md`.
- **Analizador de incidencias** (`feature/incidents-analyzer`): `scripts/analyze.py` (consola + exportación a `results.csv`), `POST /api/incidents/analyze` y `GET /api/incidents/results/export`, y la página `/incidents/analysis` del backoffice (enlace "Análisis de tickets" en el menú). La validación y las métricas viven solo en `packages/shared/incidents_analysis.py`, que importan el script y la API. Con `scripts/incidents-nexova.csv` produce exactamente los valores del briefing oficial (100 filas, 96 válidas, 4 inválidas, satisfacción 3.84). Nunca imprime ni exporta emails. El último análisis se guarda en la memoria del proceso de la API. Mergeado en `main` (PR #3).
- **Migración del sitio público** (`feature/website-landing`): la landing y el formulario del Hito 1 pasan de `uis/backoffice` a `uis/website` (con Tailwind). El `/` del backoffice redirige a `/tracker`, y los frontends se enlazan entre sí con `NEXT_PUBLIC_WEBSITE_URL` y `NEXT_PUBLIC_BACKOFFICE_URL`. Se corrigió además el build de producción del backoffice, que fallaba porque las páginas de órdenes de inventario usaban `useSearchParams()` sin `<Suspense>`. Es la base de la auditoría de rendimiento frontend.
- **Auditoría de rendimiento frontend** (`feature/frontend-performance-audit`, sobre `feature/website-landing`): `AUDIT.md`, `REPORT.md` y evidencias en `audit/` (`before/`, `after/`, `steps/`), medidas con `audit/lighthouse/run.mjs` (Lighthouse 12, modo producción, mediana de N ejecuciones). Once correcciones, una por commit: favicon, contrastes, `aria-label`, Custom Hook `useRevealOnScroll`, landing como Server Component, sin Geist Mono, auth sin cascada, `TrackerShell`, componente `NexovaLogo`, `lang="es"` y nombres accesibles en incidencias. Website: A11y 95→100, Best Practices 96→100, Performance móvil de `/application` 89→96. Backoffice: A11y 92→100 (`/incidents`) y 96→100 (`/register`). Medir siempre con el portátil enchufado (con batería la CPU se limita y Lighthouse móvil cae hasta 20 puntos). En `main` (integrada con el PR #4).
- **Auditoría de serialización del backend** (`feature/serialization-audit`, sobre `feature/frontend-performance-audit`): `docs/serialization-audit.md` con los 38 endpoints (15 ✅, 13 ⚠️ y 10 ❌ al inicio; todos ✅ al final). Todas las rutas declaran `response_model` (None explícito en las 204 y en la descarga CSV). Los cuerpos de entrada heredan de `InputModel` (`extra="forbid"`): un campo desconocido devuelve 400. El registro ya no devuelve el email y acepta `full_name` (antes el nombre se perdía). Las listas usan schemas reducidos (`RecordListItem`, `ProductListItem`, `UserListItem`). Se ocultan `user_uuid`, `user_id` y el id de perfil; las órdenes devuelven `created_by` (nombre). 98 tests en verde, incluido `tests/test_serialization.py`. Mergeado en `main` con el PR #4 (`feat: serialization audit and implementation`).
- **Optimización: caché** (`feature/caching-optimisation`, PR #6, mergeado): `CACHING_REPORT.md`. Backend: middleware de tiempos (`Server-Timing` y log), `scripts/seed_load.py` (solo SQLite: 250 programas, 5.488 pedidos, 2.000 incidencias, 800 candidatos) y `scripts/bench_endpoints.py`. `app/cache.py` (TTL en memoria, bytes JSON, `X-Cache`, `Cache-Control: private, no-store`) en `GET /inventory/products` (145→8 ms), `GET /inventory/orders` (437→13 ms, clave por filtro) y `GET /api/incidents/summary` (19→8 ms). Invalidación por prefijo tras escrituras con éxito (pedidos, productos, incidencias, nombre de perfil, borrado de usuario); la auth corre antes de la caché y el stock de salida se valida siempre contra la BD. Frontend: modales de alta de candidato e incidencia con `next/dynamic` (~5,5 KB fuera del chunk inicial y el formulario ya no re-renderiza la tabla) y `useMemo` en el historial de movimientos (fechas formateadas una vez por carga; contadores por tipo). 110 tests en verde (`tests/test_caching.py`).
- **Plan de telemetría** (`feature/telemetry-plan`, desde `main` con el PR #6): `docs/telemetry/telemetry-plan.md` + `event-schemas.json` (JSON Schema draft-07, validado). 26 eventos: los 5 obligatorios del BRIEFING de telemetría de Nexova (`inbound_order_created`, `outbound_order_created`, `stock_threshold_triggered`, `direct_stock_edit_rejected`, `kit_cost_variance_detected`) y 21 oportunidades en inventario, negocio, autenticación, rendimiento, errores y navegación; 7 stream y 19 batch. Envelope común con `userId` seudonimizado (HMAC con `TELEMETRY_HASH_KEY`) y lista blanca por evento (`additionalProperties: false`). **Prerrequisito para la captura:** el modelo de inventario no tiene `category`, `programme_id`, `min_stock`, `office`, `unit_cost`, `currency`, `supplier_id` ni `recipient_type` (plan §2.1; `models.py` es protegido).

## Problemas conocidos / deuda técnica

1. **Contenerización:** se corrigió el rechazo; el backoffice usa `/backend-api` y Next lo reenvía a `http://backend:8000` (`API_INTERNAL_URL` en `.env`). Probado en local el 2026-11-19: API, website, backoffice, login, inventario e incidencias funcionan. Falta desplegarlo en el VPS y reenviar el proyecto.
2. **Flujo de ramas:** cada rama nueva sale de `main`, que ya está al día, y vuelve a `main` mediante PR. Hay que mergear cada PR al aprobarlo, para no volver a encadenar ramas.
3. **Duplicado `uis/talent-pipeline-tracker`**: su `app/` es igual a la de `uis/backoffice`. Hay que decidir si se elimina.
4. **Artefactos versionados en el historial:** `node_modules`, `.venv` y `coverage/`.
5. **Calidad del frontend:** ESLint marca `setState` síncrono dentro de `useEffect` en las páginas de inventario (renders en cascada); la animación `fade-in` ya está corregida (`useRevealOnScroll`); faltan SEO y schema.org en `uis/website`. Queda pendiente el hook `useAsyncData` (D4 en `AUDIT.md`).
6. **Recarga en caliente en Docker sobre Windows:** los cambios hechos desde Windows no llegan a `next dev` dentro del contenedor (bind mount de Docker Desktop). Probar `watchOptions.pollIntervalMs` no lo resolvió. Para desarrollar en Windows, usar el repo dentro de WSL2 o `npm run dev` en local. En Linux (VPS/Codespaces) debería funcionar, pero no está verificado.
7. **Swagger `/docs`:** el botón Authorize no funciona (OAuth2 password flow envía un formulario y `/auth/login` espera JSON). Además, la validación devuelve 400, pero OpenAPI documenta 422.
8. **Cobertura de tests:** faltan tests de `records`, `incidents` (en `tests/`), `profiles`, `users` e `inventory`.
9. **Rendimiento tras la caché** (`CACHING_REPORT.md` §8): la auth relee el JSON de TinyDB en cada petición (suelo de ~8–14 ms); N+1 de `_compute_stock` (2 `SUM` por producto) solo escondido por la caché; `/inventory/orders` sin paginación (pintar ~5.500 filas tarda ~1 s en el navegador). La caché es por proceso: con varios workers, pasar a Redis.

## Próximos pasos

1. Desplegar la contenerización en el VPS y reenviar el proyecto.
2. Backend development: Supplier Directory (la propuesta de arquitectura y el analizador ya están en `main`).
3. Application telemetry: PR del plan (`docs: telemetry design plan`); después, captura (migración de §2.1 del plan, `app/telemetry.py`, cabeceras `X-Request-Id`/`X-Session-Id`), almacenamiento y reporte.
5. Limpieza: decidir si se elimina `uis/talent-pipeline-tracker` y borrar las ramas `feature/*` ya integradas.
