"""Strict storyboard input. Check all chapters before making any speech request."""

import itertools
import json
import re
from pathlib import Path

import docmodel
import presenter
import speech
from art import ICONS
from narration import plain
from stage import LAYOUTS, TONES
from storyline import short_title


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


def check_rate(rate, where):
    require(
        re.fullmatch(r"[+-]\d{1,2}%", line(rate, 4, where + " rate")) and -30 <= int(rate[:-1]) <= 30,
        f"{where} use a rate from -30% to +30%",
    )


def validate(obj, base):
    presenter.normalize(obj, "story")
    # An outline without layout names is a project script. Legacy layouts keep their look.
    if "style" not in obj and isinstance(obj.get("chapters"), list):
        shots = [sh for ch in obj["chapters"] if isinstance(ch, dict) and isinstance(ch.get("shots"), list)
                 for sh in ch["shots"] if isinstance(sh, dict)]
        if shots and all(sh.get("layout", "custom") == "custom" for sh in shots):
            obj["style"] = "custom"
    custom = obj.get("style") == "custom"
    mapping(obj, "title series chapters voice rate pace style music sfx subtitles intent audience answer narrative "
            "engine qwen_size speaker instruct seed voice_anchor presenter presenter_corner presenter_size", "story")
    require(obj.get("presenter_corner", "bottom-right") in presenter.CORNERS, "Unknown presenter_corner")
    require(number(obj.get("presenter_size", .20), .12, .26), "presenter_size must be 0.12–0.26")
    if "narrative" in obj:
        mapping(obj["narrative"], "topic context bridge payoff", "story narrative")
        for role, quote in obj["narrative"].items():
            line(quote, 180, "narrative " + role)
            require(plain(quote), f"narrative {role} needs a spoken phrase")
    for key in ("audience", "intent", "answer"):
        if key in obj:
            line(obj[key], 180, "story " + key)
    docmodel.validate_style(obj, base)
    line(obj.get("title"), 60, "title")
    if "series" in obj:
        line(obj["series"], 12, "series")
    voice = obj.get("voice", speech.EDGE_VOICE)
    pace = obj.get("pace", "standard")
    require(pace in ("standard", "brisk"), "pace must be standard or brisk")
    check_rate(obj.setdefault("rate", "+8%" if pace == "brisk" else "-3%"), "story")
    require(re.fullmatch(r"[a-zA-Z0-9-]+", line(voice, 80, "voice")), "Invalid voice ID")
    chapters = obj.get("chapters")
    require(isinstance(chapters, list) and 1 <= len(chapters) <= 60, "Use 1–60 chapters")
    for i, ch in enumerate(chapters):
        mapping(ch, "title short point shots", f"chapter {i + 1}")
        if "short" in ch:
            line(ch["short"], 8, f"chapter {i+1} short")
        if "point" in ch:
            line(ch["point"], 160, f"chapter {i+1} point")
        line(ch.get("title"), 24, f"chapter {i + 1} title")
        require(isinstance(ch.get("shots"), list) and ch["shots"], f"Chapter {i + 1} requires shots")
        for j, shot in enumerate(ch["shots"]):
            ref = f"shot {i + 1}.{j + 1}"
            presenter.normalize(shot, ref, obj)
            common = "say pause audio cuts marker visual rate speaker instruct seed emphasis presenter presenter_corner gestures"
            if custom:
                mapping(shot, common + " layout cues data source", ref)
                require(shot.setdefault("layout", "custom") == "custom", f"{ref} omit layout for custom art")
                shot["items"] = []
                if "source" in shot:
                    line(shot["source"], 500, ref + " source")
            else:
                mapping(shot, common + " layout items note tag scene words focus layers input", ref)
            require(shot.get("presenter_corner", "bottom-right") in presenter.CORNERS, f"{ref} invalid presenter_corner")
            if "rate" in shot:
                require("audio" not in shot, f"{ref} rate only applies to synthesized speech")
                check_rate(shot["rate"], ref)
            if "visual" in shot:
                line(shot["visual"], 180, ref + " visual")
            if "marker" in shot:
                require(j > 0, f"{ref} use chapter short for the first shot")
                line(shot["marker"], 8, ref + " marker")
            layout = shot.get("layout")
            require(isinstance(layout, str) and (custom or layout in LAYOUTS or layout == "sequence"),
                    f"{ref} layouts: {list(LAYOUTS)} or sequence")
            if layout == "sequence":
                require(obj.get("style") in ("documentary", "technical"),
                        f"{ref} sequence needs style documentary or technical")
            if layout == "cover":
                require(
                    i == 0 and len(ch["shots"]) == 1 and "tag" not in shot,
                    f"{ref} put the cover alone in chapter one, without tag",
                )
            if layout == "scene":
                require(shot.get("scene") in ("attention", "stack"), f"{ref} scenes: attention, stack")
                if shot["scene"] == "attention":
                    words = shot.get("words")
                    require(
                        isinstance(words, list) and 2 <= len(words) <= 5,
                        f"{ref} attention needs 2–5 words",
                    )
                    for word in words:
                        line(word, 4, ref + " word")
                    require(
                        type(shot.get("focus", 0)) is int and 0 <= shot.get("focus", 0) < len(words),
                        f"{ref} focus is a word index",
                    )
                    require(
                        len(shot.get("items", [])) == len(words) - 1,
                        f"{ref} attention needs one weight item per non-focus word",
                    )
                else:
                    require(
                        2 <= len(shot.get("items", [])) <= 3, f"{ref} stack needs encoder, decoder, output items"
                    )
                    if "layers" in shot:
                        require(
                            type(shot["layers"]) is int and 3 <= shot["layers"] <= 8,
                            f"{ref} stack layers must be an integer from 3 to 8",
                        )
                    if "input" in shot:
                        line(shot["input"], 4, ref + " input")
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
            emphasis = shot.get("emphasis", [])
            require(isinstance(emphasis, list), f"{ref} emphasis must be a list of spoken phrases")
            targets = set()
            for phrase in emphasis:
                target = plain(line(phrase, 180, ref + " emphasis"))
                transcript = plain(spoken)
                require(target and target not in targets and target in transcript
                        and transcript.find(target) == transcript.rfind(target),
                        f"{ref} choose distinct, unambiguous emphasis phrases from say")
                targets.add(target)
            gestures = shot.get("gestures", [])
            require(isinstance(gestures, list), f"{ref} gestures must be a list")
            for n, cue in enumerate(gestures, 1):
                where = f"{ref} gesture {n}"
                mapping(cue, "at action", where)
                require(isinstance(cue.get("action"), str) and cue["action"] in presenter.POSE,
                        f"{where} choose from {tuple(presenter.POSE)}")
                require("at" in cue, f"{where} requires at")
                docmodel.timing(cue, shot, where)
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
            if custom:
                require(isinstance(shot.get("cues", {}), dict), f"{ref} cues must map names to anchors")
                for name, at in shot.get("cues", {}).items():
                    line(name, 80, ref + " cue")
                    docmodel.timing({"at": at}, shot, f"{ref} cues.{name}")
                continue
            if layout == "sequence":
                docmodel.validate_sequence(shot, base, ref, obj["style"])
                continue
            lo, hi = LAYOUTS[layout]
            items = shot.get("items")
            require(isinstance(items, list) and lo <= len(items) <= hi, f"{ref} needs {lo}–{hi} items")
            for k, item in enumerate(items):
                loc = f"{ref} item {k + 1}"
                mapping(item, "icon label tone at count", loc)
                if "label" in item:
                    line(item["label"], 14 if layout != "cover" else 16, loc + " label")
                else:
                    item["label"] = ""
                icon = item.get("icon")
                if icon is None and layout == "scene":
                    item["icon"] = "image"
                elif isinstance(icon, str) and icon.startswith("net:"):
                    require(
                        re.fullmatch(r"net:[a-z0-9-]+:[a-z0-9-]+", icon),
                        f"{loc} use net:prefix:name from iconify.design",
                    )
                else:
                    require(
                        isinstance(icon, str) and icon in ICONS,
                        f"{loc} choose one of {sorted(ICONS)}, or net:prefix:name",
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
    if "voice_anchor" in obj:
        ref = line(obj["voice_anchor"], 32, "voice_anchor")
        require(any(ref == f"{i}.{j}" for i, ch in enumerate(chapters, 1)
                    for j in range(1, len(ch["shots"]) + 1)), "voice_anchor must identify an existing shot, e.g. 1.1")
    obj.setdefault("engine", speech.requested_engine(obj))
    speech.validate(obj)
    if obj["engine"] == "edge":
        obj.setdefault("voice", voice)
    return obj


def load(path, style=None, *, engine=None, speaker=None, qwen_size=None):
    obj = json.loads(path.read_text("utf-8-sig"))
    if isinstance(obj, dict):
        for k, value in (("style", style), ("engine", engine), ("speaker", speaker), ("qwen_size", qwen_size)):
            if value is not None:
                obj[k] = value
    return validate(obj, path.parent)


def lines(story):
    yield story.get("series", "")
    for ch in story["chapters"]:
        yield ch["title"]
        yield short_title(ch)
        for shot in ch["shots"]:
            yield shot.get("marker", "")
            yield shot["say"].replace("|", "")
            yield shot.get("note", "")
            yield shot.get("tag", "")
            yield from shot.get("words", [])
            yield shot.get("input", "")
            if shot["layout"] == "sequence":
                yield from docmodel.strings(shot)
            else:
                for item in shot["items"]:
                    yield item["label"]
