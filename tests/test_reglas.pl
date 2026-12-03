:- encoding(utf8).
/*  Pruebas unitarias del motor lógico (plunit).
    Ejecutar desde la raíz:  swipl -g run_tests -t halt tests/test_reglas.pl
*/
:- consult('../logico/reglas.pl').
:- use_module(library(plunit)).

:- begin_tests(reglas).

cargar(Hechos) :-
    retractall(user:orden(_,_,_,_,_,_)), retractall(user:estandar(_,_,_,_,_)),
    retractall(user:resumen(_,_,_,_,_,_,_)),
    forall(member(H, Hechos), assertz(user:H)).

base :-
    cargar([ orden('OP-1','L-1','FERT',2.0,'2026-11-01','CERRADA'),
             orden('OP-2','L-2','FERT',2.0,'2026-11-01','ABIERTA'),
             orden('OP-3','L-3','FERT',2.0,'2026-11-01','CERRADA'),
             estandar('FERT','UREA',10.0,'KG',10),
             estandar('FERT','KNO3',5.0,'KG',10),
             resumen('OP-1','FERT','UREA',26.0,20.0,30.0,si),
             resumen('OP-1','FERT','KNO3',10.0,10.0,0.0,si),
             resumen('OP-2','FERT','UREA',5.0,20.0,-75.0,si),
             resumen('OP-2','FERT','KNO3',0.0,10.0,-100.0,si),
             resumen('OP-3','FERT','UREA',0.0,20.0,-100.0,si),
             resumen('OP-3','FERT','KNO3',0.0,10.0,-100.0,si) ]).

test(excedido_alta, [setup(base), nondet]) :-
    alerta('OP-1', 'UREA', consumo_excedido, alta).

test(abierta_sin_alertas_por_faltante, [setup(base), fail]) :-
    alerta('OP-2', _, _, _).

test(abierta_en_proceso, [setup(base)]) :-
    estado_orden('OP-2', en_proceso).

test(cerrada_sin_consumos, [setup(base), nondet]) :-
    alerta('OP-3', '-', orden_sin_consumos, alta).

test(contar_recursivo) :-
    contar([a,b,c,d], 4).

:- end_tests(reglas).
