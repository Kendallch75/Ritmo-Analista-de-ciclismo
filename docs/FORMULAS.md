# Fórmulas, supuestos y límites

## Geometría y señales

Los saltos anómalos de distancia usan GPS válido como primera alternativa, luego
velocidad válida cuando se conserva continuidad temporal. El GPS usa distancia
esférica de Haversine entre puntos consecutivos. La distancia es
acumulada en metros. Con distancia recorrida sobre superficie `ds` y variación
de altitud `dh`, la pendiente usa `100 dh / sqrt(ds² − dh²)`. Si el intervalo
no puede representar una distancia horizontal real, la pendiente queda ausente.
La curva espacial se interpola por tramos continuos, con paso inicial de 10 m,
mediana y promedio local. Se comparan pendientes anteriores y posteriores
dentro de ventanas configurables. Histéresis, persistencia y longitud mínima
controlan la clasificación. Los cambios internos quedan asociados al segmento.

La estimación temporal usa el tiempo real entre muestras y filtrado local
dentro de tramos activos. Los intervalos de más de 15 s, o que cruzan una
transición interior del temporizador FIT, no aportan potencia ni carga temporal.
La interpolación de altitud, velocidad y FC en huecos breves exige extremos
válidos con una separación máxima de 8 s. No se rellena la cadencia ni
la potencia medida. Los intervalos pausados no aportan a la NP ni al trabajo.

## Potencia mecánica

Sea `m` la masa total en kg, `v` la velocidad media en m/s de un intervalo,
`dh` la altura en m ganada durante `dt` segundos, y `w` el viento frontal en
m/s. El modelo usa `sin θ ≈ (dh / dt) / v`, con velocidad invalidada si el
intervalo implica una inclinación incompatible con el filtro de calidad.

| Componente | Potencia (W) |
|---|---|
| Gravedad | `m g v sin θ` |
| Rodadura | `Crr m g v cos θ` |
| Aerodinámica | `½ ρ CdA (v + w) abs(v + w) v` |
| Aceleración | `½ (m + m_inercial) (v_final² − v_inicial²) / dt` |
| Potencia estimada en pedales | `max(0, suma de componentes / eficiencia_transmisión)` |

La potencia medida válida del dispositivo tiene prioridad, incluidos los ceros.
La fuente queda marcada como mixta cuando se necesitan ambos métodos. El
modelo conserva el signo de las componentes. La clasificación de rueda libre
sin potenciómetro usa balance negativo en movimiento y se marca como inferida.
Las frenadas, el drafting y las ráfagas reducen la confianza de las estimaciones.
No se limita artificialmente la potencia máxima. Los cálculos de densidad
usan `1.225 (1 − 0.0000225577 h)^4.25588` en kg/m³ o la ecuación de
gas ideal `presión_pa / (287.05 × temperatura_K)` si se documentan ambas entradas.

Referencias: Martin, Olds y U.S. Standard Atmosphere. Casos analíticos
verificados para plano, subida, bajada, viento positivo y negativo, reposo,
aceleración, frenado, densidad, masa, CdA y Crr.

## Trabajo y energía

El trabajo mecánico en kJ es `Σ (P_i dt_i) / 1000` y la media temporal de
potencia es `Σ (P_i dt_i) / Σ dt_i` sobre intervalos observables.
El gasto bruto en kcal es `Σ (P_i dt_i) / (4184 × eficiencia_bruta)`.
A 200 W constantes durante 7 200 s resulta en 1 440 kJ y alrededor de
1 564 kcal con una eficiencia bruta de 0,22.

El modelo incremental alternativo suma el coste basal de los intervalos con
potencia utilizable y de las pausas conocidas. El gasto activo agrega
`P_mech / eficiencia_incremental` y un coste configurable en los intervalos de
rueda libre. Se excluyen los huecos de observación sin estado conocido. El
cálculo incremental es experimental y el coste basal no interviene en el
modelo bruto. Véase la revisión de Ettema y Lorås.

La sensibilidad varía CdA ±15 %, Crr ±25 %, viento ±2 m/s, masa corporal ±3 %,
velocidad ±3 %, pendiente ±0,5 puntos y eficiencia bruta entre 18 y 26 %.
Las contribuciones extremas se agregan como escenarios determinísticos y
las desviaciones individuales ayudan a identificar qué supuesto influye
más en el trabajo. El modelo incremental también utiliza una variación de
eficiencia de ±3 puntos porcentuales. Se trata de escenarios de sensibilidad.

## Rendimiento y carga

