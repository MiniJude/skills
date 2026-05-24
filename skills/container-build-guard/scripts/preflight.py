#!/usr/bin/env python3
"""Generic guardrail checks before container image builds.

This script intentionally uses only the Python standard library. It scans a
repository for common container build inputs, infers external network sources,
performs lightweight DNS/TCP/HTTPS probes without downloading large files, and
can generate foreground log-wrapping snippets for long builds.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import shutil
import socket
import ssl
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError


DEFAULT_TIMEOUT = 5.0
MAX_FILE_BYTES = 2_000_000
SKIP_DIRS = {
    ".git",
    ".hg",
    ".svn",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    "dist",
    "build",
    ".next",
    "target",
}


@dataclass
class Finding:
    severity: str
    message: str
    source: str = ""


@dataclass
class Endpoint:
    key: str
    host: str
    port: int = 443
    scheme: str = "https"
    path: str = "/"
    reason: str = ""
    source: str = ""
    kind: str = "generic"

    def url(self) -> str:
        return f"{self.scheme}://{self.host}{self.path or '/'}"


@dataclass
class ProbeResult:
    endpoint: Endpoint
    dns_ok: bool = False
    tcp_ok: bool = False
    https_ok: bool | None = None
    status: int | None = None
    error: str = ""
    elapsed_ms: int = 0

    @property
    def ok(self) -> bool:
        if not self.dns_ok or not self.tcp_ok:
            return False
        if self.endpoint.scheme == "https" and self.https_ok is False:
            return False
        return True


@dataclass
class DockerManifestResult:
    image: str
    source: str = ""
    ok: bool = False
    error: str = ""
    elapsed_ms: int = 0


def iter_files(root: Path) -> Iterable[Path]:
    for path in root.rglob("*"):
        if path.is_dir():
            continue
        rel_parts = path.relative_to(root).parts
        if any(part in SKIP_DIRS for part in rel_parts):
            continue
        try:
            if path.stat().st_size > MAX_FILE_BYTES:
                continue
        except OSError:
            continue
        yield path


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


def rel(path: Path, root: Path) -> str:
    try:
        return str(path.relative_to(root)).replace("\\", "/")
    except ValueError:
        return str(path)


def endpoint_from_url(url: str, reason: str, source: str, kind: str = "url") -> Endpoint | None:
    if "{" in url or "}" in url:
        return None
    if "://" not in url:
        url = "https://" + url
    parsed = urlparse(url)
    if not parsed.hostname:
        return None
    if not is_external_host(parsed.hostname):
        return None
    scheme = parsed.scheme if parsed.scheme in {"http", "https"} else "https"
    try:
        port = parsed.port or (80 if scheme == "http" else 443)
    except ValueError:
        return None
    path = parsed.path or "/"
    return Endpoint(
        key=f"{scheme}://{parsed.hostname}:{port}",
        host=parsed.hostname,
        port=port,
        scheme=scheme,
        path=path,
        reason=reason,
        source=source,
        kind=kind,
    )


def add_endpoint(endpoints: dict[str, Endpoint], endpoint: Endpoint | None) -> None:
    if endpoint is None:
        return
    existing = endpoints.get(endpoint.key)
    if existing:
        if endpoint.reason not in existing.reason:
            existing.reason += f"; {endpoint.reason}"
        if endpoint.source and endpoint.source not in existing.source:
            existing.source += f"; {endpoint.source}"
        return
    endpoints[endpoint.key] = endpoint


def registry_hosts_for_image(image: str) -> list[str]:
    image = image.strip().strip("'\"")
    if not image or image.startswith("${") or "{" in image or "}" in image:
        return []
    if "/" not in image:
        if image in {"scratch"}:
            return []
        return ["registry-1.docker.io", "auth.docker.io"]
    first = image.split("/", 1)[0]
    if "." in first or ":" in first or first == "localhost":
        return [first.split(":")[0]]
    return ["registry-1.docker.io", "auth.docker.io"]


def is_external_host(host: str) -> bool:
    host = host.strip().lower()
    if not host or host in {"localhost", "127.0.0.1", "::1"}:
        return False
    if re.match(r"^\d+\.\d+\.\d+\.\d+$", host):
        return not (
            host.startswith("10.")
            or host.startswith("192.168.")
            or re.match(r"^172\.(1[6-9]|2\d|3[0-1])\.", host)
            or host.startswith("127.")
        )
    return "." in host


def discover_container_files(root: Path) -> list[Path]:
    names = []
    for path in iter_files(root):
        name = path.name.lower()
        if (
            name.startswith("dockerfile")
            or name.startswith("containerfile")
            or name in {"docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml"}
            or re.match(r"docker-compose\..+\.(ya?ml)$", name)
            or re.match(r"compose\..+\.(ya?ml)$", name)
        ):
            names.append(path)
    return sorted(names)


def discover_package_manifests(root: Path) -> list[Path]:
    interesting = {
        "package.json",
        "package-lock.json",
        "pnpm-lock.yaml",
        "yarn.lock",
        ".npmrc",
        "pyproject.toml",
        "requirements.txt",
        "requirements-dev.txt",
        "uv.lock",
        "poetry.lock",
        "pip.conf",
        "go.mod",
        "go.sum",
        "Cargo.toml",
        "Cargo.lock",
        "pom.xml",
        "build.gradle",
        "build.gradle.kts",
        "Gemfile",
        "Gemfile.lock",
        "nuget.config",
    }
    found = []
    for path in iter_files(root):
        if path.name in interesting:
            found.append(path)
    return sorted(found)


URL_RE = re.compile(r"https?://[^\s'\"<>\\)\|]+")
FROM_RE = re.compile(r"^\s*FROM\s+(?:--platform=\S+\s+)?([^\s]+)", re.IGNORECASE)
IMAGE_RE = re.compile(r"^\s*image:\s*([^\s#]+)", re.IGNORECASE)
PY_INDEX_RE = re.compile(r"(?:--index-url|--extra-index-url|--default-index|-i)\s+([^\s\\]+)")


def clean_image_ref(image: str) -> str:
    image = image.strip().strip("'\"")
    if " AS " in image.upper():
        image = re.split(r"\s+AS\s+", image, flags=re.IGNORECASE)[0]
    return image


def is_dynamic_ref(value: str) -> bool:
    return not value or value.startswith("${") or "{" in value or "}" in value or "$" in value


def add_image(images: dict[str, str], image: str, source: str) -> None:
    image = clean_image_ref(image)
    if is_dynamic_ref(image) or image == "scratch":
        return
    existing = images.get(image)
    if existing:
        if source not in existing:
            images[image] += f"; {source}"
        return
    images[image] = source


def discover_shell_references(text: str) -> set[str]:
    refs: set[str] = set()
    for match in re.finditer(r"[\w./-]+\.sh\b", text):
        refs.add(match.group(0).lstrip("./"))
    return refs


def has_crlf_shebang(path: Path) -> bool:
    try:
        data = path.read_bytes()[:4096]
    except OSError:
        return False
    first_line = data.split(b"\n", 1)[0]
    return first_line.startswith(b"#!") and first_line.endswith(b"\r")


def scan_crlf_shebangs(root: Path, container_files: list[Path], findings: list[Finding]) -> None:
    referenced: set[str] = set()
    for path in container_files:
        referenced.update(discover_shell_references(read_text(path)))
    referenced_names = {Path(ref).name for ref in referenced}

    def is_referenced(source: str) -> bool:
        basename = Path(source).name
        for ref in referenced:
            normalized_ref = ref.replace("\\", "/").lstrip("/")
            if source == normalized_ref or source.endswith("/" + normalized_ref):
                return True
        return basename in referenced_names

    for path in iter_files(root):
        source = rel(path, root)
        if path.suffix.lower() not in {".sh", ".bash"} and not is_referenced(source):
            continue
        if not has_crlf_shebang(path):
            continue
        severity = "BLOCKER" if is_referenced(source) else "WARN"
        findings.append(
            Finding(
                severity,
                "Shell script has a CRLF shebang; Linux containers may fail with 'no such file or directory' when it is used as ENTRYPOINT/CMD or executed directly.",
                source,
            )
        )


def add_python_index_checks(
    text: str,
    source: str,
    endpoints: dict[str, Endpoint],
    findings: list[Finding],
    warned_indexes: set[tuple[str, str]],
) -> None:
    for match in PY_INDEX_RE.finditer(text):
        raw = match.group(1).strip().strip("'\"")
        endpoint = endpoint_from_url(raw, "Python package index configured in build command", source, "python-index")
        add_endpoint(endpoints, endpoint)
        if endpoint:
            sample = urljoin(endpoint.url().rstrip("/") + "/", "wheel/")
            add_endpoint(
                endpoints,
                endpoint_from_url(sample, "Python package index simple page for wheel", source, "python-index"),
            )
            warn_key = (raw, source)
            if warn_key not in warned_indexes:
                warned_indexes.add(warn_key)
                findings.append(
                    Finding(
                        "WARN",
                        f"Python package index '{raw}' should be artifact-tested; some mirrors return 200 for /simple but 403 for wheel files.",
                        source,
                    )
                )


def analyze_text(
    path: Path,
    root: Path,
    text: str,
    endpoints: dict[str, Endpoint],
    findings: list[Finding],
    images: dict[str, str],
    warned_indexes: set[tuple[str, str]],
) -> None:
    source = rel(path, root)
    lower = text.lower()
    is_lockfile = path.name in {"package-lock.json", "pnpm-lock.yaml", "yarn.lock", "uv.lock", "poetry.lock", "Cargo.lock", "go.sum", "Gemfile.lock"}
    lower_name = path.name.lower()
    is_container_file = (
        lower_name.startswith("dockerfile")
        or lower_name.startswith("containerfile")
        or lower_name in {"docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml"}
        or bool(re.match(r"docker-compose\..+\.(ya?ml)$", lower_name))
        or bool(re.match(r"compose\..+\.(ya?ml)$", lower_name))
    )
    explicit_url_scan = is_container_file or path.name in {"requirements.txt", "requirements-dev.txt", "pyproject.toml", "pip.conf", ".npmrc", "nuget.config"}

    if explicit_url_scan and not is_lockfile:
        for raw_line in text.splitlines():
            line = raw_line.strip()
            if line.startswith("#"):
                continue
            for url in URL_RE.findall(raw_line):
                clean = url.rstrip(".,;")
                add_endpoint(endpoints, endpoint_from_url(clean, "explicit URL in build-related files", source, "url"))
        add_python_index_checks(text, source, endpoints, findings, warned_indexes)

    for line in text.splitlines():
        from_match = FROM_RE.match(line)
        if from_match:
            image = clean_image_ref(from_match.group(1))
            add_image(images, image, source)
            for host in registry_hosts_for_image(image):
                add_endpoint(
                    endpoints,
                    Endpoint(
                        key=f"https://{host}:443",
                        host=host,
                        reason=f"base image registry for {image}",
                        source=source,
                        kind="registry",
                    ),
                )
        image_match = IMAGE_RE.match(line)
        if image_match:
            image = clean_image_ref(image_match.group(1))
            add_image(images, image, source)
            for host in registry_hosts_for_image(image):
                add_endpoint(
                    endpoints,
                    Endpoint(
                        key=f"https://{host}:443",
                        host=host,
                        reason=f"compose image registry for {image}",
                        source=source,
                        kind="registry",
                    ),
                )

    if re.search(r"\bapt(-get)?\s+.*\b(update|install)\b", lower):
        for host in ("deb.debian.org", "security.debian.org"):
            add_endpoint(endpoints, Endpoint(f"https://{host}:443", host, reason="Debian/Ubuntu apt packages", source=source, kind="apt"))

    if re.search(r"\bapk\s+add\b|\bapk\s+update\b", lower):
        host = "dl-cdn.alpinelinux.org"
        add_endpoint(endpoints, Endpoint(f"https://{host}:443", host, reason="Alpine apk packages", source=source, kind="apk"))

    if re.search(r"\b(yum|dnf|microdnf)\s+", lower):
        findings.append(Finding("WARN", "RPM package manager found; repository hosts depend on the base image repo files.", source))

    if re.search(r"\b(npm|npx|yarn|pnpm)\s+(install|ci|add|dlx|exec|create|i)\b", lower) or path.name in {"package.json", "package-lock.json", "pnpm-lock.yaml", "yarn.lock"}:
        host = "registry.npmjs.org"
        add_endpoint(endpoints, Endpoint(f"https://{host}:443", host, reason="Node package registry", source=source, kind="npm"))

    if re.search(r"\b(pip|uv|poetry)\s+", lower) or path.name in {"pyproject.toml", "requirements.txt", "uv.lock", "poetry.lock"}:
        for host in ("pypi.org", "files.pythonhosted.org"):
            add_endpoint(endpoints, Endpoint(f"https://{host}:443", host, reason="Python package index/artifacts", source=source, kind="python"))

    if path.name == "go.mod" or re.search(r"\bgo\s+(mod\s+download|get|install|build)\b", lower):
        for host in ("proxy.golang.org", "sum.golang.org"):
            add_endpoint(endpoints, Endpoint(f"https://{host}:443", host, reason="Go modules", source=source, kind="go"))

    if path.name in {"Cargo.toml", "Cargo.lock"} or re.search(r"\bcargo\s+(build|fetch|install|update)\b", lower):
        for host in ("index.crates.io", "static.crates.io", "crates.io"):
            add_endpoint(endpoints, Endpoint(f"https://{host}:443", host, reason="Rust crates", source=source, kind="cargo"))

    if path.name in {"pom.xml", "build.gradle", "build.gradle.kts"} or re.search(r"\b(mvn|gradle|gradlew)\b", lower):
        for host in ("repo.maven.apache.org", "plugins.gradle.org", "services.gradle.org"):
            add_endpoint(endpoints, Endpoint(f"https://{host}:443", host, reason="Java/Gradle dependencies", source=source, kind="java"))

    if "playwright" in lower:
        for host in ("cdn.playwright.dev", "playwright.azureedge.net"):
            add_endpoint(endpoints, Endpoint(f"https://{host}:443", host, reason="Playwright browser downloads", source=source, kind="browser"))

    if "puppeteer" in lower:
        for host in ("storage.googleapis.com", "chrome-for-testing-public.storage.googleapis.com"):
            add_endpoint(endpoints, Endpoint(f"https://{host}:443", host, reason="Puppeteer/Chrome downloads", source=source, kind="browser"))

    if re.search(r"\bgit\s+clone\b|\bcurl\b|\bwget\b", lower):
        findings.append(Finding("WARN", "Dynamic download command found; static scan may miss URLs generated by scripts.", source))

    if re.search(r"\|\s*(bash|sh|powershell|pwsh)\b", lower):
        findings.append(Finding("WARN", "Pipe-to-shell installer found; it may download additional resources during build.", source))


def env_findings() -> list[Finding]:
    findings = []
    proxies = {k: os.environ.get(k) for k in ("HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "no_proxy") if os.environ.get(k)}
    if proxies:
        keys = ", ".join(sorted(proxies))
        findings.append(Finding("INFO", f"Proxy environment variables are set: {keys}"))
    else:
        findings.append(Finding("INFO", "No HTTP(S) proxy environment variables detected in this shell."))

    docker_host = os.environ.get("DOCKER_HOST")
    if docker_host:
        findings.append(Finding("INFO", f"DOCKER_HOST is set: {docker_host}. Builder networking may differ from this shell."))
    return findings


def docker_findings(timeout: float) -> list[Finding]:
    findings = []
    docker = shutil.which("docker")
    if not docker:
        findings.append(Finding("WARN", "docker CLI was not found on PATH; skipping Docker daemon checks."))
        return findings
    try:
        result = subprocess.run(
            [docker, "info", "--format", "{{.ServerVersion}}"],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except Exception as exc:
        findings.append(Finding("WARN", f"Could not query Docker daemon: {exc}"))
        return findings
    if result.returncode == 0:
        findings.append(Finding("OK", f"Docker daemon is reachable; server version {result.stdout.strip()}."))
    else:
        msg = (result.stderr or result.stdout).strip().splitlines()
        findings.append(Finding("WARN", f"Docker daemon check failed: {msg[0] if msg else 'unknown error'}"))
    return findings


def docker_manifest_probes(images: dict[str, str], timeout: float, limit: int = 0) -> list[DockerManifestResult]:
    docker = shutil.which("docker")
    if not docker:
        return []
    selected = sorted(images.items())
    if limit > 0:
        selected = selected[:limit]
    results: list[DockerManifestResult] = []
    for image, source in selected:
        start = time.time()
        try:
            result = subprocess.run(
                [docker, "manifest", "inspect", image],
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
            ok = result.returncode == 0
            output = (result.stderr or result.stdout or "").strip().splitlines()
            error = "" if ok else (output[-1] if output else f"exit code {result.returncode}")
        except Exception as exc:
            ok = False
            error = str(exc)
        results.append(
            DockerManifestResult(
                image=image,
                source=source,
                ok=ok,
                error=error,
                elapsed_ms=int((time.time() - start) * 1000),
            )
        )
    return results


def probe(endpoint: Endpoint, timeout: float) -> ProbeResult:
    start = time.time()
    result = ProbeResult(endpoint=endpoint)
    try:
        infos = socket.getaddrinfo(endpoint.host, endpoint.port, type=socket.SOCK_STREAM)
        result.dns_ok = bool(infos)
    except socket.gaierror as exc:
        result.error = f"DNS failed: {exc}"
        result.elapsed_ms = int((time.time() - start) * 1000)
        return result

    try:
        with socket.create_connection((endpoint.host, endpoint.port), timeout=timeout):
            result.tcp_ok = True
    except OSError as exc:
        result.error = f"TCP failed: {exc}"
        result.elapsed_ms = int((time.time() - start) * 1000)
        return result

    if endpoint.scheme != "https":
        result.elapsed_ms = int((time.time() - start) * 1000)
        return result

    try:
        request = Request(endpoint.url(), method="HEAD", headers={"User-Agent": "container-build-guard/1.0"})
        with urlopen(request, timeout=timeout, context=ssl.create_default_context()) as response:
            result.https_ok = True
            result.status = response.status
    except HTTPError as exc:
        result.https_ok = True
        result.status = exc.code
    except URLError as exc:
        result.https_ok = False
        result.error = f"HTTPS failed: {exc.reason}"
    except Exception as exc:
        result.https_ok = False
        result.error = f"HTTPS failed: {exc}"

    result.elapsed_ms = int((time.time() - start) * 1000)
    return result


def build_report(
    root: Path,
    endpoints: dict[str, Endpoint],
    findings: list[Finding],
    probes: list[ProbeResult],
    manifest_probes: list[DockerManifestResult],
) -> dict:
    blockers = []
    warnings = [f for f in findings if f.severity == "WARN"]
    infos = [f for f in findings if f.severity in {"INFO", "OK"}]
    static_blockers = [f for f in findings if f.severity == "BLOCKER"]
    blockers.extend(static_blockers)

    for item in probes:
        if not item.ok:
            blockers.append(
                Finding(
                    "BLOCKER",
                    f"{item.endpoint.host}:{item.endpoint.port} is not reachable for {item.endpoint.reason}. {item.error}".strip(),
                    item.endpoint.source,
                )
            )
    for item in manifest_probes:
        if not item.ok:
            blockers.append(
                Finding(
                    "BLOCKER",
                    f"Docker daemon cannot inspect manifest for {item.image}: {item.error}",
                    item.source,
                )
            )

    return {
        "root": str(root),
        "summary": {
            "endpoints_checked": len(probes),
            "manifests_checked": len(manifest_probes),
            "blockers": len(blockers),
            "warnings": len(warnings),
            "status": "BLOCKED" if blockers else ("WARN" if warnings else "OK"),
        },
        "endpoints": [
            {
                "host": e.host,
                "port": e.port,
                "scheme": e.scheme,
                "reason": e.reason,
                "source": e.source,
                "kind": e.kind,
            }
            for e in endpoints.values()
        ],
        "probes": [
            {
                "host": p.endpoint.host,
                "port": p.endpoint.port,
                "reason": p.endpoint.reason,
                "source": p.endpoint.source,
                "ok": p.ok,
                "dns_ok": p.dns_ok,
                "tcp_ok": p.tcp_ok,
                "https_ok": p.https_ok,
                "status": p.status,
                "error": p.error,
                "elapsed_ms": p.elapsed_ms,
            }
            for p in probes
        ],
        "manifest_probes": [
            {
                "image": p.image,
                "source": p.source,
                "ok": p.ok,
                "error": p.error,
                "elapsed_ms": p.elapsed_ms,
            }
            for p in manifest_probes
        ],
        "findings": [
            {"severity": f.severity, "message": f.message, "source": f.source}
            for f in blockers + warnings + infos
        ],
    }


def ps_single_quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def sh_single_quote(value: str) -> str:
    return "'" + value.replace("'", "'\"'\"'") + "'"


def ensure_plain_progress(command: str) -> str:
    stripped = command.strip()
    if "--progress=" in stripped:
        return stripped
    if re.search(r"\bdocker\s+build\b", stripped):
        return re.sub(r"\bdocker\s+build\b", "docker build --progress=plain", stripped, count=1)
    compose_match = re.search(r"\bdocker\s+compose\b(?P<opts>.*?)(?P<build>\s+build\b)", stripped)
    if compose_match:
        insert_at = compose_match.end("build")
        return stripped[:insert_at] + " --progress=plain" + stripped[insert_at:]
    return stripped


def wrapper_snippets(command: str, tail_lines: int, log_stem: str) -> dict[str, str]:
    command = ensure_plain_progress(command)
    safe_tail = max(20, tail_lines)
    log_name = f"{log_stem}.log"
    powershell = "\n".join(
        [
            f"$log = Join-Path $env:TEMP {ps_single_quote(log_name)}",
            f"{command} *> $log",
            "$code = $LASTEXITCODE",
            f"Get-Content $log -Tail {safe_tail}",
            "exit $code",
        ]
    )
    bash = "\n".join(
        [
            f"log=\"${{TMPDIR:-/tmp}}/{log_name}\"",
            f"{command} >\"$log\" 2>&1",
            "code=$?",
            f"tail -n {safe_tail} \"$log\"",
            "exit \"$code\"",
        ]
    )
    return {"powershell": powershell, "bash": bash, "command": command}


def print_text_report(report: dict, build_command: str | None = None, tail_lines: int = 160, log_stem: str = "container-build") -> None:
    summary = report["summary"]
    print("Container build guard")
    print(f"Root: {report['root']}")
    print(
        f"Status: {summary['status']} "
        f"({summary['blockers']} blockers, {summary['warnings']} warnings, "
        f"{summary['endpoints_checked']} endpoints checked, {summary.get('manifests_checked', 0)} manifests checked)"
    )
    print()

    findings = report["findings"]
    for severity in ("BLOCKER", "WARN", "OK", "INFO"):
        group = [f for f in findings if f["severity"] == severity]
        if not group:
            continue
        print(f"{severity}:")
        for item in group:
            source = f" [{item['source']}]" if item.get("source") else ""
            print(f"  - {item['message']}{source}")
    print()

    if report["endpoints"]:
        print("Discovered endpoints:")
        for e in report["endpoints"]:
            source = f" [{e['source']}]" if e.get("source") else ""
            print(f"  - {e['host']}:{e['port']} - {e['reason']}{source}")
        print()

    if report["probes"]:
        print("Endpoint probes:")
        for p in report["probes"]:
            mark = "OK" if p["ok"] else "FAIL"
            detail = f"HTTP {p['status']}" if p.get("status") else p.get("error", "")
            print(f"  - {mark} {p['host']}:{p['port']} - {p['reason']} {detail}".rstrip())
        print()

    if report.get("manifest_probes"):
        print("Docker daemon manifest probes:")
        for p in report["manifest_probes"]:
            mark = "OK" if p["ok"] else "FAIL"
            detail = "" if p["ok"] else p.get("error", "")
            source = f" [{p['source']}]" if p.get("source") else ""
            print(f"  - {mark} {p['image']} {detail}{source}".rstrip())
        print()

    if summary["status"] == "BLOCKED":
        print("Recommended next steps:")
        print("  - Configure proxy variables and Docker daemon proxy if the network requires a proxy.")
        print("  - Configure registry/package mirrors such as Docker Hub mirror, .npmrc, pip.conf/UV_INDEX_URL, apt/apk mirrors, GOPROXY, or PLAYWRIGHT_DOWNLOAD_HOST.")
        print("  - Fix static blockers such as CRLF shebangs before rebuilding; they usually fail only after image build time has already been spent.")
        print("  - For offline targets, build on a connected machine and transfer images with docker save/load.")
    elif summary["warnings"]:
        print("Recommended next steps:")
        print("  - Review warnings before building; dynamic installers may still fail even when the visible endpoints are reachable.")
    else:
        print("No obvious network blockers found. This guardrail check is not a guarantee that the build will pass.")

    if build_command:
        snippets = wrapper_snippets(build_command, tail_lines, log_stem)
        print()
        print("Foreground build wrapper:")
        print("  Use this after resolving blockers. It waits for the build to exit, writes full logs to a temp file, returns only the tail, and preserves the exit code.")
        print()
        print("PowerShell:")
        print("```powershell")
        print(snippets["powershell"])
        print("```")
        print()
        print("Bash:")
        print("```bash")
        print(snippets["bash"])
        print("```")


def main() -> int:
    parser = argparse.ArgumentParser(description="Check likely network prerequisites and generate safe long-build wrappers.")
    parser.add_argument("path", nargs="?", default=".", help="Repository root or build context to scan.")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT, help="Per-endpoint timeout in seconds.")
    parser.add_argument("--limit", type=int, default=0, help="Maximum endpoints to probe; 0 means no limit.")
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON.")
    parser.add_argument("--no-network", action="store_true", help="Only scan files; skip DNS/TCP/HTTPS probes.")
    parser.add_argument("--docker-probe", action="store_true", help="Ask the Docker daemon to inspect discovered image manifests without pulling layers.")
    parser.add_argument("--docker-probe-limit", type=int, default=20, help="Maximum image manifests to inspect when --docker-probe is used; 0 means no limit.")
    parser.add_argument("--build-command", help="Optional build command to wrap with foreground logging guidance.")
    parser.add_argument("--tail-lines", type=int, default=160, help="Log tail lines for generated build wrappers.")
    args = parser.parse_args()

    root = Path(args.path).resolve()
    if not root.exists():
        print(f"Path does not exist: {root}", file=sys.stderr)
        return 2
    if root.is_file():
        root = root.parent

    endpoints: dict[str, Endpoint] = {}
    findings: list[Finding] = []
    images: dict[str, str] = {}
    warned_indexes: set[tuple[str, str]] = set()

    container_files = discover_container_files(root)
    package_files = discover_package_manifests(root)

    if not container_files:
        findings.append(Finding("WARN", "No Dockerfile, Containerfile, or compose file found. Scan will rely on package manifests only."))

    for path in container_files + package_files:
        analyze_text(path, root, read_text(path), endpoints, findings, images, warned_indexes)
    scan_crlf_shebangs(root, container_files, findings)

    findings.extend(env_findings())
    findings.extend(docker_findings(args.timeout))

    probes = []
    if not args.no_network:
        selected = sorted(endpoints.values(), key=lambda e: (e.host, e.port))
        if args.limit > 0:
            selected = selected[: args.limit]
            if len(endpoints) > args.limit:
                findings.append(Finding("WARN", f"Probe limit applied: checked {args.limit} of {len(endpoints)} discovered endpoints."))
        for endpoint in selected:
            probes.append(probe(endpoint, args.timeout))

    manifest_probes = []
    if args.docker_probe:
        manifest_probes = docker_manifest_probes(images, args.timeout, args.docker_probe_limit)
        if args.docker_probe_limit > 0 and len(images) > args.docker_probe_limit:
            findings.append(Finding("WARN", f"Docker manifest probe limit applied: checked {args.docker_probe_limit} of {len(images)} discovered images."))

    report = build_report(root, endpoints, findings, probes, manifest_probes)
    log_stem = "container-build-" + _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    if args.build_command:
        report["build_wrapper"] = wrapper_snippets(args.build_command, args.tail_lines, log_stem)
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print_text_report(report, args.build_command, args.tail_lines, log_stem)

    return 1 if report["summary"]["blockers"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
