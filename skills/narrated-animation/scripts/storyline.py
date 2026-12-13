"""Editorial review, sections and screen navigation shared by all visual styles."""

import re
from bisect import bisect_right
from html import escape

import art
import presenter
from narration import plain


def short_title(ch):
    """Reuse an author's wording. Never invent an interpretation of a chapter title."""
    if "short" in ch:
        return ch["short"]
    title = ch["title"].strip()
    clean = re.sub(
        r"^第[零一二三四五六七八九十百两0-9]+[章节段部][、：: .　]*", "", title
    )
    parts = [s.strip() for s in re.split(r"[，。；、：！？,;:?!]", clean) if s.strip()]
    if len(clean) <= 8:
        return clean or title
    for part in parts:
        if 3 <= len(part) <= 8:
            return part
    return clean[:6].rstrip() + "…"


def sections(story):
    """Use scene cut times, never guessed durations, to align the bar and MP4."""
    starts = []
    for ch in story["chapters"]:
        starts.append((ch["start"], ch["title"], short_title(ch)))
        for left, right in zip(ch["shots"], ch["shots"][1:]):
            if "marker" in right:
                starts.append(
                    (
                        (left["end"] + right["start"]) / 2,
                        right["marker"],
                        right["marker"],
                    )
                )
    stops = [t for t, _, _ in starts[1:]] + [story["duration"]]
    return [
        {"title": title, "short": label, "start": t, "end": end}
        for (t, title, label), end in zip(starts, stops)
    ]


ROLES = {
    "topic": "主题",
    "context": "为什么值得讲",
    "bridge": "怎样进入正题",
    "payoff": "结尾回应",
}


def narration_map(story):
    """Locate editorial quotes in spoken lines, independently of cuts and caption breaks."""
    lines = [
        (f"{i}.{j}", shot["say"].replace("|", ""))
        for i, ch in enumerate(story["chapters"], 1)
        for j, shot in enumerate(ch["shots"], 1)
    ]
    quotes = story.get("narrative", {})
    matches = {}
    notes = []
    if not quotes:
        notes.append(
            "未标出叙事过渡。请单听片头，确认在例子或细节之前已交代主题和来由，片尾有回应。"
        )
    for role, name in ROLES.items():
        quote = plain(quotes.get(role, ""))
        if not quote:
            if quotes:
                notes.append(f"缺少{name}的旁白摘句，可补充 narrative.{role}。")
            continue
        found = []
        for index, (_, spoken) in enumerate(lines):
            line = plain(spoken)
            offset = line.find(quote)
            if offset != -1:
                found.append((index, offset))
                if len(found) > 1 or line.find(quote, offset + 1) != -1:
                    notes.append(
                        f"「{quotes[role]}」在旁白中重复，请用更完整的原话标出{name}。"
                    )
                    break
        else:
            if found:
                matches[role] = found[0]
            else:
                notes.append(f"旁白中找不到{name}「{quotes[role]}」，请核对实际口播。")

    # A sentence may do several jobs. The subject and its context may come in either order.
    if "bridge" in matches:
        for role in ("topic", "context"):
            if role in matches and matches[role] > matches["bridge"]:
                notes.append(
                    f"进入正题时还没有交代{ROLES[role]}。先给观众理解后面细节所需的背景。"
                )
    if "payoff" in matches and any(pos > matches["payoff"] for pos in matches.values()):
        notes.append("结尾回应早于引入。检查收尾是否回答了开头真正提出的问题。")
    return lines, matches, notes


def readthrough(story):
    """Read the lead into the first demonstration and compare it with the actual ending."""
    lines, matches, _ = narration_map(story)
    # With no annotations, read across the first cut instead of assuming the first shot suffices.
    intro = max(
        (matches[k][0] for k in ("topic", "context", "bridge") if k in matches),
        default=min(1, len(lines) - 1),
    )
    closing = matches.get("payoff", (len(lines) - 1, 0))[0]
    for i, (ref, spoken) in enumerate(lines):
        if i <= intro or i >= closing:
            yield f"> {ref}　{escape(spoken, quote=False)}"
            yield ""
        elif i == intro + 1:
            yield "…"
            yield ""
    for key, name in ROLES.items():
        if key in matches:
            ref = lines[matches[key][0]][0]
            quote = story["narrative"][key].replace("|", "")
            yield f"- {name}（{ref}）　{escape(quote, quote=False)}"


