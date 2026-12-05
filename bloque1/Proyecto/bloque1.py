# PROYECTO COLABORATIVO - BLOQUE 1

import re

import pandas as pd
from sklearn.linear_model import LinearRegression

CARPETA = "datasetsWC26/"


"""Importamos todos los .csv de la carpeta. Usamos encoding="utf-8-sig" porque algunos
ficheros traen BOM al principio, y el separador cambia según el fichero (unos usan "," y otros ";")."""

df_matches = pd.read_csv(CARPETA + "matches_mundial2026.csv", sep=";", encoding="utf-8-sig")
df_eventos = pd.read_csv(CARPETA + "2026match_register.csv", sep=";", encoding="utf-8-sig")
df_squads = pd.read_csv(CARPETA + "2026squads_and_players.csv", sep=";", encoding="utf-8-sig")
df_stats = pd.read_csv(CARPETA + "2026player_stats.csv", sep=";", encoding="utf-8-sig")
df_lineups = pd.read_csv(CARPETA + "2026match_lineups.csv", sep=";", encoding="utf-8-sig")
df_teams = pd.read_csv(CARPETA + "2026nationalteams.csv", sep=",", encoding="utf-8-sig")
df_venues = pd.read_csv(CARPETA + "worldcup_venues.csv", sep=";", encoding="utf-8-sig")
df_referees = pd.read_csv(CARPETA + "index_referees.csv", sep=";", encoding="utf-8-sig")
df_stages = pd.read_csv(CARPETA + "tournament_stages.csv", sep=",", encoding="utf-8-sig")
df_eurocopa = pd.read_csv(CARPETA + "2001eurocopa_fem_stats.csv", sep=",", encoding="utf-8-sig")
df_historico = pd.read_csv(CARPETA + "matches_mundial202.csv", sep=",", encoding="utf-8-sig")

""" Exploración inicial: miramos tamaño, tipos y nulos de
cada dataset para entender su contenido antes de tocar nada."""

todos = {
    "matches_mundial2026": df_matches,
    "2026match_register": df_eventos,
    "2026squads_and_players": df_squads,
    "2026player_stats": df_stats,
    "2026match_lineups": df_lineups,
    "2026nationalteams": df_teams,
    "worldcup_venues": df_venues,
    "index_referees": df_referees,
    "tournament_stages": df_stages,
    "2001eurocopa_fem_stats": df_eurocopa,
    "matches_mundial202": df_historico,
}

for nombre, df in todos.items():
    print(f"Dataset: {nombre} | Tamaño: {df.shape}")
    print(df.head(3))
    print("Nulos por columna:")
    print(df.isna().sum())
    print("Filas duplicadas:", df.duplicated().sum())

"""CONCLUSIONES de la exploración:
- matches_mundial2026: los partidos del Mundial 2026. Tiene 6 filas duplicadas,
 fechas en formatos muy distintos y penaltis con escala rara.

- 2026match_register: los eventos. Tiene filas vacías con event_id negativo,
duplicados, minutos imposibles y "VAR Review"/"Review VAR" escritos de dos formas.

- 2026squads_and_players + 2026player_stats: info de los 1248 jugadores.
En stats los nombres tienen caracteres mal codificados (JosŽ, Raœl...) y
en squads hay 7 jugadores escoceses/americanos con nombre "Mc" cortado.

- 2026nationalteams: tiene duplicados y equipos inventados
sin team_id (Groenlandia, Tibet, Real Madrid...) que no juegan el Mundial.

- worldcup_venues, index_referees, tournament_stages: tablas
de consulta con duplicados (y en venues capacidades imposibles
como -1 o 500000, aunque esa columna no la necesitamos).

- 2026match_lineups: alineaciones por partido. Los minutos y
partidos jugados ya vienen agregados en player_stats, así que NO lo usamos.

- 2001eurocopa_fem_stats y matches_mundial202: son de OTROS torneos
(Eurocopa femenina 2001 y mundiales antiguos), no aportan nada al análisis
del Mundial 2026, así que los DESCARTAMOS."""


