"""Adquisición y Visualización de Datos. Bloque 4. Grupo 5.
Carlos Montero y Lucas Piñon.

Dashboard: python -m streamlit run bloque4.py
Extracción geográfica: python bloque4.py --estadios datos/partidosWC26.xlsx
Extracción de fútbol: python bloque4.py --futbol

Las consultas se guardan en JSON para no repetirlas. La clave API_FOOTBALL_KEY
se obtiene del entorno o del archivo .env, que nunca debe subirse a Git.
Documentación y límites: véase ../documentacion/APIS_Y_METODO.md.
"""

import argparse
import hashlib
import json
import os
import re
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import plotly.express as px
import requests

BASE = Path(__file__).resolve().parent
LIGAS = {140: "España · LaLiga", 39: "Inglaterra · Premier League",
         78: "Alemania · Bundesliga", 135: "Italia · Serie A", 61: "Francia · Ligue 1"}
MESES = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio",
         "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre"]
COLORES = ["#126782", "#219EBC", "#E9A43B", "#925EAD", "#49966C", "#949DA6", "#CBD1D5"]
SIN_CLASIFICAR = "Sin clasificar"
OTRAS = "Otras ligas"
UA = "ADyV-Grupo5-Mundial2026/1.0 (academic stadium geocoding)"


def normalizar(texto):
    """Homogeneiza acentos, signos y espacios; no aproxima nombres distintos."""
    texto = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", texto.lower())).strip()


def clave_club(texto):
    # FC, CF, etc. no distinguen al club. El resto del nombre se conserva.
    return " ".join(p for p in normalizar(texto).split()
                    if p not in {"fc", "cf", "ac", "sc", "afc", "cd", "fk", "sk"})


def guardar_json(ruta, contenido):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(contenido, ensure_ascii=False, indent=2), encoding="utf-8")


def leer_json(ruta, defecto):
    return json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else defecto


def leer_excel(ruta, requeridas):
    tabla = pd.read_excel(ruta)
    tabla.columns = tabla.columns.str.strip()
    faltan = set(requeridas) - set(tabla.columns)
    if faltan:
        raise ValueError(f"En {ruta.name} faltan columnas: {', '.join(sorted(faltan))}.")
    for columna in tabla.select_dtypes(include=["object", "string"]).columns:
        tabla[columna] = tabla[columna].str.strip()
    return tabla


def datos_mundial(carpeta):
    """Se usan las plantillas completas, incluidos los convocados con cero minutos."""
    ruta = carpeta / "jugadoresWC26.xlsx"
    if not ruta.exists():
        ruta = carpeta / "jugadoresWC2026.xlsx"
    jugadores = leer_excel(ruta, ["nombre_jugador", "seleccion_nacional", "club_jugador"])
    partidos = leer_excel(carpeta / "partidosWC26.xlsx", ["index_partido", "ronda", "estadio",
                         "marcador_local", "marcador_visitante", "ciudad_partido", "pais_partido"])
    if partidos["index_partido"].isna().any() or partidos["index_partido"].duplicated().any():
        raise ValueError("Los identificadores de partidos deben ser únicos y no nulos.")
    # El Excel oficial contiene varios nombres recortados como "Mc". Son
    # personas distintas (clubes diferentes): no se eliminan por nombre.
    if jugadores.duplicated().any():
        raise ValueError("Hay filas de jugadores exactamente duplicadas.")
    for c in ["marcador_local", "marcador_visitante"]:
        partidos[c] = pd.to_numeric(partidos[c], errors="raise")
        if partidos[c].isna().any() or (partidos[c] < 0).any():
            raise ValueError("Hay marcadores vacíos o negativos.")
    return jugadores, partidos


# 1. CONSULTAS A API-FOOTBALL
def obtener_clave():
    """Lee una credencial sin mostrarla ni guardarla en respuestas o resultados."""
    clave = os.environ.get("API_FOOTBALL_KEY", "").strip()
    ruta = BASE / ".env"
    if not clave and ruta.exists():
        for linea in ruta.read_text(encoding="utf-8").splitlines():
            if linea.startswith("API_FOOTBALL_KEY="):
                clave = linea.split("=", 1)[1].strip().strip('"').strip("'")
    return clave


