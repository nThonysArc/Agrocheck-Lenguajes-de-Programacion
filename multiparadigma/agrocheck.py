"""
AgroCheck - Módulo MULTIPARADIGMA (Python)
==========================================

Aplicación principal que INTEGRA el sistema:

    datos CSV ──► [Haskell: resumen funcional] ──► hechos Prolog
              ──► [Prolog: inferencia de alertas] ──► reportes (consola, CSV, HTML)

Por qué Python (multiparadigma) aquí:
  * Orientado a objetos: clases para el dominio (Orden, Alerta...) y para los
    motores externos (herencia + polimorfismo con una clase abstracta).
  * Funcional: comprensiones, map/filter, funciones de orden superior y
    dataclasses inmutables (frozen=True) para los datos que se transmiten.
  * Imperativo: orquestación paso a paso, E/S de archivos y procesos.
  Cada estilo se usa donde aporta más, y Python actúa como "pegamento"
  entre los otros dos paradigmas.

Uso:
    python agrocheck.py --datos ../data --salida ../salida
"""
from __future__ import annotations

import argparse
import csv
import html
import shutil
import subprocess
import sys
from abc import ABC, abstractmethod
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable

RAIZ = Path(__file__).resolve().parent.parent


# =====================================================================
# 1. Modelo de dominio (POO + inmutabilidad)
# =====================================================================

@dataclass(frozen=True)
class Orden:
    id: str
    lote: str
    labor: str
    hectareas: float
    fecha: str
    estado: str


@dataclass(frozen=True)
class Estandar:
    labor: str
    insumo: str
    dosis_ha: float
    unidad: str
    tolerancia_pct: float


@dataclass(frozen=True)
class ResumenInsumo:
    orden: str
    labor: str
    insumo: str
    real: float
    esperado: float
    desviacion_pct: float
    autorizado: bool


@dataclass(frozen=True)
class Alerta:
    orden: str
    insumo: str
    tipo: str
    severidad: str

    @property
    def descripcion(self) -> str:
        return DESCRIPCIONES.get(self.tipo, self.tipo)


DESCRIPCIONES = {
    "orden_sin_consumos": "Orden cerrada sin consumos registrados",
    "insumo_no_autorizado": "Insumo fuera del estándar de la labor",
    "insumo_no_consumido": "Insumo estándar no consumido",
    "consumo_excedido": "Consumo por encima de la tolerancia",
    "consumo_insuficiente": "Consumo por debajo de la tolerancia",
}


@dataclass(frozen=True)
class ResultadoValidacion:
    resumen: tuple[ResumenInsumo, ...]
    alertas: tuple[Alerta, ...]
    estados: dict[str, str]


# =====================================================================
# 2. Lectura de datos (funciones puras de transformación)
# =====================================================================

def leer_csv(ruta: Path) -> list[dict[str, str]]:
    with ruta.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def cargar_ordenes(ruta: Path) -> list[Orden]:
    return [Orden(f["orden"], f["lote"], f["labor"], float(f["hectareas"]),
                  f["fecha"], f["estado"].upper()) for f in leer_csv(ruta)]


def cargar_estandares(ruta: Path) -> list[Estandar]:
    return [Estandar(f["labor"], f["insumo"], float(f["dosis_ha"]),
                     f["unidad"], float(f["tolerancia_pct"])) for f in leer_csv(ruta)]


def parsear_resumen(texto_csv: str) -> tuple[ResumenInsumo, ...]:
    lector = csv.DictReader(texto_csv.strip().splitlines())
    return tuple(
        ResumenInsumo(f["orden"], f["labor"], f["insumo"], float(f["real"]),
                      float(f["esperado"]), float(f["desviacion_pct"]),
                      f["autorizado"] == "si")
        for f in lector
    )


# =====================================================================
# 3. Motores externos (herencia + polimorfismo)
# =====================================================================

class ErrorMotor(RuntimeError):
    """Error al ejecutar un motor externo (Haskell o Prolog)."""


class MotorExterno(ABC):
    """Plantilla común: localizar ejecutable, correr proceso, validar salida."""

    nombre: str = "motor"

    @abstractmethod
    def comando(self, *args: str) -> list[str]:
        ...

    def ejecutar(self, *args: str) -> str:
        cmd = self.comando(*args)
        if shutil.which(cmd[0]) is None and not Path(cmd[0]).exists():
            raise ErrorMotor(f"[{self.nombre}] No se encontró '{cmd[0]}'. Revise el README.")
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
        if proc.returncode != 0:
            raise ErrorMotor(f"[{self.nombre}] falló:\n{proc.stderr}")
        return proc.stdout


class MotorFuncional(MotorExterno):
    """Ejecuta el procesador Haskell (binario compilado o runghc)."""

    nombre = "Haskell"
    fuente = RAIZ / "funcional" / "Procesador.hs"
    binario = RAIZ / "funcional" / "procesador"

    def comando(self, *args: str) -> list[str]:
        for candidato in (self.binario, self.binario.with_suffix(".exe")):
            if candidato.exists():
                return [str(candidato), *args]
        return ["runghc", str(self.fuente), *args]

    def resumir(self, datos: Path) -> tuple[ResumenInsumo, ...]:
        salida = self.ejecutar(str(datos / "ordenes.csv"),
                               str(datos / "estandares.csv"),
                               str(datos / "consumos.csv"))
        return parsear_resumen(salida)


