# Optimización de rendimiento: caché

Rama: `feature/caching-optimisation`. Este informe explica qué se cachea, qué no y por qué. Cada decisión se apoya en mediciones con datos de carga realistas.

## 1. Cómo se midió

| Pieza | Archivo | Qué hace |
|---|---|---|
| Middleware de tiempos | `services/backend/app/main.py` (`timing_middleware`) | Mide cada petición. Escribe la duración en la cabecera `Server-Timing: app;dur=…`. Registra en el log `GET /ruta -> 200 \| 12.3ms \| cache=HIT/MISS/-`. |
| Seeder de carga | `services/backend/scripts/seed_load.py` | Llena una base **local** con datos variados y reproducibles (semilla fija). Se niega a ejecutarse si `SUPABASE_DATABASE_URL` no es SQLite, así que nunca toca Supabase. |
| Benchmark | `services/backend/scripts/bench_endpoints.py` | Llama 30 veces a cada GET. Mide **en el mismo proceso** sin caché y con caché, para que el ruido de la máquina afecte igual a las dos columnas. |

Datos sembrados (filas reales en la base de prueba):

| Tabla | Filas | Variedad |
|---|---|---|
| Programas de formación (`trainingprogram`) | 250, de ellos 240 activos | 25 temas × 5 niveles × 2 formatos, precios de 300 a 4.500 € |
| Pedidos de stock (`stockentry` + `stockexit`) | 5.488 (3.202 entradas y 2.286 salidas) | 25 autores, 12 clientes, fechas repartidas en un año, nunca stock negativo |
| Incidencias | 2.000 | 8 categorías, 4 estados con peso realista, 3 orígenes, 3 sedes |
| Candidatos (`records`) | 800 | 12 puestos, todos los estados y etapas |
| Perfiles de staff | 25 | Autores de los pedidos |

Para reproducirlo (desde `services/backend`, con bases desechables):

```bash
export SUPABASE_DATABASE_URL=sqlite:///./load.db NEXOVA_TINYDB_PATH=./load_tinydb.json
python -m scripts.seed_load
python -m scripts.bench_endpoints
```

## 2. Inventario de endpoints: coste, frecuencia y tasa de cambio

El coste es la mediana en el servidor sin caché, con los datos de la tabla anterior. La frecuencia y la tasa de cambio se estiman a partir de cómo usa cada pantalla del backoffice el endpoint.

| Endpoint | Filas | Coste p50 | Frecuencia de lectura | Cambia… | Decisión |
|---|---|---|---|---|---|
| `GET /inventory/orders` | 5.488 | **437 ms** (p95 530) | Cada visita a Historial de movimientos y tras cada pedido | Solo al crear un pedido (unas pocas veces al día) | **Cachear, TTL 60 s** |
| `GET /inventory/orders?product_id=` | 22 | **115 ms** | Detalle de un programa | Igual que el anterior | **Cachear (clave por filtro)** |
| `GET /inventory/products` | 240 | **145 ms** (p95 188) | Catálogo, formularios de entrada y salida, a cada carga | Al crear un producto o un pedido | **Cachear, TTL 60 s** |
| `GET /api/incidents/summary` | 1 | 19 ms (p95 33) | Cada visita a Incidencias y tras cada cambio de estado | Con cada alta o cambio de incidencia | **Cachear, TTL 30 s** |
| `GET /api/incidents` | 2.000 | 28 ms | Cada visita y cada cambio de filtro | A menudo (triaje) | No cachear (ver §5) |
| `GET /records` | 800 | 26 ms | Cada visita al pipeline y cada filtro | A menudo | No cachear |
| `GET /records/{id}`, `/notes` | 1 | 22 ms | Detalle de un candidato | A menudo | No cachear |
| `GET /api/incidents/{id}` | 1 | 16 ms | Poco | A menudo | No cachear |
| `GET /inventory/products/{id}` | 1 | 14 ms | Poco | Con cada pedido | No cachear |
| `GET /auth/me`, `/profiles/me` | 1 | 14 ms | En cada página | Datos **por usuario** | Nunca en clave compartida |
| `GET /users` | n | — | Solo admin | — | No cachear (datos de cuentas) |
| `POST /api/incidents/analyze`, `GET /results/export` | — | — | A demanda | Cada subida es distinta | No cachear |
| `GET /health` | 1 | 0,3 ms | Healthcheck | — | No cachear |

