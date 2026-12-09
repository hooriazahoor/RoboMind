"""Generate the report diagrams from one specification each:
  docs/diagrams/<name>.drawio  (editable in draw.io / diagrams.net)
  docs/diagrams/<name>.png and .svg  (rendered with matplotlib for the report)
"""

from __future__ import annotations

import html
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "diagrams"

COL = {"sim": "#e8eef7", "know": "#e6f2ea", "prob": "#fdf1df", "ctrl": "#f3e8fb", "plan": "#e3f1f1",
       "rule": "#fbe6e4", "out": "#eceff3", "ext": "#fff4c2", "human": "#ffffff"}

# Each diagram: size (w, h) in grid units, boxes {id: (x, y, w, h, label, colour)}, edges [(a, b, label)]
DIAGRAMS = {
    "architecture": {
        "size": (16, 11.5),
        "title": "RoboMind architecture: every layer feeds the advisory decision (one tick = 0.5 s)",
        "boxes": {
            "sim": (0.3, 9.6, 15.4, 1.3, "2-D home simulator (seeded, SYNTHETIC)\nresidents · pets · wet floor · blocked passage · stair no-go zone · LiDAR / camera / pet collar tag / battery / odometry with noise, misses, dropout", "sim"),
            "obs": (5.3, 8.2, 5.4, 0.9, "Observation (typed readings + explicit 'missing' status)", "out"),
            "onto": (0.3, 5.9, 3.0, 1.7, "① Ontology (OWL)\nProtégé + HermiT\n100 classes, 12 defined\n→ inferred zone / robot types", "know"),
            "kg": (3.5, 5.9, 3.0, 1.7, "② Knowledge graph\nrdflib + SPARQL\nzones, hazards, observations,\nmission log, decision log", "know"),
            "mdp": (6.7, 5.9, 2.6, 1.7, "Extension: MDP\nvalue iteration over\nKG zone classes + plan state\nP(complete w/o charging)\n→ charge-first advice", "ext"),
            "bn": (9.5, 5.9, 2.9, 1.7, "③ Bayesian network\npgmpy, 11 nodes\nvariable elimination\nP(person), P(pet), P(LiDAR fault)…", "prob"),
            "fz": (12.6, 5.9, 3.1, 1.7, "④ Fuzzy control\nscikit-fuzzy, 14 rules\ndistance · P(wet) · payload\n→ safe speed", "ctrl"),
            "plan": (0.3, 3.4, 3.0, 2.0, "⑤ PDDL planner\npyperplan A* + LM-cut\nbattery levels, 1 dock,\n1 carry slot, no-go zones", "plan"),
            "pl": (3.5, 3.4, 8.9, 2.0, "⑥ Prolog rule base (SWI-Prolog, 62 rules)\nfacts from ① ② ③ MDP ④ ⑤ + sensor status · defaults & exceptions\nguarded negation as failure · proof trees (why / how / why-not)\n→ action + speed mode", "rule"),
            "arb": (12.6, 1.5, 3.1, 1.9, "⑦ Arbiter\nsafety dominance\nspeed = min(fuzzy, ceiling)\n9 conflict types", "out"),
            "exp": (3.5, 1.5, 8.3, 1.3, "⑧ Explanation (also written to the KG decision log)\nrules + axioms + probabilities + fuzzy rules + plan + missing information", "out"),
            "sup": (3.5, 0.0, 12.2, 1.0, "Dashboard (FastAPI + React) → HUMAN SUPERVISOR decides · ADVISORY ONLY · no robot hardware interface", "human"),
        },
        "edges": [("sim", "obs", ""), ("obs", "onto", "battery, faults"), ("obs", "kg", "readings"), ("kg", "mdp", ""),
                  ("obs", "bn", "evidence"), ("obs", "fz", "distance, payload"), ("onto", "kg", "inferred types"),
                  ("kg", "pl", "zone classes, hazards"), ("mdp", "pl", "P(complete), mdp_policy"), ("bn", "pl", "prob/2"),
                  ("bn", "fz", "P(FloorWet)"), ("kg", "plan", "PDDL problem"), ("plan", "pl", "plan_status"),
                  ("pl", "arb", "action, mode, proofs"), ("fz", "arb", "fuzzy speed"), ("arb", "exp", ""), ("exp", "sup", "")],
    },
    "ontology": {
        "size": (16, 9),
        "title": "Ontology overview (main classes and object properties; ≡ = defined class inferred by HermiT)",
        "boxes": {
            "robot": (0.3, 6.8, 3.2, 1.6, "Robot\n└ MobileRobot └ DomesticServiceRobot\n≡ LowBatteryRobot\n≡ DegradedRobot ≡ PerceptionCapable", "know"),
            "sensor": (0.3, 3.9, 3.2, 1.4, "Sensor\nLiDAR · Camera · PetTagReceiver\nBatteryMonitor · WheelOdometry", "know"),
            "cap": (0.3, 1.2, 3.2, 1.4, "Capability\nObstacleDetection · PersonDetection\nPetDetection · Navigation · …", "know"),
            "act": (3.8, 1.2, 2.4, 1.4, "Actuator\n(Robot hasActuator)\nDriveMotor · Brake · Manipulator", "know"),
            "zone": (6.4, 6.8, 3.5, 1.6, "Zone (Environment)\nRoom · Passage · Doorway · Junction\n≡ NarrowPassage ≡ HazardousZone\n≡ ResidentActivityZone ≡ TransitZone", "know"),
            "obj": (11.6, 6.8, 4.1, 1.6, "HouseholdObject\nItem (Medicine, Laundry) · ChargingStation\n≡ HeavyLoadItem ≡ FragileItem\n≡ OperationalChargingStation", "know"),
            "haz": (6.4, 3.9, 3.5, 1.4, "Hazard\nWetFloor · BlockedPassage · DropOff\nPersonInPath · PetCrossing", "prob"),
            "fault": (4.2, 3.9, 1.9, 1.4, "Fault\n≡ SafetyCritical", "rule"),
            "rec": (6.4, 1.2, 3.5, 1.4, "RecoveryAction\nStop · SlowDown · Reroute · Wait\nRecharge · RequestAssistance · AbandonTask", "out"),
            "task": (11.6, 3.9, 4.1, 1.4, "Task · Mission\nFetchTask · PickTask · PlaceTask\nHandoverTask · ChargeTask · WaitTask", "plan"),
            "obs": (11.6, 1.2, 4.1, 1.4, "Observation · Decision · MissionLogEntry\nobservedBy → Sensor · aboutRobot → Robot\nsensorStatus (ok / missing) · recommends", "sim"),
        },
        "edges": [("robot", "sensor", "hasSensor"), ("sensor", "cap", "providesCapability"), ("robot", "zone", "currentZone"),
                  ("zone", "haz", "hasHazard"), ("haz", "rec", "mitigatedBy"), ("robot", "fault", "hasFault"),
                  ("fault", "cap", "disables"), ("fault", "rec", "recoveredBy"), ("robot", "task", "hasTask"),
                  ("task", "obj", "involvesItem"), ("obj", "zone", "locatedIn"),
                  ],
    },
    "arbiter": {
        "size": (16, 7.6),
        "title": "Decision arbitration: the more cautious layer always wins",
        "boxes": {
            "in": (0.3, 5.7, 3.4, 1.3, "Inputs of one tick\nProlog action + speed mode\nfuzzy speed · BN posteriors · plan", "out"),
            "veto": (4.3, 5.7, 3.6, 1.3, "1. Supervisor override?\naccepted only if no hard rule\nvetoes it (r48, r49, r57, r58)", "rule"),
            "act": (8.5, 5.7, 3.4, 1.3, "2. Action = highest-priority\nderivable action: abandon > stop >\nwait > recharge > reroute > slow > proceed", "rule"),
            "speed": (12.5, 5.7, 3.2, 1.3, "3. Speed = min(fuzzy, ceiling\nof most restrictive mode);\nstop / wait / abandon → 0", "ctrl"),
            "c1": (0.3, 2.7, 3.7, 1.9, "fuzzy vs rules\nfuzzy 0.80 > ceiling 0.5\n→ ceiling applied", "ctrl"),
            "c2": (4.3, 2.7, 3.7, 1.9, "BN vs camera rule / camera vs LiDAR\nP(person) low but camera sees one\n→ dangerous hypothesis kept,\nsupervisor confirmation (r52)", "prob"),
            "c3": (8.3, 2.7, 3.7, 1.9, "ontology vs observation\nperson seen in a TransitZone\n→ observation wins (open world:\nsite rule ≠ current fact)", "know"),
            "c4": (12.3, 2.7, 3.4, 1.9, "plan vs rules / plan vs MDP\nvalid plan but rules say stop,\nor P(complete) < 0.9 → plan\npaused / charge-first advised", "plan"),
            "out": (3.0, 0.3, 10.0, 1.2, "Decision record (steps 1-3 above): action · speed · every conflict with its resolution · information needed → explanation → supervisor", "human"),
        },
        "edges": [("in", "veto", ""), ("veto", "act", ""), ("act", "speed", ""),
                  ("c1", "out", ""), ("c2", "out", ""), ("c3", "out", ""), ("c4", "out", "")],
    },
}