def review(story):
    """Prompts for a human editorial pass. Alternative story orders are always valid."""
    yield from narration_map(story)[2]
    seen = set()
    sidebars = []
    for i, ch in enumerate(story["chapters"], 1):
        label = short_title(ch)
        if label.endswith("…"):
            yield f"第 {i} 章导航名已截短。可用 short 写明本段在讲什么。"
        for j, shot in enumerate(ch["shots"], 1):
            if j == 1 or "marker" in shot:
                name = label if j == 1 else shot["marker"]
                if name in seen:
                    yield f"{i}.{j} 导航名「{name}」重复，请确认观众能区分各段。"
                seen.add(name)
            if shot["layout"] != "sequence":
                continue
            for k, b in enumerate(shot["items"], 1):
                text = [
                    l
                    for l in b.get("layers", [])
                    if l["type"] in ("text", "stamp", "counter")
                ]
                for left in (True, False):
                    column = [
                        l
                        for l in text
                        if (l.get("x", 800) < 595 if left else l.get("x", 800) > 1005)
                    ]
                    if len({int(l.get("y", 0) // 60) for l in column}) >= 3:
                        sidebars.append(f"{i}.{j} 镜头 {k}")
                        break
    if sidebars:
        examples = "、".join(sidebars[:3])
        yield f"{examples}，共 {len(sidebars)} 处有多行侧栏文字。复核能否用主体变化或就地标注表达。"


def timecode(t):
    h, m = divmod(int(t) // 60, 60)
    return (f"{h:02d}:" if h else "") + f"{m:02d}:{int(t) % 60:02d}"


def plan(story):
    """A silent paper edit. Keep editorial fields out of the speech service and captions."""

    def cell(text):
        return escape(text, quote=False).replace("|", "&#124;")

    chapters = story["chapters"]
    lines = [
        "# " + cell(story["title"]),
        "",
        "## 观众与问题",
        "",
        "- 观众和已有认识　"
        + cell(story.get("audience", "待确认观众熟悉什么、可能误会什么。")),
        "- 讲述目的　" + cell(story.get("intent", story["title"])),
        "- 预期答案　" + cell(story.get("answer", "复核片尾能否回答开头的问题。")),
        "",
        "## 首尾对读",
        "",
        "先遮住标题和画面，连读引入和转场。只听这些话，能说清这条片讲什么、为什么要看接下来的例子吗？",
        "",
        *readthrough(story),
        "",
        "## 叙事顺序",
        "",
    ]
    for i, ch in enumerate(chapters, 1):
        purpose = ch.get("point", ch["title"])
        titles = [short_title(ch), *(s["marker"] for s in ch["shots"] if "marker" in s)]
        lines.append(f"{i}. **{cell(' → '.join(titles))}**　{cell(purpose)}")
    lines.extend(
        [
            "",
            "## 旁白与画面对照",
            "",
            "| 段落 | 旁白 | 让观众看见什么 |",
            "| --- | --- | --- |",
        ]
    )
    missing = []
    sources = {}
    for i, ch in enumerate(chapters, 1):
        section = short_title(ch)
        for j, shot in enumerate(ch["shots"], 1):
            section = shot.get("marker", section)
            voice = cell(shot["say"].replace("|", ""))
            visual = shot.get("visual")
            if not visual:
                missing.append(f"{i}.{j}")
                labels = [
                    item.get("label") or item.get("kind") or item.get("icon", "")
                    for item in shot["items"]
                ]
                visual = "现有分镜　" + " → ".join(filter(None, labels)) if labels else "在项目中设计画面"
            reaction = presenter.describe(shot)
            if reaction:
                visual += "　" + reaction
            lines.append(f"| {i}.{j}　{cell(section)} | {voice} | {cell(visual)} |")
            for b in [shot, *shot["items"]]:
                if b.get("source"):
                    sources.setdefault(b["source"], set()).add((i, j))
    direction = []
    for i, ch in enumerate(chapters, 1):
        for j, shot in enumerate(ch["shots"], 1):
            ref = f"{i}.{j}"
            emphasis = " / ".join(shot.get("emphasis", []))
            note = shot.get("instruct", "")
            anchor = story.get("voice_anchor") == ref
            if emphasis or note or anchor or shot.get("speaker"):
                speaker = shot.get("speaker") or ("录音" if "audio" in shot else story.get("speaker", ""))
                direction.append(f"| {ref}{' · 基准' if anchor else ''} | {cell(speaker)} | {cell(emphasis)} | {cell(note)} |")
    if direction or story.get("instruct") or story.get("speaker"):
        lines.extend(["", "## 配音导演", ""])
        if story.get("speaker"):
            lines.extend(["指定音色　" + cell(story["speaker"]), ""])
        if story.get("instruct"):
            lines.extend(["全片读法　" + cell(story["instruct"]), ""])
        if direction:
            lines.extend(["| 段落 | 音色 | 逻辑重音 | 段内读法 |", "| --- | --- | --- | --- |", *direction])
    if sources:
        lines.extend(["", "## 材料与口径", ""])
        for source, places in sources.items():
            refs = "、".join(f"{i}.{j}" for i, j in sorted(places))
            entry = (
                f"[资料来源]({source})"
                if re.fullmatch(r"https?://[^()\s<>]+", source)
                else cell(source)
            )
            lines.append(f"- {refs}　{entry}")
    lines.extend(
        [
            "",
            "## 开录前复核",
            "",
            "- 进入第一个例子、数字或术语之前，观众已经知道它在说明什么吗？",
            "- 第一幅画能帮助定位主题吗？去掉标题后，旁白还能独立成立吗？",
            "- 上一段的发现为什么会引出下一段？哪一步可以留给观众先猜？",
            "- 哪一幅画能让人查证结论？去掉说明文字后，还看得出发生了什么吗？",
            "- 片尾是否用开头的对象给出答案，并交代证据的适用范围？",
        ]
    )
    if missing:
        lines.append(
            "- 以下段落还可补充 visual，说明证据怎样出现　" + "、".join(missing)
        )
    lines.extend("- " + cell(note) for note in story.get("warnings", []))
    return "\n".join(lines) + "\n"


def write_plan(story, work):
    path = work / "plan.md"
    path.write_text(plan(story), encoding="utf8")
    return path


def write_notes(story, work):
    marks = [f"{timecode(s['start'])} {s['short']}" for s in story["segments"]]
    (work / "chapters.txt").write_text("\n".join(marks) + "\n", encoding="utf8")
    notes = [
        "# " + story["title"],
        "",
        story.get("intent", ""),
        "",
        "## 首尾对读",
        "",
        "不看画面，听到转场时能说出主题、来由和为什么要看这个例子吗？片尾给出了什么回答？",
        "",
        *readthrough(story),
        *("- " + note for note in story.get("warnings", [])),
    ]
    for ch in story["chapters"]:
        notes.extend(["", f"## {timecode(ch['start'])} {ch['title']}", ""])
        if ch.get("point"):
            notes.extend([ch["point"], ""])
        for j, shot in enumerate(ch["shots"]):
            if "marker" in shot:
                cut = (ch["shots"][j - 1]["end"] + shot["start"]) / 2
                notes.extend([f"### {timecode(cut)} {shot['marker']}", ""])
            notes.extend([shot["say"].replace("|", ""), ""])
    (work / "review.md").write_text("\n".join(notes), encoding="utf8")


# Background, reading color, accent. Each director may supply a per-frame palette.
PAPER = (art.BG, art.N, art.T)


def tint(a, b, strength):
    """Mix two palette colors, keeping a consistent foreground on both sides of the playhead."""
    return "#" + "".join(
        f"{round(int(a[i : i + 2], 16) * (1 - strength) + int(b[i : i + 2], 16) * strength):02x}"
        for i in (1, 3, 5)
    )


class Navigation:
    """One thin, labeled track. Never make a second row for a dense outline."""

    TOP, HEIGHT, SIZE = 872, 28, 18
    CENTER = TOP + HEIGHT / 2 - 1

    def __init__(self, story):
        self.times = [s["start"] for s in story["segments"]]
        self.length = story["duration"]
        self.x = [1600 * t / self.length for t in self.times] + [1600]
        self.labels = [s["short"] for s in story["segments"]]
        f = art.font(self.SIZE, 730)
        self.widths = [f.measureText(label) + 19 for label in self.labels]
        self.tight = [b - a < w for a, b, w in zip(self.x, self.x[1:], self.widths)]
        self.dense = any(self.tight)

    def draw(self, t, colors):
        bg, ink, accent = colors
        active = max(0, bisect_right(self.times, t) - 1)
        count = len(self.labels)
        head = 1600 * art.clamp(t / self.length)
        # Keep space for text within the fill. A 2px high-contrast edge marks the exact position.
        base = tint(bg, ink, 0.095)
        highlight = tint(bg, accent, 0.16)
        fill = tint(bg, accent, 0.36)
        art.rect(0, self.TOP, 1600, self.HEIGHT, base)
        art.rect(
            self.x[active],
            self.TOP,
            self.x[active + 1] - self.x[active],
            self.HEIGHT,
            highlight,
        )
        art.rect(0, self.TOP, head, self.HEIGHT, fill)
        art.rect(0, self.TOP, head, 2, accent)
        art.rect(max(0, head - 1), self.TOP, 2, self.HEIGHT, accent, a=0.56)
        for x in self.x[1:-1]:
            art.rect(x - 1.5, self.TOP, 3, self.HEIGHT, bg)

        # If the active name will not fit, float just its name over adjacent slivers inside
        # the track. The time boundaries remain visible above and below this inscription.
        left, right = -1, -1
        if self.tight[active]:
            legend = f"{active + 1}/{count}   {self.labels[active]}"
            w = art.font(self.SIZE, 740).measureText(legend) + 24
            cx = min(
                1600 - w / 2, max(w / 2, (self.x[active] + self.x[active + 1]) / 2)
            )
            left, right = cx - w / 2, cx + w / 2
            art.rect(left, self.TOP + 3, w, self.HEIGHT - 6, highlight)
            art.text(legend, cx, self.CENTER, self.SIZE, ink, 740, maxw=w - 12)
        for j, (a, b) in enumerate(zip(self.x, self.x[1:])):
            center = (a + b) / 2
            half = self.widths[j] / 2
            if self.tight[j] or (center + half > left and center - half < right):
                continue
            current = j == active
            art.text(
                self.labels[j],
                center,
                self.CENTER,
                self.SIZE,
                ink,
                760 if current else 540,
                a=1 if current else 0.79,
                maxw=b - a - 14,
            )


def caption(shot, t, style, dark=False, max_width=1500):
    """Keep open captions in the same safe band in every scene."""
    cap = next((c for c in shot["captions"] if c["start"] <= t < c["end"]), None)
    if cap is None:
        return
    txt = cap["text"]
    size = 39
    width = min(max_width, art.font(size, 600).measureText(txt) + 64)
    if not dark:
        color = {"technical": "#122E34", "documentary": "#161616"}.get(style, art.N)
        radius = {"technical": 31, "documentary": 1}.get(style, 18)
        art.rect(800 - width / 2, 782, width, 66, color, radius, a=0.96)
    art.text(txt, 800, 815, size, art.W, 600, maxw=width - 56)
