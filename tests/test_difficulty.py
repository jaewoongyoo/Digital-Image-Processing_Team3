import unittest

from game.difficulty import apply_difficulty


class DifficultyTests(unittest.TestCase):
    def test_normal_keeps_authored_hold_and_converts_only_the_chord(self):
        hold = dict(id=1, type='hold', lane=0, time=1., duration=2.)
        tap = dict(id=2, type='tap', lane=2, time=1.)
        chord = dict(id=3, type='chord', lanes=[2, 3], time=4.)
        chart = dict(notes=[hold, tap, chord])
        notes = apply_difficulty(chart, 'normal')['notes']
        self.assertEqual(notes, [hold, tap, dict(id=3, type='tap', lane=2, time=4.)])
        self.assertEqual(chord['type'], 'chord')

    def test_holds_reserve_both_lanes_on_their_side_including_endpoints(self):
        for difficulty in ('normal', 'hard'):
            for lane in range(4):
                with self.subTest(difficulty=difficulty, lane=lane):
                    neighbor = lane ^ 1
                    hold = dict(id=1, type='hold', lane=lane, time=1., duration=2.)
                    taps = [dict(id=i, type='tap', lane=neighbor, time=t)
                            for i, t in enumerate((.99, 1., 2., 3., 3.01), 2)]
                    free = dict(id=7, type='tap', lane=3 - lane, time=2.5)
                    chart = dict(notes=[*taps, hold, free])
                    notes = apply_difficulty(chart, difficulty)['notes']
                    by_id = {n['id']: n for n in notes}
                    self.assertEqual(by_id[1], hold)
                    self.assertEqual(by_id[7], free)
                    for tap in taps:
                        expected = 3 - neighbor if 1. <= tap['time'] <= 3. else neighbor
                        self.assertEqual(tap['lane'], neighbor)
                        self.assertEqual(by_id[tap['id']], dict(tap, lane=expected))

    def test_generated_charts_route_taps_to_the_free_side(self):
        taps = [dict(id=i, type='tap', lane=i % 4, time=i * .25) for i in range(96)]
        for difficulty in ('normal', 'hard'):
            notes = apply_difficulty(dict(notes=taps), difficulty)['notes']
            holds = [n for n in notes if n['type'] == 'hold']
            self.assertTrue(holds)
            for hold in holds:
                end = hold['time'] + hold['duration']
                during = [n for n in notes if n['type'] == 'tap' and hold['time'] <= n['time'] <= end]
                self.assertTrue(during)
                for tap in during:
                    self.assertNotEqual(tap['lane'] // 2, hold['lane'] // 2)

    def test_normal_promotes_taps_without_conflicts_or_moving_beats(self):
        taps = [dict(id=i, type='tap', lane=0, time=i * .25) for i in range(48)]
        chart = dict(notes=taps)
        notes = apply_difficulty(chart, 'normal')['notes']
        self.assertEqual([(n['id'], n['time']) for n in notes], [(n['id'], n['time']) for n in taps])
        self.assertTrue(all(n['type'] == 'tap' for n in taps))
        holds = [n for n in notes if n['type'] == 'hold']
        self.assertEqual(len(holds), 2)
        for hold in holds:
            end = hold['time'] + hold['duration']
            self.assertNotEqual(hold['lane'], 0)
            self.assertLess(end, notes[-1]['time'])
        self.assertEqual({n['type'] for n in notes}, {'tap', 'hold'})
        self.assertEqual({n['type'] for n in apply_difficulty(chart, 'easy')['notes']}, {'tap'})
        self.assertEqual({n['type'] for n in apply_difficulty(chart, 'hard')['notes']},
                         {'tap', 'hold', 'chord'})

    def test_normal_skips_a_section_too_short_for_a_hold(self):
        chart = dict(notes=[dict(id=i, type='tap', lane=i, time=i * .25) for i in range(3)])
        self.assertEqual(apply_difficulty(chart, 'normal'), chart)
