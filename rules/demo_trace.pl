/*  Search / backtracking trace for the report (question 4).

    Query: findall(M, speed_mode(dsr1, M), Ms) in a situation where the camera sees a person
    2.5 m ahead on the path in the west hallway. Prints Byrd-box events (call/exit/redo/fail)
    recorded by the meta-interpreter, indented by depth.

    Run:  swipl -q rules/demo_trace.pl
*/
:- prolog_load_context(directory, Dir), asserta(user:file_search_path(rm, Dir)).
:- consult(rm(robomind)).
:- consult(rm(explain)).
:- initialization(main, main).

main :-
    maplist(assertz, [robot(dsr1), in_zone(dsr1, 'HALL_W'), sensor_status(lidar, ok),
        sensor_status(camera, ok), camera_person(2.5, true), obstacle_ahead(2.6),
        payload(0), prob(person_in_path, 0.81), prob(lidar_fault, 0.02),
        threshold(person_in_path, 0.5), threshold(person_possible, 0.2),
        threshold(lidar_fault, 0.5), threshold(floor_wet, 0.5)]),
    format("Situation: camera_person(2.5, true), obstacle_ahead(2.6), prob(person_in_path, 0.81)~n"),
    format("Query: findall(M-Proof, prove(speed_mode(dsr1, M), Proof), L)~n~n"),
    trace_on,
    findall(M, prove(speed_mode(dsr1, M), _), Ms),
    trace_off,
    forall(trace_event(N, Port, D-G),
           ( Ind is D * 2, format("~t~d~5| ~w~t~12|~*c~p~n", [N, Port, Ind, 0' , G]) )),
    format("~nSolutions found by backtracking: ~w~n", [Ms]).
