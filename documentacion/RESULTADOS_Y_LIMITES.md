# Resultados y límites · Bloque 4 · Grupo 5

Carlos Montero y Lucas Piñon. Datos de la extracción del 5 de diciembre de 2026.

Según el aviso del profesor (26/11/2026), es posible que no todos los datos estén
disponibles vía API con los planes gratuitos, y cada grupo debe valorar cuándo la
información es suficientemente representativa para extraer conclusiones. Por eso,
cada resultado va acompañado de su cobertura y de una valoración explícita de su
representatividad.

## 1. Fecha de nacimiento

Hay fecha confirmada por la API para **129 de 1.248 convocados (10,3 %)**.

| Trimestre | Observados | Esperados si el mes no influyera | % observado |
|---|---:|---:|---:|
| Enero-marzo | 39 | 31,9 | 30,2 % |
| Abril-junio | 35 | 32,1 | 27,1 % |
| Julio-septiembre | 30 | 32,5 | 23,3 % |
| Octubre-diciembre | 25 | 32,5 | 19,4 % |

Los esperados reparten los 129 casos en proporción a los días de cada trimestre.

**Resultado.** El orden es descendente, la dirección que predice el efecto de la
edad relativa. El primer trimestre reúne el 30,2 % (IC 95 % de Wilson: 23,0-38,6 %)
frente al 24,7 % esperado. Sin embargo, la diferencia **no es estadísticamente
significativa**:

- chi-cuadrado por trimestres: p = 0,29;
- primer semestre (74) frente a segundo (55): p = 0,08;
- mes a mes: p = 0,02. Esta irregularidad se debe a meses sueltos (febrero 19,
  junio 16, diciembre 5) y no sigue un patrón descendente. Con unos 11 jugadores
  por mes son esperables picos aislados.

**Representatividad: insuficiente para generalizar.**

- **Tamaño:** con 129 casos el intervalo del primer trimestre incluye el valor
  esperado sin efecto.
- **Composición:** la muestra no es aleatoria. Procede de las tres primeras páginas
  del catálogo global de perfiles (que declara 2.787 páginas), de búsquedas por
  apellido y de la primera página de las plantillas de Francia y Brasil.
  - Cubre 44 de las 48 selecciones; Bosnia y Herzegovina, Jordania, Arabia Saudí
    y Uzbekistán no tienen ninguna fecha.
  - Brasil, Países Bajos, Francia, Alemania y Argentina concentran el 31 % de los casos.
- **Sesgo hacia la élite:** el 49 % de los identificados juega en las cinco grandes
  ligas, frente a un mínimo del 28 % del conjunto de convocados.

**Conclusión.** En los casos disponibles se observa la dirección compatible con el
efecto de la edad relativa, pero sin evidencia estadística suficiente para
confirmarlo y con una muestra que no representa a todos los jugadores del Mundial.
Aunque fuera significativa, una distribución por meses no probaría que nacer a
principios de año cause más éxito deportivo: haría falta comparar con una
población de referencia, por ejemplo la de nacimientos del país.

## 2. Cinco grandes ligas

Se clasifican **811 de 1.248 convocados (65,0 %)**:

- 346 en las cinco grandes ligas, con participación del club en 2025/26 confirmada
  por la API;
- 465 en otras ligas;
- 437 sin clasificar.

De los 465 de otras ligas, 436 se deducen porque la API sitúa el club fuera de las
cinco asociaciones y 29 tienen varios clubes homónimos, todos fuera de ellas.

Los 437 sin clasificar no se asignan, pero se usan para acotar cada liga. Si la API
sitúa el club de un pendiente en Italia, ese jugador podría estar en la Serie A o
en una división inferior: no se cuenta como de la Serie A, pero amplía su máximo
posible.

| Liga | Confirmados | Pendientes con club de ese país | Máximo posible |
|---|---:|---:|---:|
| Premier League | 142 | 51 | 193 |
| Bundesliga | 77 | 33 | 110 |
| LaLiga | 51 | 37 | 88 |
| Ligue 1 | 45 | 34 | 79 |
| Serie A | 31 | 38 | 69 |

Otros 244 pendientes tienen un club que no se ha localizado en los catálogos de la
API, y no se conoce su país.

