# APIs, procedencia y método · Bloque 4

## Requisitos verificados

Fuente: enunciado v5 descargado de Moodle el 5 de diciembre de 2026, páginas 4 y
11–15. El cierre de Moodle está ampliado al **10 de diciembre de 2026, 23:59**.
Se pide un script ejecutable y el enlace del repositorio compartido, con ramas,
commits, integración y documentación del proyecto completo.
El aviso de Jorge admite `.py` o `.ipynb` y resultados parciales: se debe valorar
su representatividad. No es necesario inventar ni completar el 100 % de registros.

## Fútbol

- Base: `https://v3.football.api-sports.io/`.
- Autenticación: cabecera `x-apisports-key`, nunca en una URL ni en Git.
- `GET /players/profiles?page=...`: perfiles y fechas sin filtro de temporada,
  hasta 250 perfiles por página. Reduce consultas frente a pedir cada jugador.
- `GET /players?league=...&season=...&page=...`: datos personales y estadísticas.
  Se lee `paging.total`; no se toma solo la primera página. Por defecto se limita
  a tres páginas por consulta, restricción publicada para el plan gratuito.
  El JSON de estado distingue extracción completa y páginas pendientes.
- `GET /teams?league=...&season=...`: nombres e identificadores de los clubes.
- Mundial: identificador de liga 1. Ligas: 140 (España), 39 (Inglaterra),
  78 (Alemania), 135 (Italia), 61 (Francia).
- Un error dentro de `errors` invalida la respuesta aunque HTTP sea 200.
- Caché JSON con fecha de extracción, recurso y parámetros. No contiene la clave.
- Hasta 90 consultas nuevas por ejecución, separadas por al menos 6,2 segundos.
  El plan gratuito impone 100 por día y puede incluir otros límites. Las cuotas
  se comparten con las consultas que se hagan desde el panel del proveedor.
- Una competición no cubierta no cancela las respuestas válidas de las demás.
  Al alcanzar cuota se conserva lo obtenido y se generan resultados parciales.
- Con la cuota restante se buscan apellidos de jugadores pendientes, alternando
  selecciones con orden reproducible. Una búsqueda puede devolver varios perfiles.
  El apellido no basta para asignar fechas: la unión exige identidad contrastada.

Para extraer sin compartir la clave, `--preparar-datos` solicita la credencial
localmente y genera un ZIP de respuestas JSON y tablas CSV. Su lista de archivos
admitidos excluye `.env`; se comprueba que la clave no aparece en los contenidos.

Documentación oficial:

- https://www.api-football.com/documentation-v3
- https://www.api-football.com/pricing
- https://www.api-football.com/news/post/how-to-get-all-data-from-a-league-with-api-football
- https://www.football-data.org/documentation/quickstart
- https://www.football-data.org/pricing

**Disponibilidad temporal:** el tutorial oficial, consultado el 5 de diciembre,
indica acceso gratuito a los años `año actual - 4` hasta `año actual - 2`, que
en 2026 son 2022, 2023 y 2024. No se ha comprobado una extracción autenticada
de 2026 y 2025. No debe afirmarse que el registro gratuito resuelve esa limitación.
Los perfiles sin temporada se utilizan para fechas. Una fecha contrastada en un
perfil de una temporada anterior sigue siendo válida para la misma persona,
pero su antiguo club o liga no se reutiliza como clasificación de 2026.

### Correspondencias de jugadores y clubes

Se normalizan mayúsculas, acentos, signos y espacios. Un nombre solo se acepta
cuando identifica a un único ID API con una única fecha. Las estadísticas de
la selección no se interpretan como la liga del club. Los cambios de club no
deben duplicar a un jugador al contar convocados.

El Excel oficial contiene nombres incompletos, por ejemplo varias filas llamadas
`Mc`, que corresponden a clubes diferentes. No se eliminan por nombre ni se les
asigna automáticamente la misma fecha. Para confirmar identidades manualmente,
puede utilizarse `equivalencias_jugadores.csv`, con las columnas:

```text
nombre_jugador,seleccion_nacional,club_jugador,id_api
```

