# AUDIT — Rendimiento de los frontends de Nexova

> Medición inicial (antes de cualquier corrección) de `uis/website` (sitio corporativo) y `uis/backoffice` (app interna).
> Fecha: 2026-11-27 · Rama: `feature/frontend-performance-audit` · Evidencia: [`audit/before/`](audit/before/)

## 1. Método

- **Siempre en modo producción**: `next build` + `next start` (website en `:3000`, backoffice en `:3001`), nunca `next dev`.
- **Lighthouse 12.8.2** con Chrome headless, lanzado por [`audit/lighthouse/run.mjs`](audit/lighthouse/run.mjs):
  - Móvil: configuración por defecto de Lighthouse (Moto G Power, 4G lenta simulada, CPU 4x más lenta).
  - Escritorio: `desktop-config` de Lighthouse.
  - **3 ejecuciones por vista**; se conserva la de Performance mediana para que una ejecución aislada no decida el resultado.
  - Vistas del backoffice con sesión: el script inicia sesión contra la API, guarda el token en `localStorage` (lo que lee el `AuthGuard`) y vacía la caché antes de medir.
- API local con bases de datos temporales y 8 candidatos de ejemplo, para que el tracker pinte filas reales.
- Vistas auditadas: el criterio fue mayor contenido visible o mayor complejidad de render.
  - Website: home (`/`) y formulario del banco de talento (`/application`), en escritorio y móvil.
  - Backoffice: tracker de candidatos (`/tracker`, la vista de entrada) en escritorio y móvil, y el catálogo de programas (`/backoffice/inventory/products`) en escritorio.

## 2. Puntuaciones iniciales

| Vista | Perf. | A11y | Best Pr. | SEO | FCP | LCP | TBT | CLS | Captura |
|---|---|---|---|---|---|---|---|---|---|
| Website `/` · escritorio | 100 | **95** | **96** | 100 | 0.23 s | 0.56 s | 0 ms | 0 | [ver](audit/before/website-home-desktop.jpg) |
| Website `/` · móvil | 97 | **95** | **96** | 100 | 0.77 s | **2.44 s** | **129 ms** | 0 | [ver](audit/before/website-home-mobile.jpg) |
| Website `/application` · escritorio | 100 | 100 | **96** | 100 | 0.22 s | 0.55 s | 0 ms | 0 | [ver](audit/before/website-application-desktop.jpg) |
| Website `/application` · móvil | 96 | 100 | **96** | 100 | 0.80 s | **2.47 s** | **126 ms** | 0 | [ver](audit/before/website-application-mobile.jpg) |
| Backoffice `/tracker` · escritorio | 100 | 100 | 100 | 100 | 0.22 s | 0.61 s | 4 ms | 0 | [ver](audit/before/backoffice-tracker-desktop.jpg) |
| Backoffice `/tracker` · móvil | 95 | 100 | 100 | 100 | 0.77 s | **2.74 s** | **112 ms** | 0 | [ver](audit/before/backoffice-tracker-mobile.jpg) |
| Backoffice productos · escritorio | 100 | 100 | 100 | 100 | 0.22 s | 0.63 s | 2 ms | 0 | [ver](audit/before/backoffice-products-desktop.jpg) |

Datos completos (incluido TTFB, Speed Index y las 3 puntuaciones de cada vista) en [`audit/before/summary.json`](audit/before/summary.json). El TTFB es de 3–9 ms en todas las vistas: el servidor no es el cuello de botella, el problema está en lo que ocurre en el navegador.

**Lectura general.** En escritorio todo está en verde, pero en móvil el **LCP está en el límite** (2.44–2.74 s frente al umbral de 2.5 s; el tracker lo supera). Además hay **~110–130 ms de TBT** y fallos de accesibilidad y de buenas prácticas en el website. El CLS es 0 en todas las vistas: no hay saltos de layout que corregir.

## 3. Problemas identificados y causa raíz

### P1 · Website — el contenido de la primera pantalla está oculto hasta que se ejecuta JavaScript (LCP)
- **Síntoma:** en móvil el LCP de la home es 2.44 s y el **elemento LCP es el botón del header**, no el titular del hero, que es el elemento más grande. En la tira de fotogramas del reporte el hero aparece desvaído en los primeros frames.
- **Causa raíz:** el hero (`app/page.tsx:140` y `:158`) y la cabecera del formulario (`application/page.tsx:349-350`) llevan la clase `fade-in`, que en `globals.css` arranca con `opacity: 0`. Solo pasa a visible cuando React hidrata y un `IntersectionObserver` añade `.visible`. El HTML llega del servidor completo, pero el usuario **no ve el titular hasta descargar, parsear y ejecutar el JS**. Chrome no considera candidatos a LCP los elementos con opacidad 0, así que el LCP medido cae en el botón, y el titular real aparece aún más tarde. Sin JavaScript (o si falla), la página queda en blanco.
- **Corrección prevista:** el contenido que ya está en pantalla al cargar se muestra desde el primer render. El `fade-in` solo se aplica a lo que está por debajo del pliegue, y se oculta desde JS justo antes de observarlo (mejora progresiva).

