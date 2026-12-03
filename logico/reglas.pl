:- encoding(utf8).
/*
  AgroCheck - Módulo LÓGICO (SWI-Prolog)
  --------------------------------------
  Responsabilidad: a partir de HECHOS (órdenes, estándares y el resumen
  calculado por el módulo funcional) INFERIR qué órdenes presentan
  observaciones, de qué tipo y con qué severidad.

  Por qué paradigma lógico aquí:
    * Las políticas de control son REGLAS de negocio del tipo
      "SI la orden está cerrada Y un insumo estándar no se consumió
       ENTONCES hay una alerta alta". Prolog las expresa tal cual.
    * Se declara QUÉ es una alerta, no CÓMO recorrer los datos:
      el motor de inferencia (unificación + backtracking) encuentra
      todas las soluciones.
    * Agregar una política nueva = agregar una cláusula, sin tocar
      el resto del sistema.
    * Permite consultas ad-hoc: ?- alerta(O, I, consumo_excedido, alta).

  Hechos esperados (generados por el módulo Python en hechos.pl):
    orden(Id, Lote, Labor, Hectareas, Fecha, Estado).
    estandar(Labor, Insumo, DosisHa, Unidad, TolerPct).
    resumen(Orden, Labor, Insumo, Real, Esperado, DesvPct, Autorizado).
*/

:- dynamic orden/6, estandar/5, resumen/7.
:- discontiguous alerta/4.

% ------------------------------------------------------------
% Reglas auxiliares
% ------------------------------------------------------------

orden_cerrada(O) :- orden(O, _, _, _, _, 'CERRADA').
orden_abierta(O) :- orden(O, _, _, _, _, 'ABIERTA').

% Una orden "tiene consumo" si al menos un insumo registra cantidad > 0.
tiene_consumo(O) :- resumen(O, _, _, Real, _, _, _), Real > 0, !.

tolerancia(Labor, Insumo, T) :- estandar(Labor, Insumo, _, _, T).

% Severidad: alta si la desviación supera el doble de la tolerancia.
severidad(Desv, Tol, S) :-
    (   abs(Desv) > 2 * Tol
    ->  S = alta
    ;   S = media
    ).

% ------------------------------------------------------------
% Reglas de ALERTA:  alerta(Orden, Insumo, Tipo, Severidad)
% ------------------------------------------------------------

% R1. Orden cerrada sin ningún consumo registrado (pendiente de consumir).
alerta(O, '-', orden_sin_consumos, alta) :-
    orden_cerrada(O),
    \+ tiene_consumo(O).

% R2. Se consumió un insumo que no pertenece al estándar de la labor.
alerta(O, I, insumo_no_autorizado, alta) :-
    resumen(O, _, I, Real, _, _, no),
    Real > 0.

% R3. Orden cerrada con consumos, pero un insumo estándar quedó en cero.
alerta(O, I, insumo_no_consumido, alta) :-
    orden_cerrada(O),
    tiene_consumo(O),
    resumen(O, _, I, Real, _, _, si),
    Real =:= 0.

% R4. Consumo por encima de la tolerancia (aplica aun si la orden está abierta).
alerta(O, I, consumo_excedido, S) :-
    resumen(O, Labor, I, Real, _, Desv, si),
    Real > 0,
    tolerancia(Labor, I, T),
    Desv > T,
    severidad(Desv, T, S).

% R5. Consumo por debajo de la tolerancia (solo en órdenes cerradas).
alerta(O, I, consumo_insuficiente, S) :-
    orden_cerrada(O),
    resumen(O, Labor, I, Real, _, Desv, si),
    Real > 0,
    tolerancia(Labor, I, T),
    Desv < -T,
    severidad(Desv, T, S).

% ------------------------------------------------------------
% Estado global de cada orden
% ------------------------------------------------------------

estado_orden(O, Estado) :-
    orden(O, _, _, _, _, _),
    (   alerta(O, _, _, _)  -> Estado = observada
    ;   orden_abierta(O)    -> Estado = en_proceso
    ;   Estado = conforme
    ).

% ------------------------------------------------------------
% Recursividad: contar elementos de una lista
% ------------------------------------------------------------

contar([], 0).
contar([_|Cola], N) :-
    contar(Cola, N0),
    N is N0 + 1.

total_alertas(N) :-
    findall(x, alerta(_, _, _, _), L),
    contar(L, N).

total_alertas_severidad(S, N) :-
    findall(x, alerta(_, _, _, S), L),
    contar(L, N).

% ------------------------------------------------------------
% Salida para integración (la lee el módulo Python)
% ------------------------------------------------------------

reportar :-
    forall(alerta(O, I, T, S),
           format("ALERTA;~w;~w;~w;~w~n", [O, I, T, S])),
    forall(estado_orden(O, E),
           format("ESTADO;~w;~w~n", [O, E])),
    total_alertas(N),
    format("TOTAL;~w~n", [N]).
