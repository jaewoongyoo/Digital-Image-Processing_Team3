import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np
import pygame

from interface.menu_camera import MenuCamera, VIEW
from interface.song_select import poll_menu, select_chart
from interface.title_screen import show


class MenuCameraTests(unittest.TestCase):
    def setUp(self):
        pygame.font.init()
        self.screen = pygame.Surface((640, 480))
        self.frame = np.zeros((480, 640, 3), np.uint8)
        self.frame[:, :320] = (0, 0, 255)
        self.frame[:, 320:] = (255, 0, 0)
        self.open = dict(label='Left', center=(180, 200), shape='OPEN')
        self.fist = dict(self.open, shape='FIST')
        self.down = dict(self.open, shape='THUMB', thumb='DOWN')

    def test_preview_uses_the_recognition_frame_without_flipping_or_reopening(self):
        for stage in ('title', 'song', 'difficulty'):
            reader = Mock(return_value=(self.frame, [self.open]))
            camera = MenuCamera(reader, stage)
            camera.poll()
            camera.draw(self.screen)
            reader.assert_called_once_with()
            self.assertEqual(self.screen.get_at((VIEW.left + 16, VIEW.centery))[:3], (255, 0, 0))
            self.assertEqual(self.screen.get_at((VIEW.right - 16, VIEW.centery))[:3], (0, 0, 255))
            self.assertEqual(camera.label, 'READY')

    def test_held_fist_must_reopen_and_cannot_confirm_after_tracking_loss(self):
        reader = Mock(side_effect=[(self.frame, [h] if h else []) for h in
                                   (self.fist, self.open, self.open, self.fist, self.fist, None)])
        camera = MenuCamera(reader, 'song')
        with patch('interface.menu_camera.monotonic', side_effect=[0, 1, 1.2, 2, 2.7, 2.82]):
            camera.poll()
            self.assertEqual(camera.label, 'OPEN HAND')
            for _ in range(4):
                camera.poll()
            self.assertEqual(camera.label, 'SELECT SONG')
            self.assertAlmostEqual(camera.progress, .875)
            self.assertEqual(camera.poll()[2], 0.)
            self.assertEqual(camera.label, 'SHOW HAND')

    def test_swipe_and_back_feedback(self):
        right = dict(self.open, center=(300, 200))
        reader = Mock(side_effect=[(self.frame, [h]) for h in
                                   (self.open, right, self.down, self.down, self.down)])
        camera = MenuCamera(reader, 'difficulty')
        with patch('pygame.event.get', return_value=[]), \
             patch('interface.menu_camera.monotonic', side_effect=[0, .12, .5, .9, 1.31]):
            poll_menu(camera)
            self.assertEqual(poll_menu(camera)[1], 1)
            self.assertEqual(camera.label, 'NEXT')
            poll_menu(camera)
            self.assertFalse(poll_menu(camera)[3])
            self.assertEqual(camera.label, 'BACK')
            self.assertAlmostEqual(camera.progress, .5)
            self.assertTrue(poll_menu(camera)[3])

    def test_title_starts_with_a_fist(self):
        reader = Mock(return_value=(self.frame, [self.fist]))
        with patch('pygame.event.get', return_value=[]), patch('interface.title_screen.present'), \
             patch('interface.title_screen.play_transition_sound'), \
             patch('interface.title_screen.monotonic', side_effect=[0, 2.]), \
             patch('interface.menu_camera.monotonic', side_effect=[0, .4, .81]):
            self.assertTrue(show(self.screen, reader))
        self.assertEqual(reader.call_count, 3)

    @patch('interface.song_select.create_demo', lambda path: None)
    def test_song_difficulty_back_and_reselect_by_gesture(self):
        root = Path(__file__).resolve().parents[1]
        select = [self.open, self.open, self.fist, self.fist]
        # Hold down across the return to music. One gesture should go back only once.
        sequence = select + [self.down] * 4 + select + select
        reader = Mock(side_effect=[(self.frame, [hand]) for hand in sequence])
        moments = [0, .2, .3, 1.2, 1.4, 2.3, 2.4, 3.3, 3.5, 4.1, 4.2, 5.1, 5.2, 5.4, 5.5, 6.4]
        with patch('pygame.event.get', return_value=[]), patch('pygame.mixer'), \
             patch('interface.song_select.play_transition_sound'), patch('interface.song_select.present'), \
             patch('interface.song_select.show_title') as title, \
             patch('interface.menu_camera.monotonic', side_effect=moments):
            chart = select_chart(self.screen, root / 'charts/test_music.json', root / 'music/demo.wav', reader)
        self.assertIn('notes', chart)
        self.assertEqual(reader.call_count, len(sequence))
        title.assert_not_called()

    @patch('interface.song_select.create_demo', lambda path: None)
    def test_song_back_returns_to_title(self):
        root = Path(__file__).resolve().parents[1]
        reader = Mock(side_effect=[(self.frame, [h]) for h in (self.open, self.down, self.down)])
        with patch('pygame.event.get', return_value=[]), patch('pygame.mixer'), \
             patch('interface.song_select.present'), \
             patch('interface.song_select.show_title', return_value=False) as title, \
             patch('interface.menu_camera.monotonic', side_effect=[0, .2, 1.1]):
            self.assertIsNone(select_chart(self.screen, root / 'charts/test_music.json',
                                           root / 'music/demo.wav', reader))
        title.assert_called_once_with(self.screen, reader)

    def test_keyboard_mode_hides_preview_and_offline_camera_clears_old_image(self):
        camera = MenuCamera(None, 'song')
        camera.poll()
        camera.draw(self.screen)
        camera.draw_guide(self.screen)
        self.assertFalse(pygame.surfarray.array3d(self.screen).any())
        camera = MenuCamera(Mock(side_effect=[(self.frame, [self.fist]), (None, [])]), 'title')
        camera.poll()
        camera.draw(self.screen)
        camera.poll()
        camera.draw(self.screen)
        self.assertEqual(camera.label, 'CAM OFF')
        self.assertNotEqual(self.screen.get_at((VIEW.left + 8, VIEW.top + 30))[:3], (255, 0, 0))
