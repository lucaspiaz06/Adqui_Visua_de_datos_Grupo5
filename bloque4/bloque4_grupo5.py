"""Adquisición y Visualización de Datos. Bloque 4. Grupo 5.
Carlos Montero y Lucas Piñon.

Dashboard:             python -m streamlit run bloque4_grupo5.py
Extracción geográfica: python bloque4_grupo5.py --estadios datos/partidosWC26.xlsx
Extracción de fútbol:  python bloque4_grupo5.py --futbol
Tablas y conclusiones: python bloque4_grupo5.py --exportar

Las consultas se guardan en JSON para no repetirlas. La clave API_FOOTBALL_KEY
se obtiene del entorno o del archivo .env, que nunca debe subirse a Git.
Documentación y límites: APIS_Y_METODO.md, en la carpeta documentacion.
"""

import argparse
import hashlib
import getpass
import json
import math
import os
import re
import time
import unicodedata
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import requests

BASE = Path(__file__).resolve().parent
SCRIPT = Path(__file__).name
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
    texto = str(texto)
    # Algunas respuestas contienen texto UTF-8 interpretado como Latin-1.
    # Se repara solo cuando la conversión es válida; no se adivinan letras.
    for _ in range(2):
        if not any(c in texto for c in ["Ã", "Â", "â"]):
            break
        try:
            texto = texto.encode("latin1").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            break
    texto = texto.replace("'", "").replace("’", "")
    # Algunos nombres del Excel unen un apellido en mayúsculas al nombre:
    # GUIMARAESBruno -> GUIMARAES Bruno. También se separa MacAllister.
    texto = re.sub(r"(?<=[A-ZÀ-ÖØ-Þ]{2})(?=[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ])", " ", texto)
    texto = re.sub(r"(?<=[a-zà-öø-ÿ])(?=[A-ZÀ-ÖØ-Þ])", " ", texto)
    texto = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    texto = re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", texto.lower())).strip()
    return re.sub(r"\bjr\b", "junior", texto)


def clave_club(texto):
    # FC, CF, etc. no distinguen al club. El resto del nombre se conserva.
    texto = re.sub(r"\b(c f|f c|a c|s c|c d)\b", lambda m: m[0].replace(" ", ""), normalizar(texto))
    return " ".join(p for p in texto.split()
                    if p not in {"fc", "cf", "ac", "sc", "afc", "cd", "fk", "sk"})


def clave_pais(texto):
    """Equivalencias lingüísticas, no una lista fija de selecciones del gráfico."""
    clave = normalizar(texto)
    return {"united states": "usa", "united states of america": "usa", "czech republic": "czechia",
            "ivory coast": "cote d ivoire", "dr congo": "congo dr", "iran": "ir iran",
            "cape verde": "cabo verde", "turkey": "turkiye", "korea republic": "south korea"}.get(clave, clave)


def guardar_json(ruta, contenido):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    temporal = ruta.with_suffix(".tmp")
    temporal.write_text(json.dumps(contenido, ensure_ascii=False, indent=2), encoding="utf-8")
    temporal.replace(ruta)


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


