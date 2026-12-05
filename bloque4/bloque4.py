"""Adquisición y Visualización de Datos. Bloque 4. Grupo 5.
Carlos Montero y Lucas Piñon.

Dashboard: python -m streamlit run bloque4.py
Extracción geográfica: python bloque4.py --estadios datos/partidosWC26.xlsx
Extracción de fútbol: python bloque4.py --futbol

Las consultas se guardan en JSON para no repetirlas. La clave API_FOOTBALL_KEY
se obtiene del entorno o del archivo .env, que nunca debe subirse a Git.
Documentación y límites: APIS_Y_METODO.md, en la carpeta documentacion.
"""

import argparse
import hashlib
import getpass
import json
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
            raise ValueError("Falta API_FOOTBALL_KEY en el entorno o en bloque4/.env.")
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


def cobertura_selecciones(tabla):
    """La cobertura se calcula sobre los convocados, no sobre los identificados."""
    return tabla.assign(fecha_disponible=tabla["fecha_nacimiento"].notna(),
                        liga_disponible=tabla["liga"].ne(SIN_CLASIFICAR)).groupby(
        "seleccion_nacional", as_index=False).agg(convocados=("nombre_jugador", "size"),
        fechas=("fecha_disponible", "sum"), ligas=("liga_disponible", "sum")).assign(
            cobertura_fechas=lambda x: 100 * x["fechas"] / x["convocados"],
            cobertura_ligas=lambda x: 100 * x["ligas"] / x["convocados"])


def grafico_historico(tabla):
    """Se representan límites de cobertura, sin inventar una estimación central."""
    hist = comparacion_historica(tabla)
    anteriores = hist.iloc[:2]
    actual = hist.iloc[-1]
    minimo = float(actual["porcentaje"])
    maximo = 100 * (actual["cinco_ligas"] + actual["sin_clasificar"]) / actual["total"]
    fig = go.Figure(go.Scatter(x=anteriores["Mundial"], y=anteriores["porcentaje"], mode="markers+text",
        text=[f"{v:.1f}%" for v in anteriores["porcentaje"]], textposition="top center",
        marker={"size": 12, "color": COLORES[0]}, name="Datos del enunciado",
        hovertemplate="%{x}: %{y:.1f}%<extra></extra>"))
    if actual["sin_clasificar"]:
        fig.add_trace(go.Scatter(x=["2026", "2026"], y=[minimo, maximo], mode="lines+markers+text",
            text=[f"Mín. {minimo:.1f}%", f"Máx. {maximo:.1f}%"], textposition=["top left", "bottom right"],
            marker={"size": 11, "symbol": "circle-open", "color": COLORES[2]},
            line={"width": 4, "color": COLORES[2]}, name="2026 · intervalo posible",
            hovertemplate="Límite 2026: %{y:.1f}%<extra>No es una estimación puntual</extra>"))
    else:
        fig.add_trace(go.Scatter(x=["2026"], y=[minimo], mode="markers+text",
            text=[f"{minimo:.1f}%"], textposition="top center", marker={"size": 12, "color": COLORES[0]},
            name="2026 · clasificación completa", hovertemplate="2026: %{y:.1f}%<extra></extra>"))
    fig.update_layout(title="Representación en las cinco ligas: porcentajes sobre todos los convocados",
        xaxis_title="Mundial", yaxis_title="Convocados en las cinco ligas (%)", yaxis_range=[0, 100])
    fig.update_xaxes(type="category", categoryorder="array", categoryarray=["2018", "2022", "2026"])
    return fig


def conclusion_nacimientos(tabla):
    resumen = resumen_nacimientos(tabla)
    n = int(resumen["jugadores"].sum())
    if not n:
        return "Pendiente de extracción: aún no hay fechas de nacimiento contrastadas con la API."
    primero = int(resumen.iloc[:3]["jugadores"].sum())
    ultimo = int(resumen.iloc[9:]["jugadores"].sum())
    maximo = int(resumen["jugadores"].max())
    meses = ", ".join(resumen.loc[resumen["jugadores"].eq(maximo), "mes"])
    return (f"En los {n} casos identificados ({n/len(tabla):.1%} de los convocados), la frecuencia máxima "
            f"se observa en {meses}: {maximo} jugadores por mes. Primer trimestre: {primero} ({primero/n:.1%}); "
            f"último trimestre: {ultimo} ({ultimo/n:.1%}). Diferencia: {(primero-ultimo)/n*100:+.1f} puntos porcentuales. "
            "Estos valores describen los casos identificados y no demuestran una relación causal con el éxito deportivo.")


