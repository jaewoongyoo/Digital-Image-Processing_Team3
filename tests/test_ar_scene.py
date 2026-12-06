import copy
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np

from interface.game_ui import draw_hands
from interface.virtual_hands import draw_virtual_hand
from main import main
from vision import webcam
from vision.ar_scene import ARCompositor, composite_person, hand_mask, neon_stage
from vision.hand_identity import HandIdentityTracker
from vision.hand_shape import HandShapeFilter


def hand():
    return dict(label='Left', center=(160, 240), shape='OPEN',
                landmarks=[(160 + (index % 5) * 5, 220 + (index // 5) * 5) for index in range(21)])


class ARSceneTests(unittest.TestCase):
    def test_background_is_replaced_and_person_pixels_are_kept(self):
        frame = np.full((480, 640, 3), (80, 160, 240), dtype=np.uint8)
        mask = np.zeros((480, 640), dtype=np.float32)
        mask[100:300, 200:440] = 1.
        before = frame.copy()
        result, hands = composite_person(frame, mask, [])
        np.testing.assert_array_equal(result[200, 320], frame[200, 320])
        np.testing.assert_array_equal(result[100, 50], neon_stage()[100, 50])
        np.testing.assert_array_equal(frame, before)
        self.assertEqual(hands, [])

    def test_real_hand_is_removed_but_tracking_data_is_unchanged(self):
        frame = np.full((480, 640, 3), 200, dtype=np.uint8)
        hands = [hand()]
        before = copy.deepcopy(hands)
        result, decorated = composite_person(frame, np.ones((480, 640), np.float32), hands)
        np.testing.assert_array_equal(result[240, 160], neon_stage()[240, 160])
        self.assertEqual(hands, before)
        self.assertEqual(decorated, [dict(before[0], avatar=True)])

    def test_no_person_shows_stage_without_stale_foreground(self):
        frame = np.full((480, 640, 3), 255, dtype=np.uint8)
        result, _ = composite_person(frame, np.zeros((480, 640), np.float32), [])
        np.testing.assert_array_equal(result, neon_stage())
        self.assertFalse(neon_stage().flags.writeable)

    def test_invalid_model_output_is_rejected(self):
        frame = np.zeros((480, 640, 3), np.uint8)
        for mask in (np.zeros((20, 20)), np.full((480, 640), np.nan)):
            with self.assertRaises(ValueError):
                composite_person(frame, mask, [])

    def test_hand_removal_is_clipped_to_image_edges(self):
        hands = [dict(hand(), center=(-10, -10), landmarks=[(-20, -20)] * 21)]
        mask = hand_mask(hands)
        self.assertEqual(mask.shape, (480, 640))
        self.assertEqual(mask.dtype, np.uint8)

    def test_real_hand_removal_expires_after_tracking_loss(self):
        compositor = ARCompositor.__new__(ARCompositor)
        compositor.removals = {}
        compositor.segmenter = Mock()
        compositor.segmenter.process.return_value = SimpleNamespace(segmentation_mask=np.ones((240, 320), np.float32))
        frame = np.full((480, 640, 3), 200, np.uint8)
        with patch('vision.ar_scene.monotonic', side_effect=[0., .1, .2]):
            compositor.compose(frame, [hand()])
            hidden, missing = compositor.compose(frame, [])
            self.assertEqual(missing, [])
            np.testing.assert_array_equal(hidden[240, 160], neon_stage()[240, 160])
            restored, _ = compositor.compose(frame, [])
            self.assertGreater(int(restored[240, 160, 0]), int(hidden[240, 160, 0]))
        compositor.close()
        compositor.segmenter.close.assert_called_once()
        self.assertEqual(compositor.removals, {})


class VirtualHandTests(unittest.TestCase):
    def test_avatar_has_filled_geometry_and_preserves_landmarks(self):
        hands = [hand(), dict(hand(), label='Right', shape='FIST'), dict(hand(), landmarks=[])]
        for observation in hands:
            before = copy.deepcopy(observation)
            frame = np.zeros((480, 640, 3), np.uint8)
            draw_virtual_hand(frame, observation)
            self.assertGreater(np.count_nonzero(frame), 150)
            self.assertEqual(observation, before)

    def test_only_ar_metadata_uses_virtual_hands(self):
        frame = np.zeros((480, 640, 3), np.uint8)
        with patch('interface.game_ui.draw_virtual_hand') as avatar:
            draw_hands(frame, [hand()], set())
            avatar.assert_not_called()
            draw_hands(frame, [dict(hand(), avatar=True)], set())
            avatar.assert_called_once()


class ARRoutingTests(unittest.TestCase):
    def test_preview_default_does_not_initialize_segmentation(self):
        camera, tracker = Mock(), Mock()
        with patch.object(webcam, 'tracker', tracker), patch.object(webcam, 'scene', None), \
             patch('vision.ar_scene.ARCompositor') as ar:
            webcam.configure(camera)
            ar.assert_not_called()
            webcam.configure(camera, ar=True)
            ar.assert_called_once()
            webcam.close()
            tracker.hands.close.assert_called_once()
            ar.return_value.close.assert_called_once()

    def test_main_ar_read_uses_clean_pixels_and_leaves_raw_preview_annotated(self):
        camera, tracker, scene = Mock(), Mock(), Mock()
        raw = np.zeros((480, 640, 3), np.uint8)
        hands = [hand()]
        camera.read.return_value = (True, raw)
        tracker.process.return_value = (raw, hands)
        scene.compose.return_value = ('composited', 'avatars')
        with patch.object(webcam, 'tracker', tracker), patch.object(webcam, 'scene', scene):
            self.assertEqual(webcam.read(camera), ('composited', 'avatars'))
            self.assertFalse(tracker.process.call_args.kwargs['annotate'])
            camera.read.return_value = (False, None)
            self.assertEqual(webcam.read(camera), (None, []))
            scene.reset.assert_called_once()
        with patch.object(webcam, 'tracker', tracker), patch.object(webcam, 'scene', None):
            camera.read.return_value = (True, raw)
            webcam.read(camera)
            self.assertTrue(tracker.process.call_args.kwargs['annotate'])

    def test_segmentation_failure_keeps_camera_play_available(self):
        camera, tracker, scene = Mock(), Mock(), Mock()
        raw = np.zeros((480, 640, 3), np.uint8)
        camera.read.return_value = (True, raw)
        tracker.process.return_value = (raw, [])
        scene.compose.side_effect = RuntimeError('model failed')
        with patch.object(webcam, 'tracker', tracker), patch.object(webcam, 'scene', scene), \
             patch('sys.stderr'):
            frame, hands = webcam.read(camera)
            self.assertIs(frame, raw)
            self.assertEqual(hands, [])
            self.assertIsNone(webcam.scene)
            scene.close.assert_called_once()

    def test_no_ar_cli_keeps_raw_game_option(self):
        with patch('main.ROOT', Path('example')), patch('sys.argv', ['main.py', '--no-ar']), \
             patch('game.session.run', return_value=0) as run:
            self.assertEqual(main(), 0)
        self.assertFalse(run.call_args.kwargs['ar'])

    def test_hand_tracker_annotation_flag_does_not_change_recognition(self):
        tracker = webcam.HandShapeTracker.__new__(webcam.HandShapeTracker)
        pose = SimpleNamespace(landmark=[SimpleNamespace(x=.5, y=.5, z=0.) for _ in range(21)])
        tracker.hands = Mock()
        tracker.hands.process.return_value = SimpleNamespace(
            multi_hand_landmarks=[pose], multi_hand_world_landmarks=[pose],
            multi_handedness=[SimpleNamespace(classification=[SimpleNamespace(label='Left', score=.9)])])
        tracker.mp_hands = SimpleNamespace(HAND_CONNECTIONS=[])
        tracker.mp_draw = Mock()
        tracker.identities = HandIdentityTracker()
        tracker.shape_filter = HandShapeFilter()
        with patch('vision.webcam.monotonic', side_effect=[0., .01]):
            frame = np.zeros((480, 640, 3), np.uint8)
            _, raw_hands = tracker.process(frame)
            _, ar_hands = tracker.process(frame, annotate=False)
        tracker.mp_draw.draw_landmarks.assert_called_once()
        self.assertEqual(raw_hands, ar_hands)