¿Por qué son caros los tres primeros?
- **products** tiene un problema N+1: `_compute_stock` lanza 2 consultas `SUM` **por programa**, así que 240 programas son 480 consultas.
- **orders** serializa miles de filas. Además, por cada autor busca su nombre en TinyDB, que **vuelve a leer el archivo JSON entero en cada consulta**.
- **summary** recorre y cuenta toda la tabla de incidencias en cada llamada.

## 3. Decisiones de backend

### Implementación (`services/backend/app/cache.py`)

- `TTLCache`: un diccionario en memoria con expiración, protegido con un `threading.Lock`. Tiene contadores de aciertos y fallos (`hits`/`misses`) y un reloj inyectable, para probar la expiración sin `sleep`.
- **Guarda los bytes JSON finales**. Un HIT se salta la base de datos **y** la serialización de Pydantic. Los bytes se generan con el mismo `response_model` de la ruta, así que el contrato de la respuesta (auditoría de serialización) no cambia.
- Toda respuesta cacheada lleva la cabecera `X-Cache: HIT|MISS`, que el log también registra.
- Lleva además `Cache-Control: private, no-store`: ni el navegador ni un proxy intermedio guardan datos internos autenticados.

### Claves, TTL e invalidación

| Clave | TTL | Se invalida con |
|---|---|---|
| `inventory:products` | 60 s | `POST /inventory/products`, `POST /orders/inbound`, `POST /orders/outbound` |
| `inventory:orders:{product_id\|all}` | 60 s | Los mismos, más `PUT /profiles/me` si cambia el `name` (es el `created_by` de las filas) y `DELETE /users/{id}` (el autor pasa a "Usuario sin nombre") |
| `incidents:summary` | 30 s | `POST`, `PUT`, `PATCH`, `PATCH /status` y `DELETE` de incidencias |

- La invalidación funciona **por prefijo** (`inventory:`, `incidents:`). Un pedido nuevo cambia a la vez el stock del catálogo y el historial, en todas sus variantes de filtro. Borrar la familia entera es más simple y más seguro que intentar adivinar qué claves concretas afecta.
- Solo se invalida **después de una escritura que tuvo éxito**. Un 404 o un 400 no vacían la caché (lo comprueba un test).
- **¿Por qué TTL además de invalidación?** La invalidación cubre todo lo que pasa por la API. El TTL acota el resto:
  - scripts que escriben directamente (`seed_inventory.py`);
  - ediciones manuales del archivo TinyDB;
  - una segunda réplica, en el futuro.
  - En el catálogo se aceptan 60 s porque cambia pocas veces al día. En el resumen de incidencias, que es el que mira operaciones en el triaje, se acorta a 30 s.

### Seguridad: nada privado en una clave compartida

- Las tres respuestas cacheadas son **idénticas para cualquier miembro del staff autenticado**. No dependen del usuario, del token ni de la sesión, y ninguna clave incluye datos del usuario.
- La dependencia `get_current_user` se ejecuta **antes** de consultar la caché. Con la caché caliente, una petición sin token o con un token inválido sigue recibiendo 401 (lo comprueba un test).
- `created_by` es el nombre visible del autor. Ya formaba parte del contrato público de la lista para todo el staff; no se exponen ni el email ni el id interno.
- **La regla de negocio del stock nunca usa la caché**: `POST /orders/outbound` comprueba el stock contra la base de datos. Un stock cacheado desfasado no puede dejar pasar una salida que deje el stock en negativo (lo comprueba un test).

### Alcance y siguiente paso

- La caché vive en la memoria del proceso. Es correcta porque la API corre como **un solo proceso uvicorn** (Dockerfile y docker-compose): todas las peticiones comparten la misma caché y la invalidación es inmediata.
- Con varios workers o réplicas, cada uno tendría su propia copia y una invalidación solo limpiaría una de ellas. En ese caso el paso natural es **Redis**, con las mismas claves y TTL; `cached_json` es el único punto que habría que cambiar.

## 4. Compromiso explícito de frescura

