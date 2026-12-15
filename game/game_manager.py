from collections import deque

from gesture.judgement import CAMERA_HOLD_WINDOW, GOOD_WINDOW, judge
from settings import CHORD_WINDOW

HOLD_RELEASE_GRACE = 0.22
HOLD_TRACKING_GRACE = 0.28
KEY_RELEASE_GRACE = 0.20


def _good_window(note, camera):
    return CAMERA_HOLD_WINDOW if camera and note["type"] == "hold" else GOOD_WINDOW


class GameManager:
    def __init__(self, notes):
        self.notes = [dict(n, state="pending") for n in notes]
        self.score = self.combo = self.max_combo = 0
        self.counts = {"PERFECT": 0, "GOOD": 0, "MISS": 0}
        self.success = {"tap": 0, "hold": 0}
        if any(note["type"] == "chord" for note in self.notes):
            self.success["chord"] = 0
        self._chord_hits = {}
        self.active = None
        self.last_valid = None
        self.release_since = None
        self.feedback = "READY"
        self.judgements = deque(maxlen=64)

    def result(self, note, grade):
        previous_score = self.score
        kind = note["type"]
        if kind == "chord":
            self._chord_hits.pop(note["id"], None)
        note["state"] = "miss" if grade == "MISS" else "complete"
        self.counts[grade] += 1
        self.feedback = grade
        if grade == "MISS":
            self.combo = 0
        else:
            points = 300 if grade == "PERFECT" else 100
            if kind == "hold":
                points += 300
            elif kind == "chord":
                points *= 2
            self.score += points
            self.combo += 1
            self.max_combo = max(self.max_combo, self.combo)
            self.success[kind] += 1

        lanes = tuple(note["lanes"]) if kind == "chord" else (note["lane"],)
        self.judgements.append(dict(
            sequence=sum(self.counts.values()), grade=grade, kind=kind,
            lanes=lanes, points=self.score - previous_score, combo=self.combo,
        ))

    @property
    def pending_chord_ids(self):
        return frozenset(self._chord_hits)

    def hit(self, lane, now, *, kind=None, hand=None):
        if self.active is not None:
            holding_hand = self.active["hand"]
            allowed_hands = {None} if holding_hand is None else {"Left", "Right"} - {holding_hand}
            if lane == self.active["lane"] or hand not in allowed_hands:
                return False
        candidates = []
        for note in self.notes:
            error = abs(note["time"] - now)
            if note["state"] != "pending" or error > _good_window(note, hand is not None) + 1e-9:
                continue
            note_type = note["type"]
            if self.active is not None and note_type != "tap":
                continue
            if note_type == "chord":
                if lane not in note["lanes"] or kind not in (None, "tap"):
                    continue
                first = self._chord_hits.get(note["id"])
                if first is not None and now - first[1] <= CHORD_WINDOW + 1e-9:
                    first_lane, first_time, first_hand = first
                    both_keys = first_hand is None and hand is None
                    both_hands = {first_hand, hand} == {"Left", "Right"}
                    if lane != first_lane and (both_keys or both_hands):
                        self.result(note, judge(max(error, abs(first_time - note["time"]))))
                        return True
                    continue
            elif lane != note["lane"] or (kind is not None and note_type != kind):
                continue
            candidates.append(note)
        if not candidates:
            return False
        note = min(candidates, key=lambda n: abs(n["time"] - now))
        if note["type"] == "chord":
            self._chord_hits[note["id"]] = (lane, now, hand)
            return True
        grade = judge(now - note["time"], good_window=_good_window(note, hand is not None))
        note["hand"] = hand
        if note["type"] == "hold":
            note["state"] = "holding"
            note["grade"] = grade
            self.active, self.last_valid = note, now
            self.release_since = None
            self.feedback = "HOLDING"
        else:
            self.result(note, grade)
        return True

    def update(self, now, held_lane, *, hold_released=False, camera_active=False):
        if self.active is not None:
            note = self.active
            end = note["time"] + note["duration"]
            # Evaluate only the interval through the scheduled end.
            check_time = min(now, end)
            if hold_released and self.release_since is None:
                self.release_since = now
            # Only the original fist returning to its lane clears a suspected release.
            released = (self.release_since is not None and
                        check_time - self.release_since > HOLD_RELEASE_GRACE + 1e-9)
            grace = HOLD_TRACKING_GRACE if note["hand"] is not None else KEY_RELEASE_GRACE
            tracking_lost = check_time - self.last_valid > grace + 1e-9
            if tracking_lost or released:
                self.result(note, "MISS")
                self.active = None
            elif now >= end:
                self.result(note, note["grade"])
                self.active = None
            elif held_lane == note["lane"]:
                self.last_valid = check_time
                self.release_since = None
        for note in self.notes:
            if (note["state"] == "pending" and
                    now - note["time"] > _good_window(note, camera_active) + 1e-9):
                self.result(note, "MISS")

    @property
    def finished(self):
        return all(n["state"] in ("complete", "miss") for n in self.notes)
