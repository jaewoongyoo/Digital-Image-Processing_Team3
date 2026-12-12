"""Build note-density variants from a song's Normal chart."""
from heapq import heappop, heappush

MIN_HARD_GAP = 0.135
HARD_PATTERN_SIZE = 16
HARD_HOLD_LENGTH = .65


def tap_only(notes):
    taps = []
    seen_times = set()
    # A chart can start a TAP and a HOLD together. Keep the authored TAP.
    for note in sorted(notes, key=lambda note: (note['time'], note['type'] != 'tap')):
        if note['time'] in seen_times:
            continue
        seen_times.add(note['time'])
        if note['type'] == 'tap':
            taps.append(note)
        else:
            lane = note['lanes'][0] if note['type'] == 'chord' else note['lane']
            taps.append(dict(id=note['id'], type='tap', lane=lane, time=note['time']))
    return taps


def hard_patterns(notes):
    """Place special notes on existing beats in an all-TAP chart."""
    patterned = []
    for start in range(0, len(notes), HARD_PATTERN_SIZE):
        section = [note.copy() for note in notes[start:start + HARD_PATTERN_SIZE]]
        hold_interval = None
        # Prefer a clear gap, then allow taps on other lanes during the hold.
        pairs = sorted(zip(section, section[1:]),
                       key=lambda pair: pair[1]['time'] - pair[0]['time'], reverse=True)
        for note, following in pairs:
            time = note['time']
            room = following['time'] - time - MIN_HARD_GAP
            duration = round(min(1.2, max(HARD_HOLD_LENGTH, room)), 3)
            end = time + duration
            if end + MIN_HARD_GAP > section[-1]['time'] + 1e-9:
                continue
            occupied = {other['lane'] for other in section if time < other['time'] <= end}
            preferred_lanes = [(note['lane'] + offset) % 4 for offset in range(4)]
            lane = next((candidate for candidate in preferred_lanes if candidate not in occupied), None)
            if lane is not None:
                note.update(type='hold', lane=lane, duration=duration)
                hold_interval = (time, end)
                break
        middle = len(section) // 2
        for note in section[middle:] + section[:middle]:
            if hold_interval is None or not hold_interval[0] <= note['time'] <= hold_interval[1]:
                lane = note.pop('lane')
                note.update(type='chord', lanes=[lane, (lane + 2) % 4])
                break
        patterned.extend(section)
    return patterned


def apply_difficulty(chart, difficulty):
    notes = chart['notes']
    if not notes:
        return chart
    if difficulty in ('normal', 'easy') and any(note['type'] != 'tap' for note in notes):
        notes = tap_only(notes)
        chart = {**chart, 'notes': notes}
    if difficulty == 'normal':
        return chart
    if difficulty == 'easy':
        count = max(1, round(len(notes) * 0.8))
        # Thin the whole chart evenly so later sections still have notes.
        selected = [notes[index * len(notes) // count] for index in range(count)]
        return {**chart, 'notes': selected}

    if all(note['type'] == 'tap' for note in notes):
        notes = hard_patterns(notes)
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
