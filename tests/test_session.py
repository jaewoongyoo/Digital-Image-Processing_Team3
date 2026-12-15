import unittest
from unittest.mock import Mock, patch

import numpy as np

from game.game_manager import GameManager
from game.session import play, run
from interface.keyboard_input import KeyboardInput, LANE_KEYS
from settings import HIT_Y


class SessionTests(unittest.TestCase):
    def test_final_hold_stays_on_score_until_a_new_fist(self):
        frame = np.zeros((480, 640, 3), np.uint8)
        audio = Mock()
        audio.busy.side_effect = [True, False]
        notes = [dict(id=1, type='hold', lane=1, time=0., duration=.2)]
        palm = dict(label='Left', center=(240, 200), shape='OPEN')
        fist = dict(palm, shape='FIST')
        frames = [palm, fist, fist, fist, fist, fist, None, fist, palm, palm, fist, fist, fist]
        times = [0, 3, 3.1, 3.21, 3.5, 5, 6, 7, 8, 8.2, 8.3, 8.8, 9.11]
        # Session start and audio.play() each read the clock once more.
        with patch('game.session.time.monotonic', side_effect=[0, *times[:2], 3, *times[2:]]), \
             patch('game.session.keyboard_input.poll_pygame', return_value=KeyboardInput()), \
             patch('game.session.webcam.read', side_effect=[(frame, [h] if h else []) for h in frames]), \
             patch('game.session.draw', return_value=frame) as draw, patch('game.session.present'):
            self.assertEqual(play(notes, audio, object(), 0, auto_start=True, screen=Mock()), 'back')
        calls = draw.call_args_list
        self.assertEqual([c.args[3] for c in calls], ['countdown'] + ['playing'] * 3 + ['result'] * 8)
        self.assertEqual(calls[-1].args[1].score, 600)
        self.assertAlmostEqual(calls[-1].kwargs['result_progress'], .625)

    def test_keyboard_result_waits_for_space(self):
        audio = Mock()
        audio.busy.return_value = False
        keys = [KeyboardInput(pressed=[1]), KeyboardInput(pressed=[2]), KeyboardInput(begin=True)]
        with patch('game.session.time.monotonic', side_effect=[0, 3, 3, 30, 31]), \
             patch('game.session.keyboard_input.poll_pygame', side_effect=keys), \
             patch('game.session.pygame.key.get_pressed', return_value=dict.fromkeys(LANE_KEYS, False)), \
             patch('game.session.present') as present:
            result = play([dict(type='tap', lane=1, time=0.)], audio, None, 0,
                          auto_start=True, screen=Mock())
        self.assertEqual(result, 'back')
        self.assertEqual(present.call_count, 2)

    def test_song_end_wins_over_back_gesture_and_space_returns_later(self):
        audio = Mock()
        audio.busy.side_effect = [True, False]
        frame = np.zeros((480, 640, 3), np.uint8)
        down = [dict(label='Left', center=(240, 200), shape='FIST', thumb='DOWN')]
        keys = [KeyboardInput()] * 3 + [KeyboardInput(begin=True)]
        with patch('game.session.time.monotonic', side_effect=[0, 3, 3, 4, 6, 7]), \
             patch('game.session.keyboard_input.poll_pygame', side_effect=keys), \
             patch('game.session.webcam.read', return_value=(frame, down)), \
             patch('game.session.draw', return_value=frame) as draw, patch('game.session.present'):
            self.assertEqual(play([], audio, object(), 0, auto_start=True, screen=Mock()), 'back')
        self.assertEqual([c.args[3] for c in draw.call_args_list], ['playing', 'result', 'result'])

    def test_camera_worker_stops_before_release(self):
        order = Mock()
        with patch('game.session.cv2.VideoCapture', return_value=order.camera), \
             patch('game.session.webcam', order.webcam), patch('game.session.pygame'), \
             patch('game.session.open_canvas'), patch('game.session.show_title', return_value=False):
            self.assertEqual(run(None, False, 0, 0, None), 0)
        self.assertEqual([call[0] for call in order.mock_calls[-2:]], ['webcam.close', 'camera.release'])

    def test_thumb_down_returns_from_result_on_shared_canvas(self):
        audio = Mock()
        audio.busy.return_value = False
        frame = np.zeros((480, 640, 3), np.uint8)
        camera, canvas = object(), Mock()
        down = [{'thumb': 'DOWN'}]
        with patch('game.session.time.monotonic', side_effect=[0, 3, 3, 4, 5]), \
             patch('game.session.keyboard_input.poll_pygame', return_value=KeyboardInput()), \
             patch('game.session.webcam.read', side_effect=[(frame, []), (frame, down), (frame, down)]), \
             patch('game.session.HandMotionDetector') as detector, \
             patch('game.session.draw', return_value=frame) as draw, \
             patch('game.session.present') as present:
            detector.return_value.update.return_value = ([], {})
            result = play([], audio, camera, 0, auto_start=True, screen=canvas)
        self.assertEqual(draw.call_args.args[3], 'result')
        self.assertEqual(result, 'back')
        present.assert_called_with(canvas)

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

    def test_late_camera_hold_stays_lit_across_lane_edge_and_recovers_tracking(self):
        notes = [dict(id=1, type='hold', lane=1, time=0., duration=1.)]
        frame = np.zeros((480, 640, 3), np.uint8)
        fist = dict(label='Left', center=(319, 230), shape='FIST')
        edge = dict(fist, center=(332, 230))
        hands = [[dict(fist, shape='OPEN')], [fist], [edge], [edge], [], [edge], [fist], []]
        controls = [KeyboardInput()] * 7 + [KeyboardInput(quit_requested=True)]
        times = [0, 3, 3, 3.24, 3.4, 3.6, 3.72, 3.86, 4.01]
        with patch('game.session.time.monotonic', side_effect=times), \
             patch('game.session.keyboard_input.poll', side_effect=controls), \
             patch('game.session.webcam.read', side_effect=[(frame, h) for h in hands]), \
             patch('game.session.draw') as draw, patch('game.session.cv2.imshow'):
            play(notes, Mock(), object(), 0, auto_start=True)
        self.assertEqual([c.args[7] for c in draw.call_args_list[1:6]],
                         [{1}, {1}, {1}, set(), {1}])
        self.assertEqual(draw.call_args.args[1].score, 400)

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
             patch('game.session.cv2.imshow'), \
             patch('interface.game_ui.draw_receptors') as receptors:
            play(notes, Mock(), object(), 0)
        self.assertEqual(game.success, {'tap': 1, 'hold': 1})
        self.assertEqual(game.score, 900)
        pad_frames = [call.args[2] for call in receptors.call_args_list
                      if call.kwargs.get('draw_bursts') is False]
        before_hit, during_hold = pad_frames[2:4]
        self.assertGreater(during_hold[2], before_hit[2])
        self.assertEqual(during_hold[1], 1.)
        self.assertEqual(during_hold[1], before_hit[1])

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
        notes = [dict(id=1, type='chord', lanes=[0, 3], time=0.06)]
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
             patch('game.session.time.monotonic', side_effect=[0, 0, 2.95, 3, 3, 3.12]), \
             patch('game.session.keyboard_input.poll', side_effect=controls), \
             patch('game.session.pygame.key.get_pressed', return_value=dict.fromkeys(LANE_KEYS, False)), \
             patch('game.session.webcam.read', side_effect=[(image, hands) for hands in frames]), \
             patch('game.session.cv2.imshow') as show:
            play(notes, Mock(), object(), 0)
        self.assertEqual(game.score, 600)
        self.assertEqual(game.success['chord'], 1)
        first = show.call_args_list[-2].args[1]
        both = show.call_args_list[-1].args[1]

        # Sample the pad below its center, away from the incoming note rim and lane number.
        def brightness(frame, x):
            return frame[HIT_Y + 3:HIT_Y + 10, x + 18:x + 38, 0].mean()

        self.assertGreater(brightness(both, 560), brightness(first, 560))
        for x in (80, 560):
            self.assertGreater(brightness(both, x), 100)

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
