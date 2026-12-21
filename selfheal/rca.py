"""Root cause analysis: deterministic scoring, with an optional LLM tie-breaker."""
from __future__ import annotations

from typing import Protocol

from .models import Anomaly, Diagnosis, FailureType as F

# rule name -> (failure type, weight)
EVIDENCE: dict[str, tuple[F, float]] = {
    "log_oom": (F.OOM, 3), "mem_high": (F.OOM, 2),
    "log_disk": (F.DISK_FULL, 3), "disk_high": (F.DISK_FULL, 3),
    "log_db_conn": (F.DB_CONNECTION, 3), "db_conns_high": (F.DB_CONNECTION, 2), "health_db": (F.DB_CONNECTION, 2),
    "log_deadlock": (F.DB_DEADLOCK, 3),
    "log_crash": (F.SERVICE_CRASH, 2), "health_process": (F.SERVICE_CRASH, 3), "health_http": (F.SERVICE_CRASH, 1),
    "log_deploy": (F.BAD_DEPLOYMENT, 4), "error_rate_high": (F.BAD_DEPLOYMENT, 1),
    "log_network": (F.NETWORK_PARTITION, 3),
    "log_upstream": (F.DEPENDENCY_DOWN, 3), "latency_high": (F.DEPENDENCY_DOWN, 1),
    "log_rate": (F.TRAFFIC_SPIKE, 2), "rps_spike": (F.TRAFFIC_SPIKE, 3),
    "cpu_high": (F.HIGH_CPU, 3),
}


class LLM(Protocol):
    def complete(self, prompt: str) -> str: ...


class RCAEngine:
    def __init__(self, llm: LLM | None = None):
        self.llm = llm

    def diagnose(self, anomaly: Anomaly) -> Diagnosis:
        scores: dict[F, float] = {}
        for rule in anomaly.rule.split(","):
            if rule in EVIDENCE:
                ftype, w = EVIDENCE[rule]
                scores[ftype] = scores.get(ftype, 0) + w
        if not scores:
            return Diagnosis(F.UNKNOWN, 0.0, "no matching evidence")
        ranked = sorted(scores.items(), key=lambda kv: -kv[1])
        best, top = ranked[0]
        confidence = top / sum(scores.values())
        reason = f"evidence {anomaly.rule} scored {top:g}"
        # Only ask the LLM when the call is close; it may pick among candidates, never invent one.
        if self.llm and len(ranked) > 1 and ranked[1][1] == top:
            tied = [f.value for f, s in ranked if s == top]
            try:
                answer = self.llm.complete(
                    f"Service {anomaly.service}: {anomaly.detail}. Pick the most likely cause from {tied}. Reply with one."
                ).strip()
                if answer in tied:
                    best, reason = F(answer), reason + " (LLM tie-break)"
            except Exception:
                pass
        return Diagnosis(best, round(confidence, 2), reason)
