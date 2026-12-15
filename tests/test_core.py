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

    def test_fast_strikes_after_a_pause(self):
        # A pause dilutes the 180 ms speed below the ordinary 230 px/s threshold.
        for descent in ([230], [215, 230], [224], [210, 220, 230]):
            with self.subTest(descent=descent):
                detector = GestureDetector()
                hits = [detector.update((240, y), i / 30)
                        for i, y in enumerate([200] * 6 + descent)]
                self.assertLess(detector.vy, 230)
                self.assertEqual(hits, [None] * (len(hits) - 1) + [1])

    def test_fast_strike_rejects_jitter_small_spikes_and_slow_motion(self):
        for descent in ([204, 197, 202, 198], [220, 200], [202, 225, 200],
                        [205, 210, 215, 220, 225, 230], [213, 227]):
            with self.subTest(descent=descent):
                detector = GestureDetector()
                for i, y in enumerate([200] * 6 + list(descent)):
                    self.assertIsNone(detector.update((240, y), i / 30))

    def test_fast_strike_counts_each_camera_frame_once(self):
        detector = HandMotionDetector()
        actions = []
        # Three renders per capture. Duplicating the intermediate point would
        # hide the two-step descent, and an old frame must not start a new hit.
        for i, y in enumerate([200] * 6 + [215, 230, 275, 300, 200]):
            palm = dict(label='Left', center=(80, y), shape='OPEN', captured_at=i / 30)
            for j in range(3):
                actions.extend(detector.update([palm], 10 + i / 30 + j / 90)[0])
            if i == 7:
                self.assertEqual(actions, [('tap', 0, 'Left')])
        stale = dict(palm, center=(80, 300), captured_at=7 / 30)
        self.assertEqual(detector.update([stale], 11)[0], [])
        self.assertEqual(actions, [('tap', 0, 'Left')])

    def test_fast_strike_uses_camera_time_and_respects_lane_cooldown(self):
        detector = HandMotionDetector()
        hits = []
        for i, y in enumerate([200] * 6 + [230, 200, 230, 200, 200, 200, 200, 200, 230]):
            palm = dict(label='Right', center=(560, y), shape='OPEN', captured_at=i / 30)
            actions, _ = detector.update([palm], i / 30)
            if actions:
                hits.append(i)
        self.assertEqual(hits, [6, 14])

    def test_rebound_rearms_from_bottom_without_counting_the_upstroke(self):
        for interval, expected in ((.149, []), (.150, [('tap', 0, 'Left')])):
            with self.subTest(interval=interval):
                detector = HandMotionDetector()
                def tap(t, y):
                    palm = dict(label='Left', center=(80, y), shape='OPEN', captured_at=t)
                    return detector.update([palm], t + .02)[0]
                self.assertEqual(tap(0, 200), [])
                self.assertEqual(tap(.03, 235), [('tap', 0, 'Left')])
                self.assertEqual(tap(.07, 320), [])
                self.assertEqual(tap(.11, 300), [])
                self.assertTrue(detector.open_hands['Left'].ready)
                self.assertEqual(tap(.03 + interval, 335), expected)

    def test_tracking_gap_recovers_only_a_recent_open_hand_in_the_same_lane(self):
        palm = dict(label='Left', center=(80, 200), shape='OPEN')
        down = dict(palm, center=(80, 230))
        for hand, gap, expected in (
            (down, .067, [('tap', 0, 'Left')]),
            (down, .100, []),
            (dict(down, center=(240, 230)), .067, []),
            (dict(down, label='Right'), .067, []),
            (dict(down, shape='FIST'), .067, []),
        ):
            with self.subTest(hand=hand, gap=gap):
                detector = HandMotionDetector()
                for i in range(6):
                    detector.update([palm], i / 30)
                self.assertEqual(detector.update([], .2)[0], [])
                self.assertEqual(detector.update([hand], 5 / 30 + gap)[0], expected)

    def test_tracking_gap_does_not_repeat_an_already_counted_strike(self):
        detector = HandMotionDetector()
        palm = dict(label='Right', center=(400, 200), shape='OPEN')
        detector.update([palm], 0.)
        # This short stroke is eligible for the tracking-loss fallback only.
        self.assertEqual(detector.update([dict(palm, center=(400, 214))], .06)[0], [])
        self.assertEqual(detector.update([], .09)[0], [('tap', 2, 'Right')])
        self.assertEqual(detector.update([dict(palm, center=(400, 270))], .12)[0], [])
        self.assertIsNone(detector.open_hands['Right'].bottom_y)

    def test_slow_capture_is_not_a_fast_strike_when_rendered_in_quick_succession(self):
        detector = HandMotionDetector()
        for i, (captured, y) in enumerate(((0., 200), (.05, 200), (.09, 200), (.17, 230))):
            palm = dict(label='Right', center=(560, y), shape='OPEN', captured_at=captured)
            self.assertEqual(detector.update([palm], 1 + i / 100)[0], [])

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

    def test_only_camera_holds_get_a_wider_good_window(self):
        notes = [dict(id=1, type='hold', lane=1, time=1., duration=1.)]
        for delta in (-.26, .26):
            with self.subTest(delta=delta):
                game = GameManager(notes)
                game.update(1 + delta, None, camera_active=True)
                self.assertFalse(game.hit(1, 1 + delta))
                self.assertTrue(game.hit(1, 1 + delta, kind='hold', hand='Left'))
                for i in range(8, 21):
                    if i / 10 > 1 + delta:
                        game.update(i / 10, 1)
                self.assertEqual(game.counts['GOOD'], 1)
                self.assertEqual(game.score, 400)

        game = GameManager(notes + [dict(id=2, type='tap', lane=2, time=1.)])
        self.assertFalse(game.hit(1, .739, kind='hold', hand='Left'))
        self.assertFalse(game.hit(2, 1.201, kind='tap', hand='Right'))
        game.update(1.201, None, camera_active=True)
        self.assertEqual(game.counts['MISS'], 1)
        game.update(1.261, None, camera_active=True)
        self.assertEqual(game.counts['MISS'], 2)

    def test_camera_hold_recovers_short_interruptions_only(self):
        for released, gap, success in [(False, .28, True), (False, .281, False),
                                       (True, .24, True), (True, .241, False)]:
            with self.subTest(released=released, gap=gap):
                game = GameManager([dict(id=1, type='hold', lane=1, time=1., duration=.65)])
                game.hit(1, 1., kind='hold', hand='Right')
                game.update(1.02, None, hold_released=released)
                game.update(1.18, None, hold_released=released)
                game.update(1 + gap, 1)
                game.update(1.45, 1)
                game.update(1.66, 1)
                self.assertEqual(game.score, 600 if success else 0)
                self.assertEqual(game.counts['MISS'], 0 if success else 1)

    def test_only_holding_fist_can_drift_24_pixels_across_lane_edges(self):
        for x, expected in [(135, 0), (136, 1), (343, 1), (344, 2)]:
            with self.subTest(x=x):
                detector = HandMotionDetector()
                owner = dict(label='Left', shape='FIST', center=(x, 200))
                free = dict(owner, label='Right')
                actions, fists = detector.update([owner, free], 1., holding_hand='Left', holding_lane=1)
                self.assertEqual(actions, [])
                self.assertEqual(fists, {'Left': expected, 'Right': x // 160})

    def test_releasing_fist_misses_after_release_grace(self):
        game = GameManager([dict(id=1, type='hold', lane=1, time=1., duration=1.)])
        game.hit(1, 1., kind='hold', hand='Left')
        game.update(1.08, 1)
        self.assertIsNotNone(game.active)
        game.update(1.1, None, hold_released=True)
        game.update(1.32, None, hold_released=True)
        self.assertIsNotNone(game.active)
        game.update(1.321, None, hold_released=True)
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
