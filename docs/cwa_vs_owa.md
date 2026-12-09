# Closed-world (Prolog) versus open-world (OWL) assumption

*(Assignment constraint C4; report questions 4 and 12.)*

## The two assumptions

| | OWL / description logic (HermiT) | Prolog (SWI-Prolog) |
|---|---|---|
| Assumption | **Open world**: what is not stated is *unknown*. | **Closed world**: what cannot be proved is *false* (negation as failure, `\+`). |
| Example | The ABox says nothing about a person in the hallway. HermiT concludes **nothing** about people in the hallway. | No `camera_person/2` fact exists, so `\+ camera_person(_, true)` **succeeds**: "there is no person". |
| Monotonic? | Yes: adding facts never removes conclusions. | No: adding `camera_person(2.5, true)` removes the conclusion `speed_mode(dsr1, nominal)` (plunit test `exception_retracts_conclusion_nonmonotonic`). |
| Good for | Classifying zones, items and faults from definitions that hold regardless of missing data. | Policies with defaults and exceptions, and decisions that must be made *now* despite incomplete data. |

## The danger: "no obstacle detected" is not "no obstacle present"

Under the closed-world assumption, a naive rule

```prolog
path_clear :- \+ obstacle_ahead(_).          % UNSAFE
```

succeeds whenever the LiDAR publishes **nothing**. That happens when the path really is empty,
but also when the LiDAR is disconnected (scenario S06), or when it cannot see a toddler crawling
below its scan plane (S08). Prolog cannot tell "no reading" from "the reading says empty", because
both leave no fact to prove.

## How RoboMind avoids it

1. **Missing is explicit, not absent.** The simulator and the pipeline send
   `sensor_status(lidar, missing)` instead of silently leaving out the LiDAR facts (rule r2).
2. **Negation is guarded by sensor health** (rule r6):

   ```prolog
   path_verified_clear :- rid(r6), sensor_ok(lidar), sensor_ok(camera),
       \+ obstacle_ahead(_), \+ camera_person(_, true), \+ person_possible.
   ```

   `\+ obstacle_ahead(_)` is consulted only after both detectors have been proved to be *working*.
3. **Missing detectors lower the speed instead of raising it.** `perception_degraded` (r8, r9) is
   an *exception* to the nominal-speed default (r27) and forces creep speed (r30). A missing
   reading therefore makes the robot more cautious, never less.
4. **Missing information is reported.** `info_needed/1` (r50, r51) lists the readings needed for a
   confident decision, and the explanation shows them to the supervisor.
5. **Probabilistic evidence fills the gap.** When the LiDAR is missing, the Bayesian network sums
   out the unobserved node and still gives `P(person_in_path)` from the camera and the zone prior.
   Rule r7 (`person_possible`) acts on that posterior.
6. **OWL keeps the open world where it is safe.** Zone and fault classification (NarrowPassage,
   SafetyCriticalFault, ...) never depends on the *absence* of a fact. The ontology layer therefore
   never draws conclusions from missing perception. Likewise, a TransitZone is a statement about
   how a zone is *usually* used, not a statement that nobody is there now. A person seen in the
   hallway is believed, and the observation wins.

The evidence is scenario S06 (`scenarios/s06_lidar_dropout.yaml`) and the plunit tests
`missing_lidar_is_not_clear` and `clear_requires_working_sensors` in `rules/tests.pl`.
