#!/usr/bin/env python3
"""启动和管理本机只读项目看板。项目资料来自所选根目录的 .ztone/。"""
from __future__ import annotations

import argparse
import hashlib
import json
import mimetypes
import os
import re
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import uuid
import webbrowser
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from project_root import DOC_DIR, find_root

APP = "ztone-board"
BOARD_VERSION = "0.9"
LOOPBACK = "127.0.0.1"
DEFAULT_PORT = 4780
PORT_TRIES = 20
DOC_DIRS = (DOC_DIR,)
LOCAL_HTTP = urllib.request.build_opener(urllib.request.ProxyHandler({}))
TEXT_EXT = {
    ".md", ".markdown", ".txt", ".json", ".yaml", ".yml", ".csv", ".tsv", ".py", ".js", ".ts",
    ".html", ".css", ".sh", ".ps1", ".cmd", ".toml", ".ini", ".xml", ".sql", ".log",
}
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", ".run"}
MAX_TEXT_BYTES = 2 * 1024 * 1024
VIDEO_TYPES = {".mp4": "video/mp4", ".m4v": "video/mp4", ".webm": "video/webm", ".ogv": "video/ogg"}
PAGE_TYPES = {
    ".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8", ".vtt": "text/vtt; charset=utf-8",
    ".svg": "image/svg+xml", ".png": "image/png", ".webp": "image/webp",
    ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
    ".woff": "font/woff", ".woff2": "font/woff2",
}
PAGE_POLICY = (
    "default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; font-src 'self' data:; media-src 'self'; "
    "base-uri 'none'; form-action 'none'; frame-ancestors 'self'; sandbox allow-scripts"
)


def project_name(root: Path) -> str:
    return root.name or root.anchor


def list_files(root: Path) -> list[dict]:
    """列出 .ztone/ 下的资料文件。"""
    out = []
    for doc_dir in DOC_DIRS:
        base = root / doc_dir
        if not base.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.startswith("."))
            for name in sorted(filenames):
                if name.startswith(".") or name.lower() == "desktop.ini":
                    continue
                p = Path(dirpath) / name
                try:
                    st = p.stat()
                except OSError:
                    continue
                out.append({
                    "path": p.relative_to(root).as_posix(),
                    "size": st.st_size,
                    "mtime": st.st_mtime_ns,
                    "text": p.suffix.lower() in TEXT_EXT,
                })
    return out


def tree_version(files: list[dict]) -> str:
    digest = hashlib.sha256()
    for item in files:
        digest.update(("%s\\0%s\\0%s\\n" % (item["path"], item["size"], item["mtime"])).encode("utf-8"))
    return "%d-%s" % (len(files), digest.hexdigest()[:16])


def safe_path(root: Path, rel: str) -> Path | None:
    """只允许读取 <root>/.ztone/ 内的公开记录文件。"""
    p = (root / rel).resolve()
    for doc_dir in DOC_DIRS:
        base = (root / doc_dir).resolve()
        try:
            relative = p.relative_to(base)
        except (ValueError, OSError):
            continue
        parts = relative.parts
        secret_suffixes = {".env", ".pem", ".key", ".p12", ".pfx", ".secret"}
        if any(part.startswith(".") or part.lower() in secret_suffixes for part in parts):
            return None
        return p if p.is_file() else None
    return None


def page_asset(root: Path, relative: str) -> Path | None:
    page_dir = root / DOC_DIR / "pages"
    path = safe_path(root, f"{DOC_DIR}/pages/{relative}")
    if path is None:
        return None
    try:
        path.relative_to(page_dir.resolve())
    except ValueError:
        return None
    return path


def video_range(header: str, size: int) -> tuple[int, int] | None:
    match = re.fullmatch(r"bytes=([0-9]*)-([0-9]*)", header.strip(), re.IGNORECASE)
    if not match:
        return None
    first, last = match.groups()
    try:
        if first:
            start = int(first)
            end = min(int(last), size - 1) if last else size - 1
        elif last:
            start = max(0, size - int(last))
            end = size - 1
        else:
            return None
    except ValueError:
        return None
    return (start, end) if start <= end else None


