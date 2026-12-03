# REPORT — Correcciones de rendimiento de los frontends de Nexova

> Continúa [`AUDIT.md`](AUDIT.md). Rama `feature/frontend-performance-audit`. Evidencia: [`audit/before/`](audit/before/), [`audit/after/`](audit/after/) y una medición por corrección en [`audit/steps/`](audit/steps/).

## 1. Correcciones (una por commit, medidas después de cada una)

Cada fila se volvió a medir en la URL afectada justo después del commit. Los resultados están en `audit/steps/<nn>/summary.json`.

| # | Commit | Problema | Corrección | Medido después (móvil salvo que se indique) |
|---|---|---|---|---|
| 01 | `944c866` | P3 favicon 404 | `uis/website/app/favicon.ico` | Best Practices **96 → 100** en `/` y `/application` |
| 02 | `42400e4` | P4 contraste del copyright | `text-gray-500` → `text-gray-400` sobre el fondo oscuro del footer (3.66:1 → por encima del 4.5:1 de WCAG AA) | Accesibilidad `/` **95 → 100** |
| 03 | `14f8149` | P5 `aria-label` distinto del texto visible | Se quitan los 3 `aria-label`; el texto del enlace ya es su nombre | `label-content-name-mismatch` resuelto en `/` y `/application` (auditoría sin peso en la puntuación) |
| 04 | `dd2e24e` | P1 + D1 | **Custom Hook `useRevealOnScroll()`** (`uis/website/lib/`). Solo oculta lo que está fuera de pantalla y respeta `prefers-reduced-motion`. El hero ya no espera a JS | `/` LCP 2589 → **2488 ms** |
| 05 | `d46c53f` | P8 Geist Mono | Se quita `Geist_Mono` del layout | `/application` LCP 2537 → **2465 ms** |
| 06 | `9824298` | P2 landing cliente | La landing pasa a Server Component; el efecto vive en una isla `<RevealOnScroll />` | `/` LCP 2459 → **2384 ms**; escritorio TBT 0 |
| 07 | `d5464fc` | P6 cascada `/auth/me` | `AuthProvider` deja de bloquear el render esperando a `/auth/me` si hay token | LCP observado 349 → 290 ms; en simulado, sin cambio medible (ver §4) |
| 08 | `2ed1cce` | P6 | `TrackerShell`: cabecera, título y spinner como fallback del guard y del `Suspense` | Tracker móvil LCP 2952 → **2475 ms** |
| — | `09f466a` | D2 | **Componente reutilizable `NexovaLogo`** en el website; el backoffice importa el de `lib/components.tsx` (8 copias eliminadas) | Sin efecto en métricas (refactor) |
| — | `83a0fb5` | P7 | `lang="es"` en el backoffice | Correcto para lectores de pantalla y traducción |
| 09 | `efb7b4b` | P9 | Se quita `opacity-80` de las etiquetas de las tarjetas | Accesibilidad `/incidents` 92 → **96** |
| 10 | `206314e` | P10 | `aria-label="Estado de la incidencia: …"` en cada `<select>` | Accesibilidad `/incidents` 96 → **100** |
| 11 | `7ae1853` | P11 | "(opcional)" en `text-gray-500` | Accesibilidad `/register` 96 → **100** |

## 2. Antes / después

Comparación A/B en la misma sesión: build original contra build final, 5 ejecuciones por vista (3 en las dos últimas), mediana de Performance (método en AUDIT §6). Las capturas enlazan al informe de Lighthouse de cada lado.

| Vista | Perf. | A11y | Best Pr. | LCP | TBT | Capturas |
|---|---|---|---|---|---|---|
| Website `/` · escritorio | 100 → 100 | **95 → 100** | **96 → 100** | 530 → 578 ms | 0 → 16 ms | [antes](audit/before/website-home-desktop.jpg) · [después](audit/after/website-home-desktop.jpg) |
| Website `/` · móvil | 93 → 94 | **95 → 100** | **96 → 100** | 2626 → **2488 ms** | 229 → 223 ms | [antes](audit/before/website-home-mobile.jpg) · [después](audit/after/website-home-mobile.jpg) |
| Website `/application` · escritorio | 100 → 100 | 100 | **96 → 100** | 536 → 534 ms | 0 → 11 ms | [antes](audit/before/website-application-desktop.jpg) · [después](audit/after/website-application-desktop.jpg) |
| Website `/application` · móvil | **89 → 96** | 100 | **96 → 100** | 2764 → **2471 ms** | 311 → **147 ms** | [antes](audit/before/website-application-mobile.jpg) · [después](audit/after/website-application-mobile.jpg) |
| Backoffice `/tracker` · escritorio | 100 → 100 | 100 | 100 | 618 → **562 ms** | 0 → 0 ms | [antes](audit/before/backoffice-tracker-desktop.jpg) · [después](audit/after/backoffice-tracker-desktop.jpg) |
| Backoffice `/tracker` · móvil | 96 → 95 | 100 | 100 | 2754 → 2864 ms | 87 → **49 ms** | [antes](audit/before/backoffice-tracker-mobile.jpg) · [después](audit/after/backoffice-tracker-mobile.jpg) |
| Backoffice productos · escritorio | 100 → 100 | 100 | 100 | 602 → 667 ms | 0 → 6 ms | [antes](audit/before/backoffice-products-desktop.jpg) · [después](audit/after/backoffice-products-desktop.jpg) |
| Backoffice `/incidents` · móvil | 92 → 94 | **92 → 100** | 100 | 2631 → 2447 ms | 244 → 234 ms | [antes](audit/before/backoffice-incidents-mobile.jpg) · [después](audit/after/backoffice-incidents-mobile.jpg) |
| Backoffice `/register` · móvil | **81 → 88** | **96 → 100** | 100 | 2960 → 2769 ms | 557 → 362 ms | [antes](audit/before/backoffice-register-mobile.jpg) · [después](audit/after/backoffice-register-mobile.jpg) |

