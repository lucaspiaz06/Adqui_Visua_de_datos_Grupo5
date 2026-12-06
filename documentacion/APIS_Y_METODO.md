# APIs, procedencia y método · Bloque 4

Grupo 5 · Carlos Montero y Lucas Piñon. Extracción: 5 de diciembre de 2026.

## Enunciado y población

Se sigue la V5 de Moodle (páginas 4 y 11–15) y el aviso del profesor del 26/11/2026,
que admite `.py` o `.ipynb` y datos parciales con una valoración de su representatividad.
Se utilizan los Excel oficiales: 1.248 convocados, 48 selecciones y 104 partidos.
Los archivos originales se conservan sin cambios. No se eliminan convocados con
cero minutos ni los siete nombres recortados como `Mc`, que son filas distintas.

## API-Football

Base: `https://v3.football.api-sports.io/`. Método GET y autenticación mediante la
cabecera `x-apisports-key`. Nunca se añade la clave a una URL, CSV o respuesta
guardada. La cuenta propia solo se necesita para consultas nuevas.

| Recurso utilizado | Respuestas válidas incluidas | Uso |
|---|---:|---|
| `/players/profiles` | 31 | Fechas y nombres legales/apodos; páginas globales 1–3 y búsquedas por texto |
| `/players` | 2 | Fechas en plantillas históricas de Francia y Brasil, temporada 2024, primera página |
| `/teams` | 27 | 26 catálogos por país y catálogo de LaLiga 2024; identificadores de clubes |
| `/leagues?team=ID` | 39 | Temporadas de participación de cada club en las competiciones |
| `/teams/countries` | 1 | Nombres admitidos para los catálogos por país |

El plan exacto, con recurso y parámetros, está en `datos/consultas_api.csv`.
Cada respuesta JSON conserva fecha UTC, recurso, parámetros y respuesta original.
`resultados/auditoria_api.csv` enumera sus registros, página y páginas totales.
Las 100 respuestas son consultas distintas; los registros repetidos entre
respuestas no se cuentan como jugadores distintos.

Se comprobaron dos restricciones: las estadísticas de 2025 no estaban disponibles
con el plan gratuito y los perfiles no admitían páginas mayores que tres. La
primera consulta global de perfiles declara 2.787 páginas: **tener las tres
primeras no equivale a descargar todo el catálogo**. Varias búsquedas por texto
también tienen páginas pendientes. Se priorizaron búsquedas que podían aportar
varios nombres del Excel y catálogos con cientos de clubes por consulta; la
selección de consultas produce sesgo de cobertura y no una muestra aleatoria.

El programa comprueba errores en el campo `errors` incluso con HTTP 200. No
guarda respuestas rechazadas. Las peticiones se separan al menos 6,2 segundos;
el máximo local por ejecución es 90 y se ajusta a la cuota de la cuenta, cuyo
límite gratuito es 100 diarias. No contrata planes ni hace reintentos de cuota.
Las respuestas guardadas se leen antes de plantear consultas nuevas. Con la
caché completa, `--futbol`, `--exportar` y el dashboard funcionan sin clave.
La geografía de fondo de Plotly puede necesitar acceso a Internet.

### Correspondencias de personas

Se reparan codificaciones válidas, acentos, mayúsculas, puntuación y nombres
concatenados. Una coincidencia automática exige nombre completo normalizado,
un único ID y una única fecha. Las formas parciales requieren una equivalencia
revisada en `equivalencias_jugadores.csv`, identificada por nombre, selección y
club. Se documentan el nombre API y la fuente de identidad. Las fechas proceden
siempre de la respuesta API; no se rellenan desde una media o una página web.

Compartir palabras y nacionalidad no confirma identidad: `Borja Iglesias` no
puede asignarse a `Borja Valero Iglesias`, ni `Pedro Joao Neves` a Jota. Esas
correspondencias se han dejado pendientes. Si un mismo ID queda asignado a dos
filas, se anula la fecha de ambas hasta revisar la ambigüedad. No hay fechas
imputadas ni identificación por apellido solo.

