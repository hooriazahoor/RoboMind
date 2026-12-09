/*  plunit tests for the RoboMind rule base.
    Run:  swipl -g run_tests -t halt rules/tests.pl
*/
:- use_module(library(plunit)).
:- prolog_load_context(directory, Dir), asserta(user:file_search_path(rm, Dir)).
:- consult(rm(robomind)).
:- consult(rm(explain)).

% A healthy baseline situation; each test adds or removes facts.
base :-
    forall(situation_predicate(N/A), (functor(H, N, A), retractall(H))),
    maplist(assertz, [robot(amr1), in_zone(amr1, 'C_MAIN'), next_zone(amr1, 'X1'),
        zone_class('C_MAIN', 'VehicleOnlyZone'), zone_class('X1', 'Intersection'),
        zone_class('A2', 'NarrowAisle'), zone_class('A2', 'PedestrianSharedZone'),
        sensor_status(lidar, ok), sensor_status(camera, ok), sensor_status(battery, ok),
        battery(80), payload(0), prob(person_in_path, 0.02), prob(lidar_fault, 0.01),
        prob(floor_wet, 0.03), threshold(person_in_path, 0.5), threshold(person_possible, 0.2),
        threshold(lidar_fault, 0.5), threshold(floor_wet, 0.5), plan_status(ok)]).

% plunit runs each unit in its own module: assert/retract through user-module helpers.
add(F) :- assertz(user:F).
del(F) :- retract(user:F).

action_of(A) :- decide(amr1, R), A = R.action.
mode_of(M) :- decide(amr1, R), M = R.speed_mode.

:- begin_tests(defaults_and_exceptions).
test(default_nominal, [setup(base)]) :- action_of(proceed), mode_of(nominal).
test(wet_floor_exception, [setup(base)]) :-
    add(zone_hazard('C_MAIN', 'WetFloor')), action_of(slow), mode_of(reduced).
test(shared_zone_exception, [setup(base)]) :-
    del(in_zone(amr1, 'C_MAIN')), add(in_zone(amr1, 'A2')), mode_of(M), M \== nominal.
test(heavy_in_narrow_aisle_is_creep, [setup(base)]) :-
    del(in_zone(amr1, 'C_MAIN')), add(in_zone(amr1, 'A2')),
    del(payload(0)), add(payload(85)), mode_of(creep).
test(exception_retracts_conclusion_nonmonotonic, [setup(base)]) :-
    once(prove(speed_mode(amr1, nominal), _)),
    add(camera_person(4.0, true)),
    \+ prove(speed_mode(amr1, nominal), _).
:- end_tests(defaults_and_exceptions).

:- begin_tests(closed_world_safety).
test(missing_lidar_is_not_clear, [setup(base)]) :-
    del(sensor_status(lidar, ok)), add(sensor_status(lidar, missing)),
    \+ prove(path_verified_clear, _),
    mode_of(creep), decide(amr1, R), memberchk(lidar, R.info_needed).
test(clear_requires_working_sensors, [setup(base)]) :- once(prove(path_verified_clear, _)).
test(missing_battery_reading_requests_info, [setup(base)]) :-
    del(battery(_)), decide(amr1, R), memberchk(battery_level, R.info_needed).
:- end_tests(closed_world_safety).

:- begin_tests(decisions).
test(person_within_stop_distance, [setup(base)]) :- add(camera_person(1.5, true)), action_of(stop).
test(forklift_right_of_way, [setup(base)]) :-
    add(forklift_detected(7.0, 'C_EAST', 'X1')), action_of(wait).
test(far_forklift_no_wait, [setup(base)]) :-
    add(forklift_detected(11.5, 'C_EAST', 'X1')), action_of(proceed).
test(occupied_narrow_aisle_wait, [setup(base)]) :-
    del(next_zone(amr1, 'X1')), add(next_zone(amr1, 'A2')),
    add(obstacle_ahead(3.0)), action_of(wait).
test(low_battery_recharge, [setup(base)]) :- del(battery(80)), add(battery(15)), action_of(recharge).
test(impossible_plan_abandon_beats_everything, [setup(base)]) :-
    del(plan_status(ok)), add(plan_status(impossible)),
    add(camera_person(1.0, true)), action_of(abandon).
test(reroute, [setup(base)]) :- del(plan_status(ok)), add(plan_status(rerouted)), action_of(reroute).
test(camera_lidar_conflict_detected, [setup(base)]) :-
    add(camera_person(3.0, true)), decide(amr1, R),
    memberchk(camera_vs_lidar, R.conflicts), memberchk(supervisor_confirmation, R.info_needed),
    R.action == slow.
:- end_tests(decisions).

:- begin_tests(supervisor_override).
test(safe_override_accepted, [setup(base)]) :-
    add(zone_hazard('C_MAIN', 'WetFloor')), add(supervisor_override(stop)), action_of(stop).
test(unsafe_override_rejected, [setup(base)]) :-
    add(camera_person(1.2, true)), add(supervisor_override(proceed)),
    decide(amr1, R), R.action == stop, R.override_accepted == false.
test(override_cannot_skip_forklift_yield, [setup(base)]) :-
    add(forklift_detected(7.0, 'C_EAST', 'X1')), add(supervisor_override(proceed)),
    decide(amr1, R), R.action == wait, R.override_accepted == false.
test(override_to_wait_is_always_accepted, [setup(base)]) :-
    add(supervisor_override(wait)), decide(amr1, R), R.action == wait, R.override_accepted == true.
:- end_tests(supervisor_override).

:- begin_tests(hmm_extension).
test(hmm_track_makes_person_possible, [setup(base)]) :-
    add(prob(person_track, 0.3)), mode_of(reduced),
    once(prove(person_possible, P)), P = by(_, r59, _).
test(low_hmm_track_keeps_nominal, [setup(base)]) :-
    add(prob(person_track, 0.05)), mode_of(nominal).
test(repeated_wheel_slip_overrides_nominal, [setup(base)]) :-
    add(recent_slips(2)), mode_of(reduced).
test(single_wheel_slip_keeps_nominal, [setup(base)]) :-
    add(recent_slips(1)), mode_of(nominal).
:- end_tests(hmm_extension).

:- begin_tests(explanations).
test(how_names_rules, [setup(base)]) :-
    add(camera_person(1.5, true)),
    once(prove(action(amr1, stop), P)), P = by(_, r41, _).
test(why_not_nominal_names_exception, [setup(base)]) :-
    add(zone_hazard('C_MAIN', 'WetFloor')),
    why_not_nominal(amr1, B), memberchk(r23-_, B).
test(every_rule_has_text) :-
    forall(( current_predicate(user:N/A), functor(H, N, A),
             \+ predicate_property(user:H, imported_from(_)),
             catch(clause(user:H, (rid(Id), _)), _, fail) ),
           rule_text(Id, _)).
:- end_tests(explanations).