def make_handler(root: Path, instance_id: str):
    class Handler(BaseHTTPRequestHandler):
        server_version = APP

        def log_message(self, *args):  # 安静运行
            pass

        def _send_headers(self, code: int, length: int, ctype: str, extra: dict | None = None):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(length))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()

        def _send(self, code: int, body: bytes, ctype: str, extra: dict | None = None):
            self._send_headers(code, len(body), ctype, extra)
            if self.command != "HEAD":
                self.wfile.write(body)

        def _send_video(self, path: Path, ctype: str):
            try:
                stream = path.open("rb")
            except OSError:
                self._json({"error": "not found"}, 404)
                return
            with stream:
                size = os.fstat(stream.fileno()).st_size
                headers = {"Accept-Ranges": "bytes"}
                request_range = self.headers.get("Range") if self.command == "GET" else None
                if request_range is None:
                    start, length, status = 0, size, 200
                else:
                    bounds = video_range(request_range, size)
                    if bounds is None:
                        headers["Content-Range"] = f"bytes */{size}"
                        self._send_headers(416, 0, ctype, headers)
                        return
                    start, end = bounds
                    length, status = end - start + 1, 206
                    headers["Content-Range"] = f"bytes {start}-{end}/{size}"

                try:
                    self._send_headers(status, length, ctype, headers)
                    if self.command == "HEAD":
                        return
                    stream.seek(start)
                    while length:
                        chunk = stream.read(min(length, 128 * 1024))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        length -= len(chunk)
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                    return

        def _json(self, obj, code: int = 200):
            self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

        def _send_page_asset(self, relative: str):
            path = page_asset(root, relative)
            if path is None:
                self._json({"error": "not found"}, 404)
                return
            suffix = path.suffix.lower()
            if suffix in VIDEO_TYPES:
                self._send_video(path, VIDEO_TYPES[suffix])
                return
            ctype = PAGE_TYPES.get(suffix)
            if ctype is None:
                self._json({"error": "not found"}, 404)
                return
            try:
                body = path.read_bytes()
            except OSError:
                self._json({"error": "not found"}, 404)
                return
            headers = {"Content-Security-Policy": PAGE_POLICY} if suffix in (".html", ".svg") else None
            self._send(200, body, ctype, headers)

        def do_HEAD(self):
            self.do_GET()

        def do_GET(self):
            url = urllib.parse.urlsplit(self.path)
            q = urllib.parse.parse_qs(url.query)
            if url.path in ("/", "/index.html"):
                self._send(200, (HERE / "index.html").read_bytes(), "text/html; charset=utf-8")
            elif url.path.startswith("/pages/"):
                self._send_page_asset(urllib.parse.unquote(url.path[len("/pages/"):]))
            elif url.path in ("/logo.png", "/favicon.ico"):
                self._send(200, (HERE / "logo.png").read_bytes(), "image/png")
            elif url.path == "/logo-lockup.svg":
                self._send(200, (HERE / "logo-lockup.svg").read_bytes(), "image/svg+xml")
            elif url.path.startswith("/fonts/"):
                rel = url.path[len("/fonts/"):]
                base = (HERE / "fonts").resolve()
                p = (base / rel).resolve()
                try:
                    p.relative_to(base)
                except ValueError:
                    self._json({"error": "not found"}, 404)
                    return
                if p.is_file() and p.suffix.lower() in (".woff2", ".txt", ".md"):
                    ctype = "font/woff2" if p.suffix.lower() == ".woff2" else "text/plain; charset=utf-8"
                    self._send(200, p.read_bytes(), ctype)
                else:
                    self._json({"error": "not found"}, 404)
            elif url.path.startswith("/vendor/"):
                rel = url.path[len("/vendor/"):]
                base = (HERE / "vendor").resolve()
                p = (base / rel).resolve()
                try:
                    p.relative_to(base)
                except ValueError:
                    self._json({"error": "not found"}, 404)
                    return
                if p.is_file() and p.suffix.lower() in (".js", ".css", ".map", ".json"):
                    ctype = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
                    self._send(200, p.read_bytes(), ctype)
                else:
                    self._json({"error": "not found"}, 404)
            elif url.path == "/api/health":
                self._json(board_info(root, self.server.server_port, instance_id))
            elif url.path == "/api/tree":
                files = list_files(root)
                version = tree_version(files)
                self._json({
                    "project": project_name(root), "dir": DOC_DIR,
                    "dirs": list(DOC_DIRS), "files": files, "version": version,
                })
            elif url.path in ("/api/file", "/api/video"):
                p = safe_path(root, (q.get("path") or [""])[0])
                if p is None:
                    self._json({"error": "not found"}, 404)
                    return
                suffix = p.suffix.lower()
                if url.path == "/api/video":
                    if suffix in VIDEO_TYPES:
                        self._send_video(p, VIDEO_TYPES[suffix])
                    else:
                        self._json({"error": "not a video"}, 415)
                elif suffix in TEXT_EXT:
                    data = p.read_bytes()[:MAX_TEXT_BYTES]
                    self._send(200, data, "text/plain; charset=utf-8")
                else:
                    ctype = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
                    name = urllib.parse.quote(p.name)
                    self._send(200, p.read_bytes(), ctype,
                               {"Content-Disposition": "attachment; filename*=UTF-8''" + name})
            else:
                self._json({"error": "not found"}, 404)

        def do_POST(self):
            if self.path != "/api/shutdown":
                self._json({"error": "read-only"}, 405)
                return
            if self.client_address[0] != LOOPBACK or self.headers.get("X-Ztone-Instance") != instance_id:
                self._json({"error": "board instance mismatch"}, 409)
                return
            self._json({"ok": True})
            threading.Thread(target=self.server.shutdown, daemon=True).start()

    return Handler