Datos completos: [`audit/after/baseline-rerun/summary.json`](audit/after/baseline-rerun/summary.json) (antes) y [`audit/after/summary.json`](audit/after/summary.json) (después). La tabla de §2 de AUDIT.md (27-nov) es la primera medición y queda como referencia.

**Mejora medible por frontend:**
- **Website:** Accesibilidad 95 → 100 y Best Practices 96 → 100 en las 4 vistas; Performance móvil de `/application` 89 → 96. El LCP móvil queda por debajo de 2.5 s en las dos páginas.
- **Backoffice:** Accesibilidad 92 → 100 (`/incidents`) y 96 → 100 (`/register`). Además, LCP de escritorio del tracker −56 ms y TBT móvil del tracker 87 → 49 ms.

## 3. Qué tuvo más impacto

1. **Dejar de ocultar el contenido inicial (`useRevealOnScroll`, 04) y sacar la landing del cliente (06).** Antes el hero tenía `opacity: 0` hasta que React hidrataba, así que el LCP dependía de descargar y ejecutar todo el JS de la página. Entre las dos correcciones el LCP móvil de `/` bajó ~200 ms (2589 → 2384 ms en las mediciones por paso) y es el cambio que mejor se mantiene en la comparación A/B (2626 → 2488 ms). En `/application`, junto con 05, explica el salto de Performance 89 → 96 y de TBT 311 → 147 ms.
2. **El esqueleto del tracker renderizado en el servidor (08).** El HTML inicial ya no está vacío mientras se valida la sesión: el LCP pasa a ser el título, que llega en el HTML. Medido justo después: 2952 → 2475 ms.
3. **Las correcciones de accesibilidad y el favicon** son las de mayor relación impacto/esfuerzo: una línea cada una y +4 a +8 puntos deterministas, que no dependen del ruido.

## 4. Lo que no mejoró y por qué

- **Tracker móvil en A/B (96 → 95, LCP 2754 → 2864 ms).** Las 5 ejecuciones del build final fueron 65, 77, 95, 97 y 97; las del original, 91–96. La mediana cae en zona de ruido. Las métricas que no dependen de la simulación del LCP sí mejoran (TBT 87 → 49 ms), y el paso 08 medido aislado sí bajó el LCP. No se puede afirmar una mejora de Performance en esta vista.
- **Corrección 07 (`/auth/me`).** El LCP observado en el navegador real bajó 349 → 290 ms, pero el modelo simulado de Lighthouse (Lantern) no lo refleja: el contenido seguía dependiendo del JS del guard. Por eso hizo falta la 08.
- **Escritorio** ya estaba en 100: las diferencias de ±50 ms de LCP son ruido.
- **Sin tocar, a propósito:** `legacy-javascript`, el CSS bloqueante y el árbol de dependencias (ver AUDIT §3). También queda D3 (header/footer repetido en `/application`) y D4 (`useAsyncData` para las 4 páginas de inventario, que además arreglaría los errores de ESLint `set-state-in-effect`). Son refactors sin impacto medible en Lighthouse y se dejan para una iteración posterior, como indica el enunciado ("no reescribir la arquitectura").

## 5. Cómo reproducir

```bash
# API con BD temporal en :8000, website y backoffice en modo producción
cd uis/website && npm run build && npx next start -p 3000
cd uis/backoffice && npm run build && npx next start -p 3001
cd audit/lighthouse && npm ci && RUNS=5 node run.mjs after
```

`ONLY=<id>` vuelve a medir una vista y `EXTRA='[...]'` añade otras. El script fusiona los resultados con el `summary.json` existente.
