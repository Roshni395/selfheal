"""Six action families (24 actions) and the playbook chosen for each failure type."""
from __future__ import annotations

from .executors import Action
from .models import FailureType as F


def _a(name, family, argv, docker=None, desc=""):
    return Action(name, family, argv.split(), docker.split() if docker else None, desc)


ACTIONS: dict[str, Action] = {a.name: a for a in [
    # service recovery
    _a("restart_service", "service", "systemctl restart {service}", "docker restart {service}", "restart the service"),
    _a("start_service", "service", "systemctl start {service}", "docker start {service}", "start a stopped service"),
    _a("reload_config", "service", "systemctl reload {service}", "docker kill -s HUP {service}", "reload configuration"),
    _a("clear_pid_lock", "service", "rm -f /var/run/{service}.pid", None, "remove a stale pid file"),
    # disk / storage
    _a("rotate_logs", "disk", "logrotate -f /etc/logrotate.d/{service}", None, "force log rotation"),
    _a("clean_tmp", "disk", "find /tmp -type f -mtime +1 -delete", None, "delete old temp files"),
    _a("vacuum_journal", "disk", "journalctl --vacuum-size=200M", None, "shrink the journal"),
    _a("prune_docker", "disk", "docker system prune -f", "docker system prune -f", "prune unused docker data"),
    # memory / cpu
    _a("drop_caches", "resource", "sync", None, "flush filesystem buffers"),
    _a("kill_runaway", "resource", "pkill -f -TERM {service}-worker", None, "stop runaway workers"),
    _a("restart_workers", "resource", "systemctl restart {service}-worker", "docker restart {service}-worker", "restart workers"),
    _a("throttle_cpu", "resource", "systemctl set-property {service} CPUQuota=60%", "docker update --cpus=0.6 {service}", "cap CPU"),
    # database healing
    _a("restart_db_pool", "database", "systemctl restart pgbouncer", "docker restart pgbouncer", "reset connection pool"),
    _a("kill_idle_conns", "database", "psql -c SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE state='idle'", None, "drop idle connections"),
    _a("kill_blocking_query", "database", "psql -c SELECT pg_cancel_backend(pid) FROM pg_locks WHERE NOT granted", None, "cancel blocking queries"),
    _a("restart_db", "database", "systemctl restart postgresql", "docker restart postgres", "restart the database"),
    # deployment rollback
    _a("rollback_release", "deploy", "deployctl rollback {service}", None, "roll back to previous release"),
    _a("restore_config", "deploy", "deployctl restore-config {service}", None, "restore last good config"),
    _a("pin_version", "deploy", "deployctl pin {service} --previous", None, "pin the previous version"),
    _a("restart_after_rollback", "deploy", "systemctl restart {service}", "docker restart {service}", "restart on old version"),
    # traffic isolation
    _a("drain_traffic", "traffic", "lbctl drain {service}", None, "drain the node from the load balancer"),
    _a("enable_rate_limit", "traffic", "lbctl rate-limit {service} 1000", None, "turn on rate limiting"),
    _a("open_circuit", "traffic", "lbctl circuit-open {service}", None, "open the circuit breaker"),
    _a("restore_traffic", "traffic", "lbctl restore {service}", None, "put the node back in rotation"),
]}

PLAYBOOKS: dict[F, list[str]] = {
    F.SERVICE_CRASH: ["clear_pid_lock", "restart_service"],
    F.OOM: ["drop_caches", "restart_workers", "restart_service"],
    F.HIGH_CPU: ["kill_runaway", "throttle_cpu"],
    F.DISK_FULL: ["rotate_logs", "clean_tmp", "vacuum_journal", "prune_docker"],
    F.DB_CONNECTION: ["kill_idle_conns", "restart_db_pool"],
    F.DB_DEADLOCK: ["kill_blocking_query", "restart_db_pool"],
    F.BAD_DEPLOYMENT: ["drain_traffic", "rollback_release", "restart_after_rollback", "restore_traffic"],
    F.TRAFFIC_SPIKE: ["enable_rate_limit"],
    F.NETWORK_PARTITION: ["drain_traffic", "restart_service", "restore_traffic"],
    F.DEPENDENCY_DOWN: ["open_circuit"],
}
