/*  plunit tests for the RoboMind rule base.
    Run:  swipl -g run_tests -t halt rules/tests.pl
*/
:- use_module(library(plunit)).
:- prolog_load_context(directory, Dir), asserta(user:file_search_path(rm, Dir)).
:- consult(rm(robomind)).
:- consult(rm(explain)).

% A healthy baseline situation: the robot drives along the west hallway towards junction J1.
% Each test adds or removes facts.
base :-
    forall(situation_predicate(N/A), (functor(H, N, A), retractall(H))),
    maplist(assertz, [robot(dsr1), in_zone(dsr1, 'HALL_W'), next_zone(dsr1, 'J1'),
        zone_class('HALL_W', 'TransitZone'), zone_class('J1', 'Junction'),
        zone_class('D_BATH', 'NarrowPassage'), zone_class('KITCHEN', 'ResidentActivityZone'),
        sensor_status(lidar, ok), sensor_status(camera, ok), sensor_status(battery, ok),
        battery(80), payload(0), prob(person_in_path, 0.02), prob(lidar_fault, 0.01),
        prob(floor_wet, 0.03), threshold(person_in_path, 0.5), threshold(person_possible, 0.2),
        threshold(lidar_fault, 0.5), threshold(floor_wet, 0.5), threshold(mission_success, 0.9),
        plan_status(ok)]).

% plunit runs each unit in its own module: assert/retract through user-module helpers.
add(F) :- assertz(user:F).
del(F) :- retract(user:F).

action_of(A) :- decide(dsr1, R), A = R.action.
mode_of(M) :- decide(dsr1, R), M = R.speed_mode.

:- begin_tests(defaults_and_exceptions).
test(default_nominal, [setup(base)]) :- action_of(proceed), mode_of(nominal).
test(wet_floor_exception, [setup(base)]) :-
    add(zone_hazard('HALL_W', 'WetFloor')), action_of(slow), mode_of(reduced).
test(activity_zone_exception, [setup(base)]) :-
    del(in_zone(dsr1, 'HALL_W')), add(in_zone(dsr1, 'KITCHEN')), mode_of(M), M \== nominal.
test(heavy_in_narrow_passage_is_creep, [setup(base)]) :-
    del(in_zone(dsr1, 'HALL_W')), add(in_zone(dsr1, 'D_BATH')),
    del(payload(0)), add(payload(6.0)), mode_of(creep).
test(exception_retracts_conclusion_nonmonotonic, [setup(base)]) :-
    once(prove(speed_mode(dsr1, nominal), _)),
    add(camera_person(2.5, true)),
    \+ prove(speed_mode(dsr1, nominal), _).
:- end_tests(defaults_and_exceptions).

:- begin_tests(closed_world_safety).
test(missing_lidar_is_not_clear, [setup(base)]) :-
    del(sensor_status(lidar, ok)), add(sensor_status(lidar, missing)),
    \+ prove(path_verified_clear, _),
    mode_of(creep), decide(dsr1, R), memberchk(lidar, R.info_needed).
test(clear_requires_working_sensors, [setup(base)]) :- once(prove(path_verified_clear, _)).
test(missing_battery_reading_requests_info, [setup(base)]) :-
    del(battery(_)), decide(dsr1, R), memberchk(battery_level, R.info_needed).
:- end_tests(closed_world_safety).

:- begin_tests(decisions).
test(person_within_stop_distance, [setup(base)]) :- add(camera_person(1.2, true)), action_of(stop).
test(pet_right_of_way, [setup(base)]) :-
    add(pet_detected(5.0, 'HALL_E', 'J1')), action_of(wait).
test(far_pet_no_wait, [setup(base)]) :-
    add(pet_detected(7.0, 'HALL_E', 'J1')), action_of(proceed).
test(occupied_narrow_passage_wait, [setup(base)]) :-
    del(next_zone(dsr1, 'J1')), add(next_zone(dsr1, 'D_BATH')),
    add(obstacle_ahead(3.0)), action_of(wait).
test(low_battery_recharge, [setup(base)]) :- del(battery(80)), add(battery(15)), action_of(recharge).
test(impossible_plan_abandon_beats_everything, [setup(base)]) :-
    del(plan_status(ok)), add(plan_status(impossible)),
    add(camera_person(1.0, true)), action_of(abandon).