### P2 · Website — toda la landing es un Client Component por un único efecto (TBT, JS sin usar)
- **Síntoma:** TBT de ~130 ms en móvil. Lighthouse marca ~29 KiB de JavaScript sin usar en el chunk principal (71 KiB) y `max-potential-fid` de 160 ms.
- **Causa raíz:** `app/page.tsx` empieza con `"use client"` solo para ejecutar el `useEffect` del `IntersectionObserver`. La landing es contenido estático (no tiene estado ni eventos), pero al ser componente cliente todo su árbol se envía como JS y se hidrata en el navegador. Eso es trabajo de main thread que no aporta nada al usuario.
- **Corrección prevista:** la landing pasa a ser Server Component. El efecto se aísla en un componente cliente mínimo que usa un hook compartido (ver §4).

### P3 · Website — `/favicon.ico` devuelve 404 (Best Practices 96)
- **Síntoma:** `errors-in-console`, "Failed to load resource: 404".
- **Causa raíz:** el navegador pide `/favicon.ico` en todas las páginas. Al migrar la landing desde el backoffice, `app/favicon.ico` se quedó allí y `uis/website` no tiene ninguno.
- **Corrección prevista:** añadir el favicon de Nexova a `uis/website/app/`.

### P4 · Website — contraste insuficiente en el pie de página (Accesibilidad 95)
- **Síntoma:** `color-contrast` falla en el `<p>` del copyright: 3.66:1 frente al mínimo de 4.5:1 para texto de 14 px.
- **Causa raíz:** `text-gray-500` (`#6a7282`) sobre `bg-gray-900` (`#101828`) en `app/page.tsx:352`. El gris elegido funciona sobre blanco, pero no sobre el fondo oscuro del footer.
- **Corrección prevista:** usar `text-gray-400`, que ya usan los enlaces del mismo footer.

### P5 · Website — el nombre accesible no coincide con el texto visible (Accesibilidad 95)
- **Síntoma:** `label-content-name-mismatch` en el CTA del header (`page.tsx:129`) y en "← Volver al sitio" (`application/page.tsx:294` y `:339`).
- **Causa raíz:** el `aria-label` sustituye al texto visible por otro distinto ("Únete **a nuestro** banco de talento" frente a "Únete **al** banco de talento"). Quien usa control por voz dice lo que ve y el navegador no encuentra el control. El texto visible ya es descriptivo, así que el `aria-label` sobra.
- **Corrección prevista:** quitar esos `aria-label`.

### P6 · Backoffice — cascada de peticiones antes del primer contenido (LCP 2.74 s en móvil)
- **Síntoma:** el tracker en móvil tiene LCP 2.74 s, el único LCP fuera de rango de la auditoría. El primer fotograma muestra solo el spinner del `AuthGuard`.
- **Causa raíz:** `lib/auth.tsx` arranca con `loading = true` y, al montar, llama a `GET /auth/me` para obtener el perfil. El `AuthGuard` no renderiza la página hasta que esa petición termina, y solo entonces el tracker pide `GET /records`. El resultado es una cascada: **descargar JS → hidratar → `/auth/me` → render → `/records` → render**. La primera ida y vuelta solo sirve para saber el nombre del usuario. La autorización real ya la hace la API, que rechaza con 401 cualquier petición con un token inválido.
- **Corrección prevista:** con un token guardado, el usuario se considera autenticado desde el primer render y el perfil se carga en paralelo. Si `/auth/me` responde con error, se cierra la sesión igual que hoy.

### P7 · Backoffice — `lang="en"` con todo el contenido en español
- **Síntoma:** Lighthouse no lo puntúa (solo comprueba que exista `lang`), pero es un error real. Los lectores de pantalla leen el español con pronunciación inglesa, y los buscadores y traductores reciben el idioma equivocado.
- **Causa raíz:** `app/layout.tsx` conserva el `lang="en"` de la plantilla de `create-next-app`.
- **Corrección prevista:** `lang="es"`.

### Señales que no se corrigen (y por qué)
- **`legacy-javascript` (~14 KiB):** son polyfills que incluye Next para su `browserslist` por defecto. Cambiar el objetivo de compatibilidad del framework no es una corrección dirigida y podría romper navegadores de los clientes.
- **`render-blocking-resources`:** es la hoja de CSS de Tailwind (7 KiB). Next la inyecta en el `<head>` y es necesaria para el primer render. Sin ella habría un flash de contenido sin estilos, que sería peor.
- **`network-dependency-tree`:** es informativa. Los chunks se cargan en paralelo tras el HTML.

## 4. Análisis de código: lógica y componentes duplicados

