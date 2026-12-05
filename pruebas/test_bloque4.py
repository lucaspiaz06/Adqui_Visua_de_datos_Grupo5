"""Pruebas funcionales. Los ejemplos sintéticos no son datos del Mundial."""

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import pandas as pd

RUTA = Path(__file__).resolve().parents[1] / "bloque4/bloque4.py"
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
        self.assertEqual(resumen.iloc[-1].sin_clasificar, 1)
        self.assertAlmostEqual(resumen.iloc[-1].porcentaje, 100 / 3)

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

    def test_osm_reutiliza_cache_sin_consultas(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(b4.requests, "get", side_effect=AssertionError("No repetir búsquedas OSM")):
                resultado = b4.geocodificar_estadios(b4.BASE / "datos/partidosWC26.xlsx",
                    b4.BASE / "cache", Path(tmp) / "estadios.csv")
            self.assertEqual(resultado.latitud.notna().sum(), 16)


if __name__ == "__main__":
    unittest.main()