class ClienteFootball:
    """GET con caché persistente, espera entre llamadas y límite por ejecución."""

    def __init__(self, clave, cache, max_consultas=90):
        self.clave, self.cache = clave, cache
        self.max_consultas = max_consultas
        self.consultas = 0
        self.ultima = 0.0
        self.sesion = requests.Session()

    def consultar(self, recurso, parametros):
        identificador = json.dumps([recurso, parametros], sort_keys=True)
        nombre = hashlib.sha256(identificador.encode()).hexdigest() + ".json"
        ruta = self.cache / nombre
        if ruta.exists():
            return leer_json(ruta, {})["datos"]
        if not self.clave:
            raise ValueError("Falta API_FOOTBALL_KEY en el entorno o en bloque4/.env.")
        if self.consultas >= self.max_consultas:
            raise RuntimeError("Límite de esta ejecución alcanzado. Se conserva la caché; continúa cuando se renueve la cuota.")
        # El plan gratuito limita también las peticiones por minuto.
        time.sleep(max(0, 6.2 - (time.monotonic() - self.ultima)))
        respuesta = self.sesion.get("https://v3.football.api-sports.io/" + recurso,
                                    params=parametros, headers={"x-apisports-key": self.clave}, timeout=40)
        self.consultas += 1
        self.ultima = time.monotonic()
        if respuesta.status_code in [401, 403, 429]:
            raise RuntimeError(f"API-Football: HTTP {respuesta.status_code}. Revisa la clave, el plan o la cuota.")
        respuesta.raise_for_status()
        datos = respuesta.json()
        # La API puede devolver HTTP 200 y un error de cuota/temporada en 'errors'.
        if datos.get("errors"):
            raise RuntimeError("API-Football ha rechazado la consulta: "
                               + json.dumps(datos["errors"], ensure_ascii=False))
        guardar_json(ruta, {"fecha_utc": datetime.now(timezone.utc).isoformat(),
                           "recurso": recurso, "parametros": parametros, "datos": datos})
        return datos

    def paginas(self, recurso, parametros):
        pagina = 1
        while True:
            datos = self.consultar(recurso, dict(parametros, page=pagina))
            yield from datos.get("response", [])
            if pagina >= int(datos.get("paging", {}).get("total", 1)):
                break
            pagina += 1


def descargar_futbol(cache, temporada_mundial, temporada_ligas, max_consultas):
    """Recorre páginas completas; no hace una petición por cada futbolista.

    Se consulta primero el Mundial (liga API 1) y después las cinco ligas.
    Si una temporada no está incluida en el plan, se detiene: NO se sustituye
    silenciosamente 2026 por 2024. Las páginas previas quedan guardadas.
    """
    api = ClienteFootball(obtener_clave(), cache, max_consultas)
    for liga, temporada in [(1, temporada_mundial)] + [(i, temporada_ligas) for i in LIGAS]:
        metadatos = api.consultar("leagues", {"id": liga, "season": temporada})
        if not metadatos.get("response"):
            raise ValueError(f"No hay cobertura para liga {liga}, temporada {temporada}.")
        for _ in api.paginas("players", {"league": liga, "season": temporada}):
            pass
        # Catálogo de clubes: servirá para revisar las correspondencias de nombres.
        if liga in LIGAS:
            api.consultar("teams", {"league": liga, "season": temporada})
    print(f"Extracción terminada. Consultas nuevas: {api.consultas}. Las ya guardadas no se repiten.")


