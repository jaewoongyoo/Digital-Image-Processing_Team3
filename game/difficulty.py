"""Build note-density variants from a song's Normal chart."""
from heapq import heappop, heappush

MIN_HARD_GAP = 0.135


def apply_difficulty(chart, difficulty):
    notes = chart['notes']
    if difficulty == 'normal' or not notes:
        return chart
    if difficulty == 'easy':
        count = max(1, round(len(notes) * 0.8))
        # Thin the whole chart evenly so later sections still have notes.
        selected = [notes[index * len(notes) // count] for index in range(count)]
        return {**chart, 'notes': selected}

    extra = (len(notes) + 1) // 2
    next_id = max(note['id'] for note in notes) + 1
    gaps = []
    covered_until = 0.0
    for left, right in zip(notes, notes[1:]):
        covered_until = max(covered_until, left['time'] + left.get('duration', 0))
        end = right['time']
        if end - covered_until >= 2 * MIN_HARD_GAP:
            lane = left['lanes'][0] if left['type'] == 'chord' else left['lane']
            heappush(gaps, (covered_until - end, covered_until, end, (lane + 1) % 4))

    added = []
    while gaps and len(added) < extra:
        _, start, end, lane = heappop(gaps)
        time = round((start + end) / 2, 6)
        if min(time - start, end - time) < MIN_HARD_GAP - 1e-9:
            continue
        added.append(dict(id=next_id, type='tap', lane=lane, time=time))
        next_id += 1
        for left, right in ((start, time), (time, end)):
            if right - left >= 2 * MIN_HARD_GAP:
                heappush(gaps, (left - right, left, right, (lane + 1) % 4))

    return {**chart, 'notes': sorted(notes + added, key=lambda note: note['time'])}