def _center(b):
    x, y, w, h = b[:4]
    return x + w / 2, y + h / 2


def _anchor(b, toward):
    """Point on the border of box b in the direction of `toward`."""
    x, y, w, h = b[:4]
    cx, cy = _center(b)
    dx, dy = toward[0] - cx, toward[1] - cy
    if dx == 0 and dy == 0:
        return cx, cy
    sx = (w / 2) / abs(dx) if dx else float("inf")
    sy = (h / 2) / abs(dy) if dy else float("inf")
    s = min(sx, sy)
    return cx + dx * s, cy + dy * s


def render(name: str, spec: dict) -> None:
    W, H = spec["size"]
    fig, ax = plt.subplots(figsize=(W * 0.85, H * 0.85))
    ax.set_xlim(0, W); ax.set_ylim(-0.2, H); ax.axis("off")
    boxes = spec["boxes"]
    for a, b, label in spec["edges"]:
        pa, pb = _anchor(boxes[a], _center(boxes[b])), _anchor(boxes[b], _center(boxes[a]))
        ax.add_patch(FancyArrowPatch(pa, pb, arrowstyle="-|>", mutation_scale=12, color="#4a5260", lw=1.1,
                                     shrinkA=2, shrinkB=2, zorder=1))
        if label:
            ax.text((pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2, label, fontsize=7, color="#33404f", ha="center",
                    va="center", zorder=3, bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.9))
    for bid, (x, y, w, h, label, col) in boxes.items():
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.12", fc=COL[col],
                                    ec="#c8312b" if bid == "sup" else "#5d6676", lw=2 if bid == "sup" else 1, zorder=2))
        lines = label.split("\n")
        lh = 0.25  # line height in diagram units
        for i, line in enumerate(lines):
            ax.text(x + w / 2, y + h / 2 + ((len(lines) - 1) / 2 - i) * lh, line, ha="center", va="center",
                    fontsize=8, zorder=4, fontweight="bold" if i == 0 else "normal", color="#1d2330")
    ax.set_title(spec["title"], fontsize=11, loc="left")
    fig.tight_layout()
    for ext in ("png", "svg"):
        fig.savefig(OUT / f"{name}.{ext}", dpi=150)
    plt.close(fig)


