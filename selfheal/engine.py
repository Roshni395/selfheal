"""The closed loop: detect -> diagnose -> recover -> verify -> summarize."""
from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

from .detector import Detector
from .executors import Executor
from .llm import Summarizer
from .models import FailureType, Incident, Signal
from .playbooks import ACTIONS, PLAYBOOKS
from .rca import RCAEngine


class HealingEngine:
    def __init__(
        self,
        executors: dict[str, Executor],
        default_executor: Executor,
        detector: Detector | None = None,
        rca: RCAEngine | None = None,
        summarizer: Summarizer | None = None,
        verify: Callable[[str], bool] | None = None,
        max_workers: int = 16,
        cooldown: float = 0.0,
    ):
        self.executors = executors
        self.default_executor = default_executor
        self.detector = detector or Detector()
        self.rca = rca or RCAEngine()
        self.summarizer = summarizer or Summarizer()
        self.verify = verify
        self.max_workers = max_workers
        self.cooldown = cooldown
        self._busy: set[str] = set()
        self._last: dict[str, float] = {}
        self._lock = threading.Lock()

    def _claim(self, service: str) -> bool:
        """One incident per service at a time, with an optional cooldown."""
        with self._lock:
            if service in self._busy:
                return False
            if time.time() - self._last.get(service, 0) < self.cooldown:
                return False
            self._busy.add(service)
            return True

    def _release(self, service: str) -> None:
        with self._lock:
            self._busy.discard(service)
            self._last[service] = time.time()

    def handle(self, anomaly) -> Incident | None:
        if not self._claim(anomaly.service):
            return None
        inc = Incident(anomaly)
        try:
            inc.diagnosis = self.rca.diagnose(anomaly)
            steps = PLAYBOOKS.get(inc.diagnosis.failure, [])
            executor = self.executors.get(anomaly.service, self.default_executor)
            for name in steps:
                res = executor.run(ACTIONS[name], anomaly.service)
                inc.results.append(res)
                if not res.ok:
                    break
            ran_all = bool(steps) and len(inc.results) == len(steps) and all(r.ok for r in inc.results)
            inc.resolved = ran_all and (self.verify(anomaly.service) if self.verify else True)
            if inc.resolved:
                inc.recovered_at = time.time()
            if inc.diagnosis.failure == FailureType.UNKNOWN or not steps:
                inc.summary = self.summarizer.suggest_playbook(inc)
            else:
                inc.summary = self.summarizer.summarize(inc)
            return inc
        finally:
            self._release(anomaly.service)

    def process(self, signals: list[Signal]) -> list[Incident]:
        """Detect anomalies in a batch of signals and heal them concurrently."""
        anomalies = self.detector.detect(signals)
        with ThreadPoolExecutor(max_workers=self.max_workers) as pool:
            done = list(pool.map(self.handle, anomalies))
        return [i for i in done if i]