"""Antes de montar los tres DataFrames limpiamos las tablas pequeñas
(selecciones, estadios, árbitros y fases), porque las vamos a usar en
los merge para pasar los ids a nombres."""

"""Selecciones: quitamos los equipos sin team_id (equipos inventados o clubes
que no juegan un Mundial: Groenlandia, Tibet, Real Madrid...) y los duplicados.
Para los cruces solo nos hace falta el id y el nombre."""
df_teams = df_teams.dropna(subset=["team_id"]).drop_duplicates(subset=["team_id"])
df_teams["team_id"] = df_teams["team_id"].astype(int)
tabla_equipos = df_teams[["team_id", "team_name"]]

"""Estadios: quitamos duplicados y ponemos el país en mayúsculas ("usa" -> "USA").
La capacidad tiene valores raros (-1, 500000) pero no la usamos en el resultado."""
df_venues = df_venues.drop_duplicates(subset=["venue_id"])
df_venues["country"] = df_venues["country"].str.upper()
tabla_estadios = df_venues[["venue_id", "stadium_name", "city", "country"]]

"""Árbitros: el fichero trae la columna referee_id repetida y filas
duplicadas, así que nos quedamos con una sola de cada."""
df_referees = df_referees.drop_duplicates(subset=["referee_id"])
tabla_arbitros = df_referees[["referee_id", "name"]]

"""Fases del torneo: quitamos duplicados, limpiamos los espacios que sobran
en el nombre ("Quarter-finals ") y pasamos la ronda a español."""
df_stages = df_stages.drop_duplicates(subset=["stage_id"])
df_stages["stage_name"] = df_stages["stage_name"].str.strip()
rondas = {
    "Group Stage": "Fase de Grupos",
    "Round of 32": "Dieciseisavos",
    "Round of 16": "Octavos",
    "Quarter-finals": "Cuartos",
    "Semi-finals": "Semifinal",
    "Third-place match": "Tercer Puesto",
    "Final": "Final",
}
df_stages["ronda"] = df_stages["stage_name"].replace(rondas)
tabla_fases = df_stages[["stage_id", "ronda"]]


"""DataFrame partidos

Primero quitamos las 6 filas duplicadas (partidos repetidos al final
del fichero con el mismo match_id)."""
df_matches = df_matches.drop_duplicates(subset=["match_id"])

"""Cruzamos con las tablas de consulta para cambiar los ids por nombres."""
partidos = df_matches.copy()
partidos = partidos.merge(tabla_fases, on="stage_id", how="left")
partidos = partidos.merge(tabla_estadios, on="venue_id", how="left")
partidos = partidos.merge(
    tabla_equipos.rename(columns={"team_id": "home_team_id", "team_name": "seleccion_local"}),
    on="home_team_id", how="left",
)
partidos = partidos.merge(
    tabla_equipos.rename(columns={"team_id": "away_team_id", "team_name": "seleccion_visitante"}),
    on="away_team_id", how="left",
)
partidos = partidos.merge(
    tabla_arbitros.rename(columns={"name": "arbitro_partido"}),
    on="referee_id", how="left",
)

"""prorroga: SI cuando el partido no acabó en los 90 minutos
(se decidió en la prórroga "AET" o en los penaltis)."""
partidos["prorroga"] = partidos["result_type"].apply(
    lambda x: "NO" if x == "Regular" else "SI"
)

"""Los penaltis vienen multiplicados por 10 (30.0 = 3 penaltis marcados), es un
error de escala, así que los dividimos entre 10. Si el partido no llegó a penaltis
el valor es nulo y lo ponemos a 0, como pide el enunciado ("0 si no aplica")."""
partidos["penalty_local"] = (partidos["home_penalty_score"] / 10).fillna(0).astype(int)
partidos["penalty_visitante"] = (partidos["away_penalty_score"] / 10).fillna(0).astype(int)