La clasificación por liga utiliza estadísticas del club o el catálogo de clubes
de la API. Cuando una correspondencia requiera revisión, se puede documentar en
`equivalencias_clubes.csv`:

```text
club_jugador,liga,fuente_api
```

La liga debe coincidir con una de las cinco etiquetas del script o con
`Otras ligas`. `fuente_api` identifica la consulta real contrastada. Un club no
encontrado se mantiene como `Sin clasificar`; no se presume que pertenece a otra
liga, pues podría tratarse de una variante de escritura.

### Fechas de nacimiento

La población de referencia son todos los convocados del Excel, incluidos quienes
tienen cero minutos. No se imputan fechas. Se cuentan meses en su orden natural
y se comparan primer y último trimestre, indicando cobertura y denominador.
Una mayor representación de un mes no demuestra por sí sola que nacer en ese
mes provoque éxito deportivo; faltan población de comparación y controles.
Las primeras páginas de la API no constituyen una muestra aleatoria. Se publica
la cobertura por selección y no se extrapola a los ausentes; una muestra grande
puede seguir sesgada. No hay un porcentaje de cobertura que por sí solo garantice
representatividad.

### Cinco grandes ligas

Se cuentan jugadores una vez y se muestran cantidades y distribución porcentual
por selección. Los valores históricos del enunciado son 385/736 (2018) y 417/831
(2022). Se comparan proporciones sobre convocados para evitar confundir el
aumento de plazas con una mayor concentración en las grandes ligas.
Con clasificaciones pendientes se muestra un intervalo posible para 2026,
sin presentar el límite inferior como porcentaje final. No se atribuye
causalmente una diferencia a la ampliación a 48 selecciones.
El gráfico histórico muestra un intervalo de posibilidades para 2026. Si todo el
intervalo queda por debajo o por encima del valor de 2022, la dirección del cambio
es robusta a los datos que faltan; si lo contiene, la dirección queda indeterminada.

## OpenStreetMap

La API v0.6 permite consultar objetos conocidos; no es un buscador de nombres.
Para geocodificar se utiliza **Nominatim**, el servicio de búsqueda de OSM.

- `GET https://nominatim.openstreetmap.org/search`.
- Parámetros: `q`, `format=jsonv2`, `limit=5`, `addressdetails=1` y `countrycodes`.
- Se utiliza el nombre comercial entre paréntesis, la ciudad y el país del Excel.
- Se aceptan únicamente resultados de tipo estadio. Una búsqueda ambigua queda
  pendiente; no se selecciona una ciudad ni un edificio homónimo arbitrariamente.
- Una conexión secuencial, al menos 1,1 segundos entre peticiones, identificador
  de aplicación en User-Agent y caché persistente. No ejecutar varios procesos
  de geocodificación simultáneamente.
- Cada resultado conserva tipo e ID de OSM, nombre completo y coordenadas.

**Política de uso, que debe respetarse al ejecutar el script:**
https://operations.osmfoundation.org/policies/nominatim/

Límite máximo de una consulta por segundo, aplicación identificada, resultados
cacheados y atribución visible. El script aplica una pausa de 1,1 segundos.
La extracción incluida realizó 16 búsquedas reales y localizó las 16 sedes.

Documentación y atribución:

- https://nominatim.org/release-docs/latest/api/Search/
- https://wiki.openstreetmap.org/wiki/API_v0.6
- https://www.openstreetmap.org/copyright

Los goles se calculan sumando los dos marcadores de cada partido. El fichero de
eventos oficial contiene menos registros de gol que los marcadores y, por eso,
no se utiliza para agregar goles por estadio. Las tandas no se suman al marcador.

## Aplicación del feedback de Jorge

- Comentarios que explican consultas, agrupaciones, claves y decisiones.
- Rondas obtenidas con `unique()` del Excel, sin depender de un idioma fijo.
- Títulos, leyendas y unidades comprensibles sin conocer las tablas.
- Conteos y porcentajes identificados, sin mezclar denominadores.
- Área de burbuja para partidos y color para goles, con escalas estables al filtrar.
- Indicadores de cobertura: los datos pendientes no pasan a ser ceros reales.
- Conclusiones numéricas sobre los datos representados, con límites concretos.