def configurar_clave():
    """Se ejecuta en el terminal del propietario: la entrada no se muestra."""
    clave = getpass.getpass("Clave de API-Football (entrada oculta): ").strip()
    if not clave or any(c.isspace() for c in clave):
        raise ValueError("La clave está vacía o contiene espacios.")
    ruta = BASE / ".env"
    # Crear con permisos privados antes de escribir, también si ya existía.
    descriptor = os.open(ruta, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    if hasattr(os, "fchmod"):
        os.fchmod(descriptor, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as archivo:
        archivo.write("API_FOOTBALL_KEY=" + clave + "\n")
    ruta.chmod(0o600)
    print("Clave configurada localmente. .env está excluido de Git.")


class LimiteConsultas(RuntimeError):
    """La cuota o el presupuesto local impide continuar esta ejecución."""


class ErrorFootball(RuntimeError):
    """Consulta rechazada; otras competiciones pueden seguir disponibles."""


class ClienteFootball:
    """GET con caché persistente, espera entre llamadas y límite por ejecución."""

    def __init__(self, clave, cache, max_consultas=90):
        self.clave, self.cache = clave, cache
        self.max_consultas = max_consultas
        self.consultas = 0
        self.ultima = 0.0
        self.sesion = requests.Session()
        self.paginacion = []

    def estado(self):
        """La consulta de estado no consume cuota ni guarda datos de la cuenta."""
        if not self.clave:
            raise ValueError("Configura API_FOOTBALL_KEY o ejecuta --configurar-clave.")
        time.sleep(max(0, 6.2 - (time.monotonic() - self.ultima)))
        respuesta = self.sesion.get("https://v3.football.api-sports.io/status",
            headers={"x-apisports-key": self.clave}, timeout=40)
        self.ultima = time.monotonic()
        respuesta.raise_for_status()
        datos = respuesta.json()
        if datos.get("errors") or not datos.get("response"):
            raise ValueError("No se ha podido validar la clave ni consultar la cuota de API-Football.")
        cuenta = datos["response"]
        return {"plan": cuenta.get("subscription", {}).get("plan", ""),
                "usadas": int(cuenta["requests"]["current"]), "limite": int(cuenta["requests"]["limit_day"])}

    def consultar(self, recurso, parametros):
        identificador = json.dumps([recurso, parametros], sort_keys=True)
        nombre = hashlib.sha256(identificador.encode()).hexdigest() + ".json"
        ruta = self.cache / nombre
        if ruta.exists():
            return leer_json(ruta, {})["datos"]
        if not self.clave:
            raise ValueError(f"Falta API_FOOTBALL_KEY en el entorno o en el archivo .env junto a {SCRIPT}.")
        if self.consultas >= self.max_consultas:
            raise LimiteConsultas("Límite de esta ejecución alcanzado. Se conserva la caché; continúa cuando se renueve la cuota.")
        # El plan gratuito limita también las peticiones por minuto.
        time.sleep(max(0, 6.2 - (time.monotonic() - self.ultima)))
        respuesta = self.sesion.get("https://v3.football.api-sports.io/" + recurso,
                                    params=parametros, headers={"x-apisports-key": self.clave}, timeout=40)
        self.consultas += 1
        self.ultima = time.monotonic()
        if respuesta.status_code == 429:
            raise LimiteConsultas("API-Football: cuota o límite por minuto alcanzado; no se reintenta automáticamente.")
        if respuesta.status_code == 401:
            raise ValueError("API-Football no acepta la clave configurada (HTTP 401).")
        if respuesta.status_code == 403:
            raise ErrorFootball("API-Football: consulta no permitida (HTTP 403).")
        respuesta.raise_for_status()
        datos = respuesta.json()
        # La API puede devolver HTTP 200 y un error de cuota/temporada en 'errors'.
        if datos.get("errors"):
            errores = json.dumps(datos["errors"], ensure_ascii=False)
            if self.clave:
                errores = errores.replace(self.clave, "[clave oculta]")
            claves_error = {str(c).lower() for c in datos["errors"]} if isinstance(datos["errors"], dict) else set()
            if claves_error & {"token", "key", "authentication"}:
                raise ValueError("API-Football no acepta la credencial configurada; revisa la clave local.")
            if claves_error & {"requests", "ratelimit"} or any(palabra in errores.lower() for palabra in ["rate limit", "ratelimit", "request limit", "daily limit"]):
                raise LimiteConsultas("API-Football: " + errores)
            raise ErrorFootball("API-Football ha rechazado la consulta: " + errores)
        guardar_json(ruta, {"fecha_utc": datetime.now(timezone.utc).isoformat(),
                           "recurso": recurso, "parametros": parametros, "datos": datos})
        print(f"Consulta {self.consultas}/{self.max_consultas} · {recurso}: "
              f"{len(datos.get('response', []))} registros recibidos.", flush=True)
        return datos

    def paginas(self, recurso, parametros, max_paginas=None):
        pagina = 1
        total, filas = 0, 0
        while True:
            datos = self.consultar(recurso, dict(parametros, page=pagina))
            total = int(datos.get("paging", {}).get("total", 1))
            filas += len(datos.get("response", []))
            yield from datos.get("response", [])
            if pagina >= total or (max_paginas is not None and pagina >= max_paginas):
                break
            pagina += 1
        self.paginacion.append({"recurso": recurso, "parametros": parametros,
            "paginas_leidas": pagina, "paginas_totales": total, "registros": filas,
            "completa": pagina >= total})


def descargar_futbol(cache, temporada_mundial, temporada_ligas, max_consultas, max_paginas=3):
    """Reproduce el plan de consultas reales y conserva cada respuesta original.

    consultas_api.csv contiene recurso y parámetros, incluidas las páginas.
    Agrupa catálogos de cientos de clubes y perfiles de hasta 250 jugadores.
    La cobertura de cada consulta se publica en la auditoría; no se supone que
    tres páginas constituyan la totalidad de la base de datos del proveedor.
    """
    plan = pd.read_csv(BASE / "datos/consultas_api.csv")
    permitidos = {"teams", "teams/countries", "leagues", "players", "players/profiles"}
    consultas = [(fila["recurso"], json.loads(fila["parametros"])) for fila in plan.to_dict("records")]
    if any(recurso not in permitidos for recurso, _ in consultas):
        raise ValueError("El plan contiene un recurso API no previsto.")
    api = ClienteFootball(obtener_clave(), cache, max_consultas)
    # Una reproducción con todos los JSON incluidos no necesita ni clave ni red.
    # Solo se valida la cuenta cuando realmente faltan respuestas por descargar.
    faltan = any(not (cache / (hashlib.sha256(json.dumps([r, p], sort_keys=True).encode()).hexdigest()
                 + ".json")).exists() for r, p in consultas)
    estado = {"plan": "No consultado: caché completa", "usadas": None, "limite": None}
    if faltan:
        estado = api.estado()
        api.max_consultas = min(max_consultas, max(0, estado["limite"] - estado["usadas"]))
        if estado["plan"].lower() == "free":
            max_paginas = min(max_paginas, 3)
    incidencias, resueltas, omitidas = [], 0, 0
    try:
        for recurso, parametros in consultas:
            if int(parametros.get("page", 1)) > max_paginas:
                omitidas += 1
                continue
            try:
                # consultar comprueba primero la caché; si ya está guardada,
                # la respuesta se puede leer aunque la cuota nueva sea cero.
                api.consultar(recurso, parametros)
                resueltas += 1
            except ErrorFootball as error:
                incidencias.append({"recurso": recurso, "parametros": parametros, "motivo": str(error)})
                print(str(error), flush=True)
    except LimiteConsultas as error:
        incidencias.append({"motivo": str(error)})
        print(str(error), flush=True)
    finally:
        guardar_json(cache / "estado_extraccion.json", {"fecha_utc": datetime.now(timezone.utc).isoformat(),
            "temporada_mundial": temporada_mundial, "temporada_ligas": temporada_ligas,
            "cuota_inicial": estado, "consultas_nuevas": api.consultas,
            "consultas_plan": len(plan), "consultas_resueltas": resueltas,
            "paginas_omitidas": omitidas, "incidencias": incidencias})
    print(f"Consultas resueltas, incluida la caché: {resueltas}/{len(plan)}. "
          f"Peticiones nuevas: {api.consultas}. Se conserva toda la información válida.")


def catalogo_api(cache, temporada_mundial, temporada_ligas):
    """Fechas inmutables de perfiles; ligas únicamente de la temporada pedida."""
    personas, equipos, competiciones = [], {}, {}
    for ruta in sorted(cache.glob("*.json")):
        registro = leer_json(ruta, {})
        recurso, parametros = registro.get("recurso"), registro.get("parametros", {})
        liga, temporada = parametros.get("league"), parametros.get("season")
        temporada_correcta = ((liga == 1 and temporada == temporada_mundial)
                               or (liga in LIGAS and temporada == temporada_ligas))
        for fila in registro.get("datos", {}).get("response", []):
            if recurso == "teams":
                equipo = fila["team"]
                if equipo.get("national"):
                    continue
                equipos[equipo["id"]] = {"id_club": equipo["id"], "club_api": equipo["name"],
                    "pais_api": equipo.get("country", ""), "clave_club": clave_club(equipo["name"]),
                    "fuente_equipo": ruta.name}
                if liga in LIGAS and temporada == temporada_ligas:
                    competiciones.setdefault(equipo["id"], []).append((LIGAS[liga], ruta.name))
            if recurso == "leagues" and parametros.get("team"):
                # Este recurso devuelve las temporadas en las que ese equipo
                # participa en cada competición. No se confunde con un catálogo
                # de temporadas globales ni se consulta una estadística de pago.
                temporadas = {s["year"] for s in fila.get("seasons", [])}
                if temporada_ligas in temporadas and fila["league"]["type"] == "League":
                    competiciones.setdefault(int(parametros["team"]), []).append(
                        (LIGAS.get(fila["league"]["id"], OTRAS), ruta.name))
            if recurso in ["players", "players/profiles"]:
                p = fila.get("player", fila)
                nombres = {p.get("name", ""), " ".join(filter(None, [p.get("firstname"), p.get("lastname")]))}
                estadisticas = fila.get("statistics", [])
                for nombre in nombres - {""}:
                    for estadistica in estadisticas or [{}]:
                        personas.append({"id_api": p["id"], "nombre_api": nombre,
                            "clave_nombre": normalizar(nombre),
                            "fecha_nacimiento": (p.get("birth") or {}).get("date"),
                            "club_api": estadistica.get("team", {}).get("name", ""),
                            "id_club": estadistica.get("team", {}).get("id"),
                            "liga_api": estadistica.get("league", {}).get("id") if temporada_correcta else None,
                            "consulta_liga": liga,
                            "fuente_fecha": ruta.name, "nacionalidad_api": p.get("nationality", "")})
    clubes = []
    # Para clubes de asociaciones ajenas a las cinco ligas, el país permite
    # descartar esas ligas. Se excluyen jurisdicciones con clubes transfronterizos.
    excepciones = {"england", "france", "germany", "italy", "spain", "wales", "monaco",
                   "andorra", "san marino", "liechtenstein", "guernsey", "jersey"}
    for identificador, equipo in equipos.items():
        opciones = competiciones.get(identificador, [])
        grandes = {nombre for nombre, _ in opciones if nombre in LIGAS.values()}
        equipo.update(liga=SIN_CLASIFICAR, fuente_liga="", metodo_liga="Pendiente")
        if len(grandes) == 1:
            equipo.update(liga=next(iter(grandes)), fuente_liga="; ".join(sorted({r for _, r in opciones})),
                          metodo_liga=f"Participación API en la temporada {temporada_ligas}/{str(temporada_ligas+1)[-2:]}")
        elif not grandes and opciones:
            equipo.update(liga=OTRAS, fuente_liga="; ".join(sorted({r for _, r in opciones})),
                          metodo_liga="Competición de liga API fuera de las cinco")
        elif not opciones and equipo["pais_api"] and normalizar(equipo["pais_api"]) not in excepciones:
            equipo.update(liga=OTRAS, fuente_liga=equipo["fuente_equipo"],
                          metodo_liga="Deducción por país del club API, con excepciones transfronterizas")
        clubes.append(equipo)
    return pd.DataFrame(personas, columns=["id_api", "nombre_api", "clave_nombre", "fecha_nacimiento",
        "club_api", "id_club", "liga_api", "consulta_liga", "fuente_fecha", "nacionalidad_api"]), pd.DataFrame(clubes,
        columns=["id_club", "club_api", "pais_api", "clave_club", "fuente_equipo", "liga", "fuente_liga", "metodo_liga"])


def enriquecer(jugadores, personas, clubes, carpeta):
    """Une nombres normalizados solo si identifican a una única persona.

    Los homónimos y nombres sin correspondencia quedan pendientes; no se usa
    coincidencia aproximada para asignar fechas. equivalencias_jugadores.csv
    permite confirmar nombre+selección+club -> ID API tras revisión manual.
    """
    equivalencias = carpeta / "equivalencias_jugadores.csv"
    confirmadas = pd.read_csv(equivalencias) if equivalencias.exists() else pd.DataFrame()
    ruta_equipos = carpeta / "equivalencias_equipos.csv"
    equivalencias_equipos = pd.read_csv(ruta_equipos) if ruta_equipos.exists() else pd.DataFrame()
    resultados = []
    por_nombre = {k: g for k, g in personas.groupby("clave_nombre")}
    for fila in jugadores.to_dict("records"):
        candidatos = por_nombre.get(normalizar(fila["nombre_jugador"]), personas.iloc[:0])
        metodo_fecha = "Nombre completo normalizado"
        # Los nombres incompletos o que mezclan apodo y nombre legal requieren
        # una equivalencia revisada. Coincidir en dos palabras no basta: por
        # ejemplo, Borja Iglesias también aparece en "Borja Valero Iglesias".
        if not confirmadas.empty:
            manual = confirmadas[(confirmadas["nombre_jugador"] == fila["nombre_jugador"])
                & (confirmadas["seleccion_nacional"] == fila["seleccion_nacional"])
                & (confirmadas["club_jugador"] == fila["club_jugador"])]
            if len(manual) == 1:
                candidatos = personas[personas["id_api"] == int(manual.iloc[0]["id_api"])]
                metodo_fecha = "Equivalencia revisada por nombre, selección y club"
        ids = candidatos["id_api"].dropna().unique()
        fechas = pd.to_datetime(candidatos["fecha_nacimiento"], errors="coerce").dropna().unique()
        fila.update(id_api=None, fecha_nacimiento=pd.NaT, estado_fecha="Sin correspondencia", fuente_fecha="", metodo_fecha=metodo_fecha)
        if len(ids) == 1 and len(fechas) == 1:
            fecha = pd.Timestamp(fechas[0])
            if pd.Timestamp("1900-01-01") <= fecha <= pd.Timestamp.today():
                fila.update(id_api=int(ids[0]), fecha_nacimiento=fecha, estado_fecha="Confirmada por API",
                            fuente_fecha="; ".join(sorted(candidatos.get("fuente_fecha", pd.Series(dtype=str)).dropna().unique())))
        elif len(ids) > 1 or len(fechas) > 1:
            fila["estado_fecha"] = "Ambigua: revisar"
        fila["liga"] = SIN_CLASIFICAR
        fila.update(id_club=None, club_api="", pais_club_api="", fuente_liga="", metodo_liga="Pendiente")
        # Una estadística de club que coincide con el club del Excel permite
        # confirmar la liga. Las estadísticas de la selección no se confunden
        # con las del club y un traspaso no duplica jugadores.
        if len(ids) == 1:
            coincidencias = candidatos[candidatos["club_api"].map(clave_club) == clave_club(fila["club_jugador"])]
            ligas = coincidencias["liga_api"].dropna().unique()
            if len(ligas) == 1:
                fila["liga"] = LIGAS.get(int(ligas[0]), OTRAS)
                fila["metodo_liga"] = "Estadística API con coincidencia del club y temporada"
        coincidencias_club = clubes[clubes["clave_club"] == clave_club(fila["club_jugador"])]
        if not equivalencias_equipos.empty:
            alias = equivalencias_equipos[equivalencias_equipos["club_jugador"] == fila["club_jugador"]]
            if len(alias) > 1:
                raise ValueError("Hay más de una equivalencia para el club " + fila["club_jugador"])
            if len(alias) == 1:
                coincidencias_club = clubes[clubes["id_club"] == int(alias.iloc[0]["id_club"])]
                # Si se agotó la cuota antes de descargar ese catálogo, la
                # equivalencia queda pendiente hasta que su respuesta esté disponible.
        if coincidencias_club["liga"].nunique() == 1 and ("id_club" not in coincidencias_club
                or coincidencias_club["id_club"].nunique() == 1):
            fila["liga"] = coincidencias_club["liga"].iloc[0]
            if "fuente_liga" in coincidencias_club:
                club = coincidencias_club.iloc[0]
                fila.update(id_club=club["id_club"], club_api=club["club_api"], pais_club_api=club["pais_api"],
                            fuente_liga=club["fuente_liga"], metodo_liga=club["metodo_liga"])
        elif not coincidencias_club.empty and coincidencias_club["liga"].eq(OTRAS).all():
            # La identidad sigue pendiente, pero la categoría es la misma para
            # todos los clubes homónimos. No se inventa un identificador de club.
            fila.update(liga=OTRAS, id_club=None,
                club_api=" / ".join(sorted(coincidencias_club["club_api"].unique())),
                pais_club_api=" / ".join(sorted(coincidencias_club["pais_api"].unique())),
                fuente_liga="; ".join(sorted(coincidencias_club["fuente_liga"].unique())),
                metodo_liga="Todos los clubes homónimos API están fuera de las cinco; identidad pendiente")
        resultados.append(fila)
    tabla = pd.DataFrame(resultados)
    repetidos = tabla["id_api"].notna() & tabla["id_api"].duplicated(keep=False)
    if repetidos.any():
        tabla.loc[repetidos, "id_api"] = None
        tabla.loc[repetidos, "fecha_nacimiento"] = pd.NaT
        tabla.loc[repetidos, "estado_fecha"] = "Ambigua: ID compartido por varias filas del Excel"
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
# Días medios de cada mes (febrero incluye los bisiestos): si el mes de nacimiento
# no influyera, cada mes recibiría jugadores en proporción a sus días.
DIAS_MES = [31, 28.25, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
TRIMESTRES = ["Ene-Mar", "Abr-Jun", "Jul-Sep", "Oct-Dic"]
# Asociación del país del club en la API -> liga de las cinco a la que podría pertenecer.
# Solo se usa para acotar los casos pendientes, nunca para clasificarlos.
PAIS_LIGA = {"england": LIGAS[39], "wales": LIGAS[39], "spain": LIGAS[140], "andorra": LIGAS[140],
             "germany": LIGAS[78], "italy": LIGAS[135], "san marino": LIGAS[135],
             "france": LIGAS[61], "monaco": LIGAS[61]}
HISTORICO = [("2018", 736, 385), ("2022", 831, 417)]  # Datos del enunciado


def chi2_sf(estadistico, grados):
    """P(X >= estadístico) en una chi-cuadrado. Serie de la gamma incompleta, sin SciPy."""
    if estadistico <= 0:
        return 1.0
    a, z = grados / 2, estadistico / 2
    termino = suma = 1 / a
    for n in range(1, 2000):
        termino *= z / (a + n)
        suma += termino
        if termino < suma * 1e-13:
            break
    inferior = math.exp(-z + a * math.log(z) - math.lgamma(a)) * suma
    return min(1.0, max(0.0, 1 - inferior))


def contraste_chi2(observados, pesos):
    """Bondad de ajuste frente a un reparto proporcional a 'pesos'."""
    n, total = sum(observados), sum(pesos)
    esperados = [n * w / total for w in pesos]
    estadistico = sum((o - e) ** 2 / e for o, e in zip(observados, esperados))
    return estadistico, chi2_sf(estadistico, len(observados) - 1), esperados


def intervalo_wilson(k, n, z=1.96):
    """Intervalo de confianza del 95 % para una proporción (Wilson)."""
    if not n:
        return 0.0, 0.0
    p = k / n
    centro = (p + z**2 / (2 * n)) / (1 + z**2 / n)
    margen = z * math.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / (1 + z**2 / n)
    return centro - margen, centro + margen


def resumen_nacimientos(tabla):
    fechas = pd.to_datetime(tabla["fecha_nacimiento"], errors="coerce")
    conteos = fechas.dt.month.value_counts().reindex(range(1, 13), fill_value=0).sort_index()
    n = int(fechas.notna().sum())
    resumen = pd.DataFrame({"mes": MESES, "jugadores": conteos.to_numpy()})
    resumen["porcentaje"] = resumen["jugadores"] / max(1, n) * 100
    resumen["esperado_uniforme"] = [n * d / sum(DIAS_MES) for d in DIAS_MES]
    return resumen


def analisis_nacimientos(tabla):
    """Contrastes y representatividad de la muestra de fechas identificadas."""
    resumen = resumen_nacimientos(tabla)
    obs = resumen["jugadores"].tolist()
    n = sum(obs)
    if not n:
        return {"n": 0}
    trimestres = [sum(obs[i:i + 3]) for i in range(0, 12, 3)]
    dias_trim = [sum(DIAS_MES[i:i + 3]) for i in range(0, 12, 3)]
    _, p_meses, _ = contraste_chi2(obs, DIAS_MES)
    _, p_trim, esp_trim = contraste_chi2(trimestres, dias_trim)
    semestres = [sum(obs[:6]), sum(obs[6:])]
    _, p_sem, _ = contraste_chi2(semestres, [sum(DIAS_MES[:6]), sum(DIAS_MES[6:])])
    con_fecha = tabla[tabla["fecha_nacimiento"].notna()]
    por_seleccion = con_fecha["seleccion_nacional"].value_counts()
    cinco = con_fecha["liga"].isin(LIGAS.values()).mean()
    return {"n": n, "cobertura": n / len(tabla), "p_meses": p_meses, "trimestres": trimestres,
            "esperado_trimestres": esp_trim, "p_trimestres": p_trim, "semestres": semestres, "p_semestres": p_sem,
            "q1": trimestres[0] / n, "q1_esperado": dias_trim[0] / sum(DIAS_MES),
            "q1_ic": intervalo_wilson(trimestres[0], n),
            "selecciones_con_fecha": int(por_seleccion.size), "selecciones": tabla["seleccion_nacional"].nunique(),
            "top5": por_seleccion.head(5), "top5_cuota": por_seleccion.head(5).sum() / n,
            "cinco_ligas_muestra": cinco,
            "cinco_ligas_poblacion": tabla["liga"].isin(LIGAS.values()).mean()}


def grafico_nacimientos(tabla):
    resumen = resumen_nacimientos(tabla)
    fig = go.Figure(go.Bar(x=resumen["mes"], y=resumen["jugadores"], text=resumen["jugadores"],
        textposition="inside", insidetextanchor="middle", marker_color=COLORES[0], name="Jugadores identificados",
        hovertemplate="%{x}: %{y} jugadores<extra></extra>"))
    fig.add_trace(go.Scatter(x=resumen["mes"], y=resumen["esperado_uniforme"], mode="lines+markers",
        line={"color": COLORES[2], "dash": "dash", "width": 2}, marker={"size": 6},
        name="Esperado si el mes no influyera", hovertemplate="%{x}: %{y:.1f} esperados<extra></extra>"))
    fig.update_layout(xaxis_title="Mes de nacimiento", yaxis_title="Jugadores", height=430,
                      legend={"orientation": "h", "y": 1.12, "x": 0}, margin={"t": 60})
    fig.update_yaxes(rangemode="tozero")
    return fig


def grafico_trimestres(tabla):
    a = analisis_nacimientos(tabla)
    n = a["n"]
    obs = [100 * v / n for v in a["trimestres"]]
    esp = [100 * v / n for v in a["esperado_trimestres"]]
    fig = go.Figure(go.Bar(x=TRIMESTRES, y=obs, marker_color=COLORES[1], name="Observado",
        text=[f"{v:.1f}%" for v in obs], textposition="inside", insidetextanchor="middle",
        hovertemplate="%{x}: %{y:.1f}%<extra></extra>"))
    fig.add_trace(go.Scatter(x=TRIMESTRES, y=esp, mode="markers", name="Esperado (días del trimestre)",
        marker={"symbol": "line-ew-open", "size": 34, "line": {"width": 3, "color": COLORES[2]}},
        hovertemplate="%{x}: %{y:.1f}% esperado<extra></extra>"))
    fig.update_layout(yaxis_title="% de los identificados", yaxis_ticksuffix="%", height=380,
                      legend={"orientation": "h", "y": 1.14, "x": 0}, margin={"t": 60})
    fig.update_yaxes(rangemode="tozero")
    return fig


def conclusion_nacimientos(tabla):
    a = analisis_nacimientos(tabla)
    n = a["n"]
    if not n:
        return "Pendiente de extracción: aún no hay fechas de nacimiento contrastadas con la API."
    t, e = a["trimestres"], a["esperado_trimestres"]
    bajo, alto = a["q1_ic"]
    texto = (f"Se han identificado {n} fechas ({a['cobertura']:.1%} de los {len(tabla)} convocados). "
             f"Por trimestres: {t[0]}, {t[1]}, {t[2]} y {t[3]} jugadores (esperados sin efecto: "
             f"{', '.join(f'{v:.1f}' for v in e)}). El primer trimestre reúne el {a['q1']:.1%} "
             f"(IC 95 %: {bajo:.1%}-{alto:.1%}) frente al {a['q1_esperado']:.1%} esperado. ")
    descendente = t[0] > t[1] > t[2] > t[3]
    if descendente:
        texto += "El orden de los trimestres es descendente, la dirección que predice el efecto de la edad relativa. "
    texto += (f"Sin embargo, la diferencia no es estadísticamente significativa: chi-cuadrado por trimestres "
              f"p = {a['p_trimestres']:.2f}; primer semestre frente al segundo, {a['semestres'][0]} frente a "
              f"{a['semestres'][1]}, p = {a['p_semestres']:.2f}. ")
    if a["p_meses"] < 0.05:
        texto += (f"El contraste mes a mes sí detecta irregularidades (p = {a['p_meses']:.2f}), pero se deben a meses "
                  "sueltos y no siguen un patrón descendente; con unos 11 jugadores por mes son esperables picos aislados.")
    return texto.strip()


def conclusion_representatividad_fechas(tabla):
    a = analisis_nacimientos(tabla)
    if not a["n"]:
        return ""
    top = ", ".join(f"{s} ({v})" for s, v in a["top5"].items())
    return (f"Representatividad: la muestra no es aleatoria. Procede de las primeras páginas del catálogo de perfiles, "
            f"de búsquedas por apellido y de la primera página de las plantillas de Francia y Brasil, y solo cubre {a['selecciones_con_fecha']} de las "
            f"{a['selecciones']} selecciones. Cinco selecciones concentran el {a['top5_cuota']:.0%} de los casos: {top}. "
            f"Además, el {a['cinco_ligas_muestra']:.0%} de los identificados juega en las cinco ligas, frente a un mínimo del "
            f"{a['cinco_ligas_poblacion']:.0%} en el conjunto de convocados: la muestra sobrerrepresenta a la élite europea. "
            "Por tamaño (n pequeño, intervalos amplios) y por composición, no es suficientemente representativa para "
            "concluir sobre todos los jugadores del Mundial. Lo que sí se puede afirmar es que, en los casos disponibles, "
            "la dirección es compatible con el efecto de la edad relativa, sin evidencia estadística suficiente para confirmarlo.")


def rangos_ligas(tabla):
    """Mínimo (confirmado por la API) y máximo de cada liga con los pendientes de ese país.

    Un pendiente cuyo club la API sitúa en Italia podría jugar en la Serie A o en
    una división inferior; por eso solo amplía el máximo de la Serie A. Los
    pendientes cuyo club no se ha localizado en la API se cuentan aparte.
    """
    pendientes = tabla[tabla["liga"].eq(SIN_CLASIFICAR)]
    paises = pendientes["pais_club_api"] if "pais_club_api" in pendientes else pd.Series("", index=pendientes.index)
    posible = paises.fillna("").map(lambda p: PAIS_LIGA.get(normalizar(p)))
    filas = []
    for liga in LIGAS.values():
        confirmados = int(tabla["liga"].eq(liga).sum())
        mismo_pais = int(posible.eq(liga).sum())
        filas.append({"liga": liga, "confirmados": confirmados, "pendientes_mismo_pais": mismo_pais,
                      "maximo": confirmados + mismo_pais})
    rangos = pd.DataFrame(filas).sort_values("confirmados", ascending=False, ignore_index=True)
    return rangos, int(posible.isna().sum())


def grafico_rangos_ligas(tabla):
    rangos, sin_pais = rangos_ligas(tabla)
    orden = rangos["liga"].tolist()[::-1]
    color = dict(zip(LIGAS.values(), COLORES))
    fig = go.Figure(go.Bar(y=rangos["liga"], x=rangos["confirmados"], orientation="h", name="Confirmados por la API",
        marker_color=[color[l] for l in rangos["liga"]], text=rangos["confirmados"], textposition="inside",
        hovertemplate="%{y}: %{x} confirmados<extra></extra>"))
    fig.add_trace(go.Bar(y=rangos["liga"], x=rangos["pendientes_mismo_pais"], orientation="h",
        name="Pendientes con club de ese país (máximo posible)",
        marker={"color": [color[l] for l in rangos["liga"]], "opacity": 0.35, "pattern": {"shape": "/"}},
        text=[f"máx. {m}" for m in rangos["maximo"]], textposition="outside", cliponaxis=False,
        hovertemplate="%{y}: hasta %{x} más<extra></extra>"))
    fig.update_layout(barmode="stack", height=360, xaxis_title="Jugadores del Mundial 2026",
                      legend={"orientation": "h", "y": 1.18, "x": 0, "traceorder": "normal"}, margin={"t": 70, "r": 70})
    fig.update_yaxes(categoryorder="array", categoryarray=orden)
    return fig


def comparacion_historica(tabla):
    rangos, sin_pais = rangos_ligas(tabla)
    total = len(tabla)
    confirmados, mismo_pais = int(rangos["confirmados"].sum()), int(rangos["pendientes_mismo_pais"].sum())
    hist = pd.DataFrame([{"Mundial": m, "total": t, "cinco_ligas": c, "pendientes_pais_cinco": 0, "pendientes_sin_pais": 0}
                         for m, t, c in HISTORICO]
                        + [{"Mundial": "2026", "total": total, "cinco_ligas": confirmados,
                            "pendientes_pais_cinco": mismo_pais, "pendientes_sin_pais": sin_pais}])
    hist["porcentaje_minimo"] = 100 * hist["cinco_ligas"] / hist["total"]
    hist["porcentaje_max_clubes_localizados"] = 100 * (hist["cinco_ligas"] + hist["pendientes_pais_cinco"]) / hist["total"]
    hist["porcentaje_max_absoluto"] = 100 * (hist["cinco_ligas"] + hist["pendientes_pais_cinco"]
                                             + hist["pendientes_sin_pais"]) / hist["total"]
    return hist


def grafico_historico(tabla):
    """Se representan límites de cobertura, sin inventar una estimación central."""
    hist = comparacion_historica(tabla)
    anios = hist["Mundial"].astype(int)  # eje numérico con marcas en cada Mundial
    previos, actual = hist.iloc[:2], hist.iloc[-1]
    fig = go.Figure(go.Scatter(x=anios[:2], y=previos["porcentaje_minimo"], mode="markers+text",
        text=[f"{v:.1f}%" for v in previos["porcentaje_minimo"]], textposition="top center",
        marker={"size": 13, "color": COLORES[0]}, name="2018 y 2022 (enunciado)",
        hovertemplate="%{x}: %{y:.1f}%<extra></extra>"))
    minimo, medio, maximo = (actual["porcentaje_minimo"], actual["porcentaje_max_clubes_localizados"],
                             actual["porcentaje_max_absoluto"])
    if maximo > minimo:
        fig.add_trace(go.Scatter(x=[2026, 2026], y=[medio, maximo], mode="lines",
            line={"width": 3, "color": COLORES[5], "dash": "dot"},
            name="2026 · si los clubes no localizados fueran de las cinco", hovertemplate="Hasta %{y:.1f}%<extra></extra>"))
        fig.add_trace(go.Scatter(x=[2026, 2026], y=[minimo, medio], mode="lines+markers",
            line={"width": 8, "color": COLORES[2]}, marker={"size": 12, "color": COLORES[2]},
            name="2026 · rango con los clubes localizados en la API", hovertemplate="%{y:.1f}%<extra></extra>"))
        for valor, etiqueta in [(minimo, "Mínimo confirmado"), (medio, "Máx. con clubes localizados"), (maximo, "Máx. absoluto")]:
            fig.add_annotation(x=2026, y=valor, text=f"{etiqueta}: {valor:.1f}%", showarrow=False,
                               xanchor="right", xshift=-16, font={"size": 12})
    else:
        fig.add_trace(go.Scatter(x=[2026], y=[minimo], mode="markers+text", text=[f"{minimo:.1f}%"],
            textposition="top center", marker={"size": 13, "color": COLORES[0]}, name="2026",
            hovertemplate="2026: %{y:.1f}%<extra></extra>"))
    nivel_2022 = previos["porcentaje_minimo"].iloc[-1]
    fig.add_shape(type="line", x0=2016.5, x1=2027.5, y0=nivel_2022, y1=nivel_2022,
                  line={"dash": "dash", "color": COLORES[5], "width": 1})
    fig.add_annotation(x=2016.6, y=nivel_2022, text="Nivel de 2022", showarrow=False, xanchor="left", yshift=10,
                       font={"size": 11, "color": "#555"})
    fig.update_layout(title="Convocados que juegan en las cinco grandes ligas (%)", height=460,
        xaxis_title="Mundial", yaxis_title="% de los convocados", yaxis_range=[0, 100],
        legend={"orientation": "h", "y": -0.22, "x": 0})
    fig.update_xaxes(tickvals=[2018, 2022, 2026], range=[2016.5, 2027.5])
    return fig


def orden_selecciones(tabla):
    """Selecciones de menor a mayor peso confirmado en las cinco ligas (para barras horizontales)."""
    peso = tabla.assign(cinco=tabla["liga"].isin(LIGAS.values())).groupby("seleccion_nacional")["cinco"].mean()
    return peso.sort_values(kind="stable").index.tolist()


def conclusion_ligas(tabla, completa=True):
    n = len(tabla)
    resueltos = int(tabla["liga"].ne(SIN_CLASIFICAR).sum())
    if not resueltos:
        return "Pendiente de extracción: aún no hay ligas contrastadas con la API."
    cinco = tabla.loc[tabla["liga"].isin(LIGAS.values()), "liga"].value_counts()
    cantidad = int(cinco.sum())
    texto = (f"Se han clasificado {resueltos} de {n} convocados ({resueltos/n:.1%}): {cantidad} confirmados en las cinco "
             f"ligas y {resueltos-cantidad} en otras ligas. ")
    if not completa:
        if cantidad:
            texto += f"La liga con más jugadores confirmados es {cinco.idxmax()} ({int(cinco.max())})."
        return texto
    rangos, sin_pais = rangos_ligas(tabla)
    lider = rangos.iloc[0]
    resto = rangos.iloc[1:]
    if lider["confirmados"] > resto["maximo"].max():
        texto += (f"{lider['liga']} es la liga más representada: sus {lider['confirmados']} confirmados superan el máximo "
                  f"posible de cualquier otra ({resto['maximo'].max()}), aunque todos los pendientes con club en Alemania, "
                  "España, Francia o Italia jugaran en la máxima categoría. ")
    # Dos ligas tienen un orden fijo solo si el mínimo de una supera el máximo de la otra.
    solapadas = sorted({x["liga"] for _, x in resto.iterrows() for _, y in resto.iterrows()
                        if x["liga"] != y["liga"] and x["confirmados"] <= y["maximo"] and y["confirmados"] <= x["maximo"]})
    if solapadas:
        texto += ("El orden entre " + ", ".join(solapadas) + " no se puede fijar: sus rangos se solapan porque "
                  "parte de sus clubes está pendiente de verificar. ")
    texto += f"Quedan {sin_pais} convocados cuyo club no se ha localizado en la API; no se asignan a ninguna liga. "
    peso = tabla.assign(cinco=tabla["liga"].isin(LIGAS.values())).groupby("seleccion_nacional")["cinco"].mean()
    mayoria, ninguno = peso[peso >= 0.5], peso[peso == 0]
    texto += (f"Por selección, {len(mayoria)} de {len(peso)} tienen al menos la mitad de sus convocados confirmados en las "
              f"cinco ligas ({', '.join(mayoria.sort_values(ascending=False).index[:6])}...), mientras que "
              f"{len(ninguno)} no tienen ninguno confirmado ({', '.join(sorted(ninguno.index)[:6])}...). "
              "La élite de clubes europeos se concentra en pocas selecciones.")
    return texto


def conclusion_historica(tabla):
    hist = comparacion_historica(tabla)
    actual = hist.iloc[-1]
    ref = hist.iloc[1]
    texto = (f"En 2018 las cinco ligas reunían el {hist.iloc[0]['porcentaje_minimo']:.1f}% de los convocados y en 2022 "
             f"el {ref['porcentaje_minimo']:.1f}%. ")
    minimo, medio, maximo = (actual["porcentaje_minimo"], actual["porcentaje_max_clubes_localizados"],
                             actual["porcentaje_max_absoluto"])
    if maximo == minimo:
        return texto + f"En 2026 representan el {minimo:.1f}% ({minimo-ref['porcentaje_minimo']:+.1f} puntos)."
    texto += (f"En 2026 el valor está entre un {minimo:.1f}% (confirmados) y un {medio:.1f}% si todos los pendientes con "
              f"club en Inglaterra, España, Alemania, Italia o Francia jugaran en la máxima categoría. ")
    necesarios = math.ceil(ref["porcentaje_minimo"] / 100 * actual["total"]) - int(actual["cinco_ligas"] + actual["pendientes_pais_cinco"])
    if medio < ref["porcentaje_minimo"] and necesarios <= actual["pendientes_sin_pais"]:
        texto += (f"Para igualar el nivel de 2022 harían falta además {necesarios} de los {int(actual['pendientes_sin_pais'])} "
                  f"convocados cuyo club no se ha localizado ({necesarios/actual['pendientes_sin_pais']:.0%}). "
                  "Salvo en ese caso, el peso relativo de las cinco ligas habría bajado respecto a 2022: los datos apuntan a un "
                  "descenso, aunque la cobertura no permite cuantificarlo con precisión. Es coherente con la ampliación: "
                  "las cinco ligas tienen un número fijo de clubes y plazas, de modo que pasar de 32 a 48 selecciones añade "
                  "sobre todo jugadores de otras competiciones. ")
    elif minimo > ref["porcentaje_minimo"]:
        texto += "Los casos confirmados ya superan la representación de 2022. "
    else:
        texto += "Con los datos disponibles la dirección del cambio queda indeterminada. "
    return texto + ("En números absolutos, los confirmados en 2026 "
                    f"({int(actual['cinco_ligas'])}) pueden ser más o menos que en 2022 (417); la proporción es la medida "
                    "comparable. Una diferencia entre torneos no aísla por sí sola el efecto de la ampliación.")


def cobertura_selecciones(tabla):
    """La cobertura se calcula sobre los convocados, no sobre los identificados."""
    return tabla.assign(fecha_disponible=tabla["fecha_nacimiento"].notna(),
                        liga_disponible=tabla["liga"].ne(SIN_CLASIFICAR)).groupby(
        "seleccion_nacional", as_index=False).agg(convocados=("nombre_jugador", "size"),
        fechas=("fecha_disponible", "sum"), ligas=("liga_disponible", "sum")).assign(
            cobertura_fechas=lambda x: 100 * x["fechas"] / x["convocados"],
            cobertura_ligas=lambda x: 100 * x["ligas"] / x["convocados"])


def exportar_resultados():
    """Guarda tablas comprobables sin hacer nuevas peticiones a la API."""
    jugadores, partidos = datos_mundial(BASE / "datos")
    personas, clubes = catalogo_api(BASE / "cache/futbol", 2026, 2025)
    tabla = enriquecer(jugadores, personas, clubes, BASE / "datos")
    salida = BASE / "resultados"
    salida.mkdir(exist_ok=True)
    tabla.to_csv(salida / "jugadores_enriquecidos.csv", index=False)
    cobertura_selecciones(tabla).to_csv(salida / "cobertura_selecciones.csv", index=False)
    comparacion_historica(tabla).to_csv(salida / "comparacion_historica.csv", index=False)
    rangos_ligas(tabla)[0].to_csv(salida / "rangos_por_liga.csv", index=False)
    if tabla["fecha_nacimiento"].notna().any():
        resumen_nacimientos(tabla).to_csv(salida / "nacimientos_por_mes.csv", index=False)
        a = analisis_nacimientos(tabla)
        pd.DataFrame({"trimestre": TRIMESTRES, "observados": a["trimestres"],
                      "esperados_sin_efecto": a["esperado_trimestres"]}).assign(
            p_valor_chi2_trimestres=a["p_trimestres"], p_valor_chi2_meses=a["p_meses"],
            p_valor_chi2_semestres=a["p_semestres"]).to_csv(salida / "contraste_nacimientos.csv", index=False)
    pd.crosstab(tabla["seleccion_nacional"], tabla["liga"]).to_csv(salida / "ligas_por_seleccion.csv")
    # Una fila por respuesta permite comprobar la procedencia y la paginación.
    auditoria = []
    for archivo in sorted((BASE / "cache/futbol").glob("*.json")):
        registro = leer_json(archivo, {})
        if "recurso" not in registro:
            continue
        datos = registro["datos"]
        auditoria.append({"archivo": archivo.name, "fecha_utc": registro["fecha_utc"],
            "recurso": registro["recurso"],
            "parametros": json.dumps(registro["parametros"], sort_keys=True, ensure_ascii=False),
            "registros": len(datos.get("response", [])),
            "pagina": datos.get("paging", {}).get("current", 1),
            "paginas_totales_consulta": datos.get("paging", {}).get("total", 1)})
    pd.DataFrame(auditoria).to_csv(salida / "auditoria_api.csv", index=False)
    (salida / "conclusiones.md").write_text("\n\n".join([
        "# Bloque 4 · Grupo 5 · Conclusiones",
        "## 1. Fecha de nacimiento", conclusion_nacimientos(tabla), conclusion_representatividad_fechas(tabla),
        "## 2. Cinco grandes ligas", conclusion_ligas(tabla),
        "## 3. Impacto de la ampliación a 48 selecciones", conclusion_historica(tabla),
        "## Fuentes", "Población y clubes: Excel oficiales de Moodle. Fechas y ligas: respuestas de API-Football guardadas "
        "en cache/futbol. Coordenadas: Nominatim (OpenStreetMap). La cobertura por selección está en "
        "cobertura_selecciones.csv y el método de cada fila en jugadores_enriquecidos.csv."
    ]) + "\n", encoding="utf-8")
    print(f"Resultados guardados. Fechas: {tabla.fecha_nacimiento.notna().sum()}/{len(tabla)}; "
          f"ligas: {tabla.liga.ne(SIN_CLASIFICAR).sum()}/{len(tabla)}.")
    return tabla


def preparar_datos(max_consultas=90, max_paginas=3):
    """El propietario ejecuta las peticiones sin compartir su credencial."""
    if not obtener_clave():
        configurar_clave()
    descargar_futbol(BASE / "cache/futbol", 2026, 2025, max_consultas, max_paginas)
    exportar_resultados()
    destino = BASE / "datos_api_grupo5.zip"
    archivos = sorted((BASE / "cache/futbol").glob("*.json")) + sorted((BASE / "resultados").glob("*.csv"))
    clave = obtener_clave().encode()
    # Lista permitida: solo respuestas y tablas, nunca .env ni carpetas completas.
    for archivo in archivos:
        if clave and clave in archivo.read_bytes():
            raise ValueError("Una respuesta incluye la credencial. No se crea el ZIP; revisa ese archivo localmente.")
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as paquete:
        for archivo in archivos:
            paquete.write(archivo, archivo.relative_to(BASE))
    print(f"Archivo de datos preparado: {destino.name}. Contiene respuestas y tablas; no contiene la clave.")


def dashboard():
    import streamlit as st
    st.set_page_config(page_title="Mundial 2026 · Grupo 5", layout="wide")
    st.title("Mundial 2026 · Datos de jugadores y estadios")
    st.caption("Carlos Montero y Lucas Piñon · Grupo 5 · Bloque 4")

    # Leer los Excel y las ~100 respuestas JSON cuesta unos segundos; se hace
    # una sola vez por sesión y los filtros reutilizan el resultado.
    @st.cache_data(show_spinner="Cargando datos y respuestas de la API…")
    def cargar():
        jugadores, partidos = datos_mundial(BASE / "datos")
        # Años del Mundial y de la temporada europea previa (2025/26).
        personas, clubes = catalogo_api(BASE / "cache/futbol", 2026, 2025)
        return jugadores, partidos, enriquecer(jugadores, personas, clubes, BASE / "datos")

    try:
        jugadores, partidos, enriquecidos = cargar()
    except (ValueError, FileNotFoundError) as error:
        st.error(str(error)); st.stop()
    tab_fechas, tab_ligas, tab_mapa = st.tabs(["1. Fechas de nacimiento", "2. Cinco grandes ligas", "3. Mapa de estadios"])

    with tab_fechas:
        st.header("¿Influye el mes de nacimiento?")
        n = int(enriquecidos["fecha_nacimiento"].notna().sum())
        col1, col2, col3 = st.columns(3)
        col1.metric("Fechas contrastadas con la API", f"{n} / {len(jugadores)}")
        if not n:
            st.info(f"Aún no hay fechas extraídas de la API. Configura la clave y ejecuta python {SCRIPT} --futbol. No se imputan fechas.")
        else:
            a = analisis_nacimientos(enriquecidos)
            col2.metric("Nacidos en enero-marzo", f"{a['q1']:.1%}", f"{100*(a['q1']-a['q1_esperado']):+.1f} p.p. sobre lo esperado")
            col3.metric("p-valor por trimestres (chi-cuadrado)", f"{a['p_trimestres']:.2f}",
                        "no significativo" if a["p_trimestres"] >= 0.05 else "significativo", delta_color="off")
            izquierda, derecha = st.columns([3, 2])
            with izquierda:
                st.subheader("Por mes")
                st.plotly_chart(grafico_nacimientos(enriquecidos), width="stretch")
            with derecha:
                st.subheader("Por trimestre")
                st.plotly_chart(grafico_trimestres(enriquecidos), width="stretch")
            st.write(conclusion_nacimientos(enriquecidos))
            st.warning(conclusion_representatividad_fechas(enriquecidos))
            st.caption("La línea discontinua es el reparto esperado si el mes no influyera (proporcional a los días de cada mes). "
                       "Se incluyen todos los convocados, aunque no hayan jugado. Una distribución por meses describe "
                       "representación; demostrar un efecto sobre el éxito exigiría una población de comparación.")
        with st.expander("Cobertura de fechas y ligas por selección"):
            st.dataframe(cobertura_selecciones(enriquecidos).rename(columns={
                "seleccion_nacional": "Selección", "convocados": "Convocados", "fechas": "Fechas identificadas",
                "ligas": "Ligas clasificadas", "cobertura_fechas": "Fechas conocidas (%)",
                "cobertura_ligas": "Ligas clasificadas (%)"}).round(1), hide_index=True)

    with tab_ligas:
        st.header("Procedencia de los jugadores por liga")
        categorias = list(LIGAS.values()) + [OTRAS, SIN_CLASIFICAR]
        colores = dict(zip(categorias, COLORES))
        st.metric("Ligas clasificadas en el Mundial", f"{enriquecidos.liga.ne(SIN_CLASIFICAR).sum()} / {len(jugadores)}")
        st.subheader("¿Qué ligas están más representadas?")
        st.plotly_chart(grafico_rangos_ligas(enriquecidos), width="stretch")
        st.write(conclusion_ligas(enriquecidos))
        st.caption("Barra sólida: participación en la liga en 2025/26 confirmada por la API para el club del Excel. "
                   "Parte rayada: convocados pendientes cuyo club la API sitúa en ese país; podrían jugar en esa liga o en una "
                   "división inferior, por eso marcan el máximo posible. 'Sin clasificar' no significa 'Otras ligas'.")

        st.subheader("Distribución de cada selección")
        seleccion = st.selectbox("Selección", ["Todas"] + sorted(jugadores["seleccion_nacional"].unique()))
        vista = enriquecidos if seleccion == "Todas" else enriquecidos[enriquecidos["seleccion_nacional"] == seleccion]
        recuento = vista["liga"].value_counts().reindex(categorias, fill_value=0).rename_axis("liga").reset_index(name="jugadores")
        fig = px.bar(recuento, x="liga", y="jugadores", color="liga", text="jugadores",
                     category_orders={"liga": categorias}, color_discrete_map=colores,
                     labels={"liga": "Liga", "jugadores": "Jugadores"}, title=f"Convocados por liga · {seleccion}")
        fig.update_yaxes(rangemode="tozero"); fig.update_layout(showlegend=False)
        fig.update_traces(textposition="outside", cliponaxis=False)
        st.plotly_chart(fig, width="stretch")
        if seleccion != "Todas":
            st.write(conclusion_ligas(vista, completa=False))
        distribucion = pd.crosstab(enriquecidos["seleccion_nacional"], enriquecidos["liga"]).reindex(columns=categorias, fill_value=0)
        porcentajes = distribucion.div(distribucion.sum(axis=1), axis=0).mul(100)
        larga = porcentajes.rename_axis("Selección").reset_index().melt(id_vars="Selección", var_name="Liga", value_name="Porcentaje")
        figura = px.bar(larga, y="Selección", x="Porcentaje", color="Liga", orientation="h",
                        color_discrete_map=colores, height=1150, category_orders={"Liga": categorias},
                        title="Las 48 selecciones, ordenadas por peso confirmado en las cinco ligas")
        figura.update_xaxes(range=[0, 100], ticksuffix="%")
        figura.update_yaxes(categoryorder="array", categoryarray=orden_selecciones(enriquecidos))
        figura.update_traces(hovertemplate="%{y} · %{fullData.name}: %{x:.1f}%<extra></extra>")
        st.plotly_chart(figura, width="stretch")

        st.subheader("¿Ha cambiado algo al pasar a 48 selecciones?")
        hist = comparacion_historica(enriquecidos)
        st.plotly_chart(grafico_historico(enriquecidos), width="stretch")
        st.write(conclusion_historica(enriquecidos))
        st.dataframe(hist.rename(columns={
            "total": "Convocados", "cinco_ligas": "Cinco ligas (confirmados)",
            "pendientes_pais_cinco": "Pendientes con club en esos países", "pendientes_sin_pais": "Pendientes sin club localizado",
            "porcentaje_minimo": "% mínimo", "porcentaje_max_clubes_localizados": "% máximo (clubes localizados)",
            "porcentaje_max_absoluto": "% máximo absoluto"}).round(1), hide_index=True)
        st.caption("2018: 385/736 y 2022: 417/831, según el enunciado. Se comparan proporciones de convocados. "
                   "El tramo de 2026 es un rango de cobertura, no una estimación puntual.")

    with tab_mapa:
        st.header("Estadios, partidos y goles")
        ruta = BASE / "resultados/estadios_coordenadas.csv"
        if not ruta.exists():
            st.info(f"Ejecuta python {SCRIPT} --estadios datos/partidosWC26.xlsx para obtener las coordenadas.")
        else:
            coordenadas = pd.read_csv(ruta)
            rondas = partidos["ronda"].dropna().unique().tolist()
            elegidas = st.multiselect("Rondas", rondas, default=rondas)
            escala_fija = st.toggle("Mantener la escala del torneo completo (para comparar rondas)", value=False)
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
                    referencia = completo if escala_fija else resumen
                    st.plotly_chart(grafico_mapa(resumen, referencia["partidos"].max(), referencia["goles"].max()), width="stretch")
                st.caption("Área de burbuja = partidos. Color más oscuro = más goles. Por defecto la escala se ajusta a las rondas "
                           "elegidas; el interruptor la fija al torneo completo para comparar tamaños entre rondas. "
                           "Goles según marcadores del Excel, sin sumar tandas de penaltis. Datos geográficos © OpenStreetMap contributors (ODbL).")
                st.dataframe(resumen[["estadio", "partidos", "goles", "latitud", "longitud"]]
                             .sort_values("partidos", ascending=False), hide_index=True)
                if not resumen.empty:
                    maximos = resumen[resumen["partidos"] == resumen["partidos"].max()]
                    st.write(f"Filtros actuales: {int(resumen['partidos'].sum())} partidos y {int(resumen['goles'].sum())} goles. "
                             f"Más partidos: {', '.join(maximos['estadio'])} ({int(maximos['partidos'].iloc[0])}).")
    st.caption("Fuentes: Excel oficiales de Moodle, API-Football y OpenStreetMap. Las fechas y ligas pendientes no se inventan.")


def main():
    argumentos = argparse.ArgumentParser(description=__doc__)
    argumentos.add_argument("--estadios", type=Path, help="Excel con columna estadio; admite el Excel de partidos")
    argumentos.add_argument("--futbol", action="store_true", help="Descargar perfiles y ligas de API-Football")
    argumentos.add_argument("--configurar-clave", action="store_true", help="Introducir la clave localmente sin mostrarla")
    argumentos.add_argument("--exportar", action="store_true", help="Guardar tablas usando la caché, sin consultar APIs")
    argumentos.add_argument("--preparar-datos", action="store_true", help="Consultar localmente y preparar un ZIP sin la clave")
    argumentos.add_argument("--max-consultas", type=int, default=90)
    argumentos.add_argument("--max-paginas", type=int, default=3, help="Páginas por consulta; el plan gratuito puede limitar a tres")
    opciones = argumentos.parse_args()
    if not 1 <= opciones.max_consultas <= 100 or opciones.max_paginas < 1:
        argumentos.error("--max-consultas debe estar entre 1 y 100 y --max-paginas debe ser al menos 1.")
    if opciones.configurar_clave:
        configurar_clave()
    elif opciones.estadios:
        resultado = geocodificar_estadios(opciones.estadios, BASE / "cache", BASE / "resultados/estadios_coordenadas.csv")
        print(f"Localizados {resultado['latitud'].notna().sum()} de {len(resultado)} estadios.")
    elif opciones.preparar_datos:
        preparar_datos(opciones.max_consultas, opciones.max_paginas)
    elif opciones.futbol:
        descargar_futbol(BASE / "cache/futbol", 2026, 2025,
                        opciones.max_consultas, opciones.max_paginas)
        exportar_resultados()
    elif opciones.exportar:
        exportar_resultados()
    else:
        dashboard()


if __name__ == "__main__":
    main()
