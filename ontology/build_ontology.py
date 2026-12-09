"""Build the RoboMind OWL ontology (TBox + base ABox) and save it as ontology/robomind.owl.

The saved RDF/XML file opens directly in Protégé (File > Open), where it can be inspected,
edited and classified with HermiT (Reasoner > HermiT > Start reasoner).

Modelling notes
---------------
* The model is the team's own; its top-level split (agents, robot parts, environment,
  capabilities) is inspired by IEEE 1872-2015 CORA, which is cited but not imported.
* Defined classes (owl:equivalentClass) are what let the reasoner *infer* classifications that
  were never asserted: NarrowAisle, HazardousZone, PedestrianSharedZone, VehicleOnlyZone,
  LowBatteryRobot, DegradedRobot, PerceptionCapableRobot, HeavyLoadItem, FragileItem,
  SafetyCriticalFault, OperationalChargingStation.

Usage:  python ontology/build_ontology.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import yaml  # noqa: E402
from owlready2 import (  # noqa: E402
    AllDisjoint, ConstrainedDatatype, DataProperty, FunctionalProperty, ObjectProperty,
    PropertyChain, SymmetricProperty, Thing, TransitiveProperty, get_ontology, locstr,
)
from owlready2 import default_world  # noqa: E402

from robomind import config  # noqa: E402

IRI = "http://robomind.local/onto#"
OWL_PATH = config.ONTOLOGY_DIR / "robomind.owl"


def build(world=None):
    world = world or default_world
    onto = world.get_ontology(IRI)
    with onto:
        # =========================================================== TBox: classes
        class Agent(Thing): comment = [locstr("Anything that acts in the warehouse.", "en")]
        class Robot(Agent): pass
        class MobileRobot(Robot): pass
        class WarehouseAMR(MobileRobot):
            comment = [locstr("Autonomous mobile robot moving totes and boxes between zones.", "en")]
        class Human(Agent): pass
        class Worker(Human): pass
        class Picker(Worker): pass
        class Supervisor(Human):
            comment = [locstr("Human who receives RoboMind's advisory decisions and may override them.", "en")]
        class Vehicle(Agent): pass
        class Forklift(Vehicle): pass
        AllDisjoint([Robot, Human, Vehicle])

        class Component(Thing): pass
        class Sensor(Component): pass
        class LiDAR(Sensor): pass
        class Camera(Sensor): pass
        class UWBReceiver(Sensor): comment = [locstr("Receives forklift beacon positions and intended routes.", "en")]
        class BatteryMonitor(Sensor): pass
        class WheelOdometry(Sensor): pass
        class Actuator(Component): pass
        class DriveMotor(Actuator): pass
        class Brake(Actuator): pass
        class LiftUnit(Actuator): pass
        AllDisjoint([Sensor, Actuator])
        AllDisjoint([LiDAR, Camera, UWBReceiver, BatteryMonitor, WheelOdometry])

        class Capability(Thing): pass
        class ObstacleDetection(Capability): pass
        class PersonDetection(Capability): pass
        class VehicleDetection(Capability): pass
        class EnergySensing(Capability): pass
        class Navigation(Capability): pass
        class LoadHandling(Capability): pass

        class Environment(Thing): pass
        class Warehouse(Environment): pass
        class Zone(Environment): pass
        class Aisle(Zone): pass
        class Corridor(Zone): pass
        class Intersection(Zone): pass
        class ChargingZone(Zone): pass
        class PedestrianWalkway(Zone): pass
        class HandoverStation(Zone): pass
        AllDisjoint([Aisle, Corridor, Intersection, ChargingZone, PedestrianWalkway, HandoverStation])

        class WarehouseObject(Thing): pass
        class Item(WarehouseObject): pass
        class Tote(Item): pass
        class Box(Item): pass
        class Shelf(WarehouseObject): pass
        class ChargingStation(WarehouseObject): pass

        class Task(Thing): pass
        class TransportTask(Task): pass
        class PickTask(Task): pass
        class PlaceTask(Task): pass
        class HandoverTask(Task): pass
        class ChargeTask(Task): pass
        class WaitTask(Task): pass

        class Hazard(Thing): pass
        class WetFloor(Hazard): pass
        class BlockedAisle(Hazard): pass
        class ForkliftTraffic(Hazard): pass
        class PersonInPath(Hazard): pass

        class Fault(Thing): pass
        class SensorFault(Fault): pass
        class LidarFault(SensorFault): pass
        class CameraFault(SensorFault): pass
        class BeaconFault(SensorFault): pass
        class LocalisationFault(Fault): pass
        class BatteryFault(Fault): pass
        class TractionFault(Fault): comment = [locstr("Wheel slip / loss of traction.", "en")]

        class RecoveryAction(Thing): pass
        class Stop(RecoveryAction): pass
        class SlowDown(RecoveryAction): pass
        class Reroute(RecoveryAction): pass
        class Recharge(RecoveryAction): pass
        class Wait(RecoveryAction): pass
        class RequestAssistance(RecoveryAction): pass
        class AbandonTask(RecoveryAction): pass
        AllDisjoint([Stop, SlowDown, Reroute, Recharge, Wait, RequestAssistance, AbandonTask])

        class Observation(Thing): comment = [locstr("A time-stamped sensor reading (knowledge graph).", "en")]
        class Decision(Thing): comment = [locstr("An advisory decision produced by RoboMind (mission log).", "en")]
        class Mission(Thing): pass
        class MissionLogEntry(Thing): comment = [locstr("An event in a mission log (arrived, pick, hand-over...).", "en")]

        # =========================================================== TBox: properties
        class hasSensor(Robot >> Sensor, ObjectProperty): pass
        class isSensorOf(ObjectProperty): inverse_property = hasSensor
        class hasActuator(Robot >> Actuator, ObjectProperty): pass
        class providesCapability(Component >> Capability, ObjectProperty): pass
        class hasCapability(Robot >> Capability, ObjectProperty): pass
        hasCapability.property_chain.append(PropertyChain([hasSensor, providesCapability]))
        class disables(Fault >> Capability, ObjectProperty): pass
        class hasFault(Robot >> Fault, ObjectProperty): pass
        class recoveredBy(Fault >> RecoveryAction, ObjectProperty): pass
        class mitigatedBy(Hazard >> RecoveryAction, ObjectProperty): pass
        class hasHazard(Zone >> Hazard, ObjectProperty): pass
        class connectedTo(Zone >> Zone, ObjectProperty, SymmetricProperty): pass
        class partOf(ObjectProperty, TransitiveProperty): pass
        class locatedIn(ObjectProperty): pass
        locatedIn.property_chain.append(PropertyChain([locatedIn, partOf]))
        class currentZone(Robot >> Zone, ObjectProperty, FunctionalProperty): pass
        class hasTask(Mission >> Task, ObjectProperty): pass
        class involvesItem(Task >> Item, ObjectProperty): pass
        class targetZone(Task >> Zone, ObjectProperty): pass
        class observedBy(Observation >> Sensor, ObjectProperty): pass
        class observedIn(Observation >> Zone, ObjectProperty): pass
        class aboutRobot(ObjectProperty): pass
        class recommends(Decision >> RecoveryAction, ObjectProperty): pass
        class inMission(ObjectProperty): pass
        class sensorStatus(DataProperty): range = [str]
        class eventType(DataProperty): range = [str]
        class inScenario(DataProperty): range = [str]

        class hasWidth(Zone >> float, DataProperty, FunctionalProperty): pass
        class allowsPedestrians(Zone >> bool, DataProperty, FunctionalProperty): pass
        class batteryLevel(Robot >> float, DataProperty, FunctionalProperty): pass
        class maxSpeed(Robot >> float, DataProperty, FunctionalProperty): pass
        class massKg(Item >> float, DataProperty, FunctionalProperty): pass
        class isFragile(Item >> bool, DataProperty, FunctionalProperty): pass
        class isOperational(ChargingStation >> bool, DataProperty, FunctionalProperty): pass
        class atTick(DataProperty, FunctionalProperty): range = [int]
        class readingValue(DataProperty): pass
        class confidence(DataProperty): range = [float]
        class actionName(DataProperty): range = [str]
        class justification(DataProperty): range = [str]

        # =========================================================== TBox: restrictions
        LiDAR.is_a.append(providesCapability.some(ObstacleDetection))
        Camera.is_a.append(providesCapability.some(PersonDetection))
        UWBReceiver.is_a.append(providesCapability.some(VehicleDetection))
        BatteryMonitor.is_a.append(providesCapability.some(EnergySensing))
        WarehouseAMR.is_a.append(hasSensor.some(LiDAR))
        WarehouseAMR.is_a.append(hasActuator.some(Brake))
        LidarFault.is_a.append(disables.some(ObstacleDetection))
        CameraFault.is_a.append(disables.some(PersonDetection))
        BeaconFault.is_a.append(disables.some(VehicleDetection))
        BatteryFault.is_a.append(disables.some(EnergySensing))
        Zone.is_a.append(partOf.some(Warehouse))

        # =========================================================== TBox: defined classes
        class NarrowAisle(Aisle):
            equivalent_to = [Aisle & hasWidth.some(ConstrainedDatatype(float, max_exclusive=1.5))]
            comment = [locstr("Aisle narrower than 1.5 m: a robot cannot pass a person (assumption A9).", "en")]
        class HazardousZone(Zone):
            equivalent_to = [Zone & hasHazard.some(Hazard)]
        class PedestrianSharedZone(Zone):
            equivalent_to = [Zone & allowsPedestrians.value(True)]
        class VehicleOnlyZone(Zone):
            equivalent_to = [Zone & allowsPedestrians.value(False)]
        class LowBatteryRobot(Robot):
            equivalent_to = [Robot & batteryLevel.some(ConstrainedDatatype(float, max_exclusive=20.0))]
            comment = [locstr("Battery below the 20 % reserve (assumption A7).", "en")]
        class DegradedRobot(Robot):
            equivalent_to = [Robot & hasFault.some(Fault)]
        class PerceptionCapableRobot(Robot):
            equivalent_to = [Robot & hasSensor.some(LiDAR) & hasSensor.some(Camera)]
        class HeavyLoadItem(Item):
            equivalent_to = [Item & massKg.some(ConstrainedDatatype(float, min_inclusive=70.0))]
            comment = [locstr("Payload of 70 kg or more (assumption A6).", "en")]
        class FragileItem(Item):
            equivalent_to = [Item & isFragile.value(True)]
        class SafetyCriticalFault(Fault):
            equivalent_to = [Fault & disables.some(ObstacleDetection | PersonDetection)]
            comment = [locstr("A fault that blinds the robot to obstacles or people.", "en")]
        class OperationalChargingStation(ChargingStation):
            equivalent_to = [ChargingStation & isOperational.value(True)]
        AllDisjoint([PedestrianSharedZone, VehicleOnlyZone])

        # =========================================================== base ABox
        # Recovery-action individuals, linked to faults/hazards by hasValue restrictions, so the
        # reasoner infers e.g. "lidar_fault_1 recoveredBy act_stop" for every LidarFault.
        acts = {n: c(f"act_{n}") for n, c in [
            ("stop", Stop), ("slow_down", SlowDown), ("reroute", Reroute), ("recharge", Recharge),
            ("wait", Wait), ("request_assistance", RequestAssistance), ("abandon", AbandonTask)]}
        for a in acts.values():
            a.actionName = [a.name.removeprefix("act_")]
        LidarFault.is_a += [recoveredBy.value(acts["slow_down"]), recoveredBy.value(acts["request_assistance"])]
        CameraFault.is_a += [recoveredBy.value(acts["slow_down"]), recoveredBy.value(acts["request_assistance"])]
        BatteryFault.is_a.append(recoveredBy.value(acts["request_assistance"]))
        TractionFault.is_a.append(recoveredBy.value(acts["slow_down"]))
        WetFloor.is_a.append(mitigatedBy.value(acts["slow_down"]))
        BlockedAisle.is_a.append(mitigatedBy.value(acts["reroute"]))
        ForkliftTraffic.is_a.append(mitigatedBy.value(acts["wait"]))
        PersonInPath.is_a.append(mitigatedBy.value(acts["stop"]))

        caps = {"obstacle": ObstacleDetection("cap_obstacle_detection"),
                "person": PersonDetection("cap_person_detection"),
                "vehicle": VehicleDetection("cap_vehicle_detection"),
                "energy": EnergySensing("cap_energy_sensing")}
        LiDAR.is_a.append(providesCapability.value(caps["obstacle"]))
        Camera.is_a.append(providesCapability.value(caps["person"]))
        UWBReceiver.is_a.append(providesCapability.value(caps["vehicle"]))
        BatteryMonitor.is_a.append(providesCapability.value(caps["energy"]))

        spec = yaml.safe_load(open(config.CONFIG_DIR / "warehouse.yaml", encoding="utf-8"))
        settings = config.load_settings()
        wh = Warehouse("warehouse_1")
        kinds = {"Aisle": Aisle, "Corridor": Corridor, "Intersection": Intersection,
                 "ChargingZone": ChargingZone, "PedestrianWalkway": PedestrianWalkway,
                 "HandoverStation": HandoverStation}
        zones = {}
        for zid, z in spec["zones"].items():
            ind = kinds[z["kind"]](zid)  # asserted ONLY as its kind; Narrow/Shared/VehicleOnly are inferred
            ind.hasWidth = float(z["width_m"])
            ind.allowsPedestrians = bool(z["allows_pedestrians"])
            ind.partOf = [wh]
            zones[zid] = ind

        from robomind.sim.world import Warehouse as Grid
        adjacency = Grid().adjacency()
        for a, ns in adjacency.items():
            for b in ns:
                if a < b:  # assert each link once; symmetry gives the reverse direction
                    zones[a].connectedTo.append(zones[b])

        amr = WarehouseAMR(settings["robot"]["id"])
        amr.maxSpeed = float(settings["robot"]["max_speed_mps"])
        amr.hasSensor = [LiDAR("lidar_1"), Camera("camera_1"), UWBReceiver("uwb_1"),
                         BatteryMonitor("bms_1"), WheelOdometry("odometry_1")]
        amr.hasActuator = [DriveMotor("drive_1"), Brake("brake_1"), LiftUnit("lift_1")]

        charger = ChargingStation("charger_1")
        charger.locatedIn = [zones[spec["charger"]["zone"]]]
        for iid, it in spec["items"].items():
            cls = Box if it["mass_kg"] >= 50 else Tote
            item = cls(iid)
            item.massKg = float(it["mass_kg"])
            item.isFragile = bool(it["fragile"])
            item.locatedIn = [zones[it["zone"]]]
        for wid, w in spec["workers"].items():
            worker = Worker(wid)
            worker.locatedIn = [zones[w["zone"]]]
        Supervisor("supervisor_1")
    return onto


def main() -> None:
    onto = build()
    onto.save(file=str(OWL_PATH), format="rdfxml")
    n_classes = len(list(onto.classes()))
    print(f"saved {OWL_PATH.relative_to(config.ROOT)}: {n_classes} classes, "
          f"{len(list(onto.object_properties()))} object properties, "
          f"{len(list(onto.data_properties()))} data properties, "
          f"{len(list(onto.individuals()))} individuals")


if __name__ == "__main__":
    main()
