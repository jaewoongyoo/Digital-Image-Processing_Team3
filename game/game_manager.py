from collections import deque

from gesture.judgement import judge
from settings import CHORD_WINDOW, HAND_CHORD_WINDOW


class GameManager:
    def __init__(self, notes, *, hand_timing_grace=0.):
        self.notes = [dict(n, state="pending") for n in notes]
        self.score = self.combo = self.max_combo = 0
        self.counts = {"PERFECT": 0, "GOOD": 0, "MISS": 0}
        self.success = {"tap": 0, "hold": 0}
        if any(note["type"] == "chord" for note in self.notes):
            self.success["chord"] = 0
        self._chord_hits = {}
        self.active = None
        self.last_valid = None
        self.feedback = "READY"
        # Bounded presentation events; the renderer never reconstructs scoring.
        self.judgements = deque(maxlen=64)
        self.hand_timing_grace = hand_timing_grace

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
        self.judgements.append(dict(
            sequence=sum(self.counts.values()), grade=grade, kind=kind,
            lanes=tuple(note['lanes'] if kind == 'chord' else [note['lane']]),
            points=self.score - previous_score,
        ))

    @property
    def pending_chord_ids(self):
        return frozenset(self._chord_hits)

    def hit(self, lane, now, *, kind=None, hand=None):
        grace = self.hand_timing_grace if hand is not None else 0.
        chord_window = HAND_CHORD_WINDOW if grace > 0 else CHORD_WINDOW
        if self.active is not None:
            holding_hand = self.active["hand"]
            allowed_hands = {None} if holding_hand is None else {"Left", "Right"} - {holding_hand}
            if lane == self.active["lane"] or hand not in allowed_hands:
                return False
        candidates = []
        for note in self.notes:
            error = abs(note["time"] - now)
            if note["state"] != "pending" or error > 0.2 + grace + 1e-9:
                continue
            note_type = note["type"]
            # A short HOLD cannot be started after its scheduled end just
            # because the assisted start window extends beyond that end.
            if note_type == 'hold' and now >= note['time'] + note['duration']:
                continue
            if self.active is not None and note_type != "tap":
                continue
            if note_type == "chord":
                if lane not in note["lanes"] or kind not in (None, "tap"):
                    continue
                first = self._chord_hits.get(note["id"])
                if first is not None and now - first[1] <= chord_window + 1e-9:
                    first_lane, first_time, first_hand = first
                    both_keys = first_hand is None and hand is None
                    both_hands = {first_hand, hand} == {"Left", "Right"}
                    if lane != first_lane and (both_keys or both_hands):
                        self.result(note, judge(max(error, abs(first_time - note["time"])), good_grace=grace))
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
        grade = judge(now - note["time"], good_grace=grace)
        note["hand"] = hand
        if note["type"] == "hold":
            note["state"] = "holding"
            note["grade"] = grade
            self.active, self.last_valid = note, now
            self.feedback = "HOLDING"
        else:
            self.result(note, grade)
        return True

    def update(self, now, held_lane, *, hold_released=False):
        if self.active is not None:
            note = self.active
            end = note["time"] + note["duration"]
            # Evaluate only the interval through the scheduled end.
            check_time = min(now, end)
            tracking_lost = check_time - self.last_valid > 0.2 + 1e-9
            if tracking_lost or (hold_released and now < end):
                self.result(note, "MISS")
                self.active = None
            elif now >= end:
                self.result(note, note["grade"])
                self.active = None
            elif held_lane == note["lane"]:
                self.last_valid = check_time
        for note in self.notes:
            if note["state"] == "pending" and now - note["time"] > 0.2 + self.hand_timing_grace + 1e-9:
                self.result(note, "MISS")

    @property
    def finished(self):
        return all(n["state"] in ("complete", "miss") for n in self.notes)
