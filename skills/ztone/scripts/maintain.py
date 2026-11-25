#!/usr/bin/env python3
"""ztone project memory maintenance.

Commands:
    python maintain.py check
    python maintain.py archive --dry-run
    python maintain.py archive --apply

The script is deliberately standard-library-only. It never deletes project
records; archive moves closed issues into explicit archive tables while
preserving their IDs and evidence.
"""
from __future__ import annotations

import argparse
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

from project_root import DOC_DIR as ROOT_MARKER, find_root

REQUIRED_DIRS = ("progress", "evals", "evidence")
REQUIRED_FILES = (
    ".ztone/DIRECTION.md",
    ".ztone/progress/STATUS.md",
    ".ztone/progress/features.md",
    ".ztone/progress/issues.md",
    ".ztone/evals/README.md",
    ".ztone/evals/golden-cases.md",
    ".ztone/evidence/README.md",
)
ARTICLE_DIRS = ("prd", "research", "docs", "evals", "evidence")
ARTICLE_KEYS = ("title", "type", "status", "created", "updated", "authors", "confidence")
VALID_STATUSES = {"draft", "review", "confirmed", "superseded"}
PROGRESS_STATUSES = {"待办", "进行中", "完成", "搁置"}
FEATURE_STATUSES = {"待淘", "已实现"}
FEATURE_TYPES = {"产品能力", "开发任务"}
FEATURE_PRIORITIES = {"P0", "P1", "P2"}
FRONTMATTER_RE = re.compile(r"^---\r?\n([\s\S]*?)\r?\n---\r?\n?", re.M)


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig")


def frontmatter(text: str) -> dict[str, str] | None:
    match = FRONTMATTER_RE.match(text)
    if not match:
        return None
    values: dict[str, str] = {}
    for raw in match.group(1).splitlines():
        match_kv = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", raw)
        if match_kv:
            value = match_kv.group(2).strip().strip('"\'')
            values[match_kv.group(1)] = value or "__present__"
    return values


def article_files(root: Path) -> list[Path]:
    base = root / ROOT_MARKER
    result = [base / "DIRECTION.md"]
    for directory in ARTICLE_DIRS:
        path = base / directory
        if path.is_dir():
            result.extend(sorted(path.rglob("*.md")))
    decisions = base / "decisions.md"
    if decisions.is_file():
        result.append(decisions)
    decision_dir = base / "decisions"
    if decision_dir.is_dir():
        result.extend(sorted(decision_dir.rglob("*.md")))
    return [path for path in result if path.is_file()]


def table_rows(path: Path) -> tuple[list[str], list[list[str]]]:
    lines = read_text(path).splitlines()
    for index in range(len(lines) - 1):
        if "|" not in lines[index] or not re.search(r"\|\s*:?-{2,}", lines[index + 1]):
            continue
        headers = split_row(lines[index])
        rows: list[list[str]] = []
        cursor = index + 2
        while cursor < len(lines) and lines[cursor].strip().startswith("|"):
            rows.append(split_row(lines[cursor]))
            cursor += 1
        return headers, rows
    return [], []


def split_row(line: str) -> list[str]:
    value = line.strip()
    if value.startswith("|"):
        value = value[1:]
    if value.endswith("|") and not value.endswith("\\|"):
        value = value[:-1]
    return [cell.strip().replace("\\|", "|") for cell in value.split("|")]


def report(level: str, message: str) -> None:
    print(f"[{level}] {message}")


