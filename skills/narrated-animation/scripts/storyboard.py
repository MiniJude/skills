"""Strict storyboard input. Check all chapters before making any speech request."""

import itertools
import json
import re
from pathlib import Path

from art import ICONS
from narration import plain
from stage import LAYOUTS, TONES


def require(cond, message):
    if not cond:
        raise ValueError(message)


def mapping(obj, keys, where):
    require(isinstance(obj, dict), f"{where} must be an object")
    extra = set(obj) - set(keys.split())
    require(not extra, f"{where} unknown fields: {sorted(extra)}")


def line(value, size, where):
    require(
        isinstance(value, str) and value.strip() and len(value) <= size and value.isprintable(),
        f"{where} needs 1–{size} printable characters on one line",
    )
    return value


def number(n, lo=0, hi=120):
    return type(n) in (int, float) and lo <= n <= hi


def validate(obj, base):
    mapping(obj, "title series chapters voice rate", "story")
    line(obj.get("title"), 60, "title")
    if "series" in obj:
        line(obj["series"], 12, "series")
    voice = obj.setdefault("voice", "zh-CN-XiaoxiaoNeural")
    rate = obj.setdefault("rate", "-3%")
    require(re.fullmatch(r"[a-zA-Z0-9-]+", line(voice, 80, "voice")), "Invalid voice ID")
    require(
        re.fullmatch(r"[+-]\d{1,2}%", line(rate, 4, "rate")) and -30 <= int(rate[:-1]) <= 30,
        "Use a rate from -30% to +30%",
    )
    chapters = obj.get("chapters")
    require(isinstance(chapters, list) and 1 <= len(chapters) <= 60, "Use 1–60 chapters")
    for i, ch in enumerate(chapters):
        mapping(ch, "title shots", f"chapter {i + 1}")
        line(ch.get("title"), 24, f"chapter {i + 1} title")
        require(isinstance(ch.get("shots"), list) and ch["shots"], f"Chapter {i + 1} requires shots")
        for j, shot in enumerate(ch["shots"]):
            ref = f"shot {i + 1}.{j + 1}"
            mapping(shot, "layout say items note tag pause audio cuts", ref)
            layout = shot.get("layout")
            require(isinstance(layout, str) and layout in LAYOUTS, f"{ref} layouts: {list(LAYOUTS)}")
            if layout == "cover":
                require(
                    i == 0 and len(ch["shots"]) == 1 and "tag" not in shot,
                    f"{ref} put the cover alone in chapter one, without tag",
                )
            if "tag" in shot:
                line(shot["tag"], 9, ref + " tag")
            if "note" in shot:
                line(shot["note"], 27 if layout == "cover" else 42, ref + " note")
            if "pause" in shot:
                require(
                    j + 1 < len(ch["shots"]) and number(shot["pause"], 0.24, 2),
                    f"{ref} pause applies between shots only, in seconds (0.24–2)",
                )
            spoken = line(shot.get("say"), 180, ref + " say")
            parts = spoken.split("|")
            require(
                all(plain(p) and len(p) <= 34 for p in parts),
                f"{ref} use | between nonempty caption phrases up to 34 characters",
            )
            if "audio" in shot:
                path = Path(line(shot["audio"], 400, ref + " audio"))
                require(
                    (base / path).is_file()
                    and path.suffix.lower() in {".wav", ".mp3", ".flac", ".m4a", ".aac"},
                    f"{ref} expected a local audio file",
                )
                cuts = shot.get("cuts", [])
                require(
                    isinstance(cuts, list)
                    and len(cuts) == len(parts) - 1
                    and all(number(x) for x in cuts)
                    and all(a < b for a, b in itertools.pairwise(cuts)),
                    f"{ref} supply one increasing cut time per | in the recording",
                )
            else:
                require("cuts" not in shot, f"{ref} cuts are for recorded audio only")
            lo, hi = LAYOUTS[layout]
            items = shot.get("items")
            require(isinstance(items, list) and lo <= len(items) <= hi, f"{ref} needs {lo}–{hi} items")
            for k, item in enumerate(items):
                loc = f"{ref} item {k + 1}"
                mapping(item, "icon label tone at count", loc)
                line(item.get("label"), 14 if layout != "cover" else 16, loc + " label")
                require(
                    isinstance(item.get("icon"), str) and item["icon"] in ICONS,
                    f"{loc} choose one of {sorted(ICONS)}",
                )
                tone = item.get("tone", "blue")
                require(isinstance(tone, str) and tone in TONES, f"{loc} tones: {list(TONES)}")
                if layout == "groups":
                    require(
                        type(item.get("count")) is int and 1 <= item["count"] <= 6,
                        f"{loc} groups need count from 1 to 6",
                    )
                else:
                    require("count" not in item, f"{loc} count is only used in groups")
                at = item.get("at", 0)
                if isinstance(at, str):
                    target = plain(at)
                    require(
                        "audio" not in shot and target and plain(spoken).count(target) == 1,
                        f"{loc} choose one unique phrase from say, or give seconds for a recording",
                    )
                else:
                    require(number(at), f"{loc} at must be a phrase or nonnegative seconds")
    return obj


def load(path):
    return validate(json.loads(path.read_text("utf-8-sig")), path.parent)


def lines(story):
    yield story.get("series", "")
    for ch in story["chapters"]:
        yield ch["title"]
        for shot in ch["shots"]:
            yield shot["say"].replace("|", "")
            yield shot.get("note", "")
            yield shot.get("tag", "")
            for item in shot["items"]:
                yield item["label"]