| Métrica | Definición y unidades |
|---|---|
| W/kg | Potencia en W dividida por masa corporal en kg |
| VAM | Metros positivos / horas en movimiento durante el ascenso |
| Curva | Mejor media de cada ventana contigua, de 5 s a 120 min |
| NP | Raíz cuarta de la media de las cuartas potencias de las medias móviles de 30 s |
| IF | NP / FTP efectivo en la fecha del esfuerzo |
| TSS | `100 × horas cubiertas × IF²`; fuente según la cobertura de potencia |
| VI | NP / potencia media |
| EF | NP / FC media, razón W/lpm |
| Desacoplamiento | `100 × [1 − (P/FC)_segunda / (P/FC)_primera]` |
| CP | Ajuste `P(t) = CP + W′/t`; CP en W y W′ en J |
| FTP de 20 min | Mejor potencia de 20 min multiplicada por un factor configurable inicial de 0,95 |
| Referencia de FTP por curva | Potencia a 40 min de un ajuste de ley de potencia con esfuerzos entre 15 y 60 min; aproximación experimental |
| TRIMP | `Σ minutos_i × a × HRres_i × exp(b × HRres_i)`, donde `HRres = (HR − HRreposo)/(HRmax − HRreposo)` |
| sRPE | Minutos de temporizador × RPE de 0 a 10 |
| Monotonía | Media semanal de carga diaria / desviación estándar poblacional |
| Strain | Monotonía × carga semanal |

La serie regular de 1 s integra el trabajo de la señal original en cada
segundo y reinicia las ventanas en huecos. NP exige al menos 120 s y 80 %
de cobertura; TSS comparte esta condición. La razón NP/FTP se eleva al
cuadrado en el TSS, por lo que los errores en ambas entradas se amplifican. La potencia medida y la estimada
tienen curvas históricas separadas. El FTP orientativo se presenta para
revisión manual. Se exige un esfuerzo de 20 min antes de calcular
desacoplamiento y solo se interpreta con cobertura suficiente y un coeficiente
de variación de potencia bajo. CP requiere al menos tres pruebas cercanas al
máximo entre 2 y 20 min, con duraciones suficientemente diferentes.

Las zonas de potencia usan límites del 55, 75, 90, 105, 120 y 150 % del FTP.
Z7 es una etiqueta operativa. Las zonas cardíacas usan porcentajes
configurables de FC máxima, FC de reserva o FC de umbral. TRIMP requiere
FC máxima, de reposo y al menos 80 % de cobertura. Sus coeficientes iniciales
son 0,64 y 1,92. La aplicación integra la variante por intervalos, de manera
que el promedio de la FC de sesión no oculta intensidades altas.

## Forma y recomendaciones

`CTL_hoy = CTL_ayer + (carga − CTL_ayer)/τ_CTL`.
ATL usa la misma ecuación con su propia constante. Los valores iniciales de
las constantes son 42 y 7 días. TSB es CTL menos ATL al inicio del día.
Un descanso confirmado aporta cero. Un día sin carga conocida conserva el
último estado estimable y disminuye la cobertura. La monotonía se omite con
datos incompletos o desviación cero.

La disponibilidad de 0 a 100 combina registros personales con puntuaciones
configurables para sueño, HRV, frecuencia en reposo, fatiga, molestia muscular,
RPE y carga. Usa como referencia personal los registros disponibles y solo
muestra puntuación con al menos dos señales. El motor de recomendaciones usa
reglas explícitas de carga, intensidad, recuperación y calidad. Ante un
registro de enfermedad, dolor anormal o síntomas preocupantes propone
descanso. Los umbrales, puntuaciones y recomendaciones son heurísticos.

La proyección ejecuta las mismas recurrencias con sesiones y descansos
futuros. Los escenarios genéricos tienen cargas de ejemplo elegidas en el
simulador. El ajuste de CdA y Crr usa SciPy con límites, pérdida cuadrática o
robusta y archivos independientes para validar. Requiere potencia medida y
variedad de velocidades. La validación de coeficientes mecánicos no estima
la eficiencia metabólica personal.

Las fórmulas publicadas y el origen de los modelos se documentan en
[Referencias](REFERENCES.md). Los resultados de las pruebas se documentan
en [Validación](VALIDATION.md).

La conversión experimental entre métodos ajusta un factor positivo con
pérdida robusta sobre al menos 12 sesiones coincidentes. Reserva
cronológicamente un mínimo de tres sesiones para medir MAE, RMSE y sesgo.
El ajuste se informa aparte del historial y de la configuración principal.
