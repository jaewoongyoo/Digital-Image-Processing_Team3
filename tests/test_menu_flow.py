"""Integration contracts for the merged menus and neon game session."""
from contextlib import ExitStack
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import numpy as np

from game.difficulty import apply_difficulty
from game.note_manager import load_chart
from game.session import play, run
from interface.keyboard_input import KeyboardInput, LANE_KEYS
from main import main


class MenuFlowTests(unittest.TestCase):
    def test_title_and_selection_route_to_autostart_and_cancel_cleanly(self):
        for stop in ('title', 'selection', None):
            with self.subTest(stop=stop), ExitStack() as stack:
                camera, audio, screen = Mock(), Mock(), Mock()
                chart = dict(audio='music/example.mp3', notes=[])
                values = {
                    'cv2.VideoCapture': camera, 'webcam.configure': None,
                    'webcam.close': None, 'pygame.display.init': None,
                    'pygame.font.init': None, 'pygame.display.set_mode': screen,
                    'pygame.display.set_caption': None, 'pygame.display.quit': None,
                    'pygame.quit': None, 'cv2.namedWindow': None,
                    'cv2.resizeWindow': None, 'cv2.destroyAllWindows': None,
                    'show_title': stop != 'title',
                    'select_chart': None if stop == 'selection' else chart,
                    'AudioManager': audio, 'play': None,
                }
                mocks = {name: stack.enter_context(patch('game.session.' + name, return_value=value))
                         for name, value in values.items()}
                self.assertEqual(run(Path('charts/test_music.json'), False, 0, 65., Path('music/demo.wav')), 0)
                if stop is None:
                    mocks['play'].assert_called_once_with(
                        [], audio, camera, .065, camera_requested=True, auto_start=True)
                    audio.close.assert_called_once()
                else:
                    mocks['AudioManager'].assert_not_called()
                    mocks['play'].assert_not_called()
                if stop == 'title':
                    mocks['select_chart'].assert_not_called()
                camera.release.assert_called_once()
                mocks['webcam.close'].assert_called_once()

    def test_live_camera_does_not_poll_closed_keyboard_and_fallback_recovers(self):
        frame = np.zeros((480, 640, 3), np.uint8)
        hand = dict(label='Left', center=(240, 310), shape='OPEN')
        with patch('game.session.time.monotonic', side_effect=[0, 0, .1]), \
             patch('game.session.keyboard_input.poll', side_effect=[KeyboardInput(), KeyboardInput(),
                                                                  KeyboardInput(quit_requested=True)]) as poll, \
             patch('game.session.webcam.read', side_effect=[(frame, [hand]), (None, []), (frame, [hand])]), \
             patch('game.session.pygame.key.get_pressed', return_value=dict.fromkeys(LANE_KEYS, False)) as keys, \
             patch('game.session.draw') as render, patch('game.session.cv2.imshow'):
            play([], Mock(), object(), 0)
        self.assertEqual([call.kwargs['keyboard'] for call in poll.call_args_list], [False, True, False])
        keys.assert_called_once()
        self.assertEqual(render.call_args_list[0].kwargs['ready_hands'], {'Left'})
        self.assertEqual(render.call_args_list[1].kwargs['camera_status'], 'unavailable')
        self.assertIn('input_lanes', render.call_args.kwargs)

    def test_selection_autostart_counts_down_then_shows_brief_start_cue(self):
        controls = [KeyboardInput()] * 3 + [KeyboardInput(quit_requested=True)]
        audio = Mock()
        with patch('game.session.time.monotonic', side_effect=[0, 0, 3, 3, 3.6]), \
             patch('game.session.keyboard_input.poll', side_effect=controls), \
             patch('game.session.pygame.key.get_pressed', return_value=dict.fromkeys(LANE_KEYS, False)), \
             patch('game.session.draw') as render, patch('game.session.cv2.imshow'):
            play([dict(id=1, type='tap', lane=0, time=10.)], audio, None, 0, auto_start=True)
        self.assertEqual([call.args[3] for call in render.call_args_list], ['countdown', 'playing', 'playing'])
        self.assertEqual([call.kwargs['start_cue'] for call in render.call_args_list], [False, True, False])
        audio.play.assert_called_once()

    def test_keyboard_test_entry_keeps_saved_offset_and_separate_runner(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            with patch('main.ROOT', root), patch('sys.argv', ['test.py', '--audio-offset-ms', '65']), \
                 patch('game.keyboard_session.run', return_value=0) as keyboard, \
                 patch('game.session.run') as camera:
                self.assertEqual(main(keyboard_test=True), 0)
            keyboard.assert_called_once_with(root / 'charts/test_music.json', 65., root / 'music/demo.wav')
            camera.assert_not_called()

    def test_all_difficulties_keep_the_selected_chart_loadable(self):
        chart = load_chart(Path(__file__).resolve().parents[1] / 'charts/test_music.json')
        for difficulty in ('easy', 'normal', 'hard'):
            with self.subTest(difficulty=difficulty):
                variant = apply_difficulty(chart, difficulty)
                with patch.object(Path, 'read_text', return_value=json.dumps(variant)):
                    validated = load_chart('charts/variant.json')
                self.assertEqual(len(validated['notes']), len(variant['notes']))
                self.assertEqual(variant['audio'], chart['audio'])


if __name__ == '__main__':
    unittest.main()