def check(root: Path, stale_days: int, *, existing_docs: bool = False) -> int:
    errors = 0
    warnings = 0
    ztone = root / ROOT_MARKER
    if not ztone.is_dir():
        report("ERROR", f"缺少 {ROOT_MARKER}/")
        return 1

    for directory in REQUIRED_DIRS:
        if not (ztone / directory).is_dir():
            report("ERROR", f"缺少 .ztone/{directory}/")
            errors += 1
    for relative in REQUIRED_FILES:
        if not (root / relative).is_file():
            report("ERROR", f"缺少 {relative}")
            errors += 1

    legacy_dirs = ("project", "prototype") if existing_docs else ("project", "docs", "prototype")
    for legacy in legacy_dirs:
        if (root / legacy).exists():
            report("ERROR", f"发现旧的 ztone 记录目录 {legacy}/；请迁移到 .ztone/，不要保留第二套真源")
            errors += 1

    for path in article_files(root):
        values = frontmatter(read_text(path))
        relative = path.relative_to(root).as_posix()
        if values is None:
            report("ERROR", f"文章缺少 frontmatter：{relative}")
            errors += 1
            continue
        missing = [key for key in ARTICLE_KEYS if not values.get(key)]
        if missing:
            report("ERROR", f"{relative} 缺少元数据：{', '.join(missing)}")
            errors += 1
        if "{{" in read_text(path).split("---", 2)[1] if "---" in read_text(path) else False:
            report("ERROR", f"{relative} 的 frontmatter 仍含模板占位符")
            errors += 1
        status = values.get("status", "")
        if status and status not in VALID_STATUSES:
            report("ERROR", f"{relative} 的 status 无效：{status}")
            errors += 1

    status_path = ztone / "progress" / "STATUS.md"
    if status_path.is_file():
        status_text = read_text(status_path)
        updated = re.search(r"更新于\*\*：\s*(\d{4}-\d{2}-\d{2})", status_text)
        if not updated:
            report("WARN", ".ztone/progress/STATUS.md 没有可识别的更新日期")
            warnings += 1
        else:
            updated_date = datetime.strptime(updated.group(1), "%Y-%m-%d").date()
            if updated_date < date.today() - timedelta(days=stale_days):
                report("WARN", f"STATUS.md 已 { (date.today() - updated_date).days } 天未更新")
                warnings += 1

    features_path = ztone / "progress" / "features.md"
    if features_path.is_file():
        headers, rows = table_rows(features_path)
        required = ("ID", "功能", "类型", "状态", "优先级", "说明")
        missing_headers = [key for key in required if key not in headers]
        if missing_headers:
            report("ERROR", f".ztone/progress/features.md 缺少列：{', '.join(missing_headers)}")
            errors += 1
        else:
            for index, row in enumerate(rows, start=2):
                values = {key: row[headers.index(key)] if len(row) > headers.index(key) else "" for key in required}
                if not values["ID"] or not values["功能"]:
                    report("ERROR", f".ztone/progress/features.md 第 {index} 行缺少 ID 或功能名")
                    errors += 1
                if values["类型"] not in FEATURE_TYPES:
                    report("ERROR", f".ztone/progress/features.md 第 {index} 行类型无效：{values['类型']}")
                    errors += 1
                if values["状态"] not in FEATURE_STATUSES:
                    report("ERROR", f".ztone/progress/features.md 第 {index} 行状态无效：{values['状态']}")
                    errors += 1
                if values["优先级"] not in FEATURE_PRIORITIES:
                    report("ERROR", f".ztone/progress/features.md 第 {index} 行优先级无效：{values['优先级']}")
                    errors += 1

    issues_path = ztone / "progress" / "issues.md"
    if issues_path.is_file():
        headers, rows = table_rows(issues_path)
        if not headers:
            report("WARN", ".ztone/progress/issues.md 没有可识别的 Markdown 表格")
            warnings += 1
        elif "状态" in headers:
            status_index = headers.index("状态")
            invalid = [row[status_index] for row in rows if len(row) > status_index and row[status_index] not in PROGRESS_STATUSES]
            if invalid:
                report("ERROR", f".ztone/progress/issues.md 有非法状态：{', '.join(sorted(set(invalid)))}")
                errors += 1

    cases_path = ztone / "evals" / "golden-cases.md"
    if cases_path.is_file():
        headers, rows = table_rows(cases_path)
        required = ("ID", "用例", "标签", "最近结果")
        missing_headers = [key for key in required if key not in headers]
        if missing_headers:
            report("ERROR", f".ztone/evals/golden-cases.md 缺少列：{', '.join(missing_headers)}")
            errors += 1
        else:
            result_index = headers.index("最近结果")
            invalid = [row[result_index] for row in rows if len(row) > result_index and row[result_index] not in {"未运行", "通过", "失败"}]
            if invalid:
                report("ERROR", f".ztone/evals/golden-cases.md 有非法结果：{', '.join(sorted(set(invalid)))}")
                errors += 1

    report("OK" if errors == 0 else "FAIL", f"检查完成：{errors} 个错误，{warnings} 个提醒")
    return 1 if errors else 0