class Server(ThreadingHTTPServer):
    # Windows 上地址复用会让两个进程同时绑到一个端口，必须关掉才能发现端口被占
    allow_reuse_address = os.name != "nt"
    daemon_threads = True


def board_url(port: int) -> str:
    return f"http://{LOOPBACK}:{port}/"


def board_info(root: Path, port: int, instance_id: str) -> dict:
    return {
        "app": APP,
        "board_version": BOARD_VERSION,
        "root": str(root),
        "dir": DOC_DIR,
        "port": port,
        "url": board_url(port),
        "pid": os.getpid(),
        "instance_id": instance_id,
    }


def state_file_for(root: Path) -> Path:
    if os.name == "nt":
        default_base = Path.home() / "AppData" / "Local"
        base = Path(os.environ.get("LOCALAPPDATA") or default_base)
    else:
        base = Path(os.environ.get("XDG_STATE_HOME") or (Path.home() / ".local" / "state"))
    root_key = hashlib.sha256(os.path.normcase(str(root)).encode("utf-8")).hexdigest()
    return base / "ztone" / "run" / f"{root_key}.json"


@contextmanager
def project_lock(state_file: Path):
    """Serialize lifecycle changes for this root, including concurrent starts."""
    state_file.parent.mkdir(parents=True, exist_ok=True)
    with state_file.with_suffix(".lock").open("a+b") as handle:
        if os.name == "nt":
            import msvcrt

            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            yield


def write_text_atomic(path: Path, text: str, encoding: str = "utf-8") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        temporary.write_text(text, encoding=encoding)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def probe(port: int) -> dict | None:
    try:
        with LOCAL_HTTP.open(board_url(port) + "api/health", timeout=1) as response:
            info = json.load(response)
    except (OSError, ValueError):
        return None
    if isinstance(info, dict) and info.get("app") == APP:
        return info
    return None


