"""Simulates many concurrent incidents and reports measured numbers."""
from __future__ import annotations

import random
import statistics
import sys
import time

from .engine import HealingEngine
from .executors import SimulatedExecutor
from .models import Signal, SignalKind as K

SCENARIOS = [
    [Signal("", K.LOG, "app.log", "FATAL: out of memory"), Signal("", K.METRIC, "mem_percent", 97)],
    [Signal("", K.METRIC, "cpu_percent", 98)],
    [Signal("", K.LOG, "app.log", "write failed: No space left on device"), Signal("", K.METRIC, "disk_percent", 99)],
    [Signal("", K.LOG, "app.log", "could not connect to server"), Signal("", K.HEALTH, "db_ping", 0)],
    [Signal("", K.LOG, "app.log", "deadlock detected")],
    [Signal("", K.LOG, "app.log", "migration failed"), Signal("", K.METRIC, "error_rate", 0.6)],
    [Signal("", K.HEALTH, "process_alive", 0), Signal("", K.LOG, "app.log", "panic: nil pointer")],
    [Signal("", K.METRIC, "requests_per_sec", 9000)],
    [Signal("", K.LOG, "app.log", "upstream unavailable")],
    [Signal("", K.LOG, "app.log", "no route to host")],
]


def run(n: int = 50, seed: int = 1) -> list:
    random.seed(seed)
    signals = []
    for i in range(n):
        for s in random.choice(SCENARIOS):
            signals.append(Signal(f"svc-{i}", s.kind, s.name, s.value))
    ex = SimulatedExecutor(delay=0.05)
    engine = HealingEngine({}, ex, max_workers=n)
    t0 = time.time()
    incidents = engine.process(signals)
    wall = time.time() - t0
    times = [i.seconds_to_recover for i in incidents if i.resolved]
    print(f"incidents: {len(incidents)}  resolved: {len(times)}  wall time: {wall:.2f}s")
    if times:
        print(f"detect-to-recover  mean: {statistics.mean(times):.2f}s  max: {max(times):.2f}s")
    for i in incidents[:3]:
        print(" ", i.summary)
    return incidents


if __name__ == "__main__":
    run(int(sys.argv[1]) if len(sys.argv) > 1 else 50)