def catalogo_api(cache, temporada_mundial, temporada_ligas):
    """Lee únicamente respuestas reales guardadas para las temporadas pedidas."""
    personas, clubes = [], []
    for ruta in sorted(cache.glob("*.json")):
        registro = leer_json(ruta, {})
        recurso, parametros = registro.get("recurso"), registro.get("parametros", {})
        liga, temporada = parametros.get("league"), parametros.get("season")
        if not ((liga == 1 and temporada == temporada_mundial)
                or (liga in LIGAS and temporada == temporada_ligas)):
            continue
        for fila in registro.get("datos", {}).get("response", []):
            if recurso == "teams":
                equipo = fila["team"]
                clubes.append({"id_club": equipo["id"], "club_api": equipo["name"],
                               "liga": LIGAS[liga], "clave_club": clave_club(equipo["name"])})
            if recurso == "players":
                p = fila["player"]
                nombres = {p.get("name", ""), " ".join(filter(None, [p.get("firstname"), p.get("lastname")]))}
                estadisticas = fila.get("statistics", [])
                for nombre in nombres - {""}:
                    for estadistica in estadisticas or [{}]:
                        personas.append({"id_api": p["id"], "nombre_api": nombre,
                            "clave_nombre": normalizar(nombre),
                            "fecha_nacimiento": (p.get("birth") or {}).get("date"),
                            "club_api": estadistica.get("team", {}).get("name", ""),
                            "id_club": estadistica.get("team", {}).get("id"),
                            "liga_api": estadistica.get("league", {}).get("id"),
                            "consulta_liga": liga})
    return pd.DataFrame(personas, columns=["id_api", "nombre_api", "clave_nombre", "fecha_nacimiento",
        "club_api", "id_club", "liga_api", "consulta_liga"]), pd.DataFrame(clubes,
        columns=["id_club", "club_api", "liga", "clave_club"]).drop_duplicates()


def enriquecer(jugadores, personas, clubes, carpeta):
    """Une nombres normalizados solo si identifican a una única persona.

    Los homónimos y nombres sin correspondencia quedan pendientes; no se usa
    coincidencia aproximada para asignar fechas. equivalencias_jugadores.csv
    permite confirmar nombre+selección+club -> ID API tras revisión manual.
    """
    equivalencias = carpeta / "equivalencias_jugadores.csv"
    confirmadas = pd.read_csv(equivalencias) if equivalencias.exists() else pd.DataFrame()
    resultados = []
    por_nombre = {k: g for k, g in personas.groupby("clave_nombre")}
    for fila in jugadores.to_dict("records"):
        candidatos = por_nombre.get(normalizar(fila["nombre_jugador"]), personas.iloc[:0])
        if not confirmadas.empty:
            manual = confirmadas[(confirmadas["nombre_jugador"] == fila["nombre_jugador"])
                & (confirmadas["seleccion_nacional"] == fila["seleccion_nacional"])
                & (confirmadas["club_jugador"] == fila["club_jugador"])]
            if len(manual) == 1:
                candidatos = personas[personas["id_api"] == int(manual.iloc[0]["id_api"])]
        ids = candidatos["id_api"].dropna().unique()
        fechas = pd.to_datetime(candidatos["fecha_nacimiento"], errors="coerce").dropna().unique()
        fila.update(id_api=None, fecha_nacimiento=pd.NaT, estado_fecha="Sin correspondencia")
        if len(ids) == 1 and len(fechas) == 1:
            fecha = pd.Timestamp(fechas[0])
            if pd.Timestamp("1900-01-01") <= fecha <= pd.Timestamp.today():
                fila.update(id_api=int(ids[0]), fecha_nacimiento=fecha, estado_fecha="Confirmada por API")
        elif len(ids) > 1 or len(fechas) > 1:
            fila["estado_fecha"] = "Ambigua: revisar"
        fila["liga"] = SIN_CLASIFICAR
        # Una estadística de club que coincide con el club del Excel permite
        # confirmar la liga. Las estadísticas de la selección no se confunden
        # con las del club y un traspaso no duplica jugadores.
        if len(ids) == 1:
            coincidencias = candidatos[candidatos["club_api"].map(clave_club) == clave_club(fila["club_jugador"])]
            ligas = coincidencias["liga_api"].dropna().unique()
            if len(ligas) == 1:
                fila["liga"] = LIGAS.get(int(ligas[0]), OTRAS)
        coincidencias_club = clubes[clubes["clave_club"] == clave_club(fila["club_jugador"])]
        if coincidencias_club["liga"].nunique() == 1:
            fila["liga"] = coincidencias_club["liga"].iloc[0]
        resultados.append(fila)
    tabla = pd.DataFrame(resultados)
    # Las equivalencias de clubes deben apoyarse en consultas a la API; un club
    # no encontrado nunca pasa automáticamente a 'Otras ligas'.
    ruta = carpeta / "equivalencias_clubes.csv"
    if ruta.exists():
        revisados = pd.read_csv(ruta)
        if revisados["club_jugador"].duplicated().any():
            raise ValueError("equivalencias_clubes.csv contiene clubes duplicados.")
        if not revisados["liga"].isin(list(LIGAS.values()) + [OTRAS]).all():
            raise ValueError("Hay una liga no reconocida en las equivalencias de clubes.")
        if revisados["fuente_api"].isna().any():
            raise ValueError("Cada equivalencia debe indicar su consulta de API como fuente.")
        mapa = revisados.set_index("club_jugador")["liga"]
        tabla["liga"] = tabla["club_jugador"].map(mapa).fillna(tabla["liga"])
    return tabla