> **Aceptamos que un cambio hecho fuera de la API (un script, una edición directa de la base o de TinyDB) tarde hasta 60 s en verse en el catálogo y el historial de inventario, y hasta 30 s en las métricas de incidencias.**
>
> Lo que pasa por la API se ve en la siguiente lectura, porque cada escritura invalida su familia de claves.

A cambio:
- el catálogo pasa de 145 ms a 8 ms;
- el historial completo, de 437 ms a 13 ms;
- y una pantalla de inventario deja de lanzar ~480 consultas `SUM` en cada carga.

Para un sistema interno donde el stock cambia unas pocas veces al día, ese desfase acotado no afecta a ninguna decisión: la regla que de verdad importa (no vender cupos sin stock) se valida siempre contra la base.

## 5. Qué NO se cachea y por qué

- **`/auth/me`, `/profiles/me`**: son datos por usuario. Habría que meter el usuario en la clave, y son baratos (~14 ms). El riesgo de servir el perfil de otra persona no compensa.
- **`GET /records` (pipeline de candidatos)**:
  - es el dominio que más se escribe (estado, etapa, notas);
  - acepta muchas combinaciones de filtros (`status × stage × search × limit`), así que el porcentaje de aciertos sería bajo;
  - cuesta ~26 ms;
  - y contiene datos personales de candidatos.
- **`GET /api/incidents` (lista)**: tiene filtros libres (`search`) y la UI hace actualizaciones optimistas de estado. Servir una lista desfasada justo después de un cambio de estado se notaría al instante, y cuesta ~28 ms.
- **Detalles por id** (`/records/{id}`, `/api/incidents/{id}`, `/inventory/products/{id}`): cuestan 14–22 ms y se leen poco. Una clave por entidad multiplicaría la invalidación a cambio de un beneficio mínimo.
- **`POST /api/incidents/analyze` y `/results/export`**: cada subida de CSV es distinta. Además, el último análisis ya se guarda en memoria por diseño.
- **`/users`**: datos de cuentas, solo para admin y con poco uso.
- **`/health`**: tiene que reflejar el estado real del proceso, y además cuesta 0,3 ms.

## 6. Decisiones de frontend (`uis/backoffice`)

### Carga diferida con `next/dynamic` (2 componentes)

| Componente | Ruta | Justificación |
|---|---|---|
| `app/tracker/create-candidate-modal.tsx` | `/tracker` | La mayoría de visitas al pipeline solo leen la tabla. El formulario de alta solo hace falta tras pulsar "Nuevo candidato". |
| `app/incidents/create-incident-modal.tsx` | `/incidents` | La pantalla se usa sobre todo para leer y hacer triaje. El formulario solo hace falta tras pulsar "Nueva incidencia". |

- Los dos se cargan con `dynamic(() => import(...), { ssr: false })`: no se pintan en el primer render, así que no tiene sentido prerenderizarlos (según la guía `node_modules/next/dist/docs/01-app/02-guides/lazy-loading.md`).
- Sacar cada modal a su propio componente tiene un segundo beneficio: **el estado del formulario vive en el modal**. Antes, cada tecla pulsada en el formulario volvía a renderizar toda la página, con la tabla de 800 candidatos o de 2.000 incidencias detrás.

Medido en el build de producción (`next build` + `next start`), con los chunks JS que carga el navegador:

| Ruta | Chunk propio de la página | Chunk del modal | ¿Cuándo se descarga el modal? |
|---|---|---|---|
| `/tracker` | 17,5 KB | **5,7 KB** | Solo al pulsar "Nuevo candidato" |
| `/incidents` | 33,1 KB | **5,4 KB** | Solo al pulsar "Nueva incidencia" |

- Antes, esos ~5,5 KB por ruta iban dentro del chunk de la página: ~25 % del JS propio de `/tracker` y ~14 % del de `/incidents`, en KB sin comprimir.
- La ganancia en bytes es modesta, porque el grueso del JS (~520 KB) es el framework compartido. La ganancia en renders al escribir sí es grande.
- Evidencia: `docs/caching-evidence/tracker-lazy-modal.jpg` y `incidents-lazy-modal.jpg`.

### `useMemo` en el historial de movimientos (`app/backoffice/inventory/orders/page.tsx`)

La página recibe el historial completo (5.488 filas con los datos de carga).

