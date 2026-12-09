"""Explanation builder: every decision names the rule, axiom, probability and fuzzy rule behind it."""

from __future__ import annotations

from robomind import config

# Defined-class axioms of the ontology, in DL notation (robomind.owl / build_ontology.py).
AXIOMS = {
    "NarrowPassage": "NarrowPassage ≡ Zone ⊓ ∃hasWidth.float[< 1.2]",
    "HazardousZone": "HazardousZone ≡ Zone ⊓ ∃hasHazard.Hazard",
    "NoGoZone": "NoGoZone ≡ Zone ⊓ ∃hasHazard.DropOff",
    "ResidentActivityZone": "ResidentActivityZone ≡ Zone ⊓ ∃residentActivity.{true}",
    "TransitZone": "TransitZone ≡ Zone ⊓ ∃residentActivity.{false}",
    "LowBatteryRobot": "LowBatteryRobot ≡ Robot ⊓ ∃batteryLevel.float[< 20.0]",
    "DegradedRobot": "DegradedRobot ≡ Robot ⊓ ∃hasFault.Fault",
    "SafetyCriticalFault": "SafetyCriticalFault ≡ Fault ⊓ ∃disables.(ObstacleDetection ⊔ PersonDetection)",
    "OperationalChargingStation": "OperationalChargingStation ≡ ChargingStation ⊓ ∃isOperational.{true}",
    "HeavyLoadItem": "HeavyLoadItem ≡ Item ⊓ ∃massKg.float[≥ 5.0]",
    "Junction": "Junction ⊑ Passage ⊑ Zone (asserted)",
}

ACTION_WORDS = {
    "proceed": "PROCEED at nominal speed", "slow": "SLOW DOWN", "stop": "STOP", "wait": "WAIT (yield)",
    "reroute": "RE-ROUTE", "recharge": "RECHARGE", "abandon": "ABANDON task and call the supervisor",
}


def _leaf_facts(node: dict, out: list) -> None:
    if node.get("kind") in {"fact", "naf"}:
        out.append(node["goal"])
    for c in node.get("children", []):
        _leaf_facts(c, out)


def _rules(node: dict, out: list) -> None:
    if node.get("kind") == "rule":
        out.append((node["rule"], node["text"]))
    for c in node.get("children", []):
        _rules(c, out)


def build(decision: dict, prolog: dict, posteriors: dict, missing_bn: list[str], fuzzy: dict, plan: dict,
          zone_ctx: dict, next_ctx: dict | None, inferred_types: dict, thresholds: dict,
          mdp: dict | None = None) -> dict:
    rid = config.load_settings()["robot"]["id"]
    rules: list = []
    _rules(prolog["action_proof"], rules)
    _rules(prolog["speed_proof"], rules)
    rules = list(dict.fromkeys(rules))
    facts: list = []
    _leaf_facts(prolog["action_proof"], facts)

    # ontology: zone classes used, marking which ones HermiT inferred
    axioms = []
    for ctx in [zone_ctx, next_ctx]:
        if not ctx:
            continue
        inferred = set(inferred_types.get(ctx["zone"], []))
        for cls in ctx["classes"]:
            if cls in AXIOMS:
                axioms.append({"individual": ctx["zone"], "class": cls, "axiom": AXIOMS[cls],
                               "inferred": cls in inferred})
    for cls in inferred_types.get(rid, []):
        if cls in AXIOMS:
            axioms.append({"individual": rid, "class": cls, "axiom": AXIOMS[cls], "inferred": True})

    probs = [{"name": k, "value": v, "threshold": thresholds.get(k)} for k, v in posteriors.items()]
    fz_rules = fuzzy["fired"][:3]

    lead = rules[0] if rules else ("-", "")
    why = f"{ACTION_WORDS[decision['action']]} at {decision['speed_mps']:.2f} m/s — rule {lead[0]}: {lead[1]}"
    parts = [why]
    if prolog.get("nominal_blocked_by"):
        parts.append("Nominal speed blocked by " + "; ".join(f"{b['rule']} ({b['text']})" for b in prolog["nominal_blocked_by"]))
    key_p = {k: v for k, v in posteriors.items() if k in {"person_in_path", "lidar_fault", "floor_wet"}}
    parts.append("Bayesian network: " + ", ".join(f"P({k})={v:.2f}" for k, v in key_p.items()))
    if mdp:
        parts.append(f"MDP (extension): P(complete without charging)={mdp['p_direct']:.2f} "
                     f"(threshold {thresholds.get('mission_success')}), optimal policy advice: {mdp['advice']}, "
                     f"first action {mdp['first_action']}")
    if fz_rules:
        parts.append(f"Fuzzy speed {fuzzy['speed_mps']:.2f} m/s from " +
                     ", ".join(f"{r['rule']} ({r['strength']:.2f})" for r in fz_rules))
    inferred_ax = [a for a in axioms if a["inferred"]]
    if inferred_ax:
        parts.append("Ontology (HermiT-inferred): " + "; ".join(f"{a['individual']} is {a['class']}" for a in inferred_ax))
    parts.append(f"Plan: {plan.get('status')}" + (f" ({plan['reason']})" if plan.get("reason") else ""))
    if decision["info_needed"] or missing_bn:
        parts.append("Information needed: " + ", ".join(dict.fromkeys(decision["info_needed"] + missing_bn)))
    if decision["conflicts"]:
        parts.append("Conflicts resolved: " + "; ".join(f"{c['id']} → {c['resolution']}" for c in decision["conflicts"]))

    return {
        "summary": why,
        "text": parts,
        "rules": [{"id": r, "text": t} for r, t in rules],
        "facts_used": facts,
        "axioms": axioms,
        "probabilities": probs + ([{"name": "mission_success (MDP)", "value": mdp["p_direct"],
                                     "threshold": thresholds.get("mission_success")}] if mdp else []),
        "mdp": mdp,
        "missing_evidence": missing_bn,
        "fuzzy_rules": fz_rules,
        "plan": {"status": plan.get("status"), "reason": plan.get("reason", ""), "actions": plan.get("actions", [])},
        "conflicts": decision["conflicts"],
        "info_needed": decision["info_needed"],
        "nominal_blocked_by": prolog.get("nominal_blocked_by", []),
        "advisory_notice": "Advisory only - the supervisor decides. Simulation only.",
    }