**Conclusiones.**

- La **Premier League es la liga más representada**, y es un resultado robusto: sus
  142 confirmados superan el máximo posible de cualquier otra liga (110).
- El **orden entre Bundesliga, LaLiga, Ligue 1 y Serie A no puede fijarse**, porque
  sus rangos se solapan. El orden de los confirmados refleja en parte qué clubes se
  han podido verificar: solo cuatro clubes de la Serie A tienen participación
  confirmada.
- Por selección, 8 de 48 tienen al menos la mitad de sus convocados confirmados en
  las cinco ligas: Alemania, Inglaterra, Francia, España, Países Bajos, Bélgica,
  Argentina y Portugal. Otras 9 no tienen ninguno confirmado, entre ellas Australia,
  Irán, Irak, Jordania, Nueva Zelanda y Qatar. Algunos ejemplos:
  - Alemania: 19 en la Bundesliga, 5 en la Premier, 1 en LaLiga y 1 en otra liga.
  - Países Bajos: 14 en la Premier.
  - Qatar: 25 en otras ligas.

La élite de clubes europeos se concentra en pocas selecciones.

## 3. ¿Ha cambiado la distribución con 48 selecciones?

| Mundial | Convocados | Cinco ligas | Proporción |
|---|---:|---:|---:|
| 2018 (enunciado) | 736 | 385 | 52,3 % |
| 2022 (enunciado) | 831 | 417 | 50,2 % |
| 2026, mínimo confirmado | 1.248 | 346 | 27,7 % |
| 2026, máximo con los clubes localizados | 1.248 | 539 | 43,2 % |
| 2026, máximo absoluto | 1.248 | 783 | 62,7 % |

- Aunque todos los pendientes con club en esos cinco países jugaran en la máxima
  categoría, 2026 quedaría en un 43,2 %, por debajo del 50,2 % de 2022.
- Para igualar 2022 tendrían que estar también en las cinco ligas al menos 88 de los
  244 jugadores cuyo club no se ha localizado (un 36 %).

**Conclusión.** Los datos apuntan a un **descenso del peso relativo de las cinco
ligas**, aunque la cobertura no permite cuantificarlo con precisión. Es coherente
con la ampliación: las cinco ligas tienen un número fijo de clubes y plazas, de
modo que pasar de 32 a 48 selecciones añade sobre todo jugadores de otras
competiciones.

El tramo de 2026 del gráfico es un **rango de cobertura**, no un intervalo de
confianza ni una estimación central. Una diferencia entre torneos tampoco aísla
por sí sola el efecto de la ampliación.

## 4. Estadios

Nominatim/OSM localizó **16 de 16 sedes**. El mapa suma **104 partidos y 308
goles** a partir de los marcadores del Excel de partidos. El archivo de eventos solo
recoge 306 goles, así que usarlo dejaría goles sin representar.

En las burbujas, el área representa los partidos y el color los goles. Las rondas se
extraen del propio Excel. Por defecto, la escala se ajusta a las rondas elegidas; un
interruptor la fija al torneo completo para comparar tamaños entre rondas.

## Comprobaciones realizadas

- **Reproducción:** los resultados se regeneran con `--exportar` desde la caché, sin
  peticiones nuevas.
- **Pruebas automáticas:** 18 pruebas superadas. Cubren identidades ambiguas, fechas
  sin imputar, paginación, errores de la API, caché sin credencial, rangos por liga,
  cotas históricas, contraste chi-cuadrado (comparado con SciPy) y mapa.
- **Interfaz:** probada con Streamlit AppTest, con filtros de selección y de rondas,
  incluido el selector vacío, sin excepciones. Los gráficos y el mapa se han
  revisado visualmente.
- **Emparejamientos más flexibles, descartados:**
  - Por apellido dentro de la misma selección: daba 31 parejas únicas, de las que 30
    eran personas distintas (por ejemplo, Arda Güler con Altan Güler).
  - Por nombre de club tolerante: emparejaba Club Nacional (Uruguay) con Nacional
    (Portugal).

  Se mantiene el criterio estricto, porque un dato erróneo es peor que un dato
  pendiente.

Las respuestas originales están en `cache` y las tablas que respaldan estas cifras
en `resultados`.