"""Hay un partido sin árbitro. Como no se pide imputarlo, lo
ponemos como "Desconocido" para no dejar un nulo."""
partidos["arbitro_partido"] = partidos["arbitro_partido"].fillna("Desconocido")


"""Fecha del partido con expresiones regulares

La columna date mezcla muchos formatos distintos:
  11/06/2026 | 06-15-2026 | 14.06.2026 | 20260614 | 2026-06-13T19:00:00Z
  12 June 2026 | June 13, 2026 | Jun 14 2026 | 13-jun-26 | 14 de junio de 2026
Con re.fullmatch vemos qué patrón tiene cada fila, sacamos día, mes y año con
grupos y construimos fecha_partido como una fecha de verdad, que en el Excel
se ve como dd/mmmm/aa (por ejemplo 11/junio/26)."""

meses_en = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11, "december": 12,
}
meses_abr = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
             "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12}
meses_es = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6,
            "julio": 7, "agosto": 8, "septiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12}


def ordenar_dia_mes(a, b):
    """Decide si la fecha está como dd/mm o como mm/dd.

    El Mundial se juega en junio (6) y julio (7) de 2026: si el segundo número
    no es junio ni julio (por ejemplo 06/12), la fecha está en formato americano
    mm/dd y hay que darle la vuelta. El único caso en el que valen las dos
    lecturas es 06.07.2026 (partido 93): lo leemos como 6 de julio, que es lo
    correcto porque las fechas con punto del fichero son europeas y ese partido
    es de octavos (del 4 al 7 de julio)."""
    if b in (6, 7):
        return a, b
    return b, a


def convertir_fecha(texto):
    """Devuelve (dia, mes, anio) a partir del texto de la fecha. Probamos
    los patrones uno a uno y si ninguno encaja devolvemos None."""
    texto = texto.strip()

    """ISO: 2026-06-13T19:00:00Z"""
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})T.*", texto)
    if m:
        return int(m.group(3)), int(m.group(2)), int(m.group(1))

    """Todo junto: 20260614"""
    m = re.fullmatch(r"(\d{4})(\d{2})(\d{2})", texto)
    if m:
        return int(m.group(3)), int(m.group(2)), int(m.group(1))

    """Números con separador: 11/06/2026, 06-15-2026, 14.06.2026"""
    m = re.fullmatch(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})", texto)
    if m:
        dia, mes = ordenar_dia_mes(int(m.group(1)), int(m.group(2)))
        return dia, mes, int(m.group(3))

    """Mes abreviado con guiones: 13-jun-26"""
    m = re.fullmatch(r"(\d{1,2})-([A-Za-z]{3})-(\d{2})", texto)
    if m:
        return int(m.group(1)), meses_abr[m.group(2).lower()], 2000 + int(m.group(3))

    """En español: 14 de junio de 2026"""
    m = re.fullmatch(r"(\d{1,2}) de ([a-záéíóú]+) de (\d{4})", texto, re.IGNORECASE)
    if m:
        return int(m.group(1)), meses_es[m.group(2).lower()], int(m.group(3))

    """En inglés con el día delante: 12 June 2026"""
    m = re.fullmatch(r"(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})", texto)
    if m:
        return int(m.group(1)), meses_en[m.group(2).lower()], int(m.group(3))

    """En inglés con el mes delante: June 13, 2026 o Jun 14 2026"""
    m = re.fullmatch(r"([A-Za-z]+)\s+(\d{1,2}),?\s+(\d{4})", texto)
    if m:
        mes_txt = m.group(1).lower()
        mes = meses_en.get(mes_txt, meses_abr.get(mes_txt[:3]))
        return int(m.group(2)), mes, int(m.group(3))

    return None


