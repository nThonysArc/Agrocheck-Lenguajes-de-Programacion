{-
  AgroCheck - Módulo FUNCIONAL (Haskell)
  ---------------------------------------
  Responsabilidad: transformar los datos crudos (órdenes, estándares y vales
  de consumo) en un RESUMEN por orden e insumo con:
      consumo real, consumo esperado, desviación % y si el insumo está autorizado.

  Por qué paradigma funcional aquí:
    * Es una transformación de datos pura: misma entrada -> misma salida.
    * Las funciones puras (sin efectos) se prueban y razonan aisladamente.
    * map / filter / foldr / Map.fromListWith expresan agregaciones sin bucles
      ni variables mutables, evitando errores de acumuladores compartidos.
    * Tipos algebraicos (records) y Maybe hacen explícitos los datos inválidos.

  Uso:  runghc Procesador.hs ordenes.csv estandares.csv consumos.csv
        (imprime el resumen en formato CSV por la salida estándar)
-}
module Main (main) where

import qualified Data.Map.Strict as Map
import Data.List (sortOn, intercalate)
import Data.Maybe (mapMaybe)
import System.Environment (getArgs)
import System.Exit (exitFailure)
import System.IO (hPutStrLn, stderr)
import Text.Printf (printf)

-- ============================================================
-- 1. Tipos de datos (inmutables)
-- ============================================================

data Orden = Orden
  { ordId       :: String
  , ordLote     :: String
  , ordLabor    :: String
  , ordHa       :: Double
  , ordFecha    :: String
  , ordEstado   :: String
  } deriving (Show, Eq)

data Estandar = Estandar
  { estLabor      :: String
  , estInsumo     :: String
  , estDosisHa    :: Double
  , estUnidad     :: String
  , estTolerancia :: Double
  } deriving (Show, Eq)

data Consumo = Consumo
  { conVale     :: String
  , conOrden    :: String
  , conInsumo   :: String
  , conCantidad :: Double
  } deriving (Show, Eq)

data Resumen = Resumen
  { resOrden      :: String
  , resLabor      :: String
  , resInsumo     :: String
  , resReal       :: Double
  , resEsperado   :: Double
  , resDesviacion :: Double
  , resAutorizado :: Bool
  } deriving (Show, Eq)

-- ============================================================
-- 2. Parsing puro (String -> Maybe a)
-- ============================================================

-- | Divide una línea CSV por comas (función recursiva pura).
dividir :: Char -> String -> [String]
dividir _ "" = [""]
dividir sep (c:cs)
  | c == sep  = "" : resto
  | otherwise = (c : head resto) : tail resto
  where resto = dividir sep cs

-- | Convierte texto a número de forma segura: Nothing si no es válido.
leerNumero :: String -> Maybe Double
leerNumero s = case reads s :: [(Double, String)] of
  [(n, "")] -> Just n
  _         -> Nothing

-- | Filas de datos (sin encabezado ni líneas vacías).
filas :: String -> [[String]]
filas = map (dividir ',') . filter (not . null) . drop 1 . lines . filter (/= '\r')

parseOrden :: [String] -> Maybe Orden
parseOrden [o, l, lab, ha, f, e] = (\h -> Orden o l lab h f e) <$> leerNumero ha
parseOrden _ = Nothing

parseEstandar :: [String] -> Maybe Estandar
parseEstandar [lab, ins, d, u, t] = Estandar lab ins <$> leerNumero d <*> pure u <*> leerNumero t
parseEstandar _ = Nothing

parseConsumo :: [String] -> Maybe Consumo
parseConsumo [v, o, ins, c, _u, _f] = Consumo v o ins <$> leerNumero c
parseConsumo _ = Nothing

-- ============================================================
-- 3. Lógica de negocio pura
-- ============================================================

-- | Agrega los consumos por (orden, insumo) sumando cantidades.
--   Map.fromListWith (+) es un "fold" que acumula sin mutar variables.
consumoPorOrdenInsumo :: [Consumo] -> Map.Map (String, String) Double
consumoPorOrdenInsumo cs =
  Map.fromListWith (+) [ ((conOrden c, conInsumo c), conCantidad c) | c <- cs ]

-- | Estándares que aplican a una labor.
estandaresDe :: String -> [Estandar] -> [Estandar]
estandaresDe labor = filter ((== labor) . estLabor)

-- | Desviación porcentual; 0 cuando no hay consumo esperado.
desviacion :: Double -> Double -> Double
desviacion real esperado
  | esperado > 0 = (real - esperado) / esperado * 100
  | otherwise    = 0

-- | Resumen de UNA orden: insumos esperados + insumos consumidos no estándar.
resumirOrden :: [Estandar] -> Map.Map (String, String) Double -> Orden -> [Resumen]
resumirOrden estandares consumos o = esperados ++ noAutorizados
  where
    ests        = estandaresDe (ordLabor o) estandares
    insumosEst  = map estInsumo ests
    realDe ins  = Map.findWithDefault 0 (ordId o, ins) consumos

    esperados =
      [ Resumen (ordId o) (ordLabor o) (estInsumo e) r esp (desviacion r esp) True
      | e <- ests
      , let esp = estDosisHa e * ordHa o
      , let r   = realDe (estInsumo e) ]

    noAutorizados =
      [ Resumen (ordId o) (ordLabor o) ins r 0 0 False
      | ((oid, ins), r) <- Map.toList consumos
      , oid == ordId o
      , ins `notElem` insumosEst ]

-- | Función principal del dominio: composición de funciones puras.
procesar :: [Orden] -> [Estandar] -> [Consumo] -> [Resumen]
procesar ordenes estandares consumos =
  sortOn (\r -> (resOrden r, resInsumo r)) $
    concatMap (resumirOrden estandares (consumoPorOrdenInsumo consumos)) ordenes

-- ============================================================
-- 4. Formato de salida (puro)
-- ============================================================

redondear :: Double -> String
redondear = printf "%.2f"

aCSV :: Resumen -> String
aCSV r = intercalate ","
  [ resOrden r, resLabor r, resInsumo r
  , redondear (resReal r), redondear (resEsperado r), redondear (resDesviacion r)
  , if resAutorizado r then "si" else "no" ]

encabezado :: String
encabezado = "orden,labor,insumo,real,esperado,desviacion_pct,autorizado"

-- ============================================================
-- 5. Único punto con efectos (IO): leer archivos e imprimir
-- ============================================================

main :: IO ()
main = do
  args <- getArgs
  case args of
    [fOrd, fEst, fCon] -> do
      ordenes    <- mapMaybe parseOrden    . filas <$> readFile fOrd
      estandares <- mapMaybe parseEstandar . filas <$> readFile fEst
      consumos   <- mapMaybe parseConsumo  . filas <$> readFile fCon
      putStrLn encabezado
      mapM_ (putStrLn . aCSV) (procesar ordenes estandares consumos)
    _ -> do
      hPutStrLn stderr "Uso: Procesador <ordenes.csv> <estandares.csv> <consumos.csv>"
      exitFailure