def conclusion_ligas(tabla):
    n = len(tabla)
    resueltos = int(tabla["liga"].ne(SIN_CLASIFICAR).sum())
    if not resueltos:
        return "Pendiente de extracción: aún no hay ligas contrastadas con la API."
    cinco = tabla.loc[tabla["liga"].isin(LIGAS.values()), "liga"].value_counts()
    cantidad = int(cinco.sum())
    texto = (f"Se han clasificado {resueltos} de {n} convocados ({resueltos/n:.1%}). "
             f"De ellos, {cantidad} pertenecen a las cinco ligas y {resueltos-cantidad} a otras ligas.")
    if cantidad:
        maximo = int(cinco.max())
        lideres = ", ".join(sorted(cinco[cinco.eq(maximo)].index))
        texto += (f" Entre los casos contrastados, la mayor representación corresponde a {lideres}, "
                  f"con {maximo} jugadores por liga ({maximo/resueltos:.1%} de todos los clasificados).")
    return texto


def conclusion_historica(tabla):
    hist = comparacion_historica(tabla)
    actual = hist.iloc[-1]
    minimo = actual["porcentaje"]
    maximo = 100 * (actual["cinco_ligas"] + actual["sin_clasificar"]) / actual["total"]
    referencia = hist.iloc[1]["porcentaje"]
    texto = (f"En 2018, las cinco ligas reunían el {hist.iloc[0]['porcentaje']:.1f}% de los convocados; "
             f"en 2022, el {referencia:.1f}%. ")
    if not actual["sin_clasificar"]:
        texto += f"En 2026 representan el {minimo:.1f}%, un cambio de {minimo-referencia:+.1f} puntos respecto a 2022."
    else:
        texto += f"En 2026, la cobertura deja un intervalo entre {minimo:.1f}% y {maximo:.1f}%. "
        if maximo < referencia:
            texto += "Incluso asignando todos los pendientes a las cinco ligas, su representación sería menor que en 2022."
        elif minimo > referencia:
            texto += "Los casos confirmados ya superan la representación de 2022."
        else:
            texto += "Los datos disponibles permiten tanto un aumento como una disminución respecto a 2022; la dirección del cambio queda indeterminada."
    return texto + " Una diferencia entre torneos no aísla el efecto de ampliar a 48 selecciones frente a otros cambios del fútbol."


