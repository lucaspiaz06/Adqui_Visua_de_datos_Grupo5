"""Pruebas funcionales. Los ejemplos sintéticos no son datos del Mundial."""

import importlib.util
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch

import pandas as pd

RUTA = Path(__file__).resolve().parents[1] / "bloque4/bloque4_grupo5.py"
spec = importlib.util.spec_from_file_location("bloque4", RUTA)
b4 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(b4)


class PruebasBloque4(unittest.TestCase):
    def test_partidos_y_sedes_reales(self):
        jugadores, partidos = b4.datos_mundial(b4.BASE / "datos")
        coordenadas = pd.read_csv(b4.BASE / "resultados/estadios_coordenadas.csv")
        resumen = b4.resumen_estadios(partidos, coordenadas, partidos.ronda.unique())
        self.assertEqual(len(jugadores), 1248)
        self.assertEqual(len(resumen), 16)
        self.assertEqual(resumen.partidos.sum(), 104)
        self.assertEqual(resumen.goles.sum(), 308)
        self.assertTrue(resumen.latitud.notna().all())
        self.assertTrue(resumen.latitud.between(12, 57).all())
        self.assertTrue(resumen.longitud.between(-130, -58).all())
        # Los nombres incompletos repetidos del fichero oficial se conservan.
        self.assertEqual((jugadores.nombre_jugador == "Mc").sum(), 7)
        final = b4.resumen_estadios(partidos, coordenadas, ["Final"])
        self.assertEqual(final.partidos.sum(), 1)
        self.assertEqual(final.goles.sum(), partidos.loc[partidos.ronda == "Final",
                         ["marcador_local", "marcador_visitante"]].sum().sum())

    def test_cobertura_no_se_convierte_en_otras_ligas(self):
        ejemplo = pd.DataFrame({"liga": [b4.LIGAS[140], b4.OTRAS, b4.SIN_CLASIFICAR]})
        resumen = b4.comparacion_historica(ejemplo)
        self.assertEqual(resumen.iloc[-1].cinco_ligas, 1)
        self.assertEqual(resumen.iloc[-1].pendientes_sin_pais, 1)
        self.assertAlmostEqual(resumen.iloc[-1].porcentaje_minimo, 100 / 3)
        self.assertAlmostEqual(resumen.iloc[-1].porcentaje_max_absoluto, 200 / 3)

    def test_rangos_por_liga_usan_el_pais_del_club(self):
        ejemplo = pd.DataFrame({"liga": [b4.LIGAS[135], b4.SIN_CLASIFICAR, b4.SIN_CLASIFICAR, b4.SIN_CLASIFICAR],
                                "pais_club_api": ["Italy", "Italy", "Brazil", ""]})
        rangos, sin_pais = b4.rangos_ligas(ejemplo)
        italia = rangos.set_index("liga").loc[b4.LIGAS[135]]
        self.assertEqual((italia.confirmados, italia.pendientes_mismo_pais, italia.maximo), (1, 1, 2))
        self.assertEqual(sin_pais, 2)

    def test_contraste_chi2(self):
        # Valores de referencia calculados con scipy.stats.chisquare
        _, p, _ = b4.contraste_chi2([39, 35, 30, 25], [90.25, 91, 92, 92])
        self.assertAlmostEqual(p, 0.28782, places=4)
        self.assertAlmostEqual(b4.chi2_sf(3.841459, 1), 0.05, places=5)

    def test_meses_sin_imputar_y_con_ceros(self):
        ejemplo = pd.DataFrame({"fecha_nacimiento": ["2000-01-03", "2000-12-04", None]})
        resumen = b4.resumen_nacimientos(ejemplo)
        self.assertEqual(len(resumen), 12)
        self.assertEqual(resumen.jugadores.sum(), 2)
        self.assertEqual(resumen.iloc[0].porcentaje, 50)
        self.assertEqual(resumen.iloc[1].jugadores, 0)

    def test_homonimos_y_transferencias(self):
        jugadores = pd.DataFrame([
            {"nombre_jugador": "Persona Duplicada", "seleccion_nacional": "A", "club_jugador": "Club A"},
            {"nombre_jugador": "Persona Unica", "seleccion_nacional": "B", "club_jugador": "Club B"}])
        personas = pd.DataFrame([
            {"id_api": 1, "clave_nombre": "persona duplicada", "fecha_nacimiento": "2000-01-01", "club_api": "Club A", "liga_api": 140},
            {"id_api": 2, "clave_nombre": "persona duplicada", "fecha_nacimiento": "2000-03-01", "club_api": "Otro", "liga_api": 39},
            {"id_api": 3, "clave_nombre": "persona unica", "fecha_nacimiento": "2000-05-01", "club_api": "Club B", "liga_api": 61},
            {"id_api": 3, "clave_nombre": "persona unica", "fecha_nacimiento": "2000-05-01", "club_api": "Club previo", "liga_api": 39}])
        clubes = pd.DataFrame(columns=["clave_club", "liga"])
        with tempfile.TemporaryDirectory() as tmp:
            resultado = b4.enriquecer(jugadores, personas, clubes, Path(tmp))
        self.assertEqual(len(resultado), 2)
        self.assertTrue(pd.isna(resultado.iloc[0].fecha_nacimiento))
        self.assertEqual(resultado.iloc[1].liga, b4.LIGAS[61])

    def test_nombre_parcial_no_asigna_otra_persona(self):
        jugadores = pd.DataFrame([{"nombre_jugador": "Borja Iglesias", "seleccion_nacional": "Spain", "club_jugador": "Celta"}])
        personas = pd.DataFrame([{"id_api": 210, "clave_nombre": "borja valero iglesias",
            "fecha_nacimiento": "1985-01-12", "club_api": "", "liga_api": None}])
        clubes = pd.DataFrame(columns=["clave_club", "liga"])
        with tempfile.TemporaryDirectory() as tmp:
            resultado = b4.enriquecer(jugadores, personas, clubes, Path(tmp))
        self.assertTrue(pd.isna(resultado.iloc[0].fecha_nacimiento))
        self.assertTrue(pd.isna(resultado.iloc[0].id_api))

    def test_plan_guardado_se_reproduce_sin_clave_ni_red(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(b4, "BASE", Path(tmp)), \
             patch.object(b4, "obtener_clave", return_value=""), \
             patch.object(b4.requests.Session, "get", side_effect=AssertionError("No debe consultar la red")):
            carpeta = Path(tmp)
            (carpeta / "datos").mkdir()
            pd.DataFrame({"recurso": ["teams"], "parametros": ['{"country":"England"}']}).to_csv(
                carpeta / "datos/consultas_api.csv", index=False)
            identificador = json.dumps(["teams", {"country": "England"}], sort_keys=True)
            nombre = b4.hashlib.sha256(identificador.encode()).hexdigest() + ".json"
            b4.guardar_json(carpeta / "cache" / nombre, {"datos": {"response": []}})
            b4.descargar_futbol(carpeta / "cache", 2026, 2025, 90)
            estado = b4.leer_json(carpeta / "cache/estado_extraccion.json", {})
        self.assertEqual(estado["consultas_nuevas"], 0)
        self.assertEqual(estado["consultas_resueltas"], 1)

    def test_cache_y_paginacion(self):
        with tempfile.TemporaryDirectory() as tmp:
            api = b4.ClienteFootball("CLAVE_DE_PRUEBA", Path(tmp))
            respuestas = []
            for pagina in [1, 2]:
                respuesta = Mock(status_code=200)
                respuesta.json.return_value = {"errors": [], "paging": {"total": 2}, "response": [pagina]}
                respuestas.append(respuesta)
            with patch.object(api.sesion, "get", side_effect=respuestas), patch.object(b4.time, "sleep"):
                self.assertEqual(list(api.paginas("players", {"league": 1, "season": 2026})), [1, 2])
            self.assertEqual(api.consultas, 2)
            with patch.object(api.sesion, "get", side_effect=AssertionError("No debe consultar de nuevo")):
                self.assertEqual(list(api.paginas("players", {"league": 1, "season": 2026})), [1, 2])
            for archivo in Path(tmp).glob("*.json"):
                self.assertNotIn("CLAVE_DE_PRUEBA", archivo.read_text())

    def test_errores_http_200_no_se_cachean(self):
        with tempfile.TemporaryDirectory() as tmp:
            api = b4.ClienteFootball("CLAVE_DE_PRUEBA", Path(tmp))
            respuesta = Mock(status_code=200)
            respuesta.json.return_value = {"errors": {"plan": "Season not available"}, "response": []}
            with patch.object(api.sesion, "get", return_value=respuesta), patch.object(b4.time, "sleep"):
                with self.assertRaises(RuntimeError):
                    api.consultar("players", {"league": 1, "season": 2026})
            self.assertEqual(list(Path(tmp).glob("*.json")), [])

    def test_paginacion_parcial_documentada(self):
        with tempfile.TemporaryDirectory() as tmp:
            api = b4.ClienteFootball("CLAVE_DE_PRUEBA", Path(tmp))
            respuesta = Mock(status_code=200)
            respuesta.json.return_value = {"errors": [], "paging": {"total": 8}, "response": [1]}
            with patch.object(api.sesion, "get", return_value=respuesta), patch.object(b4.time, "sleep"):
                self.assertEqual(list(api.paginas("players/profiles", {}, max_paginas=3)), [1, 1, 1])
            self.assertEqual(api.consultas, 3)
            self.assertFalse(api.paginacion[0]["completa"])
            self.assertEqual(api.paginacion[0]["paginas_totales"], 8)

    def test_perfil_sin_temporada_y_fecha_de_otra_temporada(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp)
            perfil = {"id": 7, "name": "Persona Unica", "firstname": "Persona", "lastname": "Unica", "birth": {"date": "2000-01-03"}}
            b4.guardar_json(cache / "perfil.json", {"recurso": "players/profiles", "parametros": {"page": 1},
                "datos": {"response": [{"player": perfil}]}})
            b4.guardar_json(cache / "antiguo.json", {"recurso": "players", "parametros": {"league": 140, "season": 2024},
                "datos": {"response": [{"player": perfil, "statistics": [{"team": {"name": "Club A", "id": 1}, "league": {"id": 140}}]}]}})
            personas, clubes = b4.catalogo_api(cache, 2026, 2025)
            self.assertEqual(set(personas.id_api), {7})
            self.assertTrue(personas.liga_api.isna().all())
            jugadores = pd.DataFrame([{"nombre_jugador": "Persona Unica", "seleccion_nacional": "A", "club_jugador": "Club A"}])
            resultado = b4.enriquecer(jugadores, personas, clubes, cache)
            self.assertEqual(str(resultado.iloc[0].fecha_nacimiento.date()), "2000-01-03")
            self.assertEqual(resultado.iloc[0].liga, b4.SIN_CLASIFICAR)

    def test_cobertura_y_cotas_historicas(self):
        ejemplo = pd.DataFrame({"nombre_jugador": ["A", "B", "C"], "seleccion_nacional": ["A", "A", "B"],
            "fecha_nacimiento": [pd.Timestamp("2000-01-03"), pd.NaT, pd.NaT],
            "liga": [b4.LIGAS[140], b4.OTRAS, b4.SIN_CLASIFICAR]})
        cobertura = b4.cobertura_selecciones(ejemplo).set_index("seleccion_nacional")
        self.assertEqual(cobertura.loc["A", "cobertura_fechas"], 50)
        self.assertEqual(cobertura.loc["B", "cobertura_fechas"], 0)
        figura = b4.grafico_historico(ejemplo)
        tramos = [list(t.y) for t in figura.data if t.x is not None and list(t.x) == [2026, 2026]]
        self.assertEqual(len(tramos), 2)
        self.assertAlmostEqual(max(max(t) for t in tramos), 200/3)
        self.assertAlmostEqual(min(min(t) for t in tramos), 100/3)
        self.assertIn("harían falta", b4.conclusion_historica(ejemplo))

    def test_un_catalogo_rechazado_no_cancela_otros(self):
        api = Mock(consultas=0, paginacion=[])
        api.estado.return_value = {"plan": "Free", "usadas": 0, "limite": 100}
        api.paginas.return_value = iter([])
        def consultar(recurso, parametros):
            if parametros.get("country") == "England":
                raise b4.ErrorFootball("Catálogo no disponible")
            return {"response": []}
        api.consultar.side_effect = consultar
        with tempfile.TemporaryDirectory() as tmp, patch.object(b4, "ClienteFootball", return_value=api), \
             patch.object(b4, "obtener_clave", return_value="CLAVE_DE_PRUEBA"), \
             patch.object(b4, "BASE", Path(tmp)):
            (Path(tmp) / "datos").mkdir()
            pd.DataFrame({"recurso": ["teams", "teams"], "parametros": ['{"country":"England"}', '{"country":"Brazil"}']}).to_csv(
                Path(tmp) / "datos/consultas_api.csv", index=False)
            b4.descargar_futbol(Path(tmp) / "cache", 2026, 2025, 90)
            estado = b4.leer_json(Path(tmp) / "cache/estado_extraccion.json", {})
        self.assertEqual(len(estado["incidencias"]), 1)
        self.assertEqual(api.consultar.call_count, 2)
        self.assertEqual({c.args[1]["country"] for c in api.consultar.call_args_list}, {"England", "Brazil"})

    def test_nombres_concatenados_y_abreviaturas(self):
        self.assertEqual(b4.normalizar("MARQUINHOSMarcos"), "marquinhos marcos")
        self.assertEqual(b4.normalizar("Neymar Jr"), "neymar junior")
        self.assertEqual(b4.clave_club("Real Madrid C. F."), b4.clave_club("Real Madrid"))

    def test_temporada_de_participacion_y_excepciones(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp)
            equipos = [{"team": {"id": i, "name": n, "country": p}} for i,n,p in [
                (1,"Club España","Spain"), (2,"Club Portugal","Portugal"), (3,"Club Gales","Wales")]]
            b4.guardar_json(cache / "equipos.json", {"recurso": "teams", "parametros": {}, "datos": {"response": equipos}})
            b4.guardar_json(cache / "liga.json", {"recurso": "leagues", "parametros": {"team": 1}, "datos": {"response": [
                {"league": {"id": 140, "type": "League"}, "seasons": [{"year": 2024}]},
                {"league": {"id": 141, "type": "League"}, "seasons": [{"year": 2025}]}]}})
            _, clubes = b4.catalogo_api(cache,2026,2025)
        clubes = clubes.set_index("id_club")
        self.assertEqual(clubes.loc[1,"liga"], b4.OTRAS)
        self.assertEqual(clubes.loc[2,"liga"], b4.OTRAS)
        self.assertIn("Deducción", clubes.loc[2,"metodo_liga"])
        self.assertEqual(clubes.loc[3,"liga"], b4.SIN_CLASIFICAR)

    def test_paquete_local_excluye_credencial(self):
        with tempfile.TemporaryDirectory() as tmp:
            carpeta = Path(tmp)
            (carpeta / ".env").write_text("API_FOOTBALL_KEY=CLAVE_SOLO_DE_PRUEBA")
            b4.guardar_json(carpeta / "cache/futbol/respuesta.json", {"response": []})
            (carpeta / "resultados").mkdir()
            (carpeta / "resultados/tabla.csv").write_text("nombre,valor\nejemplo,1\n")
            with patch.object(b4, "BASE", carpeta), patch.object(b4, "obtener_clave", return_value="CLAVE_SOLO_DE_PRUEBA"), \
                 patch.object(b4, "descargar_futbol"), patch.object(b4, "exportar_resultados"):
                b4.preparar_datos()
            with zipfile.ZipFile(carpeta / "datos_api_grupo5.zip") as paquete:
                self.assertEqual(set(paquete.namelist()), {"cache/futbol/respuesta.json", "resultados/tabla.csv"})
                for nombre in paquete.namelist():
                    self.assertNotIn(b"CLAVE_SOLO_DE_PRUEBA", paquete.read(nombre))

    def test_osm_reutiliza_cache_sin_consultas(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(b4.requests, "get", side_effect=AssertionError("No repetir búsquedas OSM")):
                resultado = b4.geocodificar_estadios(b4.BASE / "datos/partidosWC26.xlsx",
                    b4.BASE / "cache", Path(tmp) / "estadios.csv")
            self.assertEqual(resultado.latitud.notna().sum(), 16)


if __name__ == "__main__":
    unittest.main()