- `rows = useMemo(..., [orders])` formatea la fecha de cada pedido **una vez por carga de datos**. Antes se formateaba en cada render y en cada cambio de pestaña.
- `counts = useMemo(..., [rows])` calcula los totales por tipo en una sola pasada. Ahora se muestran en las pestañas: Todos 5.488 · Recepciones 3.202 · Entregas 2.286.
- `filtered = useMemo(..., [rows, filterType])` devuelve la misma referencia si nada cambió.
- El `Intl.DateTimeFormat` se crea una sola vez a nivel de módulo. Antes se construía uno nuevo **por fila y por render**.

Medido en el navegador con las 5.488 fechas:

| Variante | Coste |
|---|---|
| Nuevo `Intl.DateTimeFormat` por fila (código anterior, en cada render) | **486 ms** |
| Formateador reutilizado (ahora, una vez por carga) | 12 ms |
| Cambio de pestaña con `useMemo` | Formatear 0 fechas |

- Aun así, un cambio de pestaña sigue tardando ~0,65–1,5 s. Ese tiempo ya es **pintar miles de `<tr>`**, no calcular.
- El siguiente paso es paginar `GET /inventory/orders` o virtualizar la tabla (ver §8).

## 7. Resultados antes y después (backend)

Salida completa: `docs/caching-evidence/backend-benchmark.txt`. Tiempos de servidor en ms (`Server-Timing`), 30 llamadas por endpoint y modo, en el mismo proceso.

| Endpoint | Filas | Antes p50 | Antes p95 | Después (MISS) | Después p50 | Después p95 | Mejora p50 |
|---|---|---|---|---|---|---|---|
| `/inventory/orders` | 5.488 | 437,1 | 529,7 | 440,3 | **13,1** | 21,8 | ×33 |
| `/inventory/orders?product_id=` | 22 | 114,7 | 230,6 | 102,2 | **8,8** | 10,7 | ×13 |
| `/inventory/products` | 240 | 145,4 | 188,2 | 136,2 | **8,4** | 9,9 | ×17 |
| `/api/incidents/summary` | 1 | 18,8 | 32,8 | 16,5 | **8,2** | 10,1 | ×2,3 |

- Un MISS cuesta lo mismo que antes: solo se paga la primera lectura tras una escritura o tras caducar el TTL.
- Un HIT baja a **~8 ms**. Ese suelo es la autenticación: `get_current_user` relee el archivo TinyDB (1,1 MB con los datos de carga) en **cada** petición. Por eso la mejora del resumen es menor.
- Por HTTP real, con el backoffice de producción (`docs/caching-evidence/api-timing-log.txt`):
  - `GET /inventory/orders`: 578 ms (MISS) → 48 ms (HIT), con las 5.488 filas;
  - `GET /inventory/products`: 227 ms → 31 ms.
  - El segundo `summary` salió MISS porque habían pasado más de 30 s, que es el TTL funcionando.

Tests: `services/backend/tests/test_caching.py` (12 tests). Cubren:
- HIT y MISS;
- expiración del TTL con reloj falso;
- invalidación por prefijo;
- invalidación en cada tipo de escritura, incluido el cambio de nombre de perfil;
- que una escritura fallida no invalida;
- auth con la caché caliente;
- que la regla de stock no usa la caché;
- la cabecera `Cache-Control`.

Suite completa del backend: **110 passed**.

## 8. Deuda y siguientes pasos

- **Auth sobre TinyDB**: es el nuevo cuello de botella. Cada petición relee el JSON completo, y eso son ~8–14 ms de suelo para todo.
  - Opción A: cachear la búsqueda del usuario por id con un TTL corto, invalidando en update y delete.
  - Opción B: mover los usuarios a Supabase.
- **N+1 de stock**: la caché lo esconde, pero no lo arregla. Un único `GROUP BY` con dos `SUM` dejaría el MISS de `/inventory/products` en pocos ms.
- **Paginación** de `/inventory/orders`, y virtualización de la tabla en el front. El render de miles de filas es ahora el coste dominante en el navegador.
- **Redis** si la API pasa a varios workers o réplicas (§3).
- **Lint**: `npm run lint` del backoffice ya fallaba en `main`, con la regla `react-hooks/set-state-in-effect` en 9 archivos, el patrón de cargar datos en `useEffect`. Este cambio no añade avisos nuevos, pero la deuda sigue ahí.