Se probó un emparejamiento más flexible, por apellido e inicial dentro de la misma
selección. Daba 31 parejas únicas, pero 30 eran personas distintas (por ejemplo,
Arda Güler con Altan Güler, o Jordan Pickford con un Jordan Williams), así que se
descartó. Lo mismo ocurrió con un emparejamiento tolerante de nombres de club, que
confundía Club Nacional (Uruguay) con Nacional (Portugal).

Una fecha de nacimiento de una persona confirmada puede tomarse de un perfil o
de estadísticas antiguas: no cambia con la temporada. Su club antiguo **no** se
reutiliza como club del Mundial 2026.

### Correspondencias de clubes y ligas

Se parte del club indicado por el Excel. Se normalizan signos y abreviaturas
como FC/CF. Las variantes revisadas constan en `equivalencias_equipos.csv` como
club del Excel → ID del club en una respuesta API. No se usa similitud automática
para equiparar, por ejemplo, Newcastle Jets con Newcastle United.

Las cinco ligas tienen ID 140 (España), 39 (Inglaterra), 78 (Alemania), 135
(Italia) y 61 (Francia). La temporada de referencia es **2025/26**, identificada
por su año inicial 2025. `/leagues?team=ID` informa de temporadas en las que ese
equipo participa, y permite verificar la liga sin descargar estadísticas de
jugadores de una temporada no cubierta. Se comprobó el caso de Valladolid:
LaLiga en 2024 y Segunda en 2025; el catálogo de 2024 no demuestra pertenencia a
LaLiga en 2025/26.

Se distinguen tres niveles de evidencia:

1. Participación API del club en una de las cinco ligas en 2025/26: 346 convocados.
2. País API del club fuera de las cinco asociaciones: 436 casos se deducen como
   «Otras ligas». Se excluyen jurisdicciones transfronterizas como Gales, Mónaco,
   Andorra, San Marino, Liechtenstein, Guernsey y Jersey. En otros 29 casos hay
   varios clubes homónimos del catálogo, pero todos quedan fuera de las cinco:
   se clasifica la categoría, sin inventar un ID único. Esta inferencia depende
   de la cobertura del catálogo y no confirma la división exacta del club.
3. Sin evidencia suficiente: 437 filas permanecen «Sin clasificar».

Cada fila conserva `fuente_liga`, `metodo_liga`, país API e ID cuando es único.
Un club de un país de las cinco ligas no se supone de primera división. Los
catálogos históricos solo sirven para identificar clubes. Tampoco se utiliza la
liga de una selección nacional como si fuera la liga profesional de sus jugadores.

### Interpretación estadística

Los recuentos se refieren a convocados, coherentes con los totales históricos del
enunciado. Los porcentajes de meses usan las fechas conocidas como denominador;
la cobertura usa los 1.248 convocados.

**Nacimientos.** Si el mes no influyera, cada mes recibiría jugadores en proporción
a sus días (febrero con 28,25 por los bisiestos). La distribución observada se
compara con ese reparto mediante una prueba chi-cuadrado de bondad de ajuste por
meses, por trimestres y por semestres. El p-valor se calcula con la función gamma
incompleta, sin dependencias adicionales, y se ha comprobado con SciPy. Para la
proporción del primer trimestre se da un intervalo de Wilson al 95 %. La prueba por
trimestres es la que corresponde a la hipótesis del enunciado. La mensual detecta
cualquier irregularidad, también picos aleatorios.

**Representatividad.** La selección de perfiles y la disponibilidad de nombres
sesgan la muestra. Se cuantifica por tres vías:

- la cobertura por selección;
- la concentración en pocas selecciones;
- la proporción de jugadores de las cinco ligas en la muestra frente a la del total.

