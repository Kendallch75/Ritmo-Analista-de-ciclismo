# Persistencia

La ra?z de datos se elige fuera del proyecto de forma predeterminada. SQLite contiene perfiles, metadatos de importación, configuraciones de bicicleta,
historial del atleta, trabajos, segmentos, laps, versiones y registros de
recuperación. Las migraciones se aplican desde el script de inicio. El
trabajador reclama trabajos dentro de una transacción, con una restricción única
para evitar análisis activos concurrentes de la misma actividad. Cada raíz
de datos tiene un bloqueo de proceso para que un solo trabajador procese
la cola. Al reiniciar, las tareas interrumpidas vuelven a quedar pendientes.

| Datos | Representación |
|---|---|
| FIT original | Archivo binario `fit/<sha256>.fit` |
| Lecturas originales | Se reconstruyen del archivo FIT original con Fitdecode |
| Series temporales y espaciales procesadas | NPZ comprimido por versión, con matrices NumPy |
| Perfil, FTP, peso y umbral de FC | Filas fechadas en `AthleteMetricsHistory` |
| Parámetros y métricas de una versión | JSON inmutable en `AnalysisVersion` |
| Geometría y estadísticas por segmento | Filas `RouteSegment`, cambios de pendiente en JSON |
| Carga diaria, fitness, fatiga, recomendaciones y curva histórica | Resultados derivados de las versiones, perfiles y calendario persistidos |
| Respaldos | ZIP con copia consistente de SQLite y los archivos referenciados |

Los segmentos y laps se insertan en lotes. El FIT y el NPZ se guardan antes de
publicar sus referencias SQLite. El campo `Activity.latest` se cambia en la
misma transacción que crea la nueva versión. Los archivos originales y los
resultados previos se pueden consultar de nuevo sin reinterpretar parámetros
que se hayan editado después.