"""Aplicamos la función a toda la columna. Con el día, mes y año que saca la
regex construimos una fecha real (datetime64[ns]) en vez de un texto, así en
los bloques 2 y 3 se puede ordenar, filtrar o restar fechas. El formato
dd/mmmm/aa se le pone al exportar a Excel (al final del script)."""
fechas = partidos["date"].apply(convertir_fecha)
print("\nFechas sin patrón reconocido:", fechas.isna().sum())
partidos["fecha_partido"] = pd.to_datetime(
    fechas.apply(lambda f: pd.Timestamp(year=f[2], month=f[1], day=f[0]))
).astype("datetime64[ns]")

"""Comprobamos que todas las fechas caen dentro del Mundial (del 11 de junio
al 19 de julio de 2026) y que no se pierde ninguna. Tiene que salir 0."""
fuera = ~partidos["fecha_partido"].between("2026-06-11", "2026-07-19")
print("Fechas fuera del calendario del Mundial:", fuera.sum())
print("Ejemplo de conversión:")
print(partidos[["date", "fecha_partido"]].head(12))

"""Nos quedamos solo con las 13 columnas que pide el enunciado y
ponemos match_id como índice (index_partido: 1, 2, 3...)."""
partidos = partidos.rename(columns={
    "match_id": "index_partido",
    "stadium_name": "estadio",
    "city": "ciudad_partido",
    "country": "pais_partido",
    "home_score": "marcador_local",
    "away_score": "marcador_visitante",
})
partidos = partidos.set_index("index_partido")[[
    "fecha_partido", "ronda", "estadio", "ciudad_partido", "pais_partido",
    "seleccion_local", "seleccion_visitante", "marcador_local",
    "marcador_visitante", "prorroga", "penalty_local", "penalty_visitante",
    "arbitro_partido",
]]

print("\nDataFrame partidos:")
print(partidos.info())
print(partidos.head())


"""DataFrame jugadores

Los dos ficheros de jugadores tienen el mismo player_id (los mismos 1248
jugadores y en el mismo orden), así que los unimos por esa columna.
En player_stats los nombres salen con caracteres raros por la codificación
(JosŽ Raœl Rangel), por eso usamos los nombres de squads_and_players..."""
jugadores = df_squads.merge(
    df_stats.drop(columns=["player_name", "team_id", "position"]),
    on="player_id", how="left",
)

"""...menos en 7 jugadores, que en squads salen cortados como "Mc" (McTominay,
McKennie...). A esos les ponemos el nombre de player_stats, que ahí sí está
bien porque no llevan acentos."""
mask_mc = jugadores["player_name"] == "Mc"
nombres_stats = df_stats.set_index("player_id")["player_name"]
jugadores.loc[mask_mc, "player_name"] = jugadores.loc[mask_mc, "player_id"].map(nombres_stats)
print("\nNombres 'Mc' corregidos:", mask_mc.sum())

"""Añadimos el nombre de la selección cruzando con la tabla de equipos."""
jugadores = jugadores.merge(
    tabla_equipos.rename(columns={"team_name": "seleccion_nacional"}),
    on="team_id", how="left",
)

"""Los jugadores que no jugaron ningún partido tienen las estadísticas a nulo.
No es información perdida, es que no jugaron, así que ponemos 0. Pasa lo mismo
con paradas y goles concedidos en los jugadores de campo (solo tienen sentido
en porteros), también 0."""
for col in ["goals", "assists", "yellow_cards", "red_cards",
            "saves", "goals_conceded"]:
    jugadores[col] = jugadores[col].fillna(0)

"""Un valor de mercado de 0 euros no tiene sentido para un jugador
de un Mundial, así que lo tratamos como nulo y lo imputamos después."""
jugadores.loc[jugadores["market_value_eur"] == 0, "market_value_eur"] = None

"""Una calificación media de 0 (sobre 10) también es un valor anómalo: son
jugadores que jugaron 1 o 2 minutos y no llegaron a tener nota. La pasamos a
nulo y la imputamos por regresión más adelante."""
jugadores.loc[jugadores["average_rating"] == 0, "average_rating"] = None

