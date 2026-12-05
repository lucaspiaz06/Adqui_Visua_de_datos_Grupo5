# Proyecto colaborativo · Adquisición y Visualización de Datos

Grupo 5 · Carlos Montero y Lucas Piñon · IMAT, ICAI · Curso 2026/27.

## Estado de esta preparación

La parte geográfica del bloque 4 está extraída de OpenStreetMap: **16 de 16
estadios**, con las respuestas JSON originales y sus identificadores OSM.
El mapa y su selector de rondas usan los **104 partidos y 308 goles** del Excel
oficial. El tamaño representa partidos y el color representa goles; las dos
escalas se mantienen al filtrar.

**Pendiente:** consultas autenticadas de fútbol, fechas de nacimiento y ligas
contrastadas, conclusiones de esos dos análisis y publicación del repositorio
privado compartido. Esta preparación no debe presentarse como una entrega final
completa. No se incluyen fechas, clasificaciones de liga ni conclusiones inventadas.

## Organización

- `bloque1/Proyecto`: copia de la entrega inicial de Moodle, con sus datos.
- `bloque2`: script adaptado a los Excel oficiales y presentación original.
- `bloque3`: PBIX entregado y plantilla PBIT adaptada a los Excel oficiales.
- `bloque4/bloque4.py`: extracción de APIs, tratamiento y dashboard.
- `bloque4/datos`: Excel oficiales descargados de Moodle el 5 de diciembre.
- `bloque4/cache`: respuestas de consultas reales, con fecha y parámetros.
- `bloque4/resultados`: coordenadas extraídas; los demás resultados se generan
  cuando se complete la extracción de fútbol.
- `documentacion`: enunciado v5, feedback revisado y explicación del método.

## Instalación

Desde la carpeta del proyecto:

```powershell
python -m pip install -r requirements.txt
```

## Bloque 4

Abrir el dashboard (el mapa funciona con las coordenadas ya incluidas):

```powershell
python -m streamlit run bloque4/bloque4.py
```

Reproducir la extracción geográfica, reutilizando la caché guardada:

```powershell
cd bloque4
python bloque4.py --estadios datos/partidosWC26.xlsx
```

También se admite otro Excel con una columna `estadio`, y opcionalmente
`ciudad_partido` y `pais_partido`. El programa busca el nombre del estadio en OSM.

Para el fútbol, copiar `.env.example` como `.env` dentro de `bloque4` y completar
`API_FOOTBALL_KEY` **solo en el equipo local**. Nunca subir `.env` al repositorio.

```powershell
python bloque4.py --futbol --max-consultas 90
```

El programa consulta el Mundial 2026 y las ligas europeas de la temporada que
empieza en 2025. En API-Football las temporadas se identifican por el año inicial.
Las consultas se guardan por recurso y parámetros: si se interrumpe el proceso,
al continuar no se vuelven a descargar las páginas completadas. El límite local
es por ejecución y no sustituye la cuota real que imponga el proveedor.

**Limitación comprobada en la documentación del proveedor:** el plan gratuito
de API-Football en 2026 permite temporadas 2022–2024. Las consultas de estadísticas
de 2025/2026 pueden ser rechazadas. La cuenta gratuita, por sí sola, no garantiza
acceso a estos años. No se contrata ningún plan desde este proyecto ni se cambian
los años de análisis silenciosamente. Antes de finalizar, hay que confirmar
acceso a las temporadas requeridas o acordar con el profesor una alternativa.

La alternativa football-data.org permite consultas con token, pero su tarifa
actual reserva los datos de plantillas de jugadores para niveles superiores.
La documentación y los enlaces oficiales están en `documentacion/APIS_Y_METODO.md`.

## Bloques anteriores

Bloque 1: ejecutar desde su propia carpeta para conservar sus rutas originales:

```powershell
cd bloque1/Proyecto
python bloque1.py
```

Se conserva como entrega histórica: sus criterios de limpieza tienen las
limitaciones que Jorge señala en su feedback. Para los bloques 2 y 4 se utilizan
los Excel oficiales de Moodle, sin sobrescribirlos con resultados anteriores.

Bloque 2, desde la raíz:

```powershell
python -m streamlit run bloque2/bloque2.py
```

Bloque 3: abrir la plantilla de Power BI y proporcionar en `CarpetaDatos` la ruta
absoluta de `bloque4/datos`, sin comillas. Cargar y guardar como `.pbix`.
Se conserva el PBIX entregado como referencia; no se ha probado su actualización
en Power BI Desktop en este entorno.

## Comprobaciones y colaboración

```powershell
python -m unittest discover -s pruebas -v
```

La comprobación de la interfaz requiere además ejecutar el dashboard. Las
pruebas usan ejemplos pequeños identificados como sintéticos únicamente para
verificar funciones; esos ejemplos no se incluyen en el análisis del Mundial.

Para terminar el requisito de Git, ambos integrantes deben contribuir mediante
sus propias cuentas, ramas y commits. No se atribuyen commits ni revisiones a
Carlos o Lucas que no hayan realizado. Véase `documentacion/COLABORACION.md`.
