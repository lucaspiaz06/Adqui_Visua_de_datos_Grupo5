"""BLOQUE 2. Mundial 2026. Grupo 5.
Carlos Montero y Lucas Piñon. Adquisición y Visualización de Datos, IMAT.

Aplicación: python -m streamlit run bloque2.py

Los cálculos usan los Excel entregados en el bloque 1 y las técnicas de clase:
máscaras, groupby, agg, merge, pivot_table, corr y gráficos de Plotly Express.
Los Excel de entrada se leen, pero no se modifican. Las funciones separan el
cálculo, el gráfico y la interfaz para reutilizar los mismos resultados.
"""

from pathlib import Path

import pandas as pd
import plotly.express as px


# 0. CONFIGURACIÓN Y CRITERIOS COMUNES
BASE = Path(__file__).resolve().parent
RONDAS = ["Fase de Grupos", "Dieciseisavos", "Octavos", "Cuartos",
          "Semifinal", "Tercer Puesto", "Final"]
INTERVALOS = ["1-15", "16-30", "31-45", "46-60", "61-75", "76-90",
              "91-105", "106-120"]
TIPOS = ["Gol", "Asistencia", "Tarjeta Amarilla", "Tarjeta Roja",
         "Revision VAR", "Penalti Marcado", "Penalti Fallado"]
COLORES = {"Gol": "#087F8C", "Asistencia": "#5CB8AE",
           "Tarjeta Amarilla": "#E3AF28", "Tarjeta Roja": "#C94C4C",
           "Revision VAR": "#7766A6", "Penalti Marcado": "#3C78AF",
           "Penalti Fallado": "#8994A5"}
POSICIONES = {"GK": "Portero", "DEF": "Defensa", "MID": "Centrocampista",
              "FWD": "Delantero"}
METRICAS = {
    "Goles/minuto": ("goles_min", False),
    "Goles + asistencias/minuto": ("contribuciones_min", False),
    "Asistencias/minuto": ("asistencias_min", False),
    "Goles concedidos/minuto": ("concedidos_min", True),
    "Amarillas/minuto": ("amarillas_min", True),
    "Rojas/minuto": ("rojas_min", True),
    "Índice combinado/minuto": ("indice_combinado", False),
}
PESOS_ARBITRO = {"Tarjeta Amarilla": 1, "Tarjeta Roja": 3,
                "Revision VAR": 1, "Gol": 0.2}
px.defaults.template = "plotly_white"


def formato_figura(fig, titulo, alto=460):
    """Misma tipografía y fondo en todos los gráficos."""
    fig.update_layout(title=titulo, height=alto,
                      font={"family": "Arial", "size": 14, "color": "#20324A"},
                      title_font_size=22, margin={"l": 40, "r": 35, "t": 80, "b": 60},
                      legend_title_text="", paper_bgcolor="white")
    return fig


