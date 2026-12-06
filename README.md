# Ritmo · Laboratorio de ciclismo

Aplicación web personal y local para importar archivos FIT, analizar recorridos,
estimar potencia y energía, y seguir la carga de entrenamiento. La interfaz está
en español y usa el sistema métrico.

## Inicio

Instala Python 3.11 o posterior y Node.js 22 LTS con npm. En la primera ejecución
se necesitan los repositorios de paquetes para resolver las dependencias. Desde
la carpeta de este proyecto, ejecuta:

**Windows (PowerShell)**

```powershell
python scripts/start.py
```

También puedes ejecutar `./start.ps1`. Si PowerShell aplica una política de
ejecución de scripts, usa directamente el comando de Python.

**Linux**

```sh
sh ./start.sh
```

Abre [Ritmo en el navegador](http://127.0.0.1:5173/). El comando prepara el
entorno de Python, la configuración, SQLite, las migraciones y las dependencias
de React. Luego inicia Django, el procesador FIT y Vite. Pulsa Ctrl+C para
detener los procesos. Puedes volver a iniciar con `python scripts/start.py --offline`
(o `sh ./start.sh --offline` en Linux). Añade `--setup-only` para preparar los
entornos y la base de datos sin iniciar los servidores.

En **Configuración**, registra el peso, el FTP y la frecuencia cardíaca de
referencia con sus fechas efectivas. El perfil inicial usa 62 kg de masa
corporal, 10 kg para bicicleta y equipo y 22 % de eficiencia bruta. El FTP
también se puede registrar al importar un FIT con un esfuerzo de 20 minutos.
En **Zonas de entrenamiento** puedes ajustar los límites de potencia y pulso.

## Uso

- **Importar FIT** admite varios archivos. Selecciona una configuración de
  bicicleta. La cola local muestra el progreso y el resultado de cada archivo.
- La vista de actividad coordina el mapa, el perfil de elevación y las subidas
  clasificadas por dificultad. Puedes analizar intervalos por distancia o
  tiempo, registrar el RPE, descargar el FIT y consultar sus versiones.
- **Recalcular** permite probar otros supuestos físicos, condiciones ambientales
  o parámetros de geometría. Selecciona **En pelotón** en las condiciones de
  la actividad para ajustar la resistencia aerodinámica media de esa salida.
  El cálculo crea una versión y conserva cada
  resultado histórico. Selecciona explícitamente el historial del ciclista si
  quieres volver a aplicar los valores vigentes para la fecha del FIT.
- Puedes elegir TSS medido, TSS estimado, TRIMP o sRPE para el seguimiento. El
  calendario permite confirmar descansos, marcar fechas con información ausente
  y planificar sesiones. Las cargas de distinta escala permanecen independientes.
- La calibración ajusta CdA y Crr con archivos de potenciómetro distintos para
  ajuste y validación. Puedes aplicar los parámetros resultantes a una
  configuración. El simulador proyecta escenarios TSS en 3, 7, 14, 30 o 42 días.
- Los cálculos y el mapa básico funcionan localmente. Al habilitar las teselas
  de OpenStreetMap, el navegador solicita los recuadros geográficos visibles.

## Respaldos

```text
python scripts/backup.py create
python scripts/backup.py restore "ruta/al/respaldo.zip" "ruta/al/directorio-nuevo"
```

El respaldo incluye SQLite, los FIT originales y los archivos de análisis
referenciados. Para iniciar con una restauración, asigna la variable de entorno
`CYCLING_STORAGE` al directorio nuevo. Ejemplo en PowerShell:

```powershell
$env:CYCLING_STORAGE = 'ruta/al/directorio-nuevo'
python scripts/start.py --offline
```

La ruta predeterminada de almacenamiento es `storage/`. Esto separa los
datos persistentes de los archivos de código. `CYCLING_TIME_ZONE` define la zona
horaria del historial diario y su valor inicial es `America/Costa_Rica`.

## Verificación y documentación

```text
python -m pytest
npm --prefix frontend run build
```

Ejecuta pytest con el Python de `.venv` si no activaste el entorno virtual.

- [Arquitectura y plan por fases](docs/ARCHITECTURE.md)
- [Persistencia](docs/DATABASE.md)
- [API REST](docs/API.md)
- [Fórmulas y supuestos](docs/FORMULAS.md)
- [Referencias científicas](docs/REFERENCES.md)
- [Validación](docs/VALIDATION.md)
