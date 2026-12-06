import unittest
from unittest.mock import Mock, patch

import numpy as np

from game.game_manager import GameManager
from game.session import play
from interface.keyboard_input import KeyboardInput, LANE_KEYS
from settings import HIT_Y


class SessionTests(unittest.TestCase):
    def run_keyboard_hold(self, camera, hands, release=False):
        notes = [dict(id=1, type='hold', lane=1, time=0., duration=0.3)]
        game = GameManager(notes)
        controls = [KeyboardInput(begin=True), KeyboardInput(pressed=[1]),
                    KeyboardInput(), KeyboardInput(), KeyboardInput(),
                    KeyboardInput(quit_requested=True)]
        down = {key: key == LANE_KEYS[1] for key in LANE_KEYS}
        up = dict.fromkeys(LANE_KEYS, False)
        with patch('game.session.GameManager', return_value=game), \
             patch('game.session.time.monotonic', side_effect=[0, 0, 3, 3, 3.1, 3.2, 3.31, 3.4]), \
             patch('game.session.keyboard_input.poll', side_effect=controls), \
             patch('game.session.pygame.key.get_pressed', side_effect=[up, down] + [up if release else down] * 3), \
             patch('game.session.webcam.read', return_value=(None, hands)), \
             patch('game.session.draw'), patch('game.session.cv2.imshow'):
            play(notes, Mock(), camera, 0)
        return game

    def test_unmatched_keyboard_input_lights_in_ready_countdown_and_play(self):
        notes = [dict(id=1, type='tap', lane=0, time=10.)]
        game = GameManager(notes)
        controls = [KeyboardInput(pressed=[1]), KeyboardInput(begin=True, pressed=[2]),
                    KeyboardInput(pressed=[3]), KeyboardInput(quit_requested=True)]
        samples = []

        def capture(frame, current, now, state, hands, fps, effects, held, stamp, **kwargs):
            samples.append((state, effects.strengths(stamp, held, kwargs['input_lanes']),
                            current.score, list(effects.bursts)))
            return frame

        with patch('game.session.GameManager', return_value=game), \
             patch('game.session.time.monotonic', side_effect=[0, 0, 1, 4, 4]), \
             patch('game.session.keyboard_input.poll', side_effect=controls), \
             patch('game.session.pygame.key.get_pressed', return_value=dict.fromkeys(LANE_KEYS, False)), \
             patch('game.session.draw', side_effect=capture), patch('game.session.cv2.imshow'):
            play(notes, Mock(), None, 0)
        self.assertEqual([sample[0] for sample in samples], ['ready', 'countdown', 'playing'])
        for sample, lane in zip(samples, (1, 2, 3)):
            self.assertGreater(sample[1][lane], 0)
            self.assertLess(sample[1][lane], 1)
            self.assertEqual(sample[2:], (0, []))
        self.assertEqual(game.notes[0]['state'], 'pending')

    def test_unmatched_palm_strike_lights_without_success_burst(self):
        notes = [dict(id=1, type='tap', lane=0, time=10.)]
        game = GameManager(notes)
        hand = dict(label='Left', center=(400, 310), shape='OPEN')
        frames = [[hand], [hand], [dict(hand, center=(400, 455))], []]
        controls = [KeyboardInput(begin=True), KeyboardInput(), KeyboardInput(),
                    KeyboardInput(quit_requested=True)]
        image = np.zeros((480, 640, 3), np.uint8)
        with patch('game.session.GameManager', return_value=game), \
             patch('game.session.time.monotonic', side_effect=[0, 0, 2.95, 3, 3]), \
             patch('game.session.keyboard_input.poll', side_effect=controls), \
             patch('game.session.pygame.key.get_pressed', return_value=dict.fromkeys(LANE_KEYS, False)), \
             patch('game.session.webcam.read', side_effect=[(image, hands) for hands in frames]), \
             patch('game.session.draw') as render, patch('game.session.cv2.imshow'):
            play(notes, Mock(), object(), 0)
        effects = render.call_args.args[6]
        self.assertGreater(effects.strengths(3.)[2], 0)
        self.assertEqual(effects.bursts, [])
        self.assertEqual(game.score, 0)

    def test_keyboard_hold_when_camera_frame_is_unavailable_or_in_keyboard_mode(self):
        other_lane = [dict(label='Left', center=(80, 450), shape='FIST')]
        for camera, hands in ((object(), []), (object(), other_lane), (None, [])):
            with self.subTest(camera=camera, hands=hands):
                game = self.run_keyboard_hold(camera, hands)
                self.assertEqual(game.success['hold'], 1)
                self.assertEqual(game.counts['MISS'], 0)

    def test_releasing_keyboard_hold_in_camera_mode_misses(self):
        game = self.run_keyboard_hold(object(), [], release=True)
        self.assertEqual(game.counts['MISS'], 1)
        self.assertEqual(game.success['hold'], 0)

    def test_camera_hold_uses_active_lane_when_both_hands_are_closed(self):
        notes = [dict(id=1, type='hold', lane=1, time=0., duration=0.3)]
        game = GameManager(notes)
        left = dict(label='Left', center=(240, 450), shape='FIST')
        right = dict(label='Right', center=(480, 450), shape='FIST')
        frames = [[dict(left, shape='OPEN')], [left, right], [right, left],
                  [left, right], [right, left], []]
        controls = [KeyboardInput(begin=True)] + [KeyboardInput()] * 4
        controls.append(KeyboardInput(quit_requested=True))
        with patch('game.session.GameManager', return_value=game), \
             patch('game.session.time.monotonic', side_effect=[0, 0, 3, 3, 3.1, 3.2, 3.31, 3.4]), \
             patch('game.session.keyboard_input.poll', side_effect=controls), \
             patch('game.session.pygame.key.get_pressed', return_value=dict.fromkeys(LANE_KEYS, False)), \
             patch('game.session.webcam.read', side_effect=[(None, hands) for hands in frames]), \
             patch('game.session.draw'), patch('game.session.cv2.imshow'):
            play(notes, Mock(), object(), 0)
        self.assertEqual(game.success['hold'], 1)
        self.assertEqual(game.counts['MISS'], 0)

    def test_palm_strike_after_hold_scores_and_lights_matched_lane(self):
        notes = [dict(id=1, type='hold', lane=1, time=0., duration=0.24),
                 dict(id=2, type='tap', lane=2, time=0.3)]
        game = GameManager(notes)
        left = dict(label='Left', center=(240, 460), shape='FIST')
        right = dict(label='Right', center=(400, 460), shape='OPEN')
        left_open = dict(left, shape='OPEN')
        right_open = dict(right, center=(400, 310))
        frames = [[left_open, right_open], [left, right_open], [left, right_open],
                  [left, right_open], [left_open, right], []]
        image = np.zeros((480, 640, 3), dtype=np.uint8)
        controls = [KeyboardInput(begin=True)] + [KeyboardInput()] * 4
        controls.append(KeyboardInput(quit_requested=True))
        with patch('game.session.GameManager', return_value=game), \
             patch('game.session.time.monotonic', side_effect=[0, 0, 3, 3, 3.1, 3.2, 3.3]), \
             patch('game.session.keyboard_input.poll', side_effect=controls), \
             patch('game.session.pygame.key.get_pressed', return_value=dict.fromkeys(LANE_KEYS, False)), \
             patch('game.session.webcam.read', side_effect=[(image, hands) for hands in frames]), \
             patch('game.session.cv2.imshow') as show:
            play(notes, Mock(), object(), 0)
        self.assertEqual(game.success, {'tap': 1, 'hold': 1})
        self.assertEqual(game.score, 900)
        unlit = show.call_args_list[-2].args[1][HIT_Y - 4, 400]
        lit = show.call_args_list[-1].args[1][HIT_Y - 4, 400]
        self.assertGreater(int(lit[0]), int(unlit[0]))

    def test_opposite_palm_strike_scores_during_camera_hold(self):
        notes = [dict(id=1, type='hold', lane=1, time=0., duration=0.3),
                 dict(id=2, type='tap', lane=2, time=0.2)]
        game = GameManager(notes)
        left = dict(label='Left', center=(240, 460), shape='FIST')
        right = dict(label='Right', center=(400, 310), shape='OPEN')
        right_down = dict(right, center=(400, 460))
        frames = [[dict(left, shape='OPEN'), right], [left, right], [left, right],
                  [left, right_down], [left, right_down], []]
        image = np.zeros((480, 640, 3), dtype=np.uint8)
        controls = [KeyboardInput(begin=True)] + [KeyboardInput()] * 4
        controls.append(KeyboardInput(quit_requested=True))
        with patch('game.session.GameManager', return_value=game), \
             patch('game.session.time.monotonic', side_effect=[0, 0, 3, 3, 3.1, 3.2, 3.31]), \
             patch('game.session.keyboard_input.poll', side_effect=controls), \
             patch('game.session.pygame.key.get_pressed', return_value=dict.fromkeys(LANE_KEYS, False)), \
             patch('game.session.webcam.read', side_effect=[(image, hands) for hands in frames]), \
             patch('game.session.cv2.imshow') as show:
            play(notes, Mock(), object(), 0)
        self.assertEqual(game.success, {'tap': 1, 'hold': 1})
        self.assertEqual(game.score, 900)
        before_hit = show.call_args_list[2].args[1]
        during_hold = show.call_args_list[3].args[1]
        self.assertGreater(int(during_hold[HIT_Y - 4, 400, 0]), int(before_hit[HIT_Y - 4, 400, 0]))
        # Sample the sustained pad outside the moving, perspective HOLD ribbon.
        self.assertEqual(int(during_hold[HIT_Y - 4, 215, 0]), int(before_hit[HIT_Y - 4, 215, 0]))

    def test_camera_hold_cannot_be_transferred_between_hands(self):
        notes = [dict(id=1, type='hold', lane=1, time=0., duration=0.3)]
        game = GameManager(notes)
        left = dict(label='Left', center=(240, 450), shape='FIST')
        right = dict(left, label='Right')
        frames = [[dict(left, shape='OPEN')], [left], [right], [right], [right], []]
        controls = [KeyboardInput(begin=True), KeyboardInput(), KeyboardInput(),
                    KeyboardInput(), KeyboardInput(), KeyboardInput(quit_requested=True)]
        with patch('game.session.GameManager', return_value=game), \
             patch('game.session.time.monotonic', side_effect=[0, 0, 3, 3, 3.1, 3.21, 3.31]), \
             patch('game.session.keyboard_input.poll', side_effect=controls), \
             patch('game.session.pygame.key.get_pressed', return_value=dict.fromkeys(LANE_KEYS, False)), \
             patch('game.session.webcam.read', side_effect=[(None, hands) for hands in frames]), \
             patch('game.session.draw'), patch('game.session.cv2.imshow'):
            play(notes, Mock(), object(), 0)
        self.assertEqual(game.success['hold'], 0)
        self.assertEqual(game.counts['MISS'], 1)

    def test_two_palm_strikes_complete_chord_and_light_both_pads(self):
        notes = [dict(id=1, type='chord', lanes=[0, 3], time=0.03)]
        game = GameManager(notes)
        left = dict(label='Left', center=(80, 315), shape='OPEN')
        right = dict(label='Right', center=(560, 315), shape='OPEN')
        left_down = dict(left, center=(80, 455))
        right_down = dict(right, center=(560, 455))
        frames = [[left, right], [left, right], [left_down, right], [left_down, right_down], []]
        image = np.zeros((480, 640, 3), dtype=np.uint8)
        controls = [KeyboardInput(begin=True)] + [KeyboardInput()] * 3
        controls.append(KeyboardInput(quit_requested=True))
        with patch('game.session.GameManager', return_value=game), \
             patch('game.session.time.monotonic', side_effect=[0, 0, 2.95, 3, 3, 3.06]), \
             patch('game.session.keyboard_input.poll', side_effect=controls), \
             patch('game.session.pygame.key.get_pressed', return_value=dict.fromkeys(LANE_KEYS, False)), \
             patch('game.session.webcam.read', side_effect=[(image, hands) for hands in frames]), \
             patch('game.session.cv2.imshow') as show:
            play(notes, Mock(), object(), 0)
        self.assertEqual(game.score, 600)
        self.assertEqual(game.success['chord'], 1)
        first = show.call_args_list[-2].args[1]
        both = show.call_args_list[-1].args[1]
        self.assertGreater(int(both[HIT_Y - 4, 560, 0]), int(first[HIT_Y - 4, 560, 0]))
        self.assertGreater(int(both[HIT_Y - 4, 80, 0]), 100)

    def test_camera_frame_loss_keeps_keyboard_play_available(self):
        notes = [dict(id=1, type='tap', lane=1, time=0.)]
        game = GameManager(notes)
        controls = [KeyboardInput(begin=True), KeyboardInput(pressed=[1]),
                    KeyboardInput(quit_requested=True)]
        with patch('game.session.GameManager', return_value=game), \
             patch('game.session.time.monotonic', side_effect=[0, 0, 3, 3]), \
             patch('game.session.keyboard_input.poll', side_effect=controls), \
             patch('game.session.pygame.key.get_pressed', return_value=dict.fromkeys(LANE_KEYS, False)), \
             patch('game.session.webcam.read', return_value=(None, [])), \
             patch('game.session.draw') as draw, patch('game.session.cv2.imshow'):
            play(notes, Mock(), object(), 0)
        self.assertEqual(game.score, 300)
        self.assertEqual(draw.call_args.kwargs['camera_status'], 'unavailable')


if __name__ == '__main__':
    unittest.main()
