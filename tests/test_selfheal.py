from selfheal.detector import Detector
from selfheal.engine import HealingEngine
from selfheal.executors import (Action, DockerExecutor, LocalExecutor, SimulatedExecutor,
                                SSHExecutor)
from selfheal.llm import Summarizer
from selfheal.models import FailureType as F, Signal, SignalKind as K
from selfheal.playbooks import ACTIONS, PLAYBOOKS
from selfheal.rca import RCAEngine
from selfheal import demo


def diag(*sigs):
    a = Detector().detect(list(sigs))[0]
    return RCAEngine().diagnose(a).failure


def test_detects_nothing_when_healthy():
    assert Detector().detect([Signal("a", K.METRIC, "cpu_percent", 20)]) == []


def test_classifies_failure_types():
    assert diag(Signal("a", K.LOG, "l", "Out of memory: killed")) == F.OOM
    assert diag(Signal("a", K.METRIC, "disk_percent", 99)) == F.DISK_FULL
    assert diag(Signal("a", K.LOG, "l", "deadlock detected")) == F.DB_DEADLOCK
    assert diag(Signal("a", K.LOG, "l", "migration failed")) == F.BAD_DEPLOYMENT
    assert diag(Signal("a", K.METRIC, "requests_per_sec", 9000)) == F.TRAFFIC_SPIKE


def test_catalog_sizes():
    assert len({a.family for a in ACTIONS.values()}) == 6
    assert len(ACTIONS) >= 20
    assert len(PLAYBOOKS) >= 10
    assert all(n in ACTIONS for steps in PLAYBOOKS.values() for n in steps)


def test_executors_build_commands():
    act = ACTIONS["restart_service"]
    assert LocalExecutor().build(act, "web") == ["systemctl", "restart", "web"]
    assert DockerExecutor().build(act, "web") == ["docker", "restart", "web"]
    assert SSHExecutor("10.0.0.5").build(act, "web")[:3] == ["ssh", "-o", "BatchMode=yes"]


def test_rejects_unsafe_service_name():
    r = LocalExecutor().run(ACTIONS["restart_service"], "web; rm -rf /")
    assert not r.ok


def test_dry_run_does_not_execute():
    r = LocalExecutor().run(Action("x", "f", ["definitely-not-a-command"]), "web")
    assert r.ok and r.output.startswith("dry-run")


def test_end_to_end_recovery():
    ex = SimulatedExecutor()
    inc = HealingEngine({}, ex).process([Signal("api", K.METRIC, "disk_percent", 99)])[0]
    assert inc.resolved and inc.diagnosis.failure == F.DISK_FULL
    assert [c[1] for c in ex.calls] == PLAYBOOKS[F.DISK_FULL]


def test_stops_on_failed_action_and_reports_unresolved():
    ex = SimulatedExecutor(fail_actions={"rotate_logs"})
    inc = HealingEngine({}, ex).process([Signal("api", K.METRIC, "disk_percent", 99)])[0]
    assert not inc.resolved and len(inc.results) == 1
    assert "NOT resolved" in inc.summary


def test_verify_failure_marks_unresolved():
    eng = HealingEngine({}, SimulatedExecutor(), verify=lambda s: False)
    assert not eng.process([Signal("api", K.METRIC, "cpu_percent", 99)])[0].resolved


def test_llm_failure_falls_back_to_template():
    class Broken:
        def complete(self, p): raise RuntimeError("down")
    eng = HealingEngine({}, SimulatedExecutor(), summarizer=Summarizer(Broken()))
    assert "[api]" in eng.process([Signal("api", K.METRIC, "cpu_percent", 99)])[0].summary


def test_llm_cannot_pick_outside_candidates():
    class Wrong:
        def complete(self, p): return "disk_full_but_not_a_real_type"
    a = Detector().detect([Signal("a", K.LOG, "l", "out of memory"), Signal("a", K.LOG, "l", "no space left on device")])[0]
    assert RCAEngine(Wrong()).diagnose(a).failure in (F.OOM, F.DISK_FULL)


def test_50_concurrent_incidents():
    incidents = demo.run(50)
    assert len(incidents) == 50
    assert all(i.diagnosis for i in incidents)
