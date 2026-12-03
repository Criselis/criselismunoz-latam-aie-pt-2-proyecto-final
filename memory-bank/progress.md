# Progress — Estado del desarrollo

> Actualiza este archivo en cada PR: lo hecho, lo que está en curso y los problemas conocidos.
> Última actualización: 2026-11-19 (rama `feature/agent-memory-bank`).

## Hitos completados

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
| Contenerización | `feature/contenedorizacion` | Docker Compose. Rechazado y corregido (comunicación por nombre de servicio); probado en local con `docker compose up`; pendiente del VPS y del reenvío |

## En curso

- **Hito 4 — AI-driven Engineering** (`feature/agent-memory-bank`): `BRIEFING.md`, `memory-bank/`, `AGENTS.md`, `.agents/rules` y `.agents/skills`.
- **Propuesta de arquitectura del backend** (`feature/backend-architecture-proposal`): `docs/ARCHITECTURE_PROPOSAL.md`. Propone una arquitectura en capas organizada por dominios (`domains/<dominio>/` con router, service, repository, schemas y models), rutas bajo `/api/v1`, `CORS_ORIGINS` por entorno y una migración dominio a dominio. Pendiente de revisión: si se acepta, registrar las decisiones en `techContext.md`.
- **Analizador de incidencias** (`feature/incidents-analyzer`): `scripts/analyze.py` (consola + exportación a `results.csv`), `POST /api/incidents/analyze` y `GET /api/incidents/results/export`, y la página `/incidents/analysis` del backoffice (enlace "Análisis de tickets" en el menú). La validación y las métricas viven solo en `packages/shared/incidents_analysis.py`, que importan el script y la API. Con `scripts/incidents-nexova.csv` produce exactamente los valores del briefing oficial (100 filas, 96 válidas, 4 inválidas, satisfacción 3.84). Nunca imprime ni exporta emails. El último análisis se guarda en la memoria del proceso de la API. Pendiente: PR con las capturas de consola e interfaz.
- **Migración del sitio público** (`feature/website-landing`): la landing y el formulario del Hito 1 pasan de `uis/backoffice` a `uis/website` (con Tailwind). El `/` del backoffice redirige a `/tracker`, y los frontends se enlazan entre sí con `NEXT_PUBLIC_WEBSITE_URL` y `NEXT_PUBLIC_BACKOFFICE_URL`. Se corrigió además el build de producción del backoffice, que fallaba porque las páginas de órdenes de inventario usaban `useSearchParams()` sin `<Suspense>`. Es la base de la auditoría de rendimiento frontend.
- **Auditoría de rendimiento frontend** (`feature/frontend-performance-audit`, sobre `feature/website-landing`): `AUDIT.md`, `REPORT.md` y evidencias en `audit/` (`before/`, `after/`, `steps/`), medidas con `audit/lighthouse/run.mjs` (Lighthouse 12, modo producción, mediana de N ejecuciones). Once correcciones, una por commit: favicon, contrastes, `aria-label`, Custom Hook `useRevealOnScroll`, landing como Server Component, sin Geist Mono, auth sin cascada, `TrackerShell`, componente `NexovaLogo`, `lang="es"` y nombres accesibles en incidencias. Website: A11y 95→100, Best Practices 96→100, Performance móvil de `/application` 89→96. Backoffice: A11y 92→100 (`/incidents`) y 96→100 (`/register`). Medir siempre con el portátil enchufado (con batería la CPU se limita y Lighthouse móvil cae hasta 20 puntos). Pendiente: push y PR.
- **Auditoría de serialización del backend** (`feature/serialization-audit`, sobre `feature/frontend-performance-audit`): `docs/serialization-audit.md` con los 38 endpoints (15 ✅, 13 ⚠️ y 10 ❌ al inicio; todos ✅ al final). Todas las rutas declaran `response_model` (None explícito en las 204 y en la descarga CSV). Los cuerpos de entrada heredan de `InputModel` (`extra="forbid"`): un campo desconocido devuelve 400. El registro ya no devuelve el email y acepta `full_name` (antes el nombre se perdía). Las listas usan schemas reducidos (`RecordListItem`, `ProductListItem`, `UserListItem`). Se ocultan `user_uuid`, `user_id` y el id de perfil; las órdenes devuelven `created_by` (nombre). 98 tests en verde, incluido `tests/test_serialization.py`. Pendiente: push y PR a `main` con el título `feat: serialization audit and implementation`.

## Problemas conocidos / deuda técnica

1. **Contenerización:** se corrigió el rechazo; el backoffice usa `/backend-api` y Next lo reenvía a `http://backend:8000` (`API_INTERNAL_URL` en `.env`). Probado en local el 2026-11-19: API, website, backoffice, login, inventario e incidencias funcionan. Falta desplegarlo en el VPS y reenviar el proyecto.
2. **`main` desactualizado:** termina en el Hito 3. Las ramas posteriores no se mergearon; hay que integrarlas en orden mediante PR.
3. **Duplicado `uis/talent-pipeline-tracker`**: su `app/` es igual a la de `uis/backoffice`. Hay que decidir si se elimina.
4. **Artefactos versionados en el historial:** `node_modules`, `.venv` y `coverage/`.
5. **Calidad del frontend:** ESLint marca `setState` síncrono dentro de `useEffect` en las páginas de inventario (renders en cascada); la animación `fade-in` ya está corregida (`useRevealOnScroll`); faltan SEO y schema.org en `uis/website`. Queda pendiente el hook `useAsyncData` (D4 en `AUDIT.md`).
6. **Recarga en caliente en Docker sobre Windows:** los cambios hechos desde Windows no llegan a `next dev` dentro del contenedor (bind mount de Docker Desktop). Probar `watchOptions.pollIntervalMs` no lo resolvió. Para desarrollar en Windows, usar el repo dentro de WSL2 o `npm run dev` en local. En Linux (VPS/Codespaces) debería funcionar, pero no está verificado.
7. **Swagger `/docs`:** el botón Authorize no funciona (OAuth2 password flow envía un formulario y `/auth/login` espera JSON). Además, la validación devuelve 400, pero OpenAPI documenta 422.
8. **Cobertura de tests:** faltan tests de `records`, `incidents` (en `tests/`), `profiles`, `users` e `inventory`.

## Próximos pasos

1. Cerrar el Hito 4 con un PR a `main` y hacer el merge.
2. Desplegar la contenerización en el VPS y reenviar el proyecto.
3. Backend development (proyectos sobre el monorepo): Backend Architecture Proposal (redactada, pendiente de entrega), Analizador de archivo de incidentes (implementado, pendiente de PR) y Supplier Directory.
4. Architecture optimization: Frontend Performance Audit (implementada, pendiente de PR), Backend Serialization Audit (implementada, pendiente de PR) y Caching.
5. Application telemetry: plan, captura en el frontend, almacenamiento y reporte.
