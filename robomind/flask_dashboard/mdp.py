"""Value iteration for the RoboMind home gridworld (MDP extension)."""
MAP = ["..#TT.", ".W...G", ".W#H..", "R....C"]
REWARD = {"G": 10, "H": -10, "T": -10, "C": 3, "W": -2}
TERMINAL = set("GHTC")
MOVES = [(-1, 0), (0, 1), (1, 0), (0, -1)]  # up, right, down, left


def _step(r, c, a):
    nr, nc = r + MOVES[a][0], c + MOVES[a][1]
    if not (0 <= nr < len(MAP) and 0 <= nc < len(MAP[0])) or MAP[nr][nc] == "#":
        return r, c
    return nr, nc


def solve(gamma=0.9, cost=0.04, slip=0.1, iters=300):
    rows, cols = len(MAP), len(MAP[0])
    V = [[REWARD.get(MAP[r][c], 0) if MAP[r][c] in TERMINAL else 0.0 for c in range(cols)] for r in range(rows)]
    pi = [[-1] * cols for _ in range(rows)]
    for _ in range(iters):
        for r in range(rows):
            for c in range(cols):
                if MAP[r][c] == "#" or MAP[r][c] in TERMINAL:
                    continue
                best, arg = float("-inf"), 0
                for a in range(4):
                    q = 0.0
                    for act, p in ((a, 1 - slip), ((a + 1) % 4, slip / 2), ((a + 3) % 4, slip / 2)):
                        nr, nc = _step(r, c, act)
                        q += p * (REWARD.get(MAP[nr][nc], 0) - cost + gamma * V[nr][nc])
                    if q > best:
                        best, arg = q, a
                V[r][c], pi[r][c] = best, arg
    return {"map": MAP, "V": [[round(v, 2) for v in row] for row in V], "pi": pi}