"""Cambiamos los nombres de las columnas a los que pide el enunciado."""
jugadores = jugadores.rename(columns={
    "player_name": "nombre_jugador",
    "club_team": "club_jugador",
    "caps": "partidos_seleccion",
    "position": "posicion",
    "market_value_eur": "valor_mercado",
    "matches_played": "partidos_jugados",
    "minutes_played": "minutos_jugados",
    "goals": "goles",
    "assists": "asistencias",
    "shots": "tiros",
    "yellow_cards": "tarjetas_amarillas",
    "red_cards": "tarjetas_rojas",
    "saves": "paradas",
    "goals_conceded": "goles_concedidos",
    "average_rating": "calificacion_media",
})

"""Los contadores tienen que ser números enteros."""
for col in ["goles", "asistencias", "tarjetas_amarillas", "tarjetas_rojas",
            "paradas", "goles_concedidos"]:
    jugadores[col] = jugadores[col].astype(int)


"""DataFrame eventos

Hay filas totalmente vacías (con event_id negativo y todo lo demás nulo), así
que las quitamos. También hay eventos repetidos con el mismo event_id y nos
quedamos con el primero.
Algunas de esas filas vacías están justo en el hueco de un evento que falta en
la numeración (event_id 61, 588, 599, 657 y 820). Ese evento se perdió en el
propio CSV y no se puede recuperar, así que no nos lo inventamos. Por eso el
partido 8 (Australia 2-0 Türkiye) solo tiene 1 de sus 2 goles y en la tanda
del partido 76 falta un penalti marcado."""
eventos = df_eventos.dropna(subset=["match_id", "event_type"])
eventos = eventos.drop_duplicates(subset=["event_id"])
print("\nEventos tras quitar vacíos y duplicados:", len(eventos))

"""Tipos de evento: "Review VAR" y "VAR Review" son lo mismo escrito
de dos formas. Aprovechamos para pasarlos todos a español."""
tipos_evento = {
    "Goal": "Gol",
    "Assist": "Asistencia",
    "Yellow Card": "Tarjeta Amarilla",
    "Red Card": "Tarjeta Roja",
    "VAR Review": "Revision VAR",
    "Review VAR": "Revision VAR",
    "Penalty Shootout Goal": "Penalti Marcado",
    "Penalty Shootout Miss": "Penalti Fallado",
}
eventos["event_type"] = eventos["event_type"].replace(tipos_evento)
print(eventos["event_type"].value_counts())

"""Minutos anómalos: un partido dura como mucho 120 minutos (el minuto 121 se
usa para la tanda de penaltis, así que ese lo dejamos). Los minutos negativos
(-45, -10...) y los exagerados (301, 420, 999...) son errores y los pasamos a
nulo. No borramos esas filas porque el enunciado dice que los minutos que
falten se imputan más adelante por interpolación."""
mask_minuto_malo = (eventos["minute"] < 1) | (eventos["minute"] > 121)
print("Minutos anómalos pasados a nulo:", mask_minuto_malo.sum())
eventos.loc[mask_minuto_malo, "minute"] = None

"""Añadimos el nombre del jugador y la selección del evento.
Los goles en propia puerta vienen como "Goal" con el team_id de la selección
que suma el gol y el jugador del equipo rival que lo metió (14 casos).
Cogemos seleccion_evento del team_id del evento para que los goles de cada
selección cuadren con los marcadores."""
eventos = eventos.merge(
    jugadores[["player_id", "nombre_jugador"]], on="player_id", how="left",
)
eventos = eventos.merge(
    tabla_equipos.rename(columns={"team_id": "team_id", "team_name": "seleccion_evento"}),
    on="team_id", how="left",
)

