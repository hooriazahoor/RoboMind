"""RoboMind Flask dashboard.  Run:  python app.py  ->  http://127.0.0.1:5000"""
from flask import Flask, jsonify, render_template, request

from data import LAYERS, SCENARIOS, TEAM
from mdp import solve

app = Flask(__name__)


def _f(name, default, lo, hi):
    try:
        return min(hi, max(lo, float(request.args.get(name, default))))
    except ValueError:
        return default


def safe_speed(dist, risk, wet):
    """Simplified fuzzy-style demo. Swap in robomind.control.fuzzy_speed for the real controller."""
    near = max(0, min(1, (2 - dist) / 2))
    far = max(0, min(1, (dist - 2.5) / 2.5))
    mid = max(0, 1 - abs(dist - 2.5) / 1.5)
    speed = (near * 0.1 * (1 - risk) + mid * 0.25 + far * 0.6) / ((near + mid + far) or 1)
    speed *= 1 - 0.5 * wet
    stop = dist < 0.5 or (dist < 1 and risk > 0.6)
    return (0.0 if stop else round(speed, 2)), stop


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/api/overview")
def overview():
    return jsonify(layers=LAYERS, scenarios=SCENARIOS, team=TEAM)


@app.get("/api/mdp")
def mdp():
    return jsonify(solve(_f("gamma", 0.9, 0.5, 0.99), _f("cost", 0.04, 0, 0.5), _f("slip", 0.1, 0, 0.5)))


@app.get("/api/speed")
def speed():
    s, stop = safe_speed(_f("dist", 3, 0, 5), _f("risk", 0.3, 0, 1), _f("wet", 0, 0, 1))
    return jsonify(speed=s, stop=stop)


if __name__ == "__main__":
    app.run(debug=True, port=5000)