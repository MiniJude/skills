#!/usr/bin/env python3
"""Check Docker runtime config before build preflight.

This script inspects the three runtime-level knobs that usually decide whether
container pulls and build-time downloads will work:

1. Docker registry mirrors
2. Docker daemon proxy settings
3. Docker CLI default proxy settings for new containers/builds

It is intentionally read-only. If any item is missing or incomplete, the
report explains what is absent and leaves the actual change to the user after
explicit confirmation.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any


DEFAULT_MIRRORS = [
    "https://docker.1ms.run/",
    "https://docker.m.daocloud.io/",
    "https://dockerproxy.net/",
]


@dataclass
class Check:
    name: str
    status: str
    source: str
    summary: str
    details: dict[str, Any]


def load_json(path: Path) -> tuple[dict[str, Any] | None, str]:
    if not path.exists():
        return None, "missing"
    try:
        return json.loads(path.read_text(encoding="utf-8")), "ok"
    except Exception as exc:  # pragma: no cover - defensive
        return None, f"error: {exc}"


def load_first_json(paths: list[Path]) -> tuple[dict[str, Any] | None, str, str]:
    missing: list[str] = []
    for path in paths:
        data, state = load_json(path)
        if state == "ok":
            return data, state, str(path)
        if state == "missing":
            missing.append(str(path))
            continue
        return data, state, str(path)
    return None, "missing", ", ".join(missing)


def run_docker_info() -> tuple[dict[str, Any] | None, str]:
    try:
        proc = subprocess.run(
            ["docker", "info", "--format", "{{json .}}"],
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError:
        return None, "docker-not-found"

    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()
        return None, err or f"exit-{proc.returncode}"

    raw = (proc.stdout or "").strip()
    if not raw:
        return None, "empty-output"

    try:
        return json.loads(raw), "ok"
    except json.JSONDecodeError as exc:
        return None, f"json-error: {exc}"


def normalize_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def check_registry_mirrors(info: dict[str, Any] | None, daemon_json: dict[str, Any] | None) -> Check:
    live_mirrors: list[str] = []
    source = "docker info"
    if info:
        registry = info.get("RegistryConfig") or {}
        live_mirrors = normalize_list(registry.get("Mirrors"))
        if not live_mirrors:
            index_cfg = registry.get("IndexConfigs") or {}
            docker_io = index_cfg.get("docker.io") or {}
            live_mirrors = normalize_list(docker_io.get("Mirrors"))

    file_mirrors = []
    if daemon_json:
        file_mirrors = normalize_list(daemon_json.get("registry-mirrors"))
        if not live_mirrors and file_mirrors:
            source = "~/.docker/daemon.json"

    if live_mirrors:
        return Check(
            name="registry_mirrors",
            status="ok",
            source=source,
            summary="Registry mirrors are configured",
            details={"mirrors": live_mirrors},
        )

    if file_mirrors:
        return Check(
            name="registry_mirrors",
            status="file-only",
            source="~/.docker/daemon.json",
            summary="Mirrors exist on disk but the live daemon state was not verified",
            details={"mirrors": file_mirrors},
        )

    return Check(
        name="registry_mirrors",
        status="missing",
        source=source,
        summary="No registry mirrors are configured",
        details={"recommended": DEFAULT_MIRRORS},
    )


def check_daemon_proxy(info: dict[str, Any] | None, daemon_json: dict[str, Any] | None) -> Check:
    http_proxy = ""
    https_proxy = ""
    no_proxy = ""
    source = "docker info"

    if info:
        http_proxy = str(info.get("HttpProxy") or "").strip()
        https_proxy = str(info.get("HttpsProxy") or "").strip()
        no_proxy = str(info.get("NoProxy") or "").strip()

    if not (http_proxy or https_proxy or no_proxy) and daemon_json:
        proxies = daemon_json.get("proxies") or {}
        http_proxy = str(proxies.get("http-proxy") or "").strip()
        https_proxy = str(proxies.get("https-proxy") or "").strip()
        no_proxy = str(proxies.get("no-proxy") or "").strip()
        if http_proxy or https_proxy or no_proxy:
            source = "~/.docker/daemon.json"

    configured = bool(http_proxy or https_proxy or no_proxy)
    complete = bool(http_proxy and https_proxy and no_proxy)

    if complete:
        return Check(
            name="daemon_proxy",
            status="ok",
            source=source,
            summary="Docker daemon proxy is configured",
            details={"httpProxy": http_proxy, "httpsProxy": https_proxy, "noProxy": no_proxy},
        )

    if configured:
        return Check(
            name="daemon_proxy",
            status="partial",
            source=source,
            summary="Docker daemon proxy is only partially configured",
            details={"httpProxy": http_proxy, "httpsProxy": https_proxy, "noProxy": no_proxy},
        )

    return Check(
        name="daemon_proxy",
        status="missing",
        source=source,
        summary="Docker daemon proxy is not configured",
        details={
            "recommended": {
                "http-proxy": "http://PROXY_HOST:PORT",
                "https-proxy": "http://PROXY_HOST:PORT",
                "no-proxy": "localhost,127.0.0.1,::1,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,.local,.internal",
            }
        },
    )


def check_cli_proxy(config_json: dict[str, Any] | None) -> Check:
    proxies = {}
    if config_json:
        proxies = (config_json.get("proxies") or {}).get("default") or {}

    http_proxy = str(proxies.get("httpProxy") or "").strip()
    https_proxy = str(proxies.get("httpsProxy") or "").strip()
    no_proxy = str(proxies.get("noProxy") or "").strip()

    configured = bool(http_proxy or https_proxy or no_proxy)
    complete = bool(http_proxy and https_proxy and no_proxy)

    if complete:
        return Check(
            name="cli_default_proxy",
            status="ok",
            source="~/.docker/config.json",
            summary="Docker CLI default proxy is configured",
            details={"httpProxy": http_proxy, "httpsProxy": https_proxy, "noProxy": no_proxy},
        )

    if configured:
        return Check(
            name="cli_default_proxy",
            status="partial",
            source="~/.docker/config.json",
            summary="Docker CLI default proxy is only partially configured",
            details={"httpProxy": http_proxy, "httpsProxy": https_proxy, "noProxy": no_proxy},
        )

    return Check(
        name="cli_default_proxy",
        status="missing",
        source="~/.docker/config.json",
        summary="Docker CLI default proxy is not configured",
        details={
            "recommended": {
                "httpProxy": "http://PROXY_HOST:PORT",
                "httpsProxy": "http://PROXY_HOST:PORT",
                "noProxy": "localhost,127.0.0.1,::1,host.docker.internal,gateway.docker.internal,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,.local,.internal",
            }
        },
    )


def build_report() -> dict[str, Any]:
    home = Path.home()
    docker_dir = home / ".docker"
    daemon_json_paths = [docker_dir / "daemon.json", Path("/etc/docker/daemon.json")]
    config_json_path = docker_dir / "config.json"

    docker_info, info_state = run_docker_info()
    daemon_json, daemon_state, daemon_source = load_first_json(daemon_json_paths)
    config_json, config_state = load_json(config_json_path)

    checks = [
        check_registry_mirrors(docker_info, daemon_json),
        check_daemon_proxy(docker_info, daemon_json),
        check_cli_proxy(config_json),
    ]

    blocking = any(check.status in {"missing", "partial"} for check in checks)
    overall = "warn" if blocking else "ok"

    return {
        "overall": overall,
        "sources": {
            "docker_info": info_state,
            "daemon_json": {"state": daemon_state, "path": daemon_source},
            "config_json": {"state": config_state, "path": str(config_json_path)},
        },
        "checks": [
            {
                "name": check.name,
                "status": check.status,
                "source": check.source,
                "summary": check.summary,
                "details": check.details,
            }
            for check in checks
        ],
        "next_step": (
            "Ask the user before changing or overwriting any Docker runtime config."
            if blocking
            else "Safe to continue to preflight."
        ),
    }


def format_text(report: dict[str, Any]) -> str:
    lines = ["Docker runtime config check"]
    for idx, check in enumerate(report["checks"], start=1):
        lines.append(f"{idx}. {check['name']}: {check['status']} ({check['source']})")
        lines.append(f"   {check['summary']}")
        details = check.get("details") or {}
        if "mirrors" in details:
            lines.append(f"   mirrors: {', '.join(details['mirrors'])}")
        elif "httpProxy" in details or "httpsProxy" in details or "noProxy" in details:
            lines.append(
                "   proxy: "
                f"http={details.get('httpProxy', '') or '-'} "
                f"https={details.get('httpsProxy', '') or '-'} "
                f"no={details.get('noProxy', '') or '-'}"
            )
        elif "recommended" in details:
            lines.append(f"   recommended: {json.dumps(details['recommended'], ensure_ascii=False)}")
    lines.append(f"overall: {report['overall']}")
    lines.append(f"next: {report['next_step']}")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="print JSON")
    args = parser.parse_args()

    report = build_report()
    if args.json:
        json.dump(report, sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write("\n")
    else:
        sys.stdout.write(format_text(report) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
