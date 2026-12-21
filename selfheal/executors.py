"""Where a healing command runs: local process, Docker container, or remote host over SSH.

All executors default to dry_run=True, so nothing touches a real system unless you opt in.
Commands are argument lists (never a shell string) and service names are validated.
"""
from __future__ import annotations

import re
import subprocess
import time
from dataclasses import dataclass

from .models import ActionResult

_SAFE = re.compile(r"^[A-Za-z0-9_.@-]{1,64}$")


def check_name(value: str) -> str:
    if not _SAFE.match(value):
        raise ValueError(f"unsafe name: {value!r}")
    return value


@dataclass
class Action:
    name: str
    family: str
    argv: list[str]                       # template; "{service}" is substituted
    docker_argv: list[str] | None = None  # container-level override (e.g. docker restart)
    description: str = ""


class Executor:
    kind = "base"

    def __init__(self, dry_run: bool = True, timeout: float = 30):
        self.dry_run = dry_run
        self.timeout = timeout

    def build(self, action: Action, service: str) -> list[str]:
        check_name(service)
        return [a.format(service=service) for a in action.argv]

    def _run(self, argv: list[str]) -> tuple[int, str]:
        if self.dry_run:
            return 0, "dry-run: " + " ".join(argv)
        try:
            p = subprocess.run(argv, capture_output=True, text=True, timeout=self.timeout)
            return p.returncode, (p.stdout + p.stderr).strip()
        except (OSError, subprocess.TimeoutExpired) as e:
            return 1, str(e)

    def run(self, action: Action, service: str) -> ActionResult:
        try:
            rc, out = self._run(self.build(action, service))
        except ValueError as e:
            return ActionResult(action.name, False, str(e))
        return ActionResult(action.name, rc == 0, out)


class LocalExecutor(Executor):
    kind = "local"


class DockerExecutor(Executor):
    kind = "docker"

    def build(self, action: Action, service: str) -> list[str]:
        check_name(service)
        if action.docker_argv:
            return [a.format(service=service) for a in action.docker_argv]
        return ["docker", "exec", service] + [a.format(service=service) for a in action.argv]


class SSHExecutor(Executor):
    kind = "ssh"

    def __init__(self, host: str, user: str = "ops", **kw):
        super().__init__(**kw)
        self.host, self.user = check_name(host), check_name(user)

    def build(self, action: Action, service: str) -> list[str]:
        check_name(service)
        remote = " ".join(a.format(service=service) for a in action.argv)
        return ["ssh", "-o", "BatchMode=yes", f"{self.user}@{self.host}", remote]


class SimulatedExecutor(Executor):
    """For demos and tests: pretends to run, optionally sleeping or failing."""
    kind = "simulated"

    def __init__(self, delay: float = 0.0, fail_actions: set[str] | None = None, **kw):
        super().__init__(**kw)
        self.delay, self.fail_actions = delay, fail_actions or set()
        self.calls: list[tuple[str, str]] = []

    def run(self, action: Action, service: str) -> ActionResult:
        time.sleep(self.delay)
        self.calls.append((service, action.name))
        ok = action.name not in self.fail_actions
        return ActionResult(action.name, ok, f"simulated {action.name} on {service}")