class MotorLogico(MotorExterno):
    """Genera la base de hechos y consulta las reglas en SWI-Prolog."""

    nombre = "Prolog"
    reglas = RAIZ / "logico" / "reglas.pl"

    def comando(self, *args: str) -> list[str]:
        hechos = Path(args[0]).as_posix()
        meta = f"consult('{hechos}'), reportar"
        return ["swipl", "-q", "-g", meta, "-t", "halt", str(self.reglas)]

    @staticmethod
    def _atomo(valor: str) -> str:
        return "'" + valor.replace("\\", "\\\\").replace("'", "\\'") + "'"

    def generar_hechos(self, ordenes: Iterable[Orden], estandares: Iterable[Estandar],
                       resumen: Iterable[ResumenInsumo], destino: Path) -> Path:
        a = self._atomo
        lineas = [":- encoding(utf8).", "% Hechos generados automáticamente por AgroCheck (no editar)"]
        lineas += [f"orden({a(o.id)}, {a(o.lote)}, {a(o.labor)}, {o.hectareas}, "
                   f"{a(o.fecha)}, {a(o.estado)})." for o in ordenes]
        lineas += [f"estandar({a(e.labor)}, {a(e.insumo)}, {e.dosis_ha}, "
                   f"{a(e.unidad)}, {e.tolerancia_pct})." for e in estandares]
        lineas += [f"resumen({a(r.orden)}, {a(r.labor)}, {a(r.insumo)}, {r.real}, "
                   f"{r.esperado}, {r.desviacion_pct}, {'si' if r.autorizado else 'no'})."
                   for r in resumen]
        destino.write_text("\n".join(lineas) + "\n", encoding="utf-8")
        return destino

    def inferir(self, ruta_hechos: Path) -> tuple[tuple[Alerta, ...], dict[str, str]]:
        alertas: list[Alerta] = []
        estados: dict[str, str] = {}
        for linea in self.ejecutar(str(ruta_hechos)).splitlines():
            partes = linea.strip().split(";")
            if partes[0] == "ALERTA" and len(partes) == 5:
                alertas.append(Alerta(*partes[1:]))
            elif partes[0] == "ESTADO" and len(partes) == 3:
                estados[partes[1]] = partes[2]
        return tuple(alertas), estados


# =====================================================================
# 4. Reportes (funciones de orden superior + E/S imperativa)
# =====================================================================

ORDEN_SEVERIDAD = {"alta": 0, "media": 1}


def ordenar_alertas(alertas: Iterable[Alerta]) -> list[Alerta]:
    return sorted(alertas, key=lambda a: (ORDEN_SEVERIDAD.get(a.severidad, 9), a.orden, a.insumo))


def indicadores(res: ResultadoValidacion) -> dict[str, int]:
    estados = Counter(res.estados.values())
    severidad = Counter(map(lambda a: a.severidad, res.alertas))
    return {
        "ordenes": len(res.estados),
        "conformes": estados["conforme"],
        "observadas": estados["observada"],
        "en_proceso": estados["en_proceso"],
        "alertas": len(res.alertas),
        "alertas_altas": severidad["alta"],
        "alertas_medias": severidad["media"],
    }


def imprimir_consola(res: ResultadoValidacion) -> None:
    kpi = indicadores(res)
    print("=" * 78)
    print(" AgroCheck - Validación de consumos de insumos por orden de producción")
    print("=" * 78)
    print(f" Órdenes: {kpi['ordenes']} | Conformes: {kpi['conformes']} | "
          f"Observadas: {kpi['observadas']} | En proceso: {kpi['en_proceso']}")
    print(f" Alertas: {kpi['alertas']} (altas: {kpi['alertas_altas']}, medias: {kpi['alertas_medias']})")
    print("-" * 78)
    print(f" {'ORDEN':<10}{'INSUMO':<22}{'SEVERIDAD':<11}DESCRIPCIÓN")
    for a in ordenar_alertas(res.alertas):
        print(f" {a.orden:<10}{a.insumo:<22}{a.severidad.upper():<11}{a.descripcion}")
    print("-" * 78)
    for orden, estado in sorted(res.estados.items()):
        print(f" {orden}: {estado}")
    print("=" * 78)


def exportar_csv(res: ResultadoValidacion, carpeta: Path) -> list[Path]:
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta_alertas = carpeta / "alertas.csv"
    with ruta_alertas.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["orden", "insumo", "tipo", "severidad", "descripcion"])
        w.writerows((a.orden, a.insumo, a.tipo, a.severidad, a.descripcion)
                    for a in ordenar_alertas(res.alertas))
    ruta_resumen = carpeta / "resumen_consumos.csv"
    with ruta_resumen.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["orden", "labor", "insumo", "real", "esperado", "desviacion_pct",
                    "autorizado", "estado_orden"])
        w.writerows((r.orden, r.labor, r.insumo, r.real, r.esperado, r.desviacion_pct,
                     "si" if r.autorizado else "no", res.estados.get(r.orden, ""))
                    for r in res.resumen)
    return [ruta_alertas, ruta_resumen]