def active_board(state_file: Path, root: Path) -> dict | None:
    try:
        recorded = json.loads(state_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(recorded, dict):
        return None
    port = recorded.get("port")
    instance_id = recorded.get("instance_id")
    if type(port) is not int or not 1 <= port <= 65535:
        return None
    if not isinstance(instance_id, str) or not instance_id:
        return None
    current = probe(port)
    if current and (
        current.get("instance_id") == instance_id
        and current.get("pid") == recorded.get("pid")
        and current.get("port") == port
        and isinstance(current.get("root"), str)
        and os.path.normcase(current["root"]) == os.path.normcase(str(root))
    ):
        return current
    return None


def stop_board(state_file: Path, info: dict | None) -> None:
    if info is not None:
        port = info["port"]
        instance_id = info["instance_id"]
        request = urllib.request.Request(
            board_url(port) + "api/shutdown",
            data=b"",
            headers={"X-Ztone-Instance": instance_id},
            method="POST",
        )
        try:
            with LOCAL_HTTP.open(request, timeout=2) as response:
                response.read()
        except OSError as exc:
            raise RuntimeError(f"看板关闭请求失败：{board_url(port)}") from exc
        deadline = time.monotonic() + 4
        while time.monotonic() < deadline:
            current = probe(port)
            if not current or current.get("instance_id") != instance_id:
                break
            time.sleep(0.05)
        else:
            raise RuntimeError(f"等待看板停止超时：{board_url(port)}")
    state_file.unlink(missing_ok=True)


def bind_board(root: Path, preferred_port: int, instance_id: str) -> Server:
    ports = range(preferred_port, min(preferred_port + PORT_TRIES, 65536)) if preferred_port else (0,)
    handler = make_handler(root, instance_id)
    for port in ports:
        try:
            return Server((LOOPBACK, port), handler)
        except OSError:
            continue
    raise RuntimeError(f"无法监听端口 {ports[0]}–{ports[-1]}")


def announce(info: dict, args, note: str) -> None:
    query = urllib.parse.urlencode({"project": project_name(Path(info["root"]))})
    url = f"{board_url(info['port'])}?{query}"
    if args.url_file:
        write_text_atomic(Path(args.url_file), url, encoding="ascii")
    print(f"{note} {url}", flush=True)
    if args.open:
        webbrowser.open(url)


def start_background(root: Path, state_file: Path, port: int) -> dict:
    current = active_board(state_file, root)
    if current and current.get("board_version") == BOARD_VERSION:
        return current
    state_file.parent.mkdir(parents=True, exist_ok=True)
    log_file = state_file.with_suffix(".log")
    command = [sys.executable, str(HERE / "server.py"), "--root", str(root), "--port", str(port)]
    detached = (
        {"creationflags": subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP}
        if os.name == "nt"
        else {"start_new_session": True}
    )
    with log_file.open("ab") as errors:
        child = subprocess.Popen(
            command, cwd=root, stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=errors, **detached,
        )
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        current = active_board(state_file, root)
        exit_code = child.poll()
        # A redundant worker must exit before a later --stop can overtake it.
        if current and current.get("board_version") == BOARD_VERSION and (
            current.get("pid") == child.pid or exit_code == 0
        ):
            return current
        if exit_code not in (None, 0):
            raise RuntimeError(f"看板启动失败，日志位于 {log_file}")
        time.sleep(0.1)
    if child.poll() is None:
        child.terminate()
        child.wait(timeout=3)
    raise RuntimeError(f"等待看板启动超时，日志位于 {log_file}")


def run_board(args, root: Path) -> int:
    state_file = state_file_for(root)
    if args.background:
        current = start_background(root, state_file, args.port)
        announce(current, args, "看板地址：")
        return 0

    server = None
    worker = None
    try:
        with project_lock(state_file):
            current = active_board(state_file, root)
            if args.stop:
                stop_board(state_file, current)
                print("看板已停止" if current else "该项目的看板未运行")
                return 0
            if args.status and not current:
                print("该项目的看板未运行")
                return 1

            if args.status:
                note = f"看板运行中（PID {current['pid']}）："
            elif current and current.get("board_version") == BOARD_VERSION:
                note = "看板已在运行："
            else:
                if current:
                    stop_board(state_file, current)
                instance_id = uuid.uuid4().hex
                server = bind_board(root, args.port, instance_id)
                current = board_info(root, server.server_port, instance_id)
                write_text_atomic(state_file, json.dumps(current, ensure_ascii=False))
                worker = threading.Thread(target=server.serve_forever, daemon=True)
                worker.start()
                note = "看板已启动（Ctrl+C 停止）："

        announce(current, args, note)
        if worker is not None:
            while worker.is_alive():
                worker.join(timeout=0.25)
        return 0
    finally:
        if server is not None:
            if worker is not None and worker.is_alive():
                server.shutdown()
            server.server_close()


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    ap = argparse.ArgumentParser(description="本机只读 ztone 项目看板")
    ap.add_argument("--root", help="项目根。省略时从当前目录向上寻找 .ztone")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT, help="新建实例的首选端口，0 表示系统分配")
    ap.add_argument("--open", action="store_true", help="在默认浏览器打开看板")
    ap.add_argument("--url-file", help="将已就绪的看板地址写入指定文件")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--background", action="store_true", help="后台运行，打印就绪地址后返回")
    mode.add_argument("--status", action="store_true", help="查询该项目正在运行的看板")
    mode.add_argument("--stop", action="store_true", help="停止该项目的看板")
    args = ap.parse_args()
    if not 0 <= args.port <= 65535:
        ap.error("--port 必须在 0–65535 之间")
    try:
        root = find_root(args.root)
    except (OSError, ValueError) as exc:
        ap.error(str(exc))
    try:
        return run_board(args, root)
    except KeyboardInterrupt:
        return 0
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
