import json
import math
from pathlib import Path


def load_chart(path):
    path = Path(path).resolve()
    data = json.loads(path.read_text(encoding="utf-8"))
    notes = sorted(data["notes"], key=lambda n: n["time"])
    ids = set()
    occupied_until = -1.0
    for note in notes:
        if note["id"] in ids:
            raise ValueError("Duplicate note ID")
        ids.add(note["id"])
        kind = note["type"]
        lanes = note.get("lanes") if kind == "chord" else [note.get("lane")]
        if kind == "chord" and (not isinstance(lanes, list) or len(lanes) != 2 or lanes[0] == lanes[1]):
            raise ValueError("CHORD requires two distinct lanes")
        if kind not in ("tap", "hold", "chord") or any(
            type(lane) is not int or lane not in range(4) for lane in lanes
        ):
            raise ValueError("Invalid note type or lane")
        if not math.isfinite(note["time"]) or note["time"] < 0:
            raise ValueError("Invalid note time")
        if note["time"] <= occupied_until:
            raise ValueError("Chart contains overlapping notes")
        duration = note.get("duration", 0)
        if kind == "hold" and (not math.isfinite(duration) or duration <= 0):
            raise ValueError("HOLD requires positive duration")
        occupied_until = note["time"] + (duration if kind == "hold" else 0)
        note["state"] = "pending"
    data["notes"] = notes
    audio = Path(data["audio"])
    data["audio"] = str(audio if audio.is_absolute() else path.parent / audio)
    return data
