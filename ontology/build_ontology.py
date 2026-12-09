"""Build the RoboMind OWL ontology (TBox + base ABox) and save it as ontology/robomind.owl.

The saved RDF/XML file opens directly in Protégé (File > Open), where it can be inspected,
edited and classified with HermiT (Reasoner > HermiT > Start reasoner).

Modelling notes
---------------
* The model is the team's own; its top-level split (agents, robot parts, environment,
  capabilities) is inspired by IEEE 1872-2015 CORA, which is cited but not imported.
* Domain: a domestic service robot in a single-storey home (rooms, passages, residents, pets,
  household objects, a stair landing).
* Defined classes (owl:equivalentClass) are what let the reasoner *infer* classifications that
  were never asserted: NarrowPassage, HazardousZone, NoGoZone, ResidentActivityZone, TransitZone,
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
    PropertyChain, SymmetricProperty, Thing, TransitiveProperty, locstr,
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
        class Agent(Thing): comment = [locstr("Anything that acts in the home.", "en")]
        class Robot(Agent): pass
        class MobileRobot(Robot): pass
        class ServiceRobot(MobileRobot): pass
        class DomesticServiceRobot(ServiceRobot):
            comment = [locstr("Mobile servant robot that fetches and carries household objects for residents.", "en")]
        class Human(Agent): pass
        class Resident(Human): pass
        class Child(Resident): comment = [locstr("A resident who may be below the LiDAR scan plane (crawling).", "en")]
        class OlderAdult(Resident): pass
        class Supervisor(Human):
            comment = [locstr("Resident or remote caregiver who receives RoboMind's advisory decisions and may override them.", "en")]
        class Animal(Agent): pass
        class Pet(Animal): pass
        class Dog(Pet): pass
        class Cat(Pet): pass
        AllDisjoint([Robot, Human, Animal])

        class Component(Thing): pass
        class Sensor(Component): pass
        class LiDAR(Sensor): pass
        class Camera(Sensor): pass
        class PetTagReceiver(Sensor): comment = [locstr("Receives pet collar-tag (BLE) positions and headings from the home hub.", "en")]
        class BatteryMonitor(Sensor): pass
        class WheelOdometry(Sensor): pass
        class Actuator(Component): pass
        class DriveMotor(Actuator): pass
        class Brake(Actuator): pass
        class Manipulator(Actuator): comment = [locstr("Arm and gripper used to pick, place and hand over objects.", "en")]
        AllDisjoint([Sensor, Actuator])
        AllDisjoint([LiDAR, Camera, PetTagReceiver, BatteryMonitor, WheelOdometry])

        class Capability(Thing): pass
        class ObstacleDetection(Capability): pass
        class PersonDetection(Capability): pass
        class PetDetection(Capability): pass
        class EnergySensing(Capability): pass
        class Navigation(Capability): pass
        class ObjectHandling(Capability): pass

        class Environment(Thing): pass
        class Home(Environment): pass
        class Zone(Environment): pass
        class Room(Zone): pass
        class Kitchen(Room): pass
        class LivingRoom(Room): pass
        class Bedroom(Room): pass
        class Bathroom(Room): pass
        class UtilityRoom(Room): pass
        class Passage(Zone): pass
        class Hallway(Passage): pass
        class Junction(Passage): pass
        class Doorway(Passage): pass
        class ChargingZone(Zone): pass
        class StairLanding(Zone): pass
        AllDisjoint([Room, Passage, ChargingZone, StairLanding])
        AllDisjoint([Kitchen, LivingRoom, Bedroom, Bathroom, UtilityRoom])
        AllDisjoint([Hallway, Junction, Doorway])

        class HouseholdObject(Thing): pass
        class Item(HouseholdObject): pass
        class Drinkware(Item): pass
        class MedicineContainer(Item): pass
        class LaundryContainer(Item): pass
        class Furniture(HouseholdObject): pass
        class ChargingStation(HouseholdObject): pass

        class Task(Thing): pass
        class FetchTask(Task): pass
        class PickTask(Task): pass
        class PlaceTask(Task): pass
        class HandoverTask(Task): pass
        class ChargeTask(Task): pass
        class WaitTask(Task): pass

        class Hazard(Thing): pass
        class WetFloor(Hazard): pass
        class BlockedPassage(Hazard): pass
        class PetCrossing(Hazard): pass
        class PersonInPath(Hazard): pass
        class DropOff(Hazard): comment = [locstr("A fall hazard such as the top of a staircase.", "en")]

        class Fault(Thing): pass
        class SensorFault(Fault): pass
        class LidarFault(SensorFault): pass
        class CameraFault(SensorFault): pass
        class PetTagFault(SensorFault): pass
        class LocalisationFault(Fault): pass
        class BatteryFault(Fault): pass
        class TractionFault(Fault): comment = [locstr("Wheel slip / loss of traction.", "en")]

        class RecoveryAction(Thing): pass
        class Stop(RecoveryAction): pass
        class SlowDown(RecoveryAction): pass
        class Reroute(RecoveryAction): pass
        class KeepOut(RecoveryAction): comment = [locstr("Never enter the zone.", "en")]
        class Recharge(RecoveryAction): pass
        class Wait(RecoveryAction): pass
        class RequestAssistance(RecoveryAction): pass
        class AbandonTask(RecoveryAction): pass
        AllDisjoint([Stop, SlowDown, Reroute, KeepOut, Recharge, Wait, RequestAssistance, AbandonTask])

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
        class recipient(Task >> Resident, ObjectProperty): pass
        class observedBy(Observation >> Sensor, ObjectProperty): pass
        class observedIn(Observation >> Zone, ObjectProperty): pass
        class aboutRobot(ObjectProperty): pass
        class recommends(Decision >> RecoveryAction, ObjectProperty): pass
        class inMission(ObjectProperty): pass
        class sensorStatus(DataProperty): range = [str]
        class eventType(DataProperty): range = [str]
        class inScenario(DataProperty): range = [str]

        class hasWidth(Zone >> float, DataProperty, FunctionalProperty): pass
        class residentActivity(Zone >> bool, DataProperty, FunctionalProperty): pass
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
        PetTagReceiver.is_a.append(providesCapability.some(PetDetection))
        BatteryMonitor.is_a.append(providesCapability.some(EnergySensing))
        Manipulator.is_a.append(providesCapability.some(ObjectHandling))
        DomesticServiceRobot.is_a.append(hasSensor.some(LiDAR))
        DomesticServiceRobot.is_a.append(hasActuator.some(Brake))
        DomesticServiceRobot.is_a.append(hasActuator.some(Manipulator))
        LidarFault.is_a.append(disables.some(ObstacleDetection))
        CameraFault.is_a.append(disables.some(PersonDetection))
        PetTagFault.is_a.append(disables.some(PetDetection))
        BatteryFault.is_a.append(disables.some(EnergySensing))
        Zone.is_a.append(partOf.some(Home))

        # =========================================================== TBox: defined classes
        class NarrowPassage(Zone):
            equivalent_to = [Zone & hasWidth.some(ConstrainedDatatype(float, max_exclusive=1.2))]
            comment = [locstr("Zone narrower than 1.2 m: the robot cannot pass a person (assumption A9).", "en")]
        class HazardousZone(Zone):
            equivalent_to = [Zone & hasHazard.some(Hazard)]
        class NoGoZone(Zone):
            equivalent_to = [Zone & hasHazard.some(DropOff)]
            comment = [locstr("Zone with a fall hazard; the robot never enters it (assumption A10).", "en")]
        class ResidentActivityZone(Zone):
            equivalent_to = [Zone & residentActivity.value(True)]
            comment = [locstr("Zone where residents usually spend time (household profile, assumption A1).", "en")]
        class TransitZone(Zone):
            equivalent_to = [Zone & residentActivity.value(False)]
            comment = [locstr("Zone residents pass through but are not expected to stay in.", "en")]
        class LowBatteryRobot(Robot):
            equivalent_to = [Robot & batteryLevel.some(ConstrainedDatatype(float, max_exclusive=20.0))]
            comment = [locstr("Battery below the 20 % reserve (assumption A7).", "en")]
        class DegradedRobot(Robot):
            equivalent_to = [Robot & hasFault.some(Fault)]
        class PerceptionCapableRobot(Robot):
            equivalent_to = [Robot & hasSensor.some(LiDAR) & hasSensor.some(Camera)]
        class HeavyLoadItem(Item):
            equivalent_to = [Item & massKg.some(ConstrainedDatatype(float, min_inclusive=5.0))]
            comment = [locstr("Payload of 5 kg or more (assumption A6).", "en")]
        class FragileItem(Item):
            equivalent_to = [Item & isFragile.value(True)]
        class SafetyCriticalFault(Fault):
            equivalent_to = [Fault & disables.some(ObstacleDetection | PersonDetection)]
            comment = [locstr("A fault that blinds the robot to obstacles or people.", "en")]
        class OperationalChargingStation(ChargingStation):
            equivalent_to = [ChargingStation & isOperational.value(True)]
        AllDisjoint([ResidentActivityZone, TransitZone])

        # =========================================================== base ABox
        # Recovery-action individuals, linked to faults/hazards by hasValue restrictions, so the
        # reasoner infers e.g. "lidar_fault_1 recoveredBy act_slow_down" for every LidarFault.
        acts = {n: c(f"act_{n}") for n, c in [
            ("stop", Stop), ("slow_down", SlowDown), ("reroute", Reroute), ("keep_out", KeepOut),
            ("recharge", Recharge), ("wait", Wait), ("request_assistance", RequestAssistance),
            ("abandon", AbandonTask)]}
        for a in acts.values():
            a.actionName = [a.name.removeprefix("act_")]
        LidarFault.is_a += [recoveredBy.value(acts["slow_down"]), recoveredBy.value(acts["request_assistance"])]
        CameraFault.is_a += [recoveredBy.value(acts["slow_down"]), recoveredBy.value(acts["request_assistance"])]
        PetTagFault.is_a.append(recoveredBy.value(acts["slow_down"]))
        BatteryFault.is_a.append(recoveredBy.value(acts["request_assistance"]))
        TractionFault.is_a.append(recoveredBy.value(acts["slow_down"]))
        WetFloor.is_a.append(mitigatedBy.value(acts["slow_down"]))
        BlockedPassage.is_a.append(mitigatedBy.value(acts["reroute"]))
        PetCrossing.is_a.append(mitigatedBy.value(acts["wait"]))
        PersonInPath.is_a.append(mitigatedBy.value(acts["stop"]))
        DropOff.is_a.append(mitigatedBy.value(acts["keep_out"]))

        caps = {"obstacle": ObstacleDetection("cap_obstacle_detection"),
                "person": PersonDetection("cap_person_detection"),
                "pet": PetDetection("cap_pet_detection"),
                "energy": EnergySensing("cap_energy_sensing"),
                "handling": ObjectHandling("cap_object_handling")}
        LiDAR.is_a.append(providesCapability.value(caps["obstacle"]))
        Camera.is_a.append(providesCapability.value(caps["person"]))
        PetTagReceiver.is_a.append(providesCapability.value(caps["pet"]))
        BatteryMonitor.is_a.append(providesCapability.value(caps["energy"]))
        Manipulator.is_a.append(providesCapability.value(caps["handling"]))

        spec = yaml.safe_load(open(config.CONFIG_DIR / "home.yaml", encoding="utf-8"))
        settings = config.load_settings()
        home = Home("home_1")
        kinds = {"Kitchen": Kitchen, "LivingRoom": LivingRoom, "Bedroom": Bedroom, "Bathroom": Bathroom,
                 "UtilityRoom": UtilityRoom, "Hallway": Hallway, "Junction": Junction, "Doorway": Doorway,
                 "ChargingZone": ChargingZone, "StairLanding": StairLanding}
        zones = {}
        for zid, z in spec["zones"].items():
            # asserted ONLY as its kind; Narrow/Activity/Transit/Hazardous/NoGo are inferred
            ind = kinds[z["kind"]](zid)
            ind.hasWidth = float(z["width_m"])
            ind.residentActivity = bool(z["resident_activity"])
            ind.partOf = [home]
            zones[zid] = ind
        for k, h in enumerate(spec.get("static_hazards", [])):
            hz = onto[h["type"]](f"static_{h['type'].lower()}_{h['zone'].lower()}")
            zones[h["zone"]].hasHazard.append(hz)

        from robomind.sim.world import Home as Grid
        adjacency = Grid().adjacency()
        for a, ns in adjacency.items():
            for b in ns:
                if a < b:  # assert each link once; symmetry gives the reverse direction
                    zones[a].connectedTo.append(zones[b])

        robot = DomesticServiceRobot(settings["robot"]["id"])
        robot.maxSpeed = float(settings["robot"]["max_speed_mps"])
        robot.hasSensor = [LiDAR("lidar_1"), Camera("camera_1"), PetTagReceiver("pet_tag_1"),
                           BatteryMonitor("bms_1"), WheelOdometry("odometry_1")]
        robot.hasActuator = [DriveMotor("drive_1"), Brake("brake_1"), Manipulator("arm_1")]

        charger = ChargingStation("charger_1")
        charger.locatedIn = [zones[spec["charger"]["zone"]]]
        item_class = {"mug_tea": Drinkware, "medicine_box": MedicineContainer, "laundry_basket": LaundryContainer}
        for iid, it in spec["items"].items():
            item = item_class.get(iid, Item)(iid)
            item.massKg = float(it["mass_kg"])
            item.isFragile = bool(it["fragile"])
            item.locatedIn = [zones[it["zone"]]]
        for rid_, r in spec["residents"].items():
            res = OlderAdult(rid_)
            res.locatedIn = [zones[r["zone"]]]
        Dog("dog_rex")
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