def exportar_resultados():
    """Guarda tablas comprobables sin hacer nuevas peticiones a la API."""
    jugadores, partidos = datos_mundial(BASE / "datos")
    personas, clubes = catalogo_api(BASE / "cache/futbol", 2026, 2025)
    tabla = enriquecer(jugadores, personas, clubes, BASE / "datos")
    salida = BASE / "resultados"
    salida.mkdir(exist_ok=True)
    tabla.to_csv(salida / "jugadores_enriquecidos.csv", index=False)
    cobertura_selecciones(tabla).to_csv(salida / "cobertura_selecciones.csv", index=False)
    comparacion_historica(tabla).rename(columns={"porcentaje": "porcentaje_minimo_confirmado"}).to_csv(
        salida / "comparacion_historica.csv", index=False)
    if tabla["fecha_nacimiento"].notna().any():
        resumen_nacimientos(tabla).to_csv(salida / "nacimientos_por_mes.csv", index=False)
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
    (salida / "conclusiones.md").write_text("# Bloque 4 · Grupo 5\n\n" + "\n\n".join([
        conclusion_nacimientos(tabla), conclusion_ligas(tabla), conclusion_historica(tabla),
        "Fuente de población y clubes: Excel oficiales de Moodle. Fechas y ligas: respuestas API guardadas. "
        "La cobertura se detalla por selección en cobertura_selecciones.csv; las primeras páginas de la API no son una muestra aleatoria. "
        "La categoría Otras ligas incluye deducciones por país del club API, documentadas en metodo_liga."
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
    try:
        jugadores, partidos = datos_mundial(BASE / "datos")
    except (ValueError, FileNotFoundError) as error:
        st.error(str(error)); st.stop()
    # Estos años corresponden al Mundial y a la temporada europea previa.
    personas, clubes = catalogo_api(BASE / "cache/futbol", 2026, 2025)
    enriquecidos = enriquecer(jugadores, personas, clubes, BASE / "datos")
    tab_fechas, tab_ligas, tab_mapa = st.tabs(["1. Fechas de nacimiento", "2. Cinco grandes ligas", "3. Mapa de estadios"])
    with tab_fechas:
        st.header("Distribución de nacimientos identificados")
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
            st.write(conclusion_nacimientos(enriquecidos))
            if n < len(jugadores):
                st.warning(f"Faltan {len(jugadores)-n} fechas. Los porcentajes describen solo los casos identificados, no toda la plantilla del Mundial.")
                st.write("La muestra disponible no es aleatoria. La cobertura por selección permite comprobar "
                         "qué equipos están infrarrepresentados; el tamaño de la muestra por sí solo no garantiza representatividad.")
            st.caption("Se incluyen todos los convocados, aunque no hayan jugado. La distribución por meses describe representación; "
                       "para demostrar un efecto sobre el éxito haría falta una población de comparación y controlar otros factores.")
        with st.expander("Cobertura de fechas y ligas por selección"):
            st.dataframe(cobertura_selecciones(enriquecidos).rename(columns={
                "seleccion_nacional": "Selección", "convocados": "Convocados", "fechas": "Fechas identificadas",
                "ligas": "Ligas clasificadas", "cobertura_fechas": "Fechas conocidas (%)",
                "cobertura_ligas": "Ligas clasificadas (%)"}).round(1), hide_index=True)
    with tab_ligas:
        st.header("Procedencia de los jugadores por liga")
        st.metric("Ligas clasificadas en el Mundial", f"{enriquecidos.liga.ne(SIN_CLASIFICAR).sum()} / {len(jugadores)}")
        seleccion = st.selectbox("Selección", ["Todas"] + sorted(jugadores["seleccion_nacional"].unique()))
        vista = enriquecidos if seleccion == "Todas" else enriquecidos[enriquecidos["seleccion_nacional"] == seleccion]
        categorias = list(LIGAS.values()) + [OTRAS, SIN_CLASIFICAR]
        recuento = vista["liga"].value_counts().reindex(categorias, fill_value=0).rename_axis("liga").reset_index(name="jugadores")
        fig = px.bar(recuento, x="liga", y="jugadores", color="liga", text="jugadores",
                     category_orders={"liga": categorias}, color_discrete_map=dict(zip(categorias, COLORES)),
                     labels={"liga": "Liga", "jugadores": "Jugadores"})
        fig.update_yaxes(rangemode="tozero"); fig.update_layout(showlegend=False)
        st.plotly_chart(fig, width="stretch")
        st.write(conclusion_ligas(vista))
        st.caption("Los recuentos son casos contrastados. 'Sin clasificar' no significa 'Otras ligas'. "
                   "Se utiliza el club del Excel y la participación API en 2025/26. 'Otras ligas' también incluye una deducción "
                   "por el país API del club cuando queda fuera de las cinco asociaciones y de los casos transfronterizos excluidos. "
                   "El método y la fuente de cada fila están en la tabla de resultados.")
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
        st.dataframe(hist.rename(columns={"porcentaje": "porcentaje_minimo_confirmado"}), hide_index=True)
        st.plotly_chart(grafico_historico(enriquecidos), width="stretch")
        if hist.iloc[-1]["sin_clasificar"]:
            st.warning(f"Hay {int(hist.iloc[-1]['sin_clasificar'])} jugadores sin clasificar. "
                       "El segmento de 2026 representa límites de cobertura; no una estimación del porcentaje.")
        st.write(conclusion_historica(enriquecidos))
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
