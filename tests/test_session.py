import unittest
from unittest.mock import Mock, patch

import numpy as np

from game.game_manager import GameManager
from game.session import play
from interface.game_ui import draw, PadEffects
from interface.keyboard_input import KeyboardInput, LANE_KEYS
from settings import HIT_Y


class SessionTests(unittest.TestCase):
    def test_ready_pad_lights_for_either_hand_shape_below_the_line(self):
        game = GameManager([])
        image = np.zeros((480, 640, 3), dtype=np.uint8)
        baseline = draw(image, game, 0, 'ready', [], 30, PadEffects(), timestamp=0)
        for shape in ('OPEN', 'FIST'):
            with self.subTest(shape=shape):
                hands = [dict(label='Left', center=(0, 479), shape=shape)]
                lit = draw(image, game, 0, 'ready', hands, 30, PadEffects(), timestamp=0)
                self.assertGreater(int(lit[HIT_Y - 4, 60, 0]), int(baseline[HIT_Y - 4, 60, 0]))
                self.assertEqual(lit[HIT_Y - 4, 240, 0], baseline[HIT_Y - 4, 240, 0])

    def test_hand_inputs_light_pads_without_a_matching_note(self):
        notes = [dict(id=1, type='tap', lane=1, time=5.)]
        game = GameManager(notes)
        left = dict(label='Left', center=(80, 320), shape='OPEN')
        right = dict(label='Right', center=(560, 340), shape='OPEN')
        image = np.zeros((480, 640, 3), dtype=np.uint8)
        frames = [(image, [left, right]), (image, [left, right]),
                  (image, [dict(left, center=(80, 440)), dict(right, center=(560, 350), shape='FIST')]),
                  (image, [dict(right, center=(560, 350), shape='FIST')]), (image, [])]
        controls = [KeyboardInput(begin=True), KeyboardInput(), KeyboardInput(),
                    KeyboardInput(), KeyboardInput(quit_requested=True)]
        with patch('game.session.GameManager', return_value=game), \
             patch('game.session.time.monotonic', side_effect=[0, 0, 3, 3, 3.08, 3.5]), \
             patch('game.session.keyboard_input.poll', side_effect=controls), \
             patch('game.session.webcam.read', side_effect=frames), \
             patch('game.session.cv2.imshow') as show:
            play(notes, Mock(), object(), 0)
        before, inputs, held = (call.args[1] for call in show.call_args_list[-3:])
        self.assertGreater(int(inputs[HIT_Y - 4, 80, 0]), int(before[HIT_Y - 4, 80, 0]))
        self.assertEqual(held[HIT_Y - 4, 80, 0], before[HIT_Y - 4, 80, 0])
        self.assertGreater(int(held[HIT_Y - 4, 560, 0]), int(before[HIT_Y - 4, 560, 0]))
        self.assertEqual(game.score, 0)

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
             patch('game.session.pygame.key.get_pressed', side_effect=[down] + [up if release else down] * 3), \
             patch('game.session.webcam.read', return_value=(None, hands)), \
             patch('game.session.draw'), patch('game.session.cv2.imshow'):
            play(notes, Mock(), camera, 0)
        return game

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
        self.assertEqual(int(during_hold[HIT_Y - 4, 240, 0]), int(before_hit[HIT_Y - 4, 240, 0]))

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
