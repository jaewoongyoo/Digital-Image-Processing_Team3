import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from gesture.gesture_detector import GestureDetector, HandMotionDetector
from gesture.judgement import judge
from game.game_manager import GameManager
from game.note_manager import load_chart
from vision.webcam import HandShapeTracker


class CoreTests(unittest.TestCase):
    def test_boundaries(self):
        self.assertEqual(judge(-0.1), 'PERFECT')
        self.assertEqual(judge(0.2), 'GOOD')
        self.assertEqual(judge(0.201), 'MISS')

    def test_strike_rearm_and_tracking_loss(self):
        detector = GestureDetector()
        self.assertIsNone(detector.update((80, 300), 0))
        self.assertEqual(detector.update((80, 450), 0.1), 0)
        self.assertIsNone(detector.update((80, 460), 0.2))
        detector.update(None, 0.3)
        self.assertIsNone(detector.update((80, 450), 0.4))

    def test_fist_starts_hold_once_until_reopened(self):
        detector = HandMotionDetector()
        fist = dict(label='Left', center=(240, 450), shape='FIST')
        open_hand = dict(fist, shape='OPEN')
        self.assertEqual(detector.update([open_hand], 0.0), ([], {}))
        self.assertEqual(detector.update([fist], 0.1), ([('hold', 1, 'Left')], {'Left': 1}))
        self.assertEqual(detector.update([fist], 0.2), ([], {'Left': 1}))
        self.assertEqual(detector.update([], 0.3), ([], {}))
        self.assertEqual(detector.update([fist], 0.4), ([], {'Left': 1}))
        self.assertEqual(detector.update([open_hand], 0.5), ([], {}))
        self.assertEqual(detector.update([fist], 0.6), ([('hold', 1, 'Left')], {'Left': 1}))

    def test_palm_strikes_use_each_hands_speed_and_position(self):
        detector = HandMotionDetector()
        left = dict(label='Left', center=(80, 300), shape='OPEN')
        right = dict(label='Right', center=(560, 300), shape='OPEN')
        detector.update([left, right], 0.0)
        self.assertEqual(detector.update([dict(left, center=(80, 440)),
                                          dict(right, center=(560, 415))], 0.1),
                         ([('tap', 0, 'Left'), ('tap', 3, 'Right')], {}))
        self.assertEqual(detector.update([dict(right, center=(560, 430))], 0.2), ([], {}))
        detector.update([right], 0.3)
        self.assertEqual(detector.update([dict(right, center=(560, 440))], 0.4),
                         ([('tap', 3, 'Right')], {}))

    def test_webcam_gestures_only_match_their_note_types(self):
        game = GameManager([dict(id=1, type='tap', lane=1, time=1.),
                            dict(id=2, type='hold', lane=1, time=2., duration=1.)])
        self.assertFalse(game.hit(1, 1., kind='hold', hand='Left'))
        self.assertTrue(game.hit(1, 1., kind='tap', hand='Right'))
        self.assertEqual(game.score, 300)
        self.assertEqual(game.notes[0]['hand'], 'Right')
        self.assertFalse(game.hit(1, 2., kind='tap', hand='Right'))
        self.assertTrue(game.hit(1, 2., kind='hold', hand='Left'))
        self.assertEqual(game.active['hand'], 'Left')
        self.assertEqual(game.score, 300)

    def test_hand_shape_uses_joint_distances_instead_of_screen_direction(self):
        for direction in (-1, 1):
            for tip_distance, expected in ((3, 'OPEN'), (0.5, 'FIST')):
                with self.subTest(direction=direction, expected=expected):
                    points = [SimpleNamespace(x=0, y=0, z=0) for _ in range(21)]
                    for pip, tip in ((6, 8), (10, 12), (14, 16), (18, 20)):
                        points[pip].y = direction
                        points[tip].y = tip_distance * direction
                    tracker = HandShapeTracker.__new__(HandShapeTracker)
                    tracker.confirmed_shape = {'Left': 'OPEN'}
                    tracker.release_streak = {'Left': 0}
                    shape = tracker.update_shape('Left', SimpleNamespace(landmark=points), dy=0)
                    self.assertEqual(shape, expected)

    def test_hold_and_single_judgement(self):
        game = GameManager([dict(id=1, type='hold', lane=1, time=1., duration=1.)])
        game.hit(1, 1.)
        for i in range(1, 11):
            game.update(1 + i / 10, 1)
        game.hit(1, 2.)
        self.assertEqual(game.score, 600)
        self.assertEqual(game.counts['PERFECT'], 1)

    def test_hold_loss_and_missed_note(self):
        game = GameManager([dict(id=1, type='hold', lane=1, time=1., duration=1.),
                            dict(id=2, type='tap', lane=0, time=3.)])
        game.hit(1, 1.)
        game.update(1.1, None)
        self.assertIsNotNone(game.active)
        game.update(1.21, None)
        game.update(3.21, None)
        self.assertEqual(game.counts['MISS'], 2)
        self.assertEqual(game.combo, 0)

    def test_releasing_fist_misses_after_release_grace(self):
        game = GameManager([dict(id=1, type='hold', lane=1, time=1., duration=1.)])
        game.hit(1, 1., kind='hold', hand='Left')
        game.update(1.08, 1)
        self.assertIsNotNone(game.active)
        game.update(1.1, None, hold_released=True)
        game.update(1.25, None, hold_released=True)
        self.assertIsNotNone(game.active)
        game.update(1.251, None, hold_released=True)
        self.assertIsNone(game.active)
        self.assertEqual(game.counts['MISS'], 1)

    def test_misread_holding_hand_cannot_block_opposite_tap(self):
        for owner, free in [('Left', 'Right'), ('Right', 'Left')]:
            with self.subTest(owner=owner):
                detector = HandMotionDetector()
                game = GameManager([dict(id=1, type='hold', lane=1, time=1., duration=.3),
                                    dict(id=2, type='tap', lane=2, time=1.1)])
                game.hit(1, 1., kind='hold', hand=owner)
                for t, y in [(1.05, 300), (1.1, 440)]:
                    hands = [dict(label=h, shape='OPEN', center=(400, y)) for h in (owner, free)]
                    actions, fists = detector.update(hands, t, holding_hand=owner)
                    game.update(t, fists.get(owner), hold_released=True)
                self.assertEqual(actions, [('tap', 2, free)])
                self.assertTrue(game.hit(2, 1.1, kind='tap', hand=free))
                game.update(1.2, 1)
                game.update(1.3, 1)
                self.assertEqual(game.success, {'hold': 1, 'tap': 1})

    def test_tap_during_hold_requires_the_free_hand_or_a_second_lane_key(self):
        notes = [dict(id=1, type='hold', lane=1, time=1., duration=1.),
                 dict(id=2, type='tap', lane=2, time=1.1)]
        for holding_hand, hitting_hand in (('Left', 'Right'), ('Right', 'Left'), (None, None)):
            with self.subTest(holding_hand=holding_hand):
                game = GameManager(notes)
                self.assertTrue(game.hit(1, 1., kind='hold', hand=holding_hand))
                game.update(1.1, 1)
                if holding_hand is not None:
                    self.assertFalse(game.hit(2, 1.1, kind='tap', hand=holding_hand))
                self.assertTrue(game.hit(2, 1.1, kind='tap', hand=hitting_hand))
                self.assertEqual(game.score, 300)
                self.assertEqual(game.active['hand'], holding_hand)

    def test_chord_chart_requires_two_distinct_valid_lanes(self):
        with TemporaryDirectory() as directory:
            chart_path = Path(directory) / 'chart.json'
            for lanes in ([0, 3], [1, 1], [0, 4], [0], [0, 1, 2], [True, 2]):
                with self.subTest(lanes=lanes):
                    chart_path.write_text(json.dumps({
                        'audio': 'test.wav',
                        'notes': [dict(id=1, type='chord', lanes=lanes, time=1.)]
                    }), encoding='utf-8')
                    if lanes == [0, 3]:
                        self.assertEqual(load_chart(chart_path)['notes'][0]['lanes'], lanes)
                    else:
                        with self.assertRaises(ValueError):
                            load_chart(chart_path)

    def test_chord_completes_once_with_different_hands_and_lanes(self):
        game = GameManager([dict(id=1, type='chord', lanes=[0, 3], time=1.)])
        self.assertFalse(game.hit(3, 0.95, kind='hold', hand='Right'))
        self.assertTrue(game.hit(3, 0.95, kind='tap', hand='Right'))
        self.assertEqual(game.score, 0)
        self.assertFalse(game.hit(0, 0.98, kind='tap', hand='Right'))
        self.assertFalse(game.hit(3, 0.99, kind='tap', hand='Left'))
        self.assertFalse(game.hit(0, 1.0))
        self.assertTrue(game.hit(0, 1.05, kind='tap', hand='Left'))
        self.assertFalse(game.hit(0, 1.06, kind='tap', hand='Left'))
        self.assertEqual(game.score, 600)
        self.assertEqual(game.combo, 1)
        self.assertEqual(game.success['chord'], 1)

    def test_chart_allows_taps_in_other_lanes_while_holding(self):
        hold = dict(id=1, type='hold', lane=0, time=1., duration=2.)
        start_tap = dict(id=2, type='tap', lane=1, time=1.)
        later_tap = dict(id=3, type='tap', lane=2, time=2.)
        end_tap = dict(id=4, type='tap', lane=3, time=3.)
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'chart.json'
            path.write_text(json.dumps({
                'audio': 'test.wav', 'notes': [later_tap, start_tap, hold, end_tap]
            }), encoding='utf-8')
            self.assertEqual([note['id'] for note in load_chart(path)['notes']], [1, 2, 3, 4])

    def test_chart_rejects_unsupported_note_overlaps(self):
        hold = dict(id=1, type='hold', lane=0, time=1., duration=2.)
        chord = dict(id=2, type='chord', lanes=[1, 2], time=1.)
        tap = dict(id=2, type='tap', lane=1, time=1.)
        examples = {
            'same-lane tap': [hold, dict(tap, lane=0, time=2.)],
            'overlapping holds': [hold, dict(tap, type='hold', time=2., duration=2.)],
            'chord shares hold start': [chord, hold],
            'chord during hold': [hold, dict(chord, time=2.)],
            'simultaneous taps': [tap, dict(tap, id=3, lane=2)],
        }
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'chart.json'
            for example, notes in examples.items():
                with self.subTest(example=example):
                    path.write_text(json.dumps({'audio': 'test.wav', 'notes': notes}), encoding='utf-8')
                    with self.assertRaisesRegex(ValueError, 'overlapping notes'):
                        load_chart(path)

    def test_chord_accepts_180ms_between_hands(self):
        game = GameManager([dict(id=1, type='chord', lanes=[0, 3], time=1.)])
        game.hit(3, 0.92, kind='tap', hand='Right')
        game.hit(0, 1.10, kind='tap', hand='Left')
        self.assertEqual(game.score, 600)

    def test_chord_timing_outside_pair_window_misses(self):
        game = GameManager([dict(id=1, type='chord', lanes=[0, 3], time=1.)])
        game.hit(0, 0.92, kind='tap', hand='Left')
        game.hit(3, 1.101, kind='tap', hand='Right')
        game.update(1.21, None)
        self.assertEqual(game.score, 0)
        self.assertEqual(game.counts['MISS'], 1)
        self.assertTrue(game.finished)

    def test_keyboard_chord_uses_the_worse_timing_grade(self):
        game = GameManager([dict(id=1, type='chord', lanes=[1, 2], time=1.)])
        self.assertTrue(game.hit(1, 0.88))
        self.assertTrue(game.hit(2, 0.96))
        self.assertEqual(game.score, 200)
        self.assertEqual(game.counts['GOOD'], 1)


if __name__ == '__main__':
    unittest.main()