def drawio(name: str, spec: dict) -> None:
    """Write an mxGraph (draw.io) file with the same boxes and edges, editable by the team."""
    W, H = spec["size"]
    S = 60  # px per unit
    cells = ['<mxCell id="0"/>', '<mxCell id="1" parent="0"/>']
    for bid, (x, y, w, h, label, col) in spec["boxes"].items():
        val = html.escape(label).replace("\n", "&#xa;")
        style = (f"rounded=1;whiteSpace=wrap;html=0;fillColor={COL[col]};strokeColor="
                 f"{'#c8312b' if bid == 'sup' else '#5d6676'};fontSize=11;")
        cells.append(f'<mxCell id="{bid}" value="{val}" style="{style}" vertex="1" parent="1">'
                     f'<mxGeometry x="{x * S:.0f}" y="{(H - y - h) * S:.0f}" width="{w * S:.0f}" height="{h * S:.0f}" as="geometry"/></mxCell>')
    for i, (a, b, label) in enumerate(spec["edges"]):
        cells.append(f'<mxCell id="e{i}" value="{html.escape(label)}" style="endArrow=block;html=0;fontSize=9;" '
                     f'edge="1" parent="1" source="{a}" target="{b}"><mxGeometry relative="1" as="geometry"/></mxCell>')
    xml = (f'<mxfile host="RoboMind"><diagram name="{name}"><mxGraphModel dx="1200" dy="800" grid="1" '
           f'gridSize="10" pageWidth="{W * S:.0f}" pageHeight="{H * S:.0f}"><root>' + "".join(cells) +
           "</root></mxGraphModel></diagram></mxfile>")
    (OUT / f"{name}.drawio").write_text(xml, encoding="utf-8")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    only = sys.argv[1:]
    for name, spec in DIAGRAMS.items():
        if only and name not in only:
            continue
        render(name, spec)
        drawio(name, spec)
        print("wrote", name)


if __name__ == "__main__":
    main()