def cargar_datos():
    """Lee los Excel y adapta sus etiquetas sin modificar los archivos."""
    # Primero se usan los Excel junto al programa; también se admite datos/.
    carpeta = BASE if list(BASE.glob("partidosWC26*.xlsx")) else BASE / "datos"
    tablas = []
    for nombres in [("partidosWC26",), ("eventosWC26",),
                    ("jugadoresWC26", "jugadoresWC2026")]:
        rutas = [carpeta / (nombre + ".xlsx") for nombre in nombres]
        ruta = next((r for r in rutas if r.exists()), None)
        if ruta is None:
            copias = sorted({r for nombre in nombres
                             for r in carpeta.glob(nombre + "*.xlsx")})
            if len(copias) != 1:
                raise FileNotFoundError(
                    f"Coloca {nombres[0]}.xlsx en {carpeta}. Si hay varias copias, "
                    "deja solo la definitiva o usa el nombre canónico.")
            ruta = copias[0]
        tabla = pd.read_excel(ruta)
        tabla.columns = tabla.columns.str.strip()
        tablas.append(tabla)
    partidos, eventos, jugadores = tablas
    # Equivalencias del dataset. Los gráficos conservan sus etiquetas habituales.
    partidos["ronda"] = partidos["ronda"].str.strip().replace({
        "Group Stage": "Fase de Grupos", "Round of 32": "Dieciseisavos",
        "Round of 16": "Octavos", "Quarter-finals": "Cuartos",
        "Semi-finals": "Semifinal", "Third-place match": "Tercer Puesto"})
    partidos["prorroga"] = partidos["prorroga"].astype(str).str.strip().str.upper().replace({
        "0": "NO", "1": "SI", "SÍ": "SI"})
    partidos["arbitro_partido"] = partidos["arbitro_partido"].str.strip().replace({
        "No disponible": "Desconocido"})
    eventos["tipo_evento"] = eventos["tipo_evento"].str.strip().replace({
        "Goal": "Gol", "Assist": "Asistencia", "Yellow Card": "Tarjeta Amarilla",
        "Red Card": "Tarjeta Roja", "VAR Review": "Revision VAR",
        "Penalty Shootout Goal": "Penalti Marcado",
        "Penalty Shootout Miss": "Penalti Fallado"})
    jugadores["posicion"] = jugadores["posicion"].str.strip().replace({
        texto: codigo for codigo, texto in POSICIONES.items()})
    partidos["fecha_partido"] = pd.to_datetime(partidos["fecha_partido"])
    if partidos["index_partido"].duplicated().any():
        raise ValueError("Hay identificadores de partido repetidos.")
    partidos["partido"] = (partidos["seleccion_local"] + " "
                           + partidos["marcador_local"].astype(str) + " - "
                           + partidos["marcador_visitante"].astype(str) + " "
                           + partidos["seleccion_visitante"])
    # El identificador, y no el nombre de los equipos, relaciona las tablas.
    eventos = eventos.merge(partidos, on="index_partido", how="left",
                            validate="many_to_one")
    if eventos["partido"].isna().any():
        raise ValueError("Hay eventos asociados a un partido inexistente.")
    if not eventos["tipo_evento"].isin(TIPOS).all():
        raise ValueError("Hay un tipo de evento sin definir en el bloque 1.")
    eventos["intervalo"] = eventos["minuto_evento"].apply(intervalo_minuto)
    jugadores["posicion_texto"] = jugadores["posicion"].replace(POSICIONES)
    # Ranking global de los 1248 jugadores. Los empates comparten el puesto
    # menor: 1, 2, 2, 4. No se recalcula después de filtrar el top 15.
    jugadores["ranking_mercado"] = jugadores["valor_mercado"].rank(
        ascending=False, method="min").astype(int)
    jugadores["puesto_mercado"] = jugadores["ranking_mercado"].astype(str) + "º"
    return partidos, eventos, jugadores


