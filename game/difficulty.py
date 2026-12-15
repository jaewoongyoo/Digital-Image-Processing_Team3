"""Build note-density variants from a song's Normal chart."""
from heapq import heappop, heappush

MIN_HARD_GAP = 0.135
NORMAL_PATTERN_SIZE = 24
HARD_PATTERN_SIZE = 16
MIN_HOLD_LENGTH = .65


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


def route_hold_taps(notes):
    """Reserve both lanes on the holding hand's side, including both endpoints."""
    result = []
    hold_end = -1.
    hold_side = None
    # A tap and a hold can start together in an authored chart.
    for note in sorted(notes, key=lambda n: (n['time'], n['type'] != 'hold')):
        if note['type'] == 'hold':
            hold_end = note['time'] + note['duration']
            hold_side = note['lane'] // 2
        elif (note['type'] == 'tap' and note['time'] <= hold_end + 1e-9
              and note['lane'] // 2 == hold_side):
            # Mirror 1 <-> 4 and 2 <-> 3 without modifying the source chart.
            note = dict(note, lane=3 - note['lane'])
        result.append(note)
    return result


def add_patterns(notes, *, include_chords):
    """Place one hold per section where possible, with chords only on Hard."""
    section_size = HARD_PATTERN_SIZE if include_chords else NORMAL_PATTERN_SIZE
    patterned = []
    for start in range(0, len(notes), section_size):
        section = [note.copy() for note in notes[start:start + section_size]]
        hold_interval = None
        # Prefer a clear gap. Route any remaining conflicts after building the chart.
        pairs = sorted(zip(section, section[1:]),
                       key=lambda pair: pair[1]['time'] - pair[0]['time'], reverse=True)
        for note, following in pairs:
            time = note['time']
            room = following['time'] - time - MIN_HARD_GAP
            duration = round(min(1.2, max(MIN_HOLD_LENGTH, room)), 3)
            end = time + duration
            if end + MIN_HARD_GAP > section[-1]['time'] + 1e-9:
                continue
            # On Normal leave time to reopen the hand before the next same-lane tap.
            blocked_until = end if include_chords else end + MIN_HARD_GAP - 1e-9
            occupied = {other['lane'] for other in section if time < other['time'] <= blocked_until}
            preferred_lanes = [(note['lane'] + offset) % 4 for offset in range(4)]
            lane = next((candidate for candidate in preferred_lanes if candidate not in occupied), None)
            if lane is not None:
                note.update(type='hold', lane=lane, duration=duration)
                hold_interval = (time, end)
                break
        if include_chords:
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
    if difficulty == 'normal':
        notes = [dict(id=n['id'], type='tap', lane=n['lanes'][0], time=n['time'])
                 if n['type'] == 'chord' else n for n in notes]
        if not any(n['type'] == 'hold' for n in notes):
            notes = add_patterns(notes, include_chords=False)
        return {**chart, 'notes': route_hold_taps(notes)}
    if difficulty == 'easy':
        notes = tap_only(notes)
        count = max(1, round(len(notes) * 0.8))
        # Thin the whole chart evenly so later sections still have notes.
        selected = [notes[index * len(notes) // count] for index in range(count)]
        return {**chart, 'notes': selected}

    if all(note['type'] == 'tap' for note in notes):
        notes = add_patterns(notes, include_chords=True)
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

    return {**chart, 'notes': route_hold_taps(notes + added)}
