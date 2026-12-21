from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum


class SignalKind(str, Enum):
    LOG = "log"
    METRIC = "metric"
    HEALTH = "health"


@dataclass
class Signal:
    """One observation about a service."""
    service: str
    kind: SignalKind
    name: str            # e.g. "cpu_percent", "http_health", "app.log"
    value: float | str   # number for metrics, text for logs, 0/1 for health
    ts: float = field(default_factory=time.time)


@dataclass
class Anomaly:
    service: str
    rule: str
    detail: str
    signals: list[Signal]
    detected_at: float = field(default_factory=time.time)


class FailureType(str, Enum):
    SERVICE_CRASH = "service_crash"
    OOM = "out_of_memory"
    HIGH_CPU = "high_cpu"
    DISK_FULL = "disk_full"
    DB_CONNECTION = "db_connection_failure"
    DB_DEADLOCK = "db_deadlock"
    BAD_DEPLOYMENT = "bad_deployment"
    TRAFFIC_SPIKE = "traffic_spike"
    NETWORK_PARTITION = "network_partition"
    DEPENDENCY_DOWN = "dependency_down"
    UNKNOWN = "unknown"


@dataclass
class Diagnosis:
    failure: FailureType
    confidence: float
    reason: str


@dataclass
class ActionResult:
    action: str
    ok: bool
    output: str = ""


@dataclass
class Incident:
    anomaly: Anomaly
    diagnosis: Diagnosis | None = None
    results: list[ActionResult] = field(default_factory=list)
    resolved: bool = False
    recovered_at: float | None = None
    summary: str = ""

    @property
    def seconds_to_recover(self) -> float | None:
        if self.recovered_at is None:
            return None
        return self.recovered_at - self.anomaly.detected_at
