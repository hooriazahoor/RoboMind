/*  How / why / why-not explanations for the report (question 4, explanation facility).

    Situation: the robot dsr1 is in the west hallway, where the knowledge graph records a wet
    floor. Writes the three explanation queries used in docs/evidence/prolog_why_how_wet_floor.txt.

    Run:  swipl -q rules/demo_why_how.pl > docs/evidence/prolog_why_how_wet_floor.txt
*/
:- prolog_load_context(directory, Dir), asserta(user:file_search_path(rm, Dir)).
:- consult(rm(robomind)).
:- consult(rm(explain)).
:- initialization(main, main).

main :-
    maplist(assertz, [robot(dsr1), in_zone(dsr1, 'HALL_W'), zone_hazard('HALL_W', 'WetFloor'),
        sensor_status(lidar, ok), sensor_status(camera, ok), battery(80), payload(0),
        plan_status(ok), threshold(person_in_path, 0.5), threshold(person_possible, 0.2),
        threshold(lidar_fault, 0.5), threshold(floor_wet, 0.5)]),
    format("== how(action(dsr1, slow))~n"), how(action(dsr1, slow)),
    format("~n== why_not(speed_mode(dsr1, nominal))~n"), why_not(speed_mode(dsr1, nominal)),
    format("~n== why(zone_hazard(HALL_W, WetFloor))~n"), why(zone_hazard('HALL_W', 'WetFloor')).