# 2. LOCALIZACIÓN DE ESTADIOS EN OPENSTREETMAP
def geocodificar_estadios(ruta_excel, cache, salida):
    """Admite un Excel de estadios o el Excel de partidos. Consulta cada sede una vez.

    Nominatim es el buscador geográfico de OSM. La API v0.6 permite leer objetos
    conocidos, pero no buscar por nombre. Nominatim devuelve el identificador OSM,
    las coordenadas y la procedencia. Política: https://operations.osmfoundation.org/policies/nominatim/
    Una sola conexión, >=1.1 segundos entre peticiones, User-Agent y caché en disco.
    """
    tabla = leer_excel(ruta_excel, ["estadio"])
    campos = [c for c in ["estadio", "ciudad_partido", "pais_partido"] if c in tabla]
    estadios = tabla[campos].drop_duplicates("estadio")
    archivo = cache / "estadios_osm.json"
    guardado = leer_json(archivo, {})
    filas = []
    for sede in estadios.to_dict("records"):
        nombre = sede["estadio"]
        # El nombre comercial entre paréntesis mejora la búsqueda sin fijar
        # coordenadas manuales (el resto de Excel puede usar nombres simples).
        parentesis = re.search(r"\(([^)]+)\)", nombre)
        consulta_nombre = parentesis.group(1) if parentesis else nombre
        ciudad = sede.get("ciudad_partido", "")
        pais = {"USA": "us", "MEX": "mx", "CAN": "ca"}.get(str(sede.get("pais_partido", "")).upper())
        parametros = {"q": f"{consulta_nombre}, {ciudad}".strip(", "), "format": "jsonv2",
                      "limit": 5, "addressdetails": 1}
        if pais:
            parametros["countrycodes"] = pais
        clave = json.dumps(parametros, sort_keys=True)
        if clave not in guardado:
            # La pausa se respeta también entre búsquedas de distintas sedes.
            time.sleep(1.1)
            r = requests.get(os.environ.get("OSM_SEARCH_URL", "https://nominatim.openstreetmap.org/search"),
                             params=parametros, headers={"User-Agent": UA}, timeout=40)
            r.raise_for_status()
            guardado[clave] = {"fecha_utc": datetime.now(timezone.utc).isoformat(), "datos": r.json()}
            guardar_json(archivo, guardado)
        candidatos = guardado[clave]["datos"]
        # No aceptar la primera dirección de una ciudad o un negocio homónimo.
        candidatos = [c for c in candidatos if c.get("type") == "stadium"
                      and c.get("category", c.get("class")) == "leisure"]
        fila = dict(sede, latitud=None, longitud=None, osm_tipo=None, osm_id=None,
                    nombre_osm=None, estado="No localizado o ambiguo")
        ids = {(c["osm_type"], c["osm_id"]): c for c in candidatos}
        if len(ids) == 1:
            c = next(iter(ids.values()))
            fila.update(latitud=float(c["lat"]), longitud=float(c["lon"]),
                        osm_tipo=c["osm_type"], osm_id=c["osm_id"],
                        nombre_osm=c.get("display_name"), estado="Localizado")
        filas.append(fila)
    resultado = pd.DataFrame(filas)
    salida.parent.mkdir(parents=True, exist_ok=True)
    resultado.to_csv(salida, index=False)
    return resultado


