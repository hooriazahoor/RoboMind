"""Python side of the Prolog rule base: a persistent SWI-Prolog process speaking JSON lines.

Facts are sent as JSON lists ([name, arg1, arg2, ...]) and rebuilt as terms by rules/server.pl,
so no Prolog source is ever generated from strings.
"""

from __future__ import annotations

import json
import queue
import subprocess
import threading
from pathlib import Path

from robomind import config

RULES_DIR = config.RULES_DIR


class PrologError(RuntimeError):
    pass


class PrologEngine:
    """Start once, call `decide(facts)` many times. Thread-safe."""

    def __init__(self, timeout_s: float = 20.0):
        swipl = config.swipl_path()
        if not swipl:
            raise PrologError("SWI-Prolog not found - see README Installation.")
        self.timeout_s = timeout_s
        self._lock = threading.Lock()
        self._swipl = swipl
        self._start()

    def _start(self) -> None:
        self.proc = subprocess.Popen(
            [self._swipl, "-q", str(RULES_DIR / "server.pl")],
            cwd=str(RULES_DIR), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True, encoding="utf-8", bufsize=1,
        )
        self._lines: queue.Queue[str] = queue.Queue()
        threading.Thread(target=self._reader, daemon=True).start()
        ready = self._read_line()
        if '"ready"' not in ready:
            raise PrologError(f"Prolog server did not start: {ready}")

    def _reader(self) -> None:
        for line in self.proc.stdout:
            self._lines.put(line)
        self._lines.put("")  # EOF

    def _read_line(self) -> str:
        try:
            line = self._lines.get(timeout=self.timeout_s)
        except queue.Empty as exc:
            raise PrologError("Prolog server timed out") from exc
        if not line:
            err = self.proc.stderr.read() if self.proc.stderr else ""
            raise PrologError(f"Prolog server exited: {err.strip()[:2000]}")
        return line

    def decide(self, facts: list[list], trace: bool = False) -> dict:
        request = json.dumps({"facts": facts, "trace": trace})
        with self._lock:
            if self.proc.poll() is not None:
                self._start()
            self.proc.stdin.write(request + "\n")
            self.proc.stdin.flush()
            reply = json.loads(self._read_line())
        if "error" in reply:
            raise PrologError(reply["error"])
        return reply

    def close(self) -> None:
        if self.proc.poll() is None:
            self.proc.stdin.close()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


_shared: PrologEngine | None = None


def shared_engine() -> PrologEngine:
    """One engine per Python process (the API server and the scenario runner reuse it)."""
    global _shared
    if _shared is None or _shared.proc.poll() is not None:
        _shared = PrologEngine()
    return _shared


def count_rules(path: Path | None = None) -> dict:
    """Count rule clauses (bodies starting with rid/1), facts and rule ids in robomind.pl."""
    text = (path or RULES_DIR / "robomind.pl").read_text(encoding="utf-8")
    import re
    rule_ids = re.findall(r":-\s*rid\((r\d+)\)", text)
    return {"rule_clauses": len(rule_ids), "distinct_rule_ids": len(set(rule_ids))}
