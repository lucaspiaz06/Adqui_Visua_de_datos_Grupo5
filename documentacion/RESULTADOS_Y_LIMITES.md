# Resultados y límites · Bloque 4 · Grupo 5

Carlos Montero y Lucas Piñon. Resultados de la extracción del 5 de diciembre de 2026.

## Nacimientos

Hay fecha confirmada para **129 de 1.248 convocados (10,3 %)**. Febrero reúne el
mayor recuento: 19 jugadores (14,7 % de los identificados). El primer trimestre
suma 39 casos (30,2 %) y el último 25 (19,4 %), una diferencia de 10,9 puntos
porcentuales a favor del primero.

En los casos identificados aparece una mayor representación del inicio del año.
La cobertura es baja y no aleatoria: se descargaron páginas y búsquedas
disponibles en el plan gratuito, no una muestra probabilística de convocados.
Bosnia y Herzegovina, Jordania, Arabia Saudí y Uzbekistán no tienen fechas
confirmadas en esta extracción. Brasil aporta diez casos, frente a selecciones
con uno o ninguno. Esa desigualdad impide generalizar la distribución al Mundial.
Tampoco prueba una relación causal entre fecha de nacimiento y éxito deportivo;
se necesitaría comparar con una población de referencia y controlar otros factores.

Los 1.119 casos pendientes permanecen vacíos. Los nombres parciales revisados
se unen mediante nombre, selección, club e ID; las coincidencias dudosas se
descartan aunque dejaran un gráfico con más datos.

## Ligas

Se clasifican **811 de 1.248 convocados (65,0 %)**: 346 pertenecen a las cinco
grandes ligas, 465 a otras y 437 siguen sin clasificar. De los 465 de otras ligas,
436 se deducen por país del club API y 29 tienen varios clubes homónimos del
catálogo que comparten esa categoría. No se confirma su división exacta.

| Liga | Convocados confirmados | Porcentaje sobre los 346 de las cinco ligas |
|---|---:|---:|
| Premier League | 142 | 41,0 % |
| Bundesliga | 77 | 22,3 % |
| LaLiga | 51 | 14,7 % |
| Ligue 1 | 45 | 13,0 % |
| Serie A | 31 | 9,0 % |

La Premier es la liga más representada **entre los casos confirmados**, con 65
jugadores más que la Bundesliga. La cobertura prioriza clubes con más convocados
y no es uniforme por liga: este orden no se presenta como el total definitivo.

Por selecciones, Alemania tiene sus 26 convocados clasificados: 19 juegan en la
Bundesliga, cinco en la Premier, uno en LaLiga y uno en otras ligas. En Países
Bajos se confirman 14 jugadores de la Premier de sus 26 convocados, con tres sin
clasificar. Qatar tiene 25 en otras ligas y uno pendiente. Estos ejemplos muestran
patrones de procedencia distintos y el dashboard permite revisar cada selección.

## Comparación histórica

| Mundial | Total convocados | Cinco ligas | Proporción |
|---|---:|---:|---:|
| 2018, enunciado | 736 | 385 | 52,3 % |
| 2022, enunciado | 831 | 417 | 50,2 % |
| 2026, mínimo confirmado | 1.248 | 346 | 27,7 % |
| 2026, máximo si todos los pendientes pertenecieran a esas ligas | 1.248 | 783 | 62,7 % |

La proporción de 2022 está dentro de las cotas de 2026. La información disponible
no permite establecer si la representación aumentó o disminuyó. El segmento
del gráfico expresa límites por datos pendientes, **no un intervalo de confianza**
ni una estimación central. Comparar proporciones evita confundir el aumento de
convocados con concentración en las ligas, pero no aísla un efecto causal de la
ampliación a 48 selecciones.

## Estadios

Nominatim/OSM permitió localizar **16 de 16 sedes**. El mapa suma **104 partidos
y 308 goles** desde los marcadores del Excel. El archivo de eventos solo contiene
306 eventos de gol: usarlo para ese total dejaría información sin representar.

El selector obtiene las rondas del Excel. El área representa partidos y el color
goles; las escalas se conservan para comparar una ronda con otra. La tabla bajo
el mapa muestra los valores exactos y las coordenadas obtenidas.

## Comprobaciones

- 16 pruebas funcionales superadas: identidades ambiguas, fechas sin imputar,
  paginación, errores API, caché sin credencial, cotas históricas y mapa.
- Correspondencias y resultados conservan ID y archivo fuente; los Excel
  oficiales se mantienen sin modificaciones.
- La extracción reproducida con la caché completa no hace nuevas peticiones.
- Interfaz comprobada con Streamlit AppTest: cinco gráficos, filtros de España,
  Qatar y Alemania, ronda final y selector de rondas vacío, sin excepciones.
  Las escalas de tamaño y color del mapa se conservan al filtrar; no se hacen
  peticiones a las APIs para abrir o filtrar el dashboard.
- Los bloques anteriores se centralizan como entregas históricas. Se ha
  comprobado la ejecución de Python; la actualización del PBIX/PBIT requiere
  Power BI Desktop y no se ha verificado aquí.

Las respuestas originales están en `bloque4/cache`, y las tablas para comprobar
estas cifras en `bloque4/resultados`.
