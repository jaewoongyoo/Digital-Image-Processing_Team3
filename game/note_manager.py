import json
import math
from pathlib import Path


def load_chart(path):
    path = Path(path).resolve()
    data = json.loads(path.read_text(encoding="utf-8"))
    # At a shared start time, establish the HOLD before validating the TAP.
    notes = sorted(data["notes"], key=lambda n: (n["time"], n.get("type") != "hold"))
    ids = set()
    last_tap_or_chord_time = -1.0
    hold_lane, hold_until = None, -1.0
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
        start = note["time"]
        if not math.isfinite(start) or start < 0:
            raise ValueError("Invalid note time")
        if start <= last_tap_or_chord_time or (
            start <= hold_until and (kind != "tap" or lanes[0] == hold_lane)
        ):
            raise ValueError("Chart contains overlapping notes")
        duration = note.get("duration", 0)
        if kind == "hold" and (not math.isfinite(duration) or duration <= 0):
            raise ValueError("HOLD requires positive duration")
        if kind == "hold":
            hold_lane, hold_until = lanes[0], start + duration
        else:
            last_tap_or_chord_time = start
        note["state"] = "pending"
    data["notes"] = notes
    audio = Path(data["audio"])
    data["audio"] = str(audio if audio.is_absolute() else path.parent / audio)
    return data
