"""Keep two short-lived hand identities independent of handedness flicker.

Left/Right become stable session slots, seeded from the model on acquisition.
They are not a guarantee of anatomical handedness. Ambiguous/far observations
are withheld rather than transferred to another live hand's HOLD state.
"""
from itertools import product
from math import dist

IDENTITY_MEMORY_SECONDS = .20


class HandIdentityTracker:
    def __init__(self):
        self.tracks = {}

    def update(self, observations, timestamp):
        self.tracks = {label: track for label, track in self.tracks.items()
                       if timestamp - track['time'] <= IDENTITY_MEMORY_SECONDS}
        labels = tuple(self.tracks)
        costs = {}
        for index, observation in enumerate(observations):
            for label, track in self.tracks.items():
                dt = max(0., timestamp - track['time'])
                predicted = tuple(p + v * min(dt, .12)
                                  for p, v in zip(track['center'], track['velocity']))
                distance = dist(predicted, observation['center'])
                # Permit a fast downstroke, but reject a new hand far from the
                # last position. Use handedness only as a weak tie breaker.
                gate = 95 + 1400 * dt
                if distance <= gate and dist(track['center'], observation['center']) <= gate:
                    penalty = .05 * observation.get('handedness_score', .5)
                    costs[index, label] = distance / gate + (
                        penalty if observation['reported_label'] != label else 0.)
        candidates = []
        for assignment in product((None,) + labels, repeat=len(observations)):
            assigned = [label for label in assignment if label is not None]
            if len(assigned) != len(set(assigned)):
                continue
            if any((index, label) not in costs for index, label in enumerate(assignment)
                   if label is not None):
                continue
            cost = sum(1.2 if label is None else costs[index, label]
                       for index, label in enumerate(assignment))
            candidates.append((cost, assignment))
        candidates.sort(key=lambda item: item[0])
        best = candidates[0]
        assignment = list(best[1])
        uncertain = set()
        for cost, alternative in candidates[1:]:
            if cost - best[0] >= .12:
                break
            for index, (first, second) in enumerate(zip(assignment, alternative)):
                if first != second and first is not None and second is not None:
                    uncertain.add(index)
        # Allocate once, then preserve identity even if the raw label changes.
        reserved = set(self.tracks)
        for index, label in enumerate(assignment):
            if index in uncertain:
                assignment[index] = None
                continue
            if label is None:
                available = [slot for slot in ('Left', 'Right') if slot not in reserved]
                preferred = observations[index]['reported_label']
                if available:
                    assignment[index] = preferred if preferred in available else available[0]
                    reserved.add(assignment[index])
        output = []
        for observation, label in zip(observations, assignment):
            if label is None:
                continue
            previous = self.tracks.get(label)
            velocity = (0., 0.)
            if previous is not None:
                dt = timestamp - previous['time']
                if dt > 0:
                    velocity = tuple(max(-1400., min(1400., (p - old) / dt))
                                     for p, old in zip(observation['center'], previous['center']))
            self.tracks[label] = dict(center=observation['center'], velocity=velocity, time=timestamp)
            output.append(dict(observation, label=label))
        return output
