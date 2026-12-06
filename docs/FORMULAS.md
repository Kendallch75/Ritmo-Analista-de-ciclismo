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

## Subidas visibles

La vista de subidas agrupa tramos ascendentes contiguos del perfil. Puede unir
rampas separadas por un tramo de hasta 300 m y con hasta 20 m de descenso,
siempre dentro de la misma sección continua del recorrido. Se muestran subidas
de al menos 500 m, 3 % de pendiente media y 1 500 puntos. La puntuación es la
longitud en metros multiplicada por la pendiente media expresada como porcentaje.
Se clasifica como HC, categoría 1, 2, 3 o 4 al superar 80 000, 64 000, 32 000,
16 000 u 8 000 puntos, respectivamente. Las demás subidas elegibles se muestran
como «Menor». Ritmo detecta esas subidas a partir de la elevación registrada.
[Criterios de detección](https://support.garmin.com/en-US/?faq=KKRLD2Fo6MAlCXOzUZb1e9) ·
[Umbrales de categoría](https://support.garmin.com/en-CA/?faq=zdggRttcfT4PGwTbfifMY5)

Las calorías y el trabajo de una subida suman los resultados de sus segmentos.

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
Las frenadas, el rebufo y las ráfagas reducen la confianza de las estimaciones.
No se limita artificialmente la potencia máxima. Los cálculos de densidad
usan `1.225 (1 − 0.0000225577 h)^4.25588` en kg/m³ o la ecuación de
gas ideal `presión_pa / (287.05 × temperatura_K)` si se documentan ambas entradas.

En los modos **En pelotón** y **Rebufo frecuente**, la corrección media elegida
para la actividad multiplica el CdA base por `1 − reducción`. Solo se ajusta
la componente aerodinámica. La interfaz propone un 25 % para pelotón y un
40 % para rebufo frecuente al cambiar de modo. Son supuestos iniciales
editables que abarcan toda la actividad. La posición, las separaciones y
el viento pueden modificar el ahorro real de cada tramo.

[Blocken et al., estudio de pelotones](https://pure.tue.nl/ws/files/101844924/1_s2.0_S0167610518303751_main.pdf)
· [Spoelstra et al., medición en campo](https://doi.org/10.1016/j.jweia.2021.104797)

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
Si se aplica un ajuste por rebufo, se incluye una variación adicional de
±10 puntos porcentuales dentro del intervalo permitido de 0 a 95 %.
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
tienen curvas históricas separadas. Una nueva importación actualiza el FTP
si su mejor esfuerzo continuo de 20 min, multiplicado por el factor
configurado, supera el FTP vigente. Se prioriza la potencia medida y se usa
la estimada si falta un esfuerzo medido completo. Se exige un esfuerzo de
20 min antes de calcular desacoplamiento y solo se interpreta con cobertura suficiente y un coeficiente
de variación de potencia bajo. CP requiere al menos tres pruebas cercanas al
máximo entre 2 y 20 min, con duraciones suficientemente diferentes.

Las zonas de potencia usan límites configurables, inicialmente del 55, 75,
90, 105, 120 y 150 % del FTP.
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
