# AgroCheck 🌱

**Sistema multiparadigma de validación de consumos de insumos agrícolas por orden de producción**

Proyecto final del curso **Lenguajes de Programación** (Sección 20192) de la Universidad Tecnológica del Perú (UTP).

AgroCheck compara lo que **realmente se consumió** en cada orden de producción (vales de salida de almacén) con lo que **debía consumirse** según el estándar agronómico de cada labor (dosis por hectárea). Con eso detecta automáticamente:

- órdenes cerradas sin consumos registrados,
- insumos estándar que no se consumieron,
- insumos usados que no pertenecen a la labor,
- consumos que exceden la tolerancia o quedan por debajo de ella.

Cada problema se clasifica por severidad (alta o media).

---

## Arquitectura: un paradigma por responsabilidad

```
 data/*.csv
     │
     ▼
┌──────────────────────────┐   resumen CSV   ┌──────────────────────────┐
│ FUNCIONAL · Haskell      │ ──────────────► │ MULTIPARADIGMA · Python  │
│ funcional/Procesador.hs  │                 │ multiparadigma/          │
│ agrega y calcula         │                 │ agrocheck.py             │
│ desviaciones (puro)      │                 │ orquesta + reportes      │
└──────────────────────────┘                 └────────────┬─────────────┘
                                         hechos.pl │      ▲ alertas / estados
                                                   ▼      │
                                        ┌──────────────────────────┐
                                        │ LÓGICO · SWI-Prolog      │
                                        │ logico/reglas.pl         │
                                        │ infiere alertas con      │
                                        │ reglas de negocio        │
                                        └──────────────────────────┘
```

| Paradigma | Lenguaje | Componente | Por qué ese paradigma |
|---|---|---|---|
| Funcional | Haskell | `funcional/Procesador.hs` | Es una transformación de datos pura. Las funciones sin efectos, `fold` y `map` y los tipos con `Maybe` dan cálculos predecibles y fáciles de probar. |
| Lógico | SWI-Prolog | `logico/reglas.pl` | Las políticas de control son reglas "SI… ENTONCES…". Prolog las declara tal cual y el motor de inferencia encuentra todas las alertas. |
| Multiparadigma | Python 3 | `multiparadigma/agrocheck.py` | Integra todo. Usa POO para el dominio y los motores, estilo funcional para transformar datos y estilo imperativo para la E/S y los reportes. |

## Estructura del repositorio

```
agrocheck/
├── data/                  # Datos de entrada (CSV)
│   ├── ordenes.csv        # Órdenes de producción (lote, labor, ha, estado)
│   ├── estandares.csv     # Dosis estándar por labor e insumo + tolerancia
│   └── consumos.csv       # Vales de consumo de almacén
├── funcional/Procesador.hs
├── logico/reglas.pl
├── multiparadigma/agrocheck.py
├── tests/
│   ├── test_agrocheck.py  # Pruebas de aceptación (unittest)
│   └── test_reglas.pl     # Pruebas del motor lógico (plunit)
└── salida/                # Se genera al ejecutar (reportes)
```

## Requisitos
|---|---|---|
| Python | 3.10+ | https://www.python.org |
| GHC (Haskell) | 9.4+ | https://www.haskell.org/ghcup/ |
| SWI-Prolog | 9.x | https://www.swi-prolog.org/download/stable |


### Salida

```
 Órdenes: 10 | Conformes: 3 | Observadas: 6 | En proceso: 1
 Alertas: 6 (altas: 4, medias: 2)
 OP-24003  -                     ALTA       Orden cerrada sin consumos registrados
 OP-24004  CLORURO_POTASIO       ALTA       Insumo fuera del estándar de la labor
 OP-24005  SULFATO_MAGNESIO      ALTA       Insumo estándar no consumido
 OP-24009  NITRATO_POTASIO       ALTA       Consumo por encima de la tolerancia
 OP-24002  UREA                  MEDIA      Consumo por encima de la tolerancia
 OP-24006  AZUFRE_MOJABLE        MEDIA      Consumo por debajo de la tolerancia
```

## Reglas de negocio (motor lógico)

| Regla | Condición | Severidad |
|---|---|---|
| R1 `orden_sin_consumos` | Orden CERRADA sin ningún consumo | Alta |
| R2 `insumo_no_autorizado` | Insumo consumido fuera del estándar de la labor | Alta |
| R3 `insumo_no_consumido` | Orden CERRADA con consumos, pero un insumo estándar en 0 | Alta |
| R4 `consumo_excedido` | Desviación > tolerancia (también en órdenes abiertas) | Alta si supera el doble de la tolerancia, si no Media |
| R5 `consumo_insuficiente` | Orden CERRADA y desviación < −tolerancia | Alta si supera el doble de la tolerancia, si no Media |