| # | Duplicado | Dónde | Por qué refactorizar | Abstracción propuesta |
|---|---|---|---|---|
| D1 | `IntersectionObserver` del `fade-in` (mismo `useEffect` copiado) | `uis/website/app/page.tsx:88-104` y `uis/website/app/application/page.tsx:200-212` | Es la causa de P1 y P2. Duplicado, cualquier corrección habría que hacerla dos veces | **Custom Hook `useRevealOnScroll()`** en `uis/website/lib/`: oculta y anima solo lo que está fuera de pantalla. Un componente cliente mínimo `<RevealOnScroll />` permite usarlo desde Server Components |
| D2 | SVG del logo `NexovaLogo` definido **9 veces** | 2 en el website (las dos páginas) y 7 en el backoffice: 6 páginas con copia local (`login`, `register`, `forgot-password`, `reset-password`, `account/profile`, `account/change-password`) más `lib/components.tsx`, que ya lo exporta | Cambiar la marca exige editar 9 archivos, y es fácil que alguno quede desalineado | **Componente reutilizable `NexovaLogo`**: `uis/website/components/NexovaLogo.tsx`; en el backoffice, importar el de `lib/components.tsx` en lugar de copiarlo |
| D3 | Header y footer del formulario repetidos dentro del mismo archivo | `uis/website/app/application/page.tsx`: vista "enviado" (`:288-325`) y vista del formulario (`:333-524`) | ~60 líneas idénticas que divergen al editar una sola | Extraer `ApplicationHeader` y `ApplicationFooter` dentro de la página |
| D4 | Patrón "cargar datos en un `useEffect` con `loading`/`error`/`setState`" | 4 páginas de inventario: `products`, `orders`, `orders/inbound`, `orders/outbound` | ESLint lo marca como error (`react-hooks/set-state-in-effect`: renders en cascada) y la lógica de reintento está repetida | Custom Hook `useAsyncData(fetcher)` en `lib/` (identificado; fuera del alcance de esta auditoría, ver REPORT) |

Se implementan **D1** (Custom Hook) y **D2** (componente reutilizable) porque están ligados a los problemas medidos o tienen el mayor número de copias.

## 5. Skills de agente

No se instalaron las skills `core-web-vitals`, `performance` ni `web-perf`. El enunciado las deja como opcionales. Las correcciones se guían por los diagnósticos de Lighthouse (elemento LCP, tira de fotogramas, insights) y por el análisis del código. Cada problema se vuelve a medir en su URL después de corregirlo (ver `REPORT.md`).

## 6. Notas posteriores a la medición inicial

### Comparación A/B en la misma sesión
La línea base de §2 se tomó el 2026-11-27. Para la comparación final, el build original (commit `e891bac`, antes de cualquier corrección) se volvió a medir **en la misma sesión que el build final**: dos `next start` en paralelo (`:3100`/`:3101` el original desde un `git worktree`, `:3000`/`:3001` el corregido), **5 ejecuciones por vista** y la misma API. Así las dos columnas de `REPORT.md` comparten máquina, carga y temperatura. Los datos están en [`audit/after/baseline-rerun/summary.json`](audit/after/baseline-rerun/summary.json).

### Ruido de medición: portátil con batería
Durante el paso 08 el móvil del tracker dio TBT 899 ms. Una página de control sin cambios bajó en ese momento de 97 a 74. La causa era que el portátil estaba con batería: Windows limita la CPU y Lighthouse multiplica esa lentitud por 4 en móvil. Con el cargador conectado, el control volvió a 98 y el paso se repitió. **Todas las cifras de `REPORT.md` están tomadas con el equipo enchufado.** Aun así, el rendimiento móvil simulado varía ±5 puntos entre ejecuciones (ver `performanceRuns` en cada `summary.json`). Por eso se usa la mediana y no se da por buena una mejora de 1–2 puntos.

### P8 · Website — se precargaba una fuente que ninguna vista usa
El layout cargaba `Geist_Mono` con `next/font`. Eso añade un `<link rel="preload">` de un woff2 que compite con el CSS y la fuente principal en la ruta crítica. Ninguna clase `font-mono` aparece en el website. **Causa raíz:** es un resto de la plantilla de `create-next-app`.

### Vistas añadidas al backoffice
En la comparación A/B, el tracker móvil (la única vista del backoffice con margen) quedó dentro del ruido (96 → 95, con ejecuciones entre 65 y 97). Se añadieron dos vistas con problemas **deterministas**, que no dependen del ruido:

| Vista | Perf. | A11y | Problema | Causa raíz |
|---|---|---|---|---|
| Backoffice `/incidents` · móvil | 92 | **92** | P9: contraste de las etiquetas de las tarjetas de métricas; P10: los `<select>` de estado de cada fila no tienen nombre accesible | `opacity-80` sobre un texto de color que ya estaba en el límite; `<select>` sin `<label>` ni `aria-label` |
| Backoffice `/register` · móvil | **81** | **96** | P11: el texto "(opcional)" en `text-gray-400` (2.5:1) | Color decorativo usado para texto informativo |

Capturas de la medición original: [incidencias](audit/before/backoffice-incidents-mobile.jpg) y [registro](audit/before/backoffice-register-mobile.jpg).
