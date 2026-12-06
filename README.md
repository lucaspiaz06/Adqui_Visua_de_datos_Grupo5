# Proyecto colaborativo · Adquisición y Visualización de Datos

Grupo 5 · Carlos Montero y Lucas Piñon · IMAT, ICAI · Curso 2026/27

## Instalación

```powershell
python -m pip install -r requirements.txt
```

## Bloques

| Bloque | Contenido | Cómo ejecutarlo |
|---|---|---|
| 1 | Limpieza de los datasets | `cd bloque1/Proyecto` y `python bloque1.py` |
| 2 | Análisis y presentación | `python -m streamlit run bloque2/bloque2.py` |
| 3 | Cuadro de mando | Abrir `bloque3/Mundial_Grupo5.pbix` en Power BI |
| 4 | APIs y dashboard | `python -m streamlit run bloque4/bloque4_grupo5.py` |

Para regenerar los datos del Bloque 3 desde la plantilla: abrir `bloque3/Mundial_Grupo5_Dataset.pbit`
e indicar en `CarpetaDatos` la ruta absoluta de `bloque4/datos`.

## Bloque 4

El dashboard abre sin clave de API: las respuestas de API-Football y OpenStreetMap están
guardadas en `bloque4/cache`. Otros comandos útiles:

```powershell
python bloque4/bloque4_grupo5.py --exportar                                    # tablas y conclusiones
python bloque4/bloque4_grupo5.py --estadios bloque4/datos/partidosWC26.xlsx    # coordenadas (OSM)
python bloque4/bloque4_grupo5.py --futbol                                      # consultas a API-Football
```

Para hacer consultas nuevas a API-Football, primero ejecutar `--configurar-clave`.

**Conclusiones** (detalle en [Resultados y límites](documentacion/RESULTADOS_Y_LIMITES.md)):

- **Nacimientos:** el primer trimestre (30,2 %) supera al último (19,4 %), pero la diferencia
  no es significativa (p = 0,29). Además, la muestra (129 fechas) no es representativa.
- **Ligas:** la Premier League es la más representada. El orden del resto no puede fijarse
  con los datos disponibles.
- **Ampliación a 48 selecciones:** las cinco ligas pasan del 50,2 % de los convocados en 2022
  a un máximo del 43,2 % en 2026 con los clubes localizados en la API, lo que apunta a un descenso.

## Documentación y pruebas

- [APIs y método](documentacion/APIS_Y_METODO.md) explica las consultas, los emparejamientos
  y los contrastes.
- [Colaboración](documentacion/COLABORACION.md) describe las ramas y la integración.
- Las pruebas automáticas se ejecutan con `python -m unittest discover -s pruebas`.