def exportar_html(res: ResultadoValidacion, carpeta: Path) -> Path:
    kpi = indicadores(res)
    e = html.escape
    filas_alertas = "".join(
        f"<tr class='{e(a.severidad)}'><td>{e(a.orden)}</td><td>{e(a.insumo)}</td>"
        f"<td>{e(a.descripcion)}</td><td>{e(a.severidad.upper())}</td></tr>"
        for a in ordenar_alertas(res.alertas))
    filas_resumen = "".join(
        f"<tr><td>{e(r.orden)}</td><td>{e(r.insumo)}</td><td>{r.real:.2f}</td>"
        f"<td>{r.esperado:.2f}</td><td>{r.desviacion_pct:+.2f}%</td>"
        f"<td>{'Sí' if r.autorizado else 'No'}</td><td>{e(res.estados.get(r.orden, ''))}</td></tr>"
        for r in res.resumen)
    tarjetas = "".join(f"<div class='kpi'><b>{v}</b><span>{e(k.replace('_', ' '))}</span></div>"
                       for k, v in kpi.items())
    pagina = f"""<!DOCTYPE html><html lang="es"><head><meta charset="utf-8">
<title>AgroCheck - Reporte</title><style>
body{{font-family:Segoe UI,Arial,sans-serif;margin:32px;color:#1f2a24;background:#f6f8f5}}
h1{{color:#2f5d3a;margin-bottom:4px}} .sub{{color:#667}}
.kpis{{display:flex;gap:12px;flex-wrap:wrap;margin:20px 0}}
.kpi{{background:#fff;border:1px solid #dde5da;border-radius:8px;padding:12px 18px;min-width:110px}}
.kpi b{{display:block;font-size:26px;color:#2f5d3a}} .kpi span{{font-size:12px;color:#667;text-transform:capitalize}}
table{{border-collapse:collapse;width:100%;background:#fff;margin-bottom:28px}}
th,td{{border:1px solid #dde5da;padding:6px 10px;font-size:13px;text-align:left}}
th{{background:#2f5d3a;color:#fff}} tr.alta td{{background:#fbe9e7}} tr.media td{{background:#fff8e1}}
</style></head><body>
<h1>AgroCheck · Reporte de validación de consumos</h1>
<div class="sub">Generado el {datetime.now():%d/%m/%Y %H:%M}</div>
<div class="kpis">{tarjetas}</div>
<h2>Alertas inferidas (motor lógico)</h2>
<table><tr><th>Orden</th><th>Insumo</th><th>Descripción</th><th>Severidad</th></tr>{filas_alertas}</table>
<h2>Resumen de consumos (motor funcional)</h2>
<table><tr><th>Orden</th><th>Insumo</th><th>Real</th><th>Esperado</th><th>Desviación</th>
<th>Autorizado</th><th>Estado orden</th></tr>{filas_resumen}</table>
</body></html>"""
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / "reporte.html"
    ruta.write_text(pagina, encoding="utf-8")
    return ruta


# =====================================================================
# 5. Fachada: orquesta los tres paradigmas
# =====================================================================

class AgroCheck:
    def __init__(self, datos: Path, salida: Path,
                 motor_funcional: MotorFuncional | None = None,
                 motor_logico: MotorLogico | None = None) -> None:
        self.datos = datos
        self.salida = salida
        self.funcional = motor_funcional or MotorFuncional()
        self.logico = motor_logico or MotorLogico()

    def validar(self) -> ResultadoValidacion:
        ordenes = cargar_ordenes(self.datos / "ordenes.csv")
        estandares = cargar_estandares(self.datos / "estandares.csv")
        resumen = self.funcional.resumir(self.datos)                      # Paso 1: funcional
        self.salida.mkdir(parents=True, exist_ok=True)
        hechos = self.logico.generar_hechos(ordenes, estandares, resumen,
                                            self.salida / "hechos.pl")
        alertas, estados = self.logico.inferir(hechos)                    # Paso 2: lógico
        return ResultadoValidacion(resumen, alertas, estados)

    def ejecutar(self) -> ResultadoValidacion:
        resultado = self.validar()
        imprimir_consola(resultado)                                       # Paso 3: reportes
        archivos = exportar_csv(resultado, self.salida) + [exportar_html(resultado, self.salida)]
        print("Archivos generados:")
        for ruta in archivos:
            print(f"  - {ruta}")
        return resultado


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="AgroCheck: validación de consumos de insumos")
    parser.add_argument("--datos", type=Path, default=RAIZ / "data")
    parser.add_argument("--salida", type=Path, default=RAIZ / "salida")
    args = parser.parse_args(argv)
    try:
        AgroCheck(args.datos, args.salida).ejecutar()
    except (ErrorMotor, FileNotFoundError, KeyError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
