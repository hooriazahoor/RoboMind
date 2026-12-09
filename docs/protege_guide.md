# Showing the ontology and the reasoner in Protégé (requirement A1 / C1)

The assignment asks for the ontology to be built and checked in **Protégé with HermiT or Pellet**, and
for the report to **show the reasoner output**. RoboMind runs HermiT from Python too (owlready2 →
`ontology/reasoner_output/`), but the team should also capture screenshots in Protégé itself. This
guide gives the exact clicks. Each team member should be able to repeat this in the viva.

Protégé 5.6.9 is in `tools/Protege-5.6.9/` with its own Java runtime, and HermiT is bundled.

## 1. Open the ontology

1. Run `tools\Protege-5.6.9\Protege.exe`.
2. **File → Open…** → `ontology/robomind.owl` (the base TBox + static ABox), or
   `ontology/reasoner_output/robomind_inferred.owl` to include the showcase situation: battery 19 %,
   wet floor in HALL_W, junction J1 blocked, LiDAR fault.
3. **Window → Tabs → Entities**. The class tree should show the 100 classes under `owl:Thing`
   (Robot, Sensor, Actuator, Capability, Zone, HouseholdObject, Task, Hazard, Fault, RecoveryAction,
   Observation, …).

**Screenshot 1 — class hierarchy (asserted).** Expand Zone, Robot and Fault.

## 2. Run HermiT

1. **Reasoner → HermiT 1.4.x**, then **Reasoner → Start reasoner** (Ctrl+R).
2. Protégé reports no inconsistency. If the ontology were inconsistent, `owl:Nothing` would gain
   members and the class tree would turn red.

**Screenshot 2 — inferred hierarchy.** In the Classes tab, switch the view from *Asserted* to
*Inferred*. `LidarFault` and `CameraFault` now appear under **SafetyCriticalFault**. That is an
inferred subsumption: it follows from `SafetyCriticalFault ≡ Fault ⊓ ∃disables.(ObstacleDetection ⊔ PersonDetection)`
and the `disables` restrictions on the two fault classes. `NoGoZone` likewise appears under
**HazardousZone**, because `NoGoZone ≡ Zone ⊓ ∃hasHazard.DropOff` and `DropOff ⊑ Hazard`.

**Screenshot 3 — inferred individual types.** Open the **Individuals by class** tab and select:

| Individual | Asserted type | Inferred by HermiT (shown with a yellow background) |
|---|---|---|
| `D_BATH` | Doorway | **NarrowPassage**, TransitZone |
| `KITCHEN` | Kitchen | **ResidentActivityZone** |
| `STAIRS` | StairLanding | **NoGoZone**, **HazardousZone**, TransitZone |
| `HALL_W` | Hallway | **HazardousZone**, TransitZone (inferred file: wet floor) |
| `dsr1` | DomesticServiceRobot | **LowBatteryRobot**, **DegradedRobot**, PerceptionCapableRobot (inferred file) |
| `laundry_basket` | LaundryContainer | **HeavyLoadItem** (6 kg) |
| `mug_tea` | Drinkware | **FragileItem** |
| `charger_1` | ChargingStation | **OperationalChargingStation** |

Use the **“?” (Explain)** button next to an inferred type to show the justification. For `D_BATH`
it is `D_BATH : Doorway`, `D_BATH hasWidth 0.8`, `NarrowPassage ≡ Zone ⊓ ∃hasWidth.float[< 1.2]`.

**Screenshot 4 — explanation of one inference (report Q2).** The explanation dialog for
`D_BATH : NarrowPassage`.

## 3. Show that the reasoner really checks consistency

1. Create an individual `test_bot` with types **Robot** and **Human**. `Robot` and `Human` are
   declared disjoint.
2. Start the reasoner. Protégé reports the ontology **inconsistent**, and the explanation names the
   disjointness axiom.

**Screenshot 5 — inconsistency detected.** Then delete `test_bot`. **Do not save** the change.
The same check is automated in `robomind.ontology.reasoner.check_inconsistency_detection()`, and its
result is in `ontology/reasoner_output/inconsistency_demo.txt`.

## 4. Optional: SPARQL in Protégé

**Window → Tabs → SPARQL Query** lets you paste any query from `knowledge_graph/queries/`. Queries
that use runtime observations (CQ5, CQ8, CQ9) need the KG snapshot
(`knowledge_graph/kg_snapshot.ttl`), so run them with `python scripts/run_competency_queries.py`.

## Where to put the screenshots

Save them as `docs/screenshots/protege_1_hierarchy.png` … `protege_5_inconsistent.png`. The report
(`docs/report/RoboMind_report.md`, section Q2 / C1) references them, and they are the team's
**manual evidence**. They cannot be generated automatically, because Protégé is a desktop GUI.