"""Dejamos las 5 columnas que se piden con un índice 1, 2, 3..."""
eventos = eventos.rename(columns={
    "minute": "minuto_evento",
    "match_id": "index_partido",
    "event_type": "tipo_evento",
})
eventos = eventos[["minuto_evento", "index_partido", "nombre_jugador",
                   "tipo_evento", "seleccion_evento"]]
eventos["index_partido"] = eventos["index_partido"].astype(int)
eventos.index = range(1, len(eventos) + 1)
eventos.index.name = "index_evento"

"""Comprobación: los goles de cada partido según los eventos tienen que
coincidir con el marcador (la tanda de penaltis va aparte como "Penalti
Marcado"). Esto solo lo mostramos, no cambia nada. Sale el partido 8 por
el evento que falta en el CSV."""
goles_eventos = eventos[eventos["tipo_evento"] == "Gol"].groupby("index_partido").size()
goles_marcador = partidos["marcador_local"] + partidos["marcador_visitante"]
diferencias = goles_marcador - goles_eventos.reindex(partidos.index, fill_value=0)
print("Goles según marcadores:", goles_marcador.sum(), "| eventos Gol:", len(eventos[eventos["tipo_evento"] == "Gol"]))
print("Partidos donde no cuadran:", list(diferencias[diferencias != 0].index))
print("Eventos de partidos inexistentes:", (~eventos["index_partido"].isin(partidos.index)).sum())


"""Imputación de datos

valor_mercado: imputación por la media de la misma selección.
Agrupamos por selección y rellenamos cada nulo con la media del valor de
mercado de sus compañeros de selección (como la imputación por grupos que
vimos en clase)."""
print("\nNulos en valor_mercado antes de imputar:", jugadores["valor_mercado"].isna().sum())
jugadores["valor_mercado"] = (
    jugadores.groupby("seleccion_nacional")["valor_mercado"]
    .apply(lambda x: x.fillna(x.mean()))
    .reset_index(level=0, drop=True)
)
jugadores["valor_mercado"] = jugadores["valor_mercado"].round(2)
print("Nulos en valor_mercado después:", jugadores["valor_mercado"].isna().sum())

"""calificacion_media: imputación por regresión.
La nota depende de las estadísticas del jugador, pero lo que cuenta no es lo
mismo para un portero (paradas, goles encajados) que para un jugador de campo
(goles, asistencias, tarjetas). Por eso hacemos dos regresiones lineales
separadas, como aconseja el enunciado.

El enunciado pide completar todos los datos que faltan en esta columna, así
que también imputamos a los 213 jugadores que no jugaron ningún partido. Como
todas sus estadísticas son 0, la regresión les da el término independiente
(unos 6,6), que es casi la media del torneo, ni les sube ni les baja.
Hay que tener en cuenta que esa nota no mide un rendimiento real. Se les
reconoce porque tienen minutos_jugados = 0, así que en los bloques 2 y 3 es
mejor quitarlos al calcular medias de calificación (el análisis 4 ya pide
mínimo 180 minutos). Las notas que ya estaban bien no se tocan, solo se
rellenan los nulos."""

col_campo = ["goles", "asistencias", "tarjetas_amarillas", "tarjetas_rojas"]
col_portero = ["paradas", "goles_concedidos"]

for posiciones, columnas in [(["GK"], col_portero),
                             (["DEF", "MID", "FWD"], col_campo)]:
    grupo = jugadores["posicion"].isin(posiciones)

    """Entrenamos con los jugadores del grupo que sí tienen nota"""
    train = jugadores[grupo & jugadores["calificacion_media"].notna()]
    modelo = LinearRegression().fit(train[columnas], train["calificacion_media"])

    """Y predecimos la nota de los del grupo que no la tienen"""
    mask = grupo & jugadores["calificacion_media"].isna()
    jugadores.loc[mask, "calificacion_media"] = modelo.predict(jugadores.loc[mask, columnas])
    print(f"Calificaciones imputadas por regresión ({posiciones}): {mask.sum()}")

