# selfheal

A small closed-loop self-healing middleware: **detect → diagnose → recover → summarize**.
Pure Python standard library; no dependencies for the core.

```
signals (logs, metrics, health checks)
   -> Detector   (19 rules)             -> anomaly per service
   -> RCAEngine  (10 failure types)     -> diagnosis
   -> Playbook   (6 families, 24 actions) run by an Executor (Local / Docker / SSH)
   -> verify + Summarizer (template, optional LLM)
```

## Quick start

```bash
pip install pytest
python -m pytest
python -m selfheal.demo 50     # 50 simulated concurrent incidents
```

```python
from selfheal.engine import HealingEngine
from selfheal.executors import LocalExecutor
from selfheal.models import Signal, SignalKind

engine = HealingEngine({}, LocalExecutor())      # dry_run=True by default
incidents = engine.process([Signal("api", SignalKind.METRIC, "disk_percent", 99)])
print(incidents[0].summary)
```

## Design notes

- **Deterministic first.** Detection, diagnosis and the choice of actions are rule based. The LLM only
  writes incident summaries, suggests next steps for unknown failures, and breaks ties between equally
  scored causes (it can only choose among them).
- **Safe by default.** Executors run in `dry_run` mode unless you pass `dry_run=False`. Commands are
  argument lists, never shell strings, and service/host names are validated.
- **One incident per service at a time**, with an optional cooldown, so concurrent signals don't cause
  duplicate recoveries.
- **Playbooks stop on the first failed action** and the incident is reported as unresolved.
- `AnthropicLLM` in `selfheal/llm.py` is optional (`pip install anthropic`, set `ANTHROPIC_API_KEY`).

## Failure types and action families

Failure types: service crash, OOM, high CPU, disk full, DB connection failure, DB deadlock,
bad deployment, traffic spike, network partition, dependency down.

Action families: service recovery, disk/storage, memory/CPU, database, deployment rollback, traffic isolation.

## Status

MVP. The demo uses a simulated executor, so its timings show the pipeline overhead, not real
recovery times. Not yet built: a real signal collector (tailing logs, scraping metrics), persistence,
and real-world MTTR measurement.
