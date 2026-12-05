# Validación

## Datos de prueba

La suite genera archivos FIT sintéticos con CRC y señales controladas. El caso
sintético de 150 km produce 15 001 puntos a 10 m para un perfil continuo que
incluye ambos extremos. También se verificó la importación en el navegador con
un FIT de campo sin cadencia ni potencia medida y la detección de duplicados
mediante SHA-256.

## Comprobaciones reproducibles

- `python -m pytest` con el entorno virtual (18 pruebas aprobadas): fórmulas físicas, CRC, importación
  de FIT sintético sin sensores, huecos, pausas, datos irregulares, NP, trabajo,
  gasto metabólico, segmentación de 150 km, calibración sintética, geometría,
  carga diaria, simulación, versionado, duplicados y protección CSRF.
- `npm --prefix frontend run build`: TypeScript y compilación de producción.
- Edge con Playwright: apertura del dashboard, importación real, mapa, perfil
  de elevación, selección de segmento, intervalo temporal, simulador, navegación
  y diseño móvil.
- Inicialización y ejecución verificadas en Windows. Se comprobó la sintaxis
  de `start.sh`; la ejecución integral en Linux queda por verificar.
- Respaldo y restauración del FIT y su análisis en un directorio temporal,
  con verificación SHA-256 y `PRAGMA quick_check` de SQLite.

La calibración contra potencia medida en campo queda pendiente de FIT que
contengan esos datos. El cálculo de calorías depende del modelo metabólico,
y requeriría datos fisiológicos independientes para validarlo en el ciclista.