"""La nota tiene que estar entre 0 y 10, por si la regresión se sale."""
jugadores["calificacion_media"] = jugadores["calificacion_media"].clip(0, 10).round(2)

"""tiros: hay jugadores que jugaron pero no tienen el dato de tiros. El
enunciado no dice qué técnica usar aquí, así que hacemos lo mismo con una
regresión usando goles y minutos (que están relacionados con los tiros) para
no dejar nulos. Un jugador no puede tener menos tiros que goles, por eso
ponemos el clip. A los que no jugaron les ponemos 0."""
mask_tiros = (jugadores["partidos_jugados"] > 0) & (jugadores["tiros"].isna())
train = jugadores[jugadores["tiros"].notna()]
modelo_tiros = LinearRegression().fit(train[["goles", "minutos_jugados"]], train["tiros"])
pred = modelo_tiros.predict(jugadores.loc[mask_tiros, ["goles", "minutos_jugados"]])
jugadores.loc[mask_tiros, "tiros"] = pred.round(0)
jugadores["tiros"] = jugadores["tiros"].fillna(0)
jugadores["tiros"] = jugadores["tiros"].clip(lower=jugadores["goles"]).astype(int)
print("Tiros imputados por regresión:", mask_tiros.sum())

"""Dejamos jugadores con nombre_jugador como índice y las 15 columnas."""
jugadores = jugadores.set_index("nombre_jugador")[[
    "seleccion_nacional", "club_jugador", "partidos_seleccion", "posicion",
    "valor_mercado", "partidos_jugados", "minutos_jugados", "goles",
    "asistencias", "tiros", "tarjetas_amarillas", "tarjetas_rojas",
    "paradas", "goles_concedidos", "calificacion_media",
]]

print("\nDataFrame jugadores:")
print(jugadores.info())
print(jugadores.head())

"""minuto_evento: imputación por interpolación.
Los eventos de cada partido están en orden, así que un minuto que falta tiene
que estar entre el del evento anterior y el del siguiente del mismo partido.
Agrupamos por partido e interpolamos de forma lineal. Si el hueco está al
principio o al final del partido la interpolación no llega, y lo rellenamos
con ffill/bfill (el valor de al lado), como hicimos en clase con la serie
temporal."""
print("\nNulos en minuto_evento antes de imputar:", eventos["minuto_evento"].isna().sum())
eventos["minuto_evento"] = (
    eventos.groupby("index_partido")["minuto_evento"]
    .apply(lambda x: x.interpolate("linear").ffill().bfill())
    .reset_index(level=0, drop=True)
)
eventos["minuto_evento"] = eventos["minuto_evento"].round(0).astype(int)
print("Nulos en minuto_evento después:", eventos["minuto_evento"].isna().sum())

print("\nDataFrame eventos:")
print(eventos.info())
print(eventos.head(12))


"""Exportación a Excel

fecha_partido se guarda en el Excel como fecha (no como texto) y le ponemos
un formato de celda para que se vea como dd/mmmm/aa. Excel escribe los meses
en el idioma del ordenador que abre el archivo, así que con el prefijo
[$-0C0A] (el código de español de España) hacemos que salgan siempre en
español (11/junio/26). Power BI no usa este formato: lee la columna como fecha
y allí se elige cómo se ve."""
with pd.ExcelWriter("partidosWC26.xlsx", engine="openpyxl") as writer:
    partidos.to_excel(writer)
    hoja = writer.sheets["Sheet1"]

    """La columna B es fecha_partido (la A es el índice). Nos saltamos
    la cabecera y le damos el formato a cada celda de fecha."""
    for celda in hoja["B"][1:]:
        celda.number_format = "[$-0C0A]dd/mmmm/yy"

eventos.to_excel("eventosWC26.xlsx")
jugadores.to_excel("jugadoresWC2026.xlsx")
print("\nExportados: partidosWC26.xlsx, eventosWC26.xlsx y jugadoresWC2026.xlsx")