def resumen_estadios(partidos, coordenadas, rondas):
    """Los goles salen de los marcadores, no del fichero de eventos incompleto."""
    vista = partidos[partidos["ronda"].isin(rondas)].copy()
    vista["goles"] = vista["marcador_local"] + vista["marcador_visitante"]
    totales = vista.groupby("estadio", as_index=False).agg(
        partidos=("index_partido", "count"), goles=("goles", "sum"))
    return totales.merge(coordenadas, on="estadio", how="left", validate="one_to_one")


def grafico_mapa(tabla, limite_partidos, limite_goles):
    tabla = tabla.dropna(subset=["latitud", "longitud"])
    fig = px.scatter_geo(tabla, lat="latitud", lon="longitud", size="partidos", color="goles",
                         hover_name="estadio", size_max=42, color_continuous_scale="YlOrRd",
                         range_color=[0, max(1, limite_goles)],
                         hover_data={"partidos": True, "goles": True, "latitud": ":.4f", "longitud": ":.4f"},
                         labels={"partidos": "Partidos", "goles": "Goles", "latitud": "Latitud", "longitud": "Longitud"})
    # Área proporcional al número de partidos; escala fija al cambiar la ronda.
    fig.update_traces(marker={"sizemode": "area", "sizeref": 2 * max(1, limite_partidos) / 42**2,
                              "line": {"width": 1, "color": "#334155"}})
    fig.update_geos(scope="north america", projection_type="natural earth",
                    lataxis_range=[12, 57], lonaxis_range=[-130, -58],
                    showland=True, landcolor="#EEF2F4", showcountries=True,
                    oceancolor="#DDEDF5", showocean=True)
    fig.update_layout(height=610, margin={"l": 0, "r": 0, "t": 35, "b": 0},
                      title="Sedes del Mundial 2026")
    return fig


# 3. ANÁLISIS Y VISUALIZACIONES
def resumen_nacimientos(tabla):
    fechas = pd.to_datetime(tabla["fecha_nacimiento"], errors="coerce")
    conteos = fechas.dt.month.value_counts().reindex(range(1, 13), fill_value=0).sort_index()
    resumen = pd.DataFrame({"mes": MESES, "jugadores": conteos.to_numpy()})
    resumen["porcentaje"] = resumen["jugadores"] / max(1, fechas.notna().sum()) * 100
    return resumen


def comparacion_historica(tabla):
    conocidas = tabla["liga"].isin(list(LIGAS.values()))
    pendientes = tabla["liga"].eq(SIN_CLASIFICAR)
    total = len(tabla)
    return pd.DataFrame({"Mundial": ["2018", "2022", "2026"],
        "total": [736, 831, total], "cinco_ligas": [385, 417, int(conocidas.sum())],
        "sin_clasificar": [0, 0, int(pendientes.sum())]}).assign(
            porcentaje=lambda x: 100 * x["cinco_ligas"] / x["total"])


