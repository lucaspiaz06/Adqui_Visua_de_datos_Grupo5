# Proyecto colaborativo · Adquisición y Visualización de Datos

Grupo 5 · Carlos Montero y Lucas Piñon · IMAT, ICAI · Curso 2026/27.

Repositorio privado: https://github.com/lucaspiaz06/Adqui_Visua_de_datos_Grupo5

## Bloque 4 · Enunciado V5

El script consulta API-Football y OpenStreetMap, procesa los Excel oficiales y
genera los gráficos de nacimientos, ligas y estadios. Las respuestas reales están
incluidas: **abrir el dashboard no requiere una clave de API-Football**. El mapa
base de Plotly puede necesitar conexión a Internet.

La extracción del 5 de diciembre de 2026 contiene 100 respuestas válidas de
API-Football y 16 búsquedas de estadios en Nominatim/OSM. La cobertura es parcial,
conforme a la V5 y al aviso de Jorge:

| Información | Disponible | Población de referencia |
|---|---:|---:|
| Fechas de nacimiento | 129 (10,3 %) | 1.248 convocados |
| Clasificación de liga | 811 (65,0 %) | 1.248 convocados |
| Estadios localizados | 16 (100 %) | 16 estadios |
| Partidos en el mapa | 104 | 104 partidos |

Las fechas sin identificar se conservan vacías. Hay 437 jugadores sin clasificar
por liga, separados de los 465 de «Otras ligas». Esta última categoría incluye
deducciones a partir del país del club API, con excepciones transfronterizas;
el método de cada fila queda registrado. La muestra de nacimientos es pequeña y
no aleatoria: las conclusiones describen los casos identificados y no se
generalizan a todos los participantes. Véase
[Resultados y límites](documentacion/RESULTADOS_Y_LIMITES.md).

## Instalación y ejecución

Abrir un terminal en la raíz del proyecto. Se recomienda Python 3.11 o superior.

```powershell
python -m pip install -r requirements.txt
python -m streamlit run bloque4/bloque4.py
```

Streamlit abre una aplicación en el navegador; el terminal debe permanecer
abierto. El comando usa el módulo instalado en ese mismo intérprete de Python.
Todas las rutas de datos se resuelven desde la ubicación del script.

Regenerar las tablas y conclusiones a partir de las respuestas incluidas:

```powershell
python bloque4/bloque4.py --exportar
```

Reproducir el plan de consultas de fútbol:

```powershell
python bloque4/bloque4.py --futbol
```

Se leen `bloque4/datos/consultas_api.csv` y los JSON guardados. Si ya están las
100 respuestas, este comando no usa la red ni pide clave. Para descargar
respuestas que falten, configurar una clave propia mediante entrada oculta:

```powershell
python bloque4/bloque4.py --configurar-clave
python bloque4/bloque4.py --futbol --max-consultas 90
```

La clave se guarda en `bloque4/.env`, excluido de Git y de la entrega. También se
admite la variable de entorno `API_FOOTBALL_KEY`. El presupuesto local se ajusta
a la cuota disponible de la cuenta. No se debe borrar la caché incluida para
abrir la aplicación. La extracción del plan puede necesitar más de una ejecución
si el límite local es inferior a las respuestas pendientes.

El plan gratuito rechazó estadísticas de temporadas recientes y páginas mayores
que tres. Se utilizaron perfiles, catálogos de clubes y metadatos de participación
por temporada disponibles. No se sustituyeron ligas de 2025/26 por estadísticas
de años anteriores. El método y los recursos están en
[APIs y método](documentacion/APIS_Y_METODO.md).

Extraer coordenadas desde el Excel de partidos, reutilizando la caché:

```powershell
python bloque4/bloque4.py --estadios bloque4/datos/partidosWC26.xlsx
```

También se admite otro Excel con una columna `estadio`, y opcionalmente
`ciudad_partido` y `pais_partido`. Los estadios nuevos requieren Internet. El
servicio Nominatim se consulta secuencialmente y con pausas de 1,1 segundos.

## Organización

- `bloque1/Proyecto`: entrega histórica del primer bloque y sus datos.
- `bloque2`: script adaptado a los Excel oficiales y presentación entregada.
- `bloque3`: PBIX entregado y plantilla PBIT con carpeta de datos parametrizada.
- `bloque4/bloque4.py`: único script del bloque 4, separado en funciones y secciones.
- `bloque4/datos`: Excel oficiales y correspondencias revisadas de nombres e IDs.
- `bloque4/cache`: respuestas originales, fechas, parámetros y referencias OSM.
- `bloque4/resultados`: tablas, cobertura por selección, auditoría y conclusiones.
- `documentacion`: V5, feedback de Jorge, método y colaboración.
- `pruebas`: comprobaciones funcionales; los ejemplos sintéticos son solo pruebas.

## Bloques anteriores

Bloque 1: ejecutar desde su propia carpeta para conservar sus rutas originales:

```powershell
cd bloque1/Proyecto
python bloque1.py
```

Se conserva como entrega histórica, con las limitaciones señaladas en el feedback.
Los bloques 2 y 4 usan los Excel oficiales de Moodle sin sobrescribirlos con sus
resultados. Bloque 2, desde la raíz del repositorio:

```powershell
python -m streamlit run bloque2/bloque2.py
```

Bloque 3: abrir `bloque3/Mundial_Grupo5_Dataset.pbit` en Power BI Desktop e
introducir en `CarpetaDatos` la ruta absoluta de `bloque4/datos`, sin comillas.
Cargar y guardar como `.pbix`. Se conserva el PBIX entregado como referencia;
su actualización no se ha probado en Power BI Desktop en este entorno.

## Verificación y entrega

```powershell
python -m unittest discover -s pruebas -v
```

Se han comprobado las uniones de identidades, caché sin clave, cobertura parcial,
paginación, límites históricos y agregación geográfica. Las cifras del mapa se
calculan desde los marcadores: **104 partidos y 308 goles**, sin sumar tandas.

La V5 pide un ZIP con un `.py` o `.ipynb` y el enlace del repositorio; el cierre
es el **10 de diciembre de 2026 a las 23:59**. El ZIP preparado incluye los datos
y respuestas necesarios para reproducir los resultados, sin credenciales.

El requisito de colaboración exige aportaciones reales de los dos integrantes.
Las ramas y merges de esta preparación existen, pero los commits de asistencia
no prueban trabajo personal de Carlos y Lucas. Carlos tiene una invitación
pendiente y el profesor necesita acceso al repositorio privado. Los pasos están
en [Colaboración y entrega](documentacion/COLABORACION.md).
