"""Pruebas de aceptación de AgroCheck (verifican los requerimientos funcionales).

Ejecutar desde la raíz del repositorio:
    python -m unittest discover -s tests -v
"""
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "multiparadigma"))

import agrocheck as ac  # noqa: E402


class TestFuncional(unittest.TestCase):
    """RF-02 y RF-03: agregación de consumos y cálculo de desviación (Haskell)."""

    @classmethod
    def setUpClass(cls):
        cls.resumen = {(r.orden, r.insumo): r
                       for r in ac.MotorFuncional().resumir(RAIZ / "data")}

    def test_suma_varios_vales_de_un_insumo(self):
        r = self.resumen[("OP-24002", "UREA")]          # 35 + 34
        self.assertAlmostEqual(r.real, 69.0)
        self.assertAlmostEqual(r.esperado, 60.0)        # 12 kg/ha * 5 ha
        self.assertAlmostEqual(r.desviacion_pct, 15.0)

    def test_insumo_fuera_de_estandar_no_autorizado(self):
        self.assertFalse(self.resumen[("OP-24004", "CLORURO_POTASIO")].autorizado)

    def test_insumo_estandar_sin_consumo_aparece_en_cero(self):
        self.assertEqual(self.resumen[("OP-24005", "SULFATO_MAGNESIO")].real, 0.0)


class TestIntegracion(unittest.TestCase):
    """RF-04 a RF-07: inferencia de alertas y estado de órdenes (Prolog + Python)."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.res = ac.AgroCheck(RAIZ / "data", Path(cls.tmp.name)).validar()
        cls.alertas = {(a.orden, a.insumo, a.tipo, a.severidad) for a in cls.res.alertas}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_alertas_esperadas_exactas(self):
        esperadas = {
            ("OP-24003", "-", "orden_sin_consumos", "alta"),
            ("OP-24004", "CLORURO_POTASIO", "insumo_no_autorizado", "alta"),
            ("OP-24005", "SULFATO_MAGNESIO", "insumo_no_consumido", "alta"),
            ("OP-24009", "NITRATO_POTASIO", "consumo_excedido", "alta"),
            ("OP-24002", "UREA", "consumo_excedido", "media"),
            ("OP-24006", "AZUFRE_MOJABLE", "consumo_insuficiente", "media"),
        }
        self.assertEqual(self.alertas, esperadas)

    def test_orden_abierta_no_genera_alerta_por_faltantes(self):
        self.assertEqual(self.res.estados["OP-24007"], "en_proceso")

    def test_ordenes_conformes(self):
        conformes = {o for o, e in self.res.estados.items() if e == "conforme"}
        self.assertEqual(conformes, {"OP-24001", "OP-24008", "OP-24010"})

    def test_reportes_generados(self):
        carpeta = Path(self.tmp.name)
        ac.exportar_csv(self.res, carpeta)
        ac.exportar_html(self.res, carpeta)
        for nombre in ("alertas.csv", "resumen_consumos.csv", "reporte.html"):
            self.assertTrue((carpeta / nombre).exists(), nombre)


if __name__ == "__main__":
    unittest.main(verbosity=2)
