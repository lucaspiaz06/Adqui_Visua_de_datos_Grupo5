# Colaboración en Git · Grupo 5

Repositorio: https://github.com/lucaspiaz06/Adqui_Visua_de_datos_Grupo5

## Organización

El repositorio centraliza los cuatro bloques del proyecto, la documentación
de apoyo y las pruebas:

```text
bloque1/        tratamiento de los datasets (script y Excel resultantes)
bloque2/        análisis y presentación
bloque3/        cuadro de mando de Power BI
bloque4/        extracción vía API, análisis y dashboard (Streamlit + Plotly)
documentacion/  método y APIs, resultados y límites, colaboración
pruebas/        pruebas automáticas del Bloque 4
```

## Flujo de trabajo

- **`main`** contiene siempre una versión estable e integrada.
- Cada cambio se desarrolla en una **rama de trabajo** con el prefijo del bloque,
  por ejemplo `bloque4/extraccion-dashboard`, `bloque4/verificacion-geografia` o
  `bloque4/cobertura-v5`.
- Los **commits** describen un cambio concreto, por ejemplo «Añade las 16
  consultas OSM reales y pruebas de datos y caché».
- La integración en `main` se hace con un **merge** (o pull request) después de
  revisar el cambio y comprobar que el script y las pruebas funcionan
  (`python -m unittest discover -s pruebas`).
- La versión entregada se marca con una **etiqueta**.

Parte del código se ha desarrollado con ayuda de un asistente de programación. En
el historial, esos commits figuran con su propio nombre de autor.

## Ejecutar el proyecto desde el repositorio

```powershell
git clone https://github.com/lucaspiaz06/Adqui_Visua_de_datos_Grupo5
cd Adqui_Visua_de_datos_Grupo5
python -m pip install -r requirements.txt
python -m streamlit run bloque4/bloque4_grupo5.py
```

El `README.md` de la raíz explica cómo ejecutar los scripts de cada bloque.

## Seguridad

- `.env` y `.streamlit/secrets.toml` están excluidos en `.gitignore`.
- Ninguna respuesta guardada contiene la clave de la API.