def dashboard():
    import streamlit as st
    st.set_page_config(page_title="Mundial 2026 · Grupo 5", layout="wide")
    st.title("Mundial 2026 · Datos de jugadores y estadios")
    st.caption("Carlos Montero y Lucas Piñon · Grupo 5 · Bloque 4")
    try:
        jugadores, partidos = datos_mundial(BASE / "datos")
    except (ValueError, FileNotFoundError) as error:
        st.error(str(error)); st.stop()
    # Estos años corresponden al Mundial y a la temporada europea previa.
    personas, clubes = catalogo_api(BASE / "cache/futbol", 2026, 2025)
    enriquecidos = enriquecer(jugadores, personas, clubes, BASE / "datos")
    tab_fechas, tab_ligas, tab_mapa = st.tabs(["1. Fechas de nacimiento", "2. Cinco grandes ligas", "3. Mapa de estadios"])
    with tab_fechas:
        st.header("Distribución de nacimientos")
        n = int(enriquecidos["fecha_nacimiento"].notna().sum())
        st.metric("Fechas contrastadas con la API", f"{n} / {len(jugadores)}")
        if not n:
            st.info("Aún no hay fechas extraídas de la API. Configura la clave y ejecuta python bloque4.py --futbol. No se imputan fechas.")
        else:
            resumen = resumen_nacimientos(enriquecidos)
            fig = px.bar(resumen, x="mes", y="jugadores", text="jugadores", color_discrete_sequence=[COLORES[0]],
                         labels={"mes": "Mes de nacimiento", "jugadores": "Jugadores"})
            fig.update_yaxes(rangemode="tozero")
            fig.update_traces(textposition="outside", cliponaxis=False)
            st.plotly_chart(fig, width="stretch")
            q1 = int(resumen.iloc[:3]["jugadores"].sum()); q4 = int(resumen.iloc[9:]["jugadores"].sum())
            st.write(f"Primer trimestre: {q1} jugadores ({q1/n:.1%}); último trimestre: {q4} ({q4/n:.1%}). "
                     f"Diferencia: {(q1-q4)/n*100:.1f} puntos porcentuales.")
            if n < len(jugadores):
                st.warning(f"Faltan {len(jugadores)-n} fechas. Los porcentajes describen solo los casos identificados, no toda la plantilla del Mundial.")
            st.caption("Se incluyen todos los convocados, aunque no hayan jugado. La distribución por meses describe representación; "
                       "para demostrar un efecto sobre el éxito haría falta una población de comparación y controlar otros factores.")
    with tab_ligas:
        st.header("Procedencia de los jugadores por liga")
        seleccion = st.selectbox("Selección", ["Todas"] + sorted(jugadores["seleccion_nacional"].unique()))
        vista = enriquecidos if seleccion == "Todas" else enriquecidos[enriquecidos["seleccion_nacional"] == seleccion]
        categorias = list(LIGAS.values()) + [OTRAS, SIN_CLASIFICAR]
        recuento = vista["liga"].value_counts().reindex(categorias, fill_value=0).rename_axis("liga").reset_index(name="jugadores")
        fig = px.bar(recuento, x="liga", y="jugadores", color="liga", text="jugadores",
                     category_orders={"liga": categorias}, color_discrete_map=dict(zip(categorias, COLORES)),
                     labels={"liga": "Liga", "jugadores": "Jugadores"})
        fig.update_yaxes(rangemode="tozero"); fig.update_layout(showlegend=False)
        st.plotly_chart(fig, width="stretch")
        st.caption("'Sin clasificar' no significa 'Otras ligas'. Se asigna una liga solo cuando la correspondencia con el club está contrastada.")
        st.subheader("Distribución de las 48 selecciones")
        distribucion = pd.crosstab(enriquecidos["seleccion_nacional"], enriquecidos["liga"]).reindex(columns=categorias, fill_value=0)
        porcentajes = distribucion.div(distribucion.sum(axis=1), axis=0).mul(100)
        larga = porcentajes.rename_axis("Selección").reset_index().melt(id_vars="Selección", var_name="Liga", value_name="Porcentaje")
        figura = px.bar(larga, y="Selección", x="Porcentaje", color="Liga", orientation="h",
                        color_discrete_map=dict(zip(categorias, COLORES)), height=1150,
                        category_orders={"Liga": categorias})
        figura.update_xaxes(range=[0, 100], ticksuffix="%")
        st.plotly_chart(figura, width="stretch")
        hist = comparacion_historica(enriquecidos)
        st.subheader("Comparación con 2018 y 2022")
        st.dataframe(hist, hide_index=True)
        if hist.iloc[-1]["sin_clasificar"] == 0:
            st.plotly_chart(px.bar(hist, x="Mundial", y="porcentaje", text_auto=".1f",
                                  labels={"porcentaje": "% en las cinco ligas"}, range_y=[0, 100]), width="stretch")
            delta = hist.iloc[-1]["porcentaje"] - hist.iloc[1]["porcentaje"]
            st.write(f"La representación cambia {delta:+.1f} puntos porcentuales respecto a 2022.")
        else:
            conocidos = hist.iloc[-1]["cinco_ligas"]; pendientes = hist.iloc[-1]["sin_clasificar"]
            st.warning(f"Comparación 2026 pendiente: hay {int(pendientes)} jugadores sin clasificar. "
                       f"La proporción final está entre {conocidos/len(jugadores):.1%} y {(conocidos+pendientes)/len(jugadores):.1%}.")
        st.caption("2018: 385/736; 2022: 417/831, según el enunciado. Se comparan proporciones de convocados, no solo cantidades. "
                   "Una diferencia entre torneos no demuestra por sí sola un efecto causal de ampliar las selecciones.")
    with tab_mapa:
        st.header("Estadios, partidos y goles")
        ruta = BASE / "resultados/estadios_coordenadas.csv"
        if not ruta.exists():
            st.info("Ejecuta python bloque4.py --estadios datos/partidosWC26.xlsx para obtener las coordenadas.")
        else:
            coordenadas = pd.read_csv(ruta)
            rondas = partidos["ronda"].dropna().unique().tolist()
            elegidas = st.multiselect("Rondas", rondas, default=rondas)
            if not elegidas:
                st.info("Selecciona al menos una ronda.")
            else:
                resumen = resumen_estadios(partidos, coordenadas, elegidas)
                completo = resumen_estadios(partidos, coordenadas, rondas)
                sin_coordenadas = resumen[resumen["latitud"].isna() | resumen["longitud"].isna()]
                if not sin_coordenadas.empty:
                    st.warning("No se pueden ubicar: " + ", ".join(sin_coordenadas["estadio"]))
                ubicados = resumen.dropna(subset=["latitud", "longitud"])
                if not ubicados.empty:
                    st.plotly_chart(grafico_mapa(resumen, completo["partidos"].max(), completo["goles"].max()), width="stretch")
                st.caption("Área de burbuja = partidos. Color más oscuro = más goles. Las escalas se mantienen al filtrar. "
                           "Goles según marcadores del Excel, sin sumar tandas de penaltis. Datos geográficos © OpenStreetMap contributors (ODbL).")
                st.dataframe(resumen[["estadio", "partidos", "goles", "latitud", "longitud"]], hide_index=True)
                if not resumen.empty:
                    maximos = resumen[resumen["partidos"] == resumen["partidos"].max()]
                    st.write(f"Filtros actuales: {int(resumen['partidos'].sum())} partidos y {int(resumen['goles'].sum())} goles. "
                             f"Más partidos: {', '.join(maximos['estadio'])} ({int(maximos['partidos'].iloc[0])}).")
    st.caption("Fuentes: Excel oficiales de Moodle, API-Football y OpenStreetMap. Las fechas y ligas pendientes no se inventan.")