**Ligas.** Los pendientes no se asignan a ninguna categoría. Si la API sitúa su club
en Inglaterra (o Gales), España (o Andorra), Alemania, Italia (o San Marino) o
Francia (o Mónaco), amplían el máximo posible de esa liga, pero no su mínimo: el
club podría jugar en una división inferior. Así se obtiene un rango por liga.
Una liga solo se ordena por delante de otra cuando su mínimo supera el máximo de
la otra.

**Comparación histórica.** Se usan los valores del enunciado: 385/736 (2018) y
417/831 (2022). Para 2026 se dan tres cotas:

- mínimo confirmado: 346/1.248;
- máximo con los clubes localizados en la API: 539/1.248;
- máximo absoluto, que incluye los 244 convocados cuyo club no se ha localizado:
  783/1.248.

Además se calcula cuántos de esos 244 tendrían que jugar en las cinco ligas para
igualar 2022. Son cotas de cobertura, no intervalos de confianza. La ampliación a
48 selecciones no queda aislada de otras diferencias entre torneos.

La distribución por selección incluye las siete categorías: las cinco ligas,
otras y pendientes. Las selecciones se ordenan por el peso confirmado de las cinco
ligas. El porcentaje de cada barra se calcula sobre todos sus convocados.

Documentación oficial consultada:

- https://www.api-football.com/documentation-v3
- https://www.api-football.com/pricing
- https://www.api-football.com/news/post/how-to-get-all-data-from-a-league-with-api-football
- https://www.football-data.org/documentation/quickstart
- https://www.football-data.org/pricing

Se estudió football-data.org como alternativa; su tarifa reserva determinados
datos de plantillas a planes superiores. La extracción entregada usa API-Football.

## OpenStreetMap

La API v0.6 permite consultar objetos conocidos; no busca nombres. Para obtener
coordenadas desde un nombre se usa **Nominatim**, el buscador de OSM:

`GET https://nominatim.openstreetmap.org/search`

Parámetros: `q`, `format=jsonv2`, `limit=5`, `addressdetails=1` y `countrycodes`
cuando el Excel indica USA, MEX o CAN. Se utiliza nombre comercial entre
paréntesis cuando existe, ciudad y país. Se aceptan únicamente objetos de tipo
estadio; si hay varios candidatos distintos, el resultado queda pendiente.

La consulta es secuencial, con pausas de 1,1 segundos, User-Agent identificable y
caché persistente. Se conserva cada búsqueda, respuesta, fecha UTC, tipo e ID
OSM. Las 16 sedes se localizaron mediante consultas reales. No se fijaron
coordenadas manualmente. Para otro Excel se exige la columna `estadio`; ciudad
y país son opcionales, aunque ayudan a desambiguar.

El mapa cuenta partidos por `index_partido` y suma ambos marcadores. El archivo
de eventos oficial recoge 306 eventos de gol, frente a los 308 de los marcadores;
por eso los goles del mapa se calculan desde el Excel de partidos. Las tandas no
se añaden. El área de la burbuja representa partidos y el color representa goles,
Las rondas se extraen con `.unique()`. Por defecto la escala se ajusta a las rondas elegidas y un interruptor permite fijarla al torneo completo para comparar.

Documentación, política y atribución:

- https://wiki.openstreetmap.org/wiki/API_v0.6
- https://nominatim.org/release-docs/latest/api/Search/
- https://operations.osmfoundation.org/policies/nominatim/
- https://www.openstreetmap.org/copyright

Datos geográficos © OpenStreetMap contributors (ODbL).

## Aplicación del feedback de Jorge

- Comentarios que explican consultas, agrupaciones, claves y decisiones.
- Selectores extraídos de los datos; selección nacional única en su análisis.
- Títulos, leyendas y unidades comprensibles sin conocer las tablas.
- Etiquetas numéricas en barras; cantidades y porcentajes con denominador explícito.
- Colores consistentes para las ligas; escala del mapa ajustable o fija al filtrar.
- Nulos separados de ceros y de la categoría «Otras ligas».
- Conclusiones numéricas sobre los datos representados, con contraste estadístico y valoración de representatividad.
