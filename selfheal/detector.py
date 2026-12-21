"""Turns raw signals into anomalies using simple, explicit rules."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable

from .models import Anomaly, Signal, SignalKind


@dataclass
class Rule:
    name: str
    kind: SignalKind
    match: Callable[[Signal], bool]
    detail: str


def _log(pattern: str) -> Callable[[Signal], bool]:
    rx = re.compile(pattern, re.I)
    return lambda s: bool(rx.search(str(s.value)))


def _above(metric: str, limit: float) -> Callable[[Signal], bool]:
    return lambda s: s.name == metric and float(s.value) > limit


def _health_down(s: Signal) -> bool:
    return float(s.value) == 0


# 15+ signal types across logs, metrics and health checks.
DEFAULT_RULES: list[Rule] = [
    # logs
    Rule("log_oom", SignalKind.LOG, _log(r"out of memory|oom-kill|cannot allocate memory"), "OOM in logs"),
    Rule("log_disk", SignalKind.LOG, _log(r"no space left on device|disk full"), "disk full in logs"),
    Rule("log_db_conn", SignalKind.LOG, _log(r"connection refused.*(5432|3306|db)|too many connections|could not connect to (server|database)"), "DB connection error"),
    Rule("log_deadlock", SignalKind.LOG, _log(r"deadlock detected|lock wait timeout"), "DB deadlock"),
    Rule("log_crash", SignalKind.LOG, _log(r"segmentation fault|fatal error|panic:|unhandled exception|exited with code [1-9]"), "crash in logs"),
    Rule("log_deploy", SignalKind.LOG, _log(r"migration failed|bad config|failed to start after deploy|version mismatch"), "bad deployment"),
    Rule("log_network", SignalKind.LOG, _log(r"no route to host|network is unreachable|i/o timeout"), "network error"),
    Rule("log_upstream", SignalKind.LOG, _log(r"upstream (unavailable|timed out)|503 service unavailable|circuit breaker open"), "upstream failing"),
    Rule("log_rate", SignalKind.LOG, _log(r"rate limit exceeded|too many requests|connection queue full"), "overload in logs"),
    # metrics
    Rule("cpu_high", SignalKind.METRIC, _above("cpu_percent", 90), "CPU above 90%"),
    Rule("mem_high", SignalKind.METRIC, _above("mem_percent", 92), "memory above 92%"),
    Rule("disk_high", SignalKind.METRIC, _above("disk_percent", 95), "disk above 95%"),
    Rule("latency_high", SignalKind.METRIC, _above("latency_ms", 2000), "latency above 2s"),
    Rule("error_rate_high", SignalKind.METRIC, _above("error_rate", 0.2), "error rate above 20%"),
    Rule("rps_spike", SignalKind.METRIC, _above("requests_per_sec", 5000), "request spike"),
    Rule("db_conns_high", SignalKind.METRIC, _above("db_connections", 95), "DB connections near limit"),
    # health checks
    Rule("health_http", SignalKind.HEALTH, lambda s: s.name == "http_health" and _health_down(s), "HTTP health check failing"),
    Rule("health_process", SignalKind.HEALTH, lambda s: s.name == "process_alive" and _health_down(s), "process not running"),
    Rule("health_db", SignalKind.HEALTH, lambda s: s.name == "db_ping" and _health_down(s), "DB ping failing"),
]


class Detector:
    def __init__(self, rules: list[Rule] | None = None):
        self.rules = rules or DEFAULT_RULES

    def detect(self, signals: list[Signal]) -> list[Anomaly]:
        """Group matching signals per service into one anomaly per service."""
        hits: dict[str, list[tuple[Rule, Signal]]] = {}
        for sig in signals:
            for rule in self.rules:
                if rule.kind == sig.kind and rule.match(sig):
                    hits.setdefault(sig.service, []).append((rule, sig))
        out = []
        for service, pairs in hits.items():
            names = sorted({r.name for r, _ in pairs})
            out.append(Anomaly(
                service=service,
                rule=",".join(names),
                detail="; ".join(sorted({r.detail for r, _ in pairs})),
                signals=[s for _, s in pairs],
            ))
        return out