def main():
    argumentos = argparse.ArgumentParser(description=__doc__)
    argumentos.add_argument("--estadios", type=Path, help="Excel con columna estadio; admite el Excel de partidos")
    argumentos.add_argument("--futbol", action="store_true", help="Descargar perfiles y ligas de API-Football")
    argumentos.add_argument("--temporada-mundial", type=int, default=2026)
    argumentos.add_argument("--temporada-ligas", type=int, default=2025)
    argumentos.add_argument("--max-consultas", type=int, default=90)
    opciones = argumentos.parse_args()
    if opciones.estadios:
        resultado = geocodificar_estadios(opciones.estadios, BASE / "cache", BASE / "resultados/estadios_coordenadas.csv")
        print(f"Localizados {resultado['latitud'].notna().sum()} de {len(resultado)} estadios.")
    elif opciones.futbol:
        if not 1 <= opciones.max_consultas <= 100:
            argumentos.error("--max-consultas debe estar entre 1 y 100.")
        descargar_futbol(BASE / "cache/futbol", opciones.temporada_mundial,
                        opciones.temporada_ligas, opciones.max_consultas)
        jugadores, _ = datos_mundial(BASE / "datos")
        personas, clubes = catalogo_api(BASE / "cache/futbol", opciones.temporada_mundial,
                                       opciones.temporada_ligas)
        enriquecidos = enriquecer(jugadores, personas, clubes, BASE / "datos")
        (BASE / "resultados").mkdir(exist_ok=True)
        enriquecidos.to_csv(BASE / "resultados/jugadores_enriquecidos.csv", index=False)
    else:
        dashboard()


if __name__ == "__main__":
    main()