test(reroute, [setup(base)]) :- del(plan_status(ok)), add(plan_status(rerouted)), action_of(reroute).
test(camera_lidar_conflict_detected, [setup(base)]) :-
    add(camera_person(2.5, true)), decide(dsr1, R),
    memberchk(camera_vs_lidar, R.conflicts), memberchk(supervisor_confirmation, R.info_needed),
    R.action == slow.
:- end_tests(decisions).

:- begin_tests(supervisor_override).
test(safe_override_accepted, [setup(base)]) :-
    add(zone_hazard('HALL_W', 'WetFloor')), add(supervisor_override(stop)), action_of(stop).
test(unsafe_override_rejected, [setup(base)]) :-
    add(camera_person(1.2, true)), add(supervisor_override(proceed)),
    decide(dsr1, R), R.action == stop, R.override_accepted == false.
test(override_cannot_skip_pet_yield, [setup(base)]) :-
    add(pet_detected(5.0, 'HALL_E', 'J1')), add(supervisor_override(proceed)),
    decide(dsr1, R), R.action == wait, R.override_accepted == false.
test(override_to_wait_is_always_accepted, [setup(base)]) :-
    add(supervisor_override(wait)), decide(dsr1, R), R.action == wait, R.override_accepted == true.
:- end_tests(supervisor_override).

:- begin_tests(mdp_extension).
test(risky_mission_with_charge_first_policy_recharges, [setup(base)]) :-
    add(prob(mission_success, 0.24)), add(mdp_policy(charge_first)), action_of(recharge),
    once(prove(action(dsr1, recharge), P)), P = by(_, r61, _).
test(safe_mission_does_not_recharge, [setup(base)]) :-
    add(prob(mission_success, 0.97)), add(mdp_policy(charge_first)), action_of(proceed).
test(risk_without_charge_first_policy_does_not_recharge, [setup(base)]) :-
    add(prob(mission_success, 0.24)), add(mdp_policy(continue)), action_of(proceed).
test(mdp_cannot_override_impossible_plan, [setup(base)]) :-
    del(plan_status(ok)), add(plan_status(impossible)),
    add(prob(mission_success, 0.0)), add(mdp_policy(charge_first)), action_of(abandon).
:- end_tests(mdp_extension).

:- begin_tests(traction_memory).
test(repeated_wheel_slip_overrides_nominal, [setup(base)]) :-
    add(recent_slips(2)), mode_of(reduced).
test(single_wheel_slip_keeps_nominal, [setup(base)]) :-
    add(recent_slips(1)), mode_of(nominal).
test(remembered_pet_keeps_right_of_way, [setup(base)]) :-
    add(recent_pet(5.5, 'HALL_E', 'J1', 1)), action_of(wait),
    once(prove(action(dsr1, wait), P)), P = by(_, r42, by(_, r62, _)).
test(old_pet_memory_expires, [setup(base)]) :-
    add(recent_pet(5.5, 'HALL_E', 'J1', 4)), action_of(proceed).
test(remembered_person_keeps_robot_slow, [setup(base)]) :-
    add(recent_person(2.0, 1)), mode_of(reduced),
    once(prove(person_in_path(_), P)), P = by(_, r56, _).
test(person_stop_is_held_just_above_threshold, [setup(base)]) :-
    add(previous_stop(person)), add(camera_person(1.6, true)), action_of(stop),
    once(prove(speed_mode(dsr1, stop), P)), P = by(_, r63, _).
test(without_previous_stop_no_hold, [setup(base)]) :-
    add(camera_person(1.6, true)), mode_of(reduced).
test(person_stop_released_beyond_margin, [setup(base)]) :-
    add(previous_stop(person)), add(camera_person(2.3, true)), mode_of(reduced).
:- end_tests(traction_memory).

:- begin_tests(explanations).
test(how_names_rules, [setup(base)]) :-
    add(camera_person(1.2, true)),
    once(prove(action(dsr1, stop), P)), P = by(_, r41, _).
test(why_not_nominal_names_exception, [setup(base)]) :-
    add(zone_hazard('HALL_W', 'WetFloor')),
    why_not_nominal(dsr1, B), memberchk(r23-_, B).
test(every_rule_has_text) :-
    forall(( current_predicate(user:N/A), functor(H, N, A),
             \+ predicate_property(user:H, imported_from(_)),
             catch(clause(user:H, (rid(Id), _)), _, fail) ),
           rule_text(Id, _)).
:- end_tests(explanations).