def intervalo_minuto(minuto):
    if 1 <= minuto <= 120:
        return INTERVALOS[(int(minuto) - 1) // 15]
    return "Tanda" if minuto == 121 else "Fuera de intervalo"


# 1. VENTANAS DE PARTIDOS. EJERCICIOS 1, 2 Y 3
def grafico_partido(eventos, identificador):
    vista = eventos[eventos["index_partido"] == identificador].copy()
    vista = vista.sort_values(["minuto_evento", "index_evento"])
    vista["cantidad"] = 1
    fig = px.bar(vista, x="minuto_evento", y="cantidad", color="tipo_evento",
                 hover_name="nombre_jugador", color_discrete_map=COLORES,
                 category_orders={"tipo_evento": TIPOS},
                 hover_data={"seleccion_evento": True, "minuto_evento": True,
                             "cantidad": False},
                 labels={"minuto_evento": "Minuto (121 = tanda)",
                         "cantidad": "Número de eventos", "tipo_evento": "Evento"})
    fig.update_traces(width=1.4)
    fig.update_layout(barmode="stack", legend={"orientation": "h", "y": -0.22})
    fig.update_xaxes(range=[0, 123], tickvals=[0, 15, 30, 45, 60, 75, 90, 105, 120])
    fig.update_yaxes(dtick=1)
    titulo = vista["partido"].iloc[0] if not vista.empty else f"Partido {identificador}"
    return formato_figura(fig, titulo, 470)


def tabla_calor(eventos, tipos, rondas):
    """Incluye ceros y ordena rondas e intervalos antes de dibujar."""
    vista = eventos[eventos["tipo_evento"].isin(tipos)
                    & eventos["ronda"].isin(rondas)
                    & eventos["minuto_evento"].between(1, 120)]
    orden = [r for r in RONDAS if r in rondas]
    tabla = vista.pivot_table(index="ronda", columns="intervalo",
                              values="index_evento", aggfunc="count", fill_value=0)
    tabla = tabla.reindex(index=orden, columns=INTERVALOS, fill_value=0)
    return tabla


def grafico_calor(tabla):
    # imshow recibe la matriz ya calculada, como en el formulario de clase.
    fig = px.imshow(tabla, aspect="auto", text_auto=".0f",
                    color_continuous_scale=["#F1F6F7", "#96CECA", "#087F8C", "#15445C"],
                    labels={"x": "Intervalo de minutos", "y": "Ronda", "color": "Eventos"})
    fig.update_xaxes(side="bottom")
    return formato_figura(fig, "Distribución temporal de eventos", 470)


def resumen_periodos(partidos, eventos, tipos):
    """Compara tramos con exposición diferente. El descuento no se conoce.

    Los minutos 91-120 solo se atribuyen a prórroga cuando el partido está
    marcado SI. Si no lo está, se muestran aparte sin inventar su duración.
    """
    vista = eventos[eventos["tipo_evento"].isin(tipos)]
    n = len(partidos)
    n_extra = int(partidos["prorroga"].eq("SI").sum())
    filas = []
    for nombre, mascara, expuestos, duracion in [
        ("1-45", vista["minuto_evento"].between(1, 45), n, 45),
        ("46-90", vista["minuto_evento"].between(46, 90), n, 45),
        ("Prórroga registrada", vista["minuto_evento"].between(91, 120)
         & vista["prorroga"].eq("SI"), n_extra, 30),
    ]:
        cantidad = int(mascara.sum())
        filas.append({"periodo": nombre, "eventos": cantidad, "partidos": expuestos,
                       "eventos_100_min": cantidad / (expuestos * duracion) * 100
                       if expuestos else None})
    sin_fase = int((vista["minuto_evento"].between(91, 120)
                    & vista["prorroga"].eq("NO")).sum())
    return pd.DataFrame(filas), sin_fase


def tabla_seleccion(eventos, seleccion):
    # seleccion_evento identifica a quien se beneficia del gol, incluso
    # cuando el jugador que lo anotó pertenece al rival (propia puerta).
    propios = eventos[eventos["seleccion_evento"] == seleccion]
    conteos = propios.groupby("tipo_evento").size().reindex(TIPOS, fill_value=0)
    sentido = {"Gol": "A favor", "Asistencia": "A favor",
               "Penalti Marcado": "A favor", "Tarjeta Amarilla": "En contra",
               "Tarjeta Roja": "En contra", "Penalti Fallado": "En contra",
               "Revision VAR": "Neutral: sin resultado informado"}
    tabla = conteos.rename("eventos").reset_index()
    tabla["sentido"] = tabla["tipo_evento"].replace(sentido)
    tabla["etiqueta"] = tabla["tipo_evento"] + " - " + tabla["sentido"]
    return tabla


def grafico_seleccion(tabla, seleccion):
    vista = tabla[tabla["eventos"] > 0]
    fig = px.pie(vista, names="etiqueta", values="eventos", color="tipo_evento",
                 color_discrete_map=COLORES, hole=0.52,
                 hover_data=["sentido"], labels={"eventos": "Eventos"})
    fig.update_traces(textinfo="value+percent", textposition="inside", sort=False)
    fig.update_layout(legend={"font": {"size": 12}})
    return formato_figura(fig, f"Eventos asociados a {seleccion}", 470)


# 2. RENDIMIENTO DE JUGADORES CLAVE. EJERCICIOS 4, 5 Y 6
def filtrar_jugadores(jugadores, selecciones, posiciones, partidos_rango, minimo):
    return jugadores[jugadores["seleccion_nacional"].isin(selecciones)
                      & jugadores["posicion"].isin(posiciones)
                      & jugadores["partidos_jugados"].between(*partidos_rango)
                      & (jugadores["minutos_jugados"] >= minimo)].copy()


def correlacion(vista):
    # Pearson describe asociación lineal. Una variable constante o una
    # muestra de menos de 3 jugadores no permiten una lectura útil aquí.
    if len(vista) < 3 or vista["valor_mercado"].nunique() < 2 \
            or vista["calificacion_media"].nunique() < 2:
        return None
    return float(vista[["valor_mercado", "calificacion_media"]].corr().iloc[0, 1])


def grafico_dispersion(vista):
    fig = px.scatter(vista, x="valor_mercado", y="calificacion_media",
                     color="posicion_texto", hover_name="nombre_jugador",
                     hover_data=["seleccion_nacional", "minutos_jugados",
                                 "partidos_jugados", "puesto_mercado"],
                     color_discrete_map={"Portero": "#7766A6", "Defensa": "#3C78AF",
                                         "Centrocampista": "#087F8C", "Delantero": "#D99039"},
                     labels={"valor_mercado": "Valor de mercado (escala del Excel)",
                             "calificacion_media": "Calificación media (0-10)",
                             "posicion_texto": "Posición"}, opacity=0.72)
    return formato_figura(fig, "Valor de mercado y calificación", 490)


def calcular_metricas(jugadores):
    # Excluimos 0 minutos ANTES de dividir. Su nota fue imputada en bloque 1
    # y no representa un rendimiento observado.
    tabla = jugadores[jugadores["minutos_jugados"] > 0].copy()
    for columna, origen in [("goles_min", "goles"), ("asistencias_min", "asistencias"),
                            ("concedidos_min", "goles_concedidos"),
                            ("amarillas_min", "tarjetas_amarillas"),
                            ("rojas_min", "tarjetas_rojas")]:
        tabla[columna] = tabla[origen] / tabla["minutos_jugados"]
    tabla["contribuciones_min"] = (tabla["goles"] + tabla["asistencias"]) / tabla["minutos_jugados"]
    # Ponderaciones propuestas por el grupo, no una fórmula oficial.
    # Se premia producción ofensiva y se penalizan goles encajados y tarjetas.
    # Goles y asistencias aparecen también en contribuciones: por tanto,
    # sus pesos efectivos son +5 y +3. Es un índice con sesgo ofensivo,
    # que conviene interpretar comparando jugadores de la misma posición.
    tabla["indice_combinado"] = (3 * tabla["goles_min"]
        + 2 * tabla["contribuciones_min"] + tabla["asistencias_min"]
        - tabla["concedidos_min"] - 0.5 * tabla["amarillas_min"]
        - 3 * tabla["rojas_min"])
    return tabla


def mejores_jugadores(metricas, nombre):
    columna, ascendente = METRICAS[nombre]
    # Mínimo fijo para evitar tasas extremas por participaciones muy cortas.
    vista = metricas[metricas["minutos_jugados"] >= 180].copy()
    # Goles concedidos es una métrica de porteros. Los ceros de los
    # jugadores de campo no se interpretan como mejores actuaciones en ella.
    if columna == "concedidos_min":
        vista = vista[vista["posicion"] == "GK"]
    vista = vista.sort_values([columna, "minutos_jugados", "nombre_jugador"],
                              ascending=[ascendente, False, True]).head(15)
    vista["etiqueta_top"] = (vista["nombre_jugador"] + " ("
                              + vista["seleccion_nacional"] + ") · mercado "
                              + vista["puesto_mercado"])
    return vista


def grafico_top(vista, nombre):
    columna, _ = METRICAS[nombre]
    fig = px.bar(vista, x=columna, y="etiqueta_top", orientation="h",
                 color_discrete_sequence=["#087F8C"],
                 hover_data={"minutos_jugados": True, "valor_mercado": True,
                             "puesto_mercado": True, columna: ":.5f"},
                 labels={columna: nombre, "etiqueta_top": "Jugador y puesto global de mercado"})
    fig.update_yaxes(categoryorder="array", categoryarray=vista["etiqueta_top"].tolist()[::-1])
    fig.update_xaxes(tickformat=".3f")
    return formato_figura(fig, "Top 15 por " + nombre.lower(), 660)


def grafico_burbujas(vista):
    vista = vista.copy()
    vista["ha_marcado"] = vista["goles"].apply(lambda x: "Ha marcado" if x > 0 else "Sin goles")
    fig = px.scatter(vista, x="minutos_jugados", y="calificacion_media",
                     size="valor_mercado", color="ha_marcado", size_max=34,
                     color_discrete_map={"Ha marcado": "#087F8C", "Sin goles": "#A9B3C2"},
                     hover_name="nombre_jugador", opacity=0.65,
                     hover_data=["seleccion_nacional", "posicion_texto", "goles", "valor_mercado"],
                     labels={"minutos_jugados": "Minutos jugados",
                             "calificacion_media": "Calificación media (0-10)",
                             "ha_marcado": "Goles", "valor_mercado": "Valor de mercado"})
    return formato_figura(fig, "Participación, nota y valor de mercado", 490)


# 3. IMPACTO ARBITRAL. EJERCICIOS 7 Y 8
def estadisticas_arbitrales(partidos, eventos):
    conteos = eventos.pivot_table(index="index_partido", columns="tipo_evento",
                                  values="index_evento", aggfunc="count", fill_value=0)
    # La unión izquierda conserva también los partidos con 0 tarjetas.
    tabla = partidos.merge(conteos, on="index_partido", how="left")
    for tipo in TIPOS:
        if tipo not in tabla:
            tabla[tipo] = 0
        tabla[tipo] = tabla[tipo].fillna(0).astype(int)
    tabla["tarjetas"] = tabla["Tarjeta Amarilla"] + tabla["Tarjeta Roja"]
    tabla["indice_arbitral"] = 0.0
    for tipo, peso in PESOS_ARBITRO.items():
        tabla["indice_arbitral"] = tabla["indice_arbitral"] + tabla[tipo] * peso
    return tabla


def grafico_cajas(tabla):
    fig = px.box(tabla, x="ronda", y="tarjetas", points="all",
                 hover_name="partido", hover_data=["index_partido", "arbitro_partido"],
                 category_orders={"ronda": RONDAS}, color_discrete_sequence=["#3C78AF"],
                 labels={"ronda": "Ronda", "tarjetas": "Amarillas + rojas por partido"})
    fig.update_traces(quartilemethod="linear", jitter=0.35, pointpos=0,
                       marker={"size": 6, "opacity": 0.6})
    return formato_figura(fig, "Distribución de tarjetas por partido", 490)


def filtrar_arbitraje(tabla, rondas, seleccion="Todas"):
    vista = tabla[tabla["ronda"].isin(rondas)].copy()
    if seleccion != "Todas":
        vista = vista[(vista["seleccion_local"] == seleccion)
                       | (vista["seleccion_visitante"] == seleccion)]
    return vista


def medias_arbitros(vista):
    return vista.groupby("arbitro_partido", as_index=False).agg(
        media=("indice_arbitral", "mean"), partidos=("index_partido", "count"),
        minimo=("indice_arbitral", "min"), maximo=("indice_arbitral", "max")
    ).sort_values(["media", "arbitro_partido"])


def grafico_arbitros(vista):
    medias = medias_arbitros(vista)
    puntos = vista[["arbitro_partido", "indice_arbitral", "partido"]].copy()
    puntos["clase"] = "Partido"
    promedios = medias.rename(columns={"media": "indice_arbitral"}).copy()
    promedios["partido"] = "Media de " + promedios["partidos"].astype(str) + " partidos"
    promedios["clase"] = "Media"
    dibujar = pd.concat([puntos, promedios], ignore_index=True)
    fig = px.scatter(dibujar, x="indice_arbitral", y="arbitro_partido",
                     color="clase", symbol="clase", hover_name="partido",
                     color_discrete_map={"Partido": "#94A3B8", "Media": "#087F8C"},
                     symbol_map={"Partido": "circle", "Media": "diamond"},
                     category_orders={"arbitro_partido": medias["arbitro_partido"].tolist()},
                     labels={"indice_arbitral": "Índice total del partido (ambas selecciones)",
                             "arbitro_partido": "Árbitro", "clase": ""})
    fig.update_traces(marker_size=10)
    return formato_figura(fig, "Intervención por partido y media por árbitro",
                           max(450, 26 * len(medias) + 140))


# 4. APLICACIÓN STREAMLIT
def aplicacion():
    import streamlit as st

    st.set_page_config(page_title="Mundial 2026 · Grupo 5", layout="wide")
    st.title("Mundial 2026: partidos, jugadores y arbitraje")
    st.caption("Carlos Montero y Lucas Piñon · Grupo 5 · Adquisición y Visualización de Datos")
    try:
        partidos, eventos, jugadores = cargar_datos()
    except (FileNotFoundError, ValueError) as error:
        st.error(str(error))
        st.stop()
    analisis = st.sidebar.radio("Análisis", ["1. Ventanas de partidos",
                                "2. Rendimiento de jugadores", "3. Impacto arbitral"])
    selecciones = sorted(jugadores["seleccion_nacional"].unique())
    goles_marcadores = int(partidos["marcador_local"].sum() + partidos["marcador_visitante"].sum())
    goles_eventos = int((eventos["tipo_evento"] == "Gol").sum())
    st.caption(f"Datos del bloque 1. Marcadores: {goles_marcadores} goles; "
               f"eventos: {goles_eventos}. El minuto 121 corresponde a las tandas.")

    if analisis.startswith("1"):
        st.header("1. Ventanas de partidos")
        st.subheader("1. Eventos de un partido")
        identificador = st.selectbox("Partido", partidos["index_partido"].tolist(),
            index=len(partidos)-1, format_func=lambda i: str(i) + ". "
            + partidos.loc[partidos["index_partido"] == i, "partido"].iloc[0], key="partido")
        st.plotly_chart(grafico_partido(eventos, identificador), width="stretch", key="fig1")
        st.caption("Cada segmento de barra es un evento. La altura suma eventos simultáneos, "
                   "no su importancia. Consulta jugador y minuto pasando el cursor.")

        st.subheader("2. Densidad temporal")
        tipos = st.multiselect("Tipos de evento", TIPOS, default=["Gol"], key="tipos_calor")
        rondas = st.multiselect("Rondas", RONDAS, default=RONDAS, key="rondas_calor")
        if tipos and rondas:
            tabla = tabla_calor(eventos, tipos, rondas)
            st.plotly_chart(grafico_calor(tabla), width="stretch", key="fig2")
            muestra = eventos[eventos["ronda"].isin(rondas)
                              & eventos["tipo_evento"].isin(tipos)
                              & eventos["minuto_evento"].between(1, 120)]
            suma = muestra.groupby("intervalo").size().reindex(INTERVALOS, fill_value=0)
            if suma.sum():
                maximos = suma[suma == suma.max()]
                st.write(f"Mayor recuento: {', '.join(maximos.index)} minutos, "
                         f"con {int(suma.max())} eventos en cada intervalo señalado.")
            periodo, sin_fase = resumen_periodos(partidos[partidos["ronda"].isin(rondas)],
                                               eventos[eventos["ronda"].isin(rondas)], tipos)
            st.dataframe(periodo.round(3), hide_index=True, width="stretch")
            st.caption(f"{sin_fase} eventos posteriores a 90 en partidos sin prórroga registrada "
                       "quedan fuera de esta comparación de periodos. El minuto 121 se separa siempre.")
        else:
            st.info("Selecciona al menos un tipo de evento y una ronda.")

        st.subheader("3. Distribución de eventos de una selección")
        seleccion = st.selectbox("Selección", selecciones, index=selecciones.index("Spain"), key="sel_eventos")
        tabla = tabla_seleccion(eventos, seleccion)
        st.plotly_chart(grafico_seleccion(tabla, seleccion), width="stretch", key="fig3")
        ids = partidos.loc[(partidos["seleccion_local"] == seleccion)
                            | (partidos["seleccion_visitante"] == seleccion), "index_partido"]
        goles_en_contra = eventos[(eventos["index_partido"].isin(ids))
                                  & (eventos["tipo_evento"] == "Gol")
                                  & (eventos["seleccion_evento"] != seleccion)]
        st.write(f"Goles recibidos según eventos en esos partidos: {len(goles_en_contra)}.")
        st.caption("El circular cuenta los eventos cuya seleccion_evento es la elegida. "
                   "Goles, asistencias y aciertos de tanda se consideran favorables. "
                   "Tarjetas propias y fallos de tanda, desfavorables. Una revisión VAR es neutral "
                   "porque no consta su resultado. Los goles recibidos se muestran aparte.")

    elif analisis.startswith("2"):
        st.header("2. Rendimiento de jugadores clave")
        st.subheader("4. Valor de mercado y calificación")
        sel_d = st.selectbox("Selección de jugadores", ["Todas"] + selecciones, key="sel_dispersion")
        sels = selecciones if sel_d == "Todas" else [sel_d]
        pos = st.multiselect("Posiciones", list(POSICIONES), default=list(POSICIONES),
                             format_func=lambda x: POSICIONES[x], key="pos_dispersion")
        rango = st.slider("Partidos jugados", 1, int(jugadores["partidos_jugados"].max()),
                           (1, int(jugadores["partidos_jugados"].max())), key="rango_partidos")
        vista = filtrar_jugadores(jugadores, sels, pos, rango, 180)
        if vista.empty:
            st.info("No hay jugadores con estos filtros y al menos 180 minutos.")
        else:
            st.plotly_chart(grafico_dispersion(vista), width="stretch", key="fig4")
            r = correlacion(vista)
            st.write(f"Muestra: {len(vista)} jugadores. Correlación de Pearson: "
                     + (f"{r:.3f}." if r is not None else "no calculable con esta muestra."))
            st.caption("Asociación lineal no equivale a causalidad. Usamos la escala numérica de "
                       "valor de mercado que trae el Excel, sin convertir ni asumir otra unidad.")

        st.subheader("5. Top 15 y ranking de mercado")
        nombre = st.selectbox("Métrica", list(METRICAS), key="metrica_top")
        metricas = calcular_metricas(jugadores)
        top = mejores_jugadores(metricas, nombre)
        if top.empty:
            st.info("No hay jugadores para este ranking. Goles concedidos solo compara porteros.")
        else:
            st.plotly_chart(grafico_top(top, nombre), width="stretch", key="fig5")
            _, asc = METRICAS[nombre]
            st.caption(("Menor tasa es mejor. " if asc else "Mayor tasa es mejor. ")
                       + "El puesto de mercado se calcula entre los 1248 jugadores antes de filtrar. "
                       "Mínimo fijo: 180 minutos. En empates, más minutos y después nombre.")
        with st.expander("Definición de las métricas y ponderaciones"):
            st.write("Las seis tasas son el recuento dividido por minutos. El índice combinado "
                     "es 3·g/min + 2·(g+a)/min + a/min − gc/min − 0,5·TA/min − 3·TR/min.")
            st.write("Los pesos efectivos de goles y asistencias son 5 y 3. Proponemos estos pesos "
                     "para premiar producción ofensiva y penalizar goles recibidos y tarjetas. "
                     "No es una clasificación universal: favorece el ataque. "
                     "El mínimo de 180 minutos limita los extremos por participaciones muy cortas.")

        st.subheader("6. Minutos, calificación y valor de mercado")
        sel_b = st.selectbox("Selección de las burbujas", ["Todas"] + selecciones, key="sel_burbujas")
        sels_b = selecciones if sel_b == "Todas" else [sel_b]
        pos_b = st.multiselect("Posiciones de las burbujas", list(POSICIONES), default=list(POSICIONES),
                               format_func=lambda x: POSICIONES[x], key="pos_burbujas")
        # Mismo mínimo que en la dispersión para facilitar la comparación.
        burbujas = filtrar_jugadores(jugadores, sels_b, pos_b, (0, 20), 180)
        if burbujas.empty:
            st.info("No hay jugadores con estos filtros.")
        else:
            st.plotly_chart(grafico_burbujas(burbujas), width="stretch", key="fig6")
            st.caption("Área de la burbuja: valor de mercado. Verde: al menos un gol. "
                       "Mínimo de 180 minutos. El cursor ofrece el valor exacto. "
                       "Los casos de rendimiento se comentan en el PowerPoint.")

    else:
        st.header("3. Impacto arbitral")
        tabla = estadisticas_arbitrales(partidos, eventos)
        st.subheader("7. Tarjetas por partido y ronda")
        st.plotly_chart(grafico_cajas(tabla), width="stretch", key="fig7")
        st.dataframe(tabla.groupby("ronda").agg(partidos=("index_partido", "count"),
            media_tarjetas=("tarjetas", "mean"), mediana_tarjetas=("tarjetas", "median"))
            .reindex(RONDAS).round(2), width="stretch")
        st.caption("Cada punto identifica un partido. Se incluyen los que tienen cero tarjetas. "
                   "La final y el tercer puesto solo tienen un partido. La ronda no demuestra "
                   "por sí sola un cambio de criterio arbitral.")

        st.subheader("8. Índice de intervención arbitral")
        rondas_a = st.multiselect("Rondas del índice", RONDAS, default=RONDAS, key="rondas_arbitros")
        sel_a = st.selectbox("Selección del índice", ["Todas"] + selecciones,
                             index=(["Todas"] + selecciones).index("Spain"), key="sel_arbitros")
        vista = filtrar_arbitraje(tabla, rondas_a, sel_a)
        if vista.empty:
            st.info("No hay partidos para estos filtros.")
        else:
            st.plotly_chart(grafico_arbitros(vista), width="stretch", key="fig8")
            medias = medias_arbitros(vista)
            st.dataframe(medias.round(3), hide_index=True, width="stretch")
            conocidos = medias[medias["arbitro_partido"] != "Desconocido"]
            if not conocidos.empty:
                menor = conocidos[conocidos["media"] == conocidos["media"].min()]
                mayor = conocidos[conocidos["media"] == conocidos["media"].max()]
                st.write("Menor media en la muestra: " + ", ".join(menor["arbitro_partido"])
                         + f" ({menor['media'].iloc[0]:.2f}). Mayor media: "
                         + ", ".join(mayor["arbitro_partido"])
                         + f" ({mayor['media'].iloc[0]:.2f}).")
            st.caption("Índice = amarillas + 3·rojas + revisiones VAR + 0,2·goles. "
                       "Puntos pequeños: partidos. Rombos: media con los mismos filtros. "
                       "Mide el conjunto del partido, con ambas selecciones. No prueba trato "
                       "favorable hacia la selección elegida. Los nombres se conservan tal como están en el Excel.")


if __name__ == "__main__":
    aplicacion()
