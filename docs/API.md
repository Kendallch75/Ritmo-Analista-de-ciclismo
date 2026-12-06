# API REST local

API base `http://127.0.0.1:8000/api/`. Vite coloca las rutas de la API bajo
el mismo origen que React. Las operaciones de escritura exigen la cookie CSRF
obtenida de `GET /api/csrf/` y el encabezado `X-CSRFToken`. El servidor escucha
solo en loopback en el modo de inicio local.

| Recurso | Operaciones |
|---|---|
| `athletes/` | GET y PATCH del perfil y sus valores actuales |
| `athletes/metrics/` | GET y POST del historial de valores efectivos por fecha |
| `bicycles/`, `bicycle-configurations/` | Listar, crear, consultar y editar |
| `activities/` | Listar actividades por página, con filtro `q` |
| `activities/import/` | POST multipart de uno o varios campos `files` con `configuration_id` opcional |
| `jobs/{id}/` | Estado y progreso del trabajo |
| `activities/{id}/` | GET metadatos y PATCH de título o RPE |
| `activities/{id}/file/` | Descargar archivo original |
| `activities/{id}/metrics/`, `segments/`, `quality/`, `laps/` | Resultados de actividad, con opción `version` |
| `activities/{id}/versions/` | GET historial y POST de recálculo, también mediante `reanalyze/` |
| `activities/{id}/records/` | Series con parámetros `version`, `limit`, `start` y `end` en segundos Unix |
| `activities/{id}/interval/` | Estadísticas con `domain=time\|distance`, valores `start` y `end` en segundos Unix o metros |
| `activities/compare/`, `segments/compare/` | Comparar dos elementos mediante dos parámetros `id` |
| `activities/compare-periods/` | Compara volumen y mejores esfuerzos de dos intervalos con `a_start`, `a_end`, `b_start` y `b_end` |
| `segments/` | Listado paginado de segmentos actuales con filtro `type` |
| `activities/{id}/climbs/` | Subidas de una actividad y sus métricas, con opción `version` |
| `climbs/`, `climbs/compare/` | Listado con filtro `category` y comparación por dos parámetros `id` |
| `performance/ftp/`, `performance/power-curve/` | FTP, historial y curvas con filtros `start` y `end` |
| `performance/critical-power/` | POST con `efforts` y campos `duration_s` y `watts` |
| `training/dashboard/`, `training/load/`, `training/fitness/`, `training/fatigue/`, `training/form/` | Carga y resumen, con selección de `method` |
| `training/readiness/`, `training/recommendations/` | Indicador experimental y recomendación diaria |
| `training/recovery/`, `training/calendar/` | GET y POST para recuperación, calendario, descanso y planificación |
| `training/load-conversion/` | Conversión experimental con parámetros `source` y `target`, ajustada a sesiones coincidentes |
| `training/simulation/` | POST con fechas, duración del pronóstico, escenarios y sesiones planificadas |
| `calibration/` | GET historial y POST de calibración con grupos de actividades separados |
| `settings/` | GET y PATCH de preferencias |

En el recálculo, `physical.context` acepta `solo`, `group`, `drafting` y
`aero`. Envía `physical.drafting_reduction` como fracción entre 0 y 0,95
para `group` o `drafting`. Por ejemplo, `0.25` aplica una reducción del
25 % al término aerodinámico estimado de esa actividad. La versión
anterior y las lecturas de potencia medida se conservan.

Los resultados numéricos ausentes se devuelven como `null`. Las vistas de
series reducen puntos únicamente al serializar para el navegador. La API
informa por archivo si la importación detectó un duplicado o creó un trabajo.