def table_bounds(path: Path) -> tuple[list[str], int, int, list[str]] | None:
    """Return lines, table start, table end (exclusive), and header cells."""
    lines = read_text(path).splitlines()
    for index in range(len(lines) - 1):
        if "|" not in lines[index] or not re.search(r"\|\s*:?-{2,}", lines[index + 1]):
            continue
        end = index + 2
        while end < len(lines) and lines[end].strip().startswith("|"):
            end += 1
        return lines, index, end, split_row(lines[index])
    return None


def row_status(raw: str, headers: list[str]) -> str:
    if "状态" not in headers:
        return ""
    cells = split_row(raw)
    index = headers.index("状态")
    return cells[index] if len(cells) > index else ""


def append_archive(path: Path, title: str, header_line: str, sep_line: str, rows: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        existing = path.read_text(encoding="utf-8").rstrip()
        path.write_text(existing + "\n" + "\n".join(rows).rstrip() + "\n", encoding="utf-8")
        return
    text = f"# {title}\n\n> 由 maintain.py 从当前进度表归档；编号与证据保留。\n\n{header_line}\n{sep_line}\n" + "\n".join(rows).rstrip() + "\n"
    path.write_text(text, encoding="utf-8")


def archive(root: Path, apply: bool) -> int:
    plans: list[tuple[Path, Path, str, list[str]]] = []
    for name, archive_name, title in (("issues.md", "closed-issues.md", "已关闭问题归档"),):
        path = root / ROOT_MARKER / "progress" / name
        if not path.is_file():
            continue
        bounds = table_bounds(path)
        if bounds is None:
            report("WARN", f"{path.relative_to(root).as_posix()} 没有可识别的 Markdown 表格")
            continue
        lines, start, end, headers = bounds
        closed = [line for line in lines[start + 2:end] if row_status(line, headers) == "完成"]
        if closed:
            report("PLAN", f"{path.relative_to(root).as_posix()} 有 {len(closed)} 条可归档记录")
            plans.append((path, root / ROOT_MARKER / "progress" / "archive" / archive_name, title, closed))

    superseded = [path for path in article_files(root) if (frontmatter(read_text(path)) or {}).get("status") == "superseded"]
    if superseded:
        report("PLAN", f"有 {len(superseded)} 篇 superseded 文档，建议移入冷区并保留 related 链接")

    if not plans:
        report("OK", "没有需要归档的已关闭问题")
        return 0
    if not apply:
        return 0

    for path, target, title, rows in plans:
        bounds = table_bounds(path)
        if bounds is None:
            continue
        lines, start, end, headers = bounds
        remaining = [line for line in lines[start + 2:end] if line not in rows]
        path.write_text("\n".join(lines[:start + 2] + remaining + lines[end:]).rstrip() + "\n", encoding="utf-8")
        append_archive(target, title, lines[start], lines[start + 1], rows)
        report("OK", f"已从 {path.name} 归档 {len(rows)} 条到 {target.relative_to(root).as_posix()}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="检查和收敛 ztone 项目记录")
    parser.add_argument("command", choices=("check", "archive"))
    parser.add_argument("--root", help="项目根目录，默认从当前目录向上寻找 .ztone")
    parser.add_argument("--stale-days", type=int, default=14, help="STATUS 超过多少天未更新时提醒")
    parser.add_argument("--existing-docs", action="store_true", help="检查时允许已在 STATUS 声明的根目录 docs/")
    parser.add_argument("--apply", action="store_true", help="实际写入归档；默认只报告候选项")
    parser.add_argument("--dry-run", action="store_true", help="只报告候选项，与默认行为相同")
    args = parser.parse_args()
    try:
        root = find_root(args.root)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    if args.command == "check":
        return check(root, args.stale_days, existing_docs=args.existing_docs)
    return archive(root, args.apply and not args.dry_run)


if __name__ == "__main__":
    sys.exit(main())
