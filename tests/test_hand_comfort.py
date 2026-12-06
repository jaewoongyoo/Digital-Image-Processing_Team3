"""Physical hand reach and assisted timing must stay separate from keyboard."""
import unittest
from unittest.mock import Mock, patch

from game.game_manager import GameManager
from game.session import play
from gesture.gesture_detector import HandMotionDetector
from interface.keyboard_input import KeyboardInput, LANE_KEYS
from settings import HAND_TIMING_GRACE, HIT_Y, RESET_Y, TAP_INPUT_Y


class HandReachTests(unittest.TestCase):
    def test_tap_can_finish_well_above_the_visual_pad(self):
        self.assertGreaterEqual(HIT_Y - TAP_INPUT_Y, 50)
        detector = HandMotionDetector()
        detector.update([dict(label='Left', center=(80, RESET_Y - 25), shape='OPEN')], 0.)
        actions, _ = detector.update([dict(label='Left', center=(80, TAP_INPUT_Y), shape='OPEN')], .1)
        self.assertEqual(actions, [('tap', 0, 'Left')])
        self.assertEqual(detector.update([dict(label='Left', center=(80, TAP_INPUT_Y + 3),
                                              shape='OPEN')], .12)[0], [])

    def test_real_fist_can_hold_near_the_new_tap_line(self):
        detector = HandMotionDetector()
        hand = dict(label='Left', center=(80, TAP_INPUT_Y), shape='OPEN')
        detector.update([hand], 0.)
        self.assertEqual(detector.update([dict(hand, shape='FIST')], .1),
                         ([('hold', 0, 'Left')], {'Left': 0}))


class HandTimingTests(unittest.TestCase):
    def game(self, note=None):
        return GameManager([note or dict(id=1, type='tap', lane=0, time=1.)],
                           hand_timing_grace=HAND_TIMING_GRACE)

    def test_hand_early_and_late_grace_award_good_once(self):
        for delta in (-.30, -.25, .25, .30):
            with self.subTest(delta=delta):
                game = self.game()
                now = 1 + delta
                game.update(now, None)
                self.assertTrue(game.hit(0, now, kind='tap', hand='Left'))
                self.assertEqual(game.counts, {'PERFECT': 0, 'GOOD': 1, 'MISS': 0})
                self.assertEqual(game.score, 100)
                self.assertFalse(game.hit(0, now, kind='tap', hand='Left'))

    def test_perfect_and_keyboard_windows_remain_unchanged(self):
        game = self.game()
        self.assertTrue(game.hit(0, 1.1, kind='tap', hand='Left'))
        self.assertEqual(game.score, 300)
        for now in (.75, 1.25):
            game = self.game()
            self.assertFalse(game.hit(0, now))
            self.assertEqual(game.score, 0)
        game = self.game()
        self.assertTrue(game.hit(0, 1.2))
        self.assertEqual(game.score, 100)

    def test_grace_is_bounded_and_rejects_wrong_lane_or_kind(self):
        for lane, now, kind in ((0, .699, 'tap'), (0, 1.301, 'tap'),
                                 (1, 1.25, 'tap'), (0, 1.25, 'hold')):
            game = self.game()
            self.assertFalse(game.hit(lane, now, kind=kind, hand='Left'))
        game = self.game()
        game.update(1.3, None)
        self.assertEqual(game.notes[0]['state'], 'pending')
        game.update(1.301, None)
        self.assertEqual(game.counts['MISS'], 1)

    def test_camera_chord_relaxes_pairing_but_still_requires_distinct_hands(self):
        note = dict(id=1, type='chord', lanes=[0, 3], time=1.)
        game = self.game(note)
        game.hit(0, .75, kind='tap', hand='Left')
        self.assertTrue(game.hit(3, .91, kind='tap', hand='Right'))
        self.assertEqual(game.counts['GOOD'], 1)
        self.assertEqual(game.score, 200)
        for second_hand, interval in (('Left', .05), ('Right', .161)):
            game = self.game(note)
            game.hit(0, 1., kind='tap', hand='Left')
            game.hit(3, 1 + interval, kind='tap', hand=second_hand)
            self.assertEqual(game.score, 0)
        game = self.game(note)
        game.hit(0, 1.)
        game.hit(3, 1.11)
        self.assertEqual(game.score, 0)

    def test_hold_start_grace_does_not_change_completion_or_loss_rules(self):
        game = self.game(dict(id=1, type='hold', lane=0, time=1., duration=1.))
        self.assertTrue(game.hit(0, 1.25, kind='hold', hand='Left'))
        self.assertEqual(game.score, 0)
        for now in (1.4, 1.55, 1.7, 1.85, 2.):
            game.update(now, 0)
        self.assertEqual(game.score, 400)
        game = self.game(dict(id=1, type='hold', lane=0, time=1., duration=.1))
        self.assertFalse(game.hit(0, 1.25, kind='hold', hand='Left'))
        game = self.game(dict(id=1, type='hold', lane=0, time=1., duration=1.))
        game.hit(0, 1.25, kind='hold', hand='Left')
        game.update(1.451, None)
        self.assertEqual(game.counts['MISS'], 1)


class AssistedSessionTests(unittest.TestCase):
    def run_late_input(self, camera, keyboard=False):
        notes = [dict(id=1, type='tap', lane=0, time=0.)]
        created = []
        def create_game(notes, **kwargs):
            game = GameManager(notes, **kwargs)
            created.append(game)
            return game
        open_hand = dict(label='Left', center=(80, RESET_Y - 25), shape='OPEN')
        strike = dict(open_hand, center=(80, TAP_INPUT_Y + 5))
        frames = [[open_hand]] * 3 + [[strike], []]
        controls = [KeyboardInput(begin=True), KeyboardInput(), KeyboardInput(),
                    KeyboardInput(pressed=[0] if keyboard else []), KeyboardInput(quit_requested=True)]
        with patch('game.session.GameManager', side_effect=create_game), \
             patch('game.session.time.monotonic', side_effect=[0., 0., 3., 3., 3.17, 3.27]), \
             patch('game.session.keyboard_input.poll', side_effect=controls), \
             patch('game.session.pygame.key.get_pressed', return_value=dict.fromkeys(LANE_KEYS, False)), \
             patch('game.session.webcam.read', side_effect=[(None, hands) for hands in frames]), \
             patch('game.session.draw'), patch('game.session.cv2.imshow'):
            play(notes, Mock(), camera, 0)
        return created[0]

    def test_late_camera_hit_survives_expiry_update_before_input(self):
        game = self.run_late_input(object())
        self.assertEqual(game.counts, {'PERFECT': 0, 'GOOD': 1, 'MISS': 0})
        self.assertEqual(game.score, 100)

    def test_keyboard_only_session_keeps_old_expiry(self):
        game = self.run_late_input(None, keyboard=True)
        self.assertEqual(game.score, 0)
        self.assertEqual(game.counts['MISS'], 1)
