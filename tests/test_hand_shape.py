"""Synthetic landmark tests for the teammate's pose stabilization policy."""
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np

from game.game_manager import GameManager
from gesture.gesture_detector import HandMotionDetector
from vision.hand_shape import HandShapeFilter, evaluate_fist
from vision.hand_identity import HandIdentityTracker
from vision.webcam import HandShapeTracker


def pose(tip_distance):
    points = [SimpleNamespace(x=0., y=0., z=0.) for _ in range(21)]
    points[0].y = 2.
    for pip, tip in ((6, 8), (10, 12), (14, 16), (18, 20)):
        points[pip].y = -1.
        points[tip].y = -tip_distance
    return SimpleNamespace(landmark=points)


class HandShapeTests(unittest.TestCase):
    def test_fist_hysteresis_tolerates_changed_pose_during_hold(self):
        self.assertFalse(evaluate_fist(pose(1.6)))
        self.assertTrue(evaluate_fist(pose(1.6), already_fist=True))

    def test_fast_downstroke_blocks_spurious_fist_and_still_hits(self):
        shapes, detector = HandShapeFilter(), HandMotionDetector()
        for y, landmarks, stamp in ((310, pose(3), 0.), (350, pose(.5), .05),
                                     (385, pose(.5), .1)):
            shape = shapes.update('Left', landmarks, y, stamp)
            self.assertEqual(shape, 'OPEN')
            actions, _ = detector.update([dict(label='Left', center=(80, y), shape=shape)], stamp)
        self.assertEqual(actions, [('tap', 0, 'Left')])

    def test_fist_needs_confirmed_open_interval_to_release(self):
        shapes = HandShapeFilter()
        self.assertEqual(shapes.update('Left', pose(.5), 400, 0.), 'UNKNOWN')
        self.assertEqual(shapes.update('Left', pose(.5), 400, .07), 'FIST')
        for stamp in (.10, .14, .18):
            self.assertEqual(shapes.update('Left', pose(3), 400, stamp), 'FIST')
        self.assertEqual(shapes.update('Left', pose(3), 400, .20), 'OPEN')

    def test_recovered_fist_cancels_release_streak(self):
        shapes = HandShapeFilter()
        shapes.update('Left', pose(.5), 400, 0.)
        shapes.update('Left', pose(.5), 400, .07)
        for stamp in (.10, .14, .18):
            shapes.update('Left', pose(3), 400, stamp)
        self.assertEqual(shapes.update('Left', pose(1.6), 400, .19), 'FIST')
        self.assertEqual(shapes.update('Left', pose(3), 400, .21), 'FIST')

    def test_single_stationary_bad_frame_does_not_start_hold(self):
        shapes = HandShapeFilter()
        shapes.update('Left', pose(3), 400, 0.)
        self.assertEqual(shapes.update('Left', pose(.5), 400, .03), 'OPEN')
        self.assertEqual(shapes.update('Left', pose(3), 400, .06), 'OPEN')

    def test_entering_view_with_fist_does_not_invent_open_to_fist_transition(self):
        shapes, detector = HandShapeFilter(), HandMotionDetector()
        for stamp in (0., .04, .08):
            shape = shapes.update('Left', pose(.5), 400, stamp)
            actions, held = detector.update([dict(label='Left', center=(80, 400), shape=shape)], stamp)
            self.assertEqual(actions, [])
        self.assertEqual(held, {'Left': 0})

    def test_new_closed_hand_moving_down_cannot_invent_a_tap(self):
        shapes, detector = HandShapeFilter(), HandMotionDetector()
        for stamp, y in ((0., 310), (.04, 390), (.08, 445)):
            shape = shapes.update('Left', pose(.5), y, stamp)
            self.assertNotEqual(shape, 'OPEN')
            actions, _ = detector.update([dict(label='Left', center=(80, y), shape=shape)], stamp)
            self.assertEqual(actions, [])

    def test_downstroke_guard_is_independent_of_frame_rate(self):
        for fps in (15, 30, 60):
            with self.subTest(fps=fps):
                shapes = HandShapeFilter()
                shapes.update('Left', pose(3), 300, 0.)
                for index in range(1, 5):
                    stamp = index / fps
                    shape = shapes.update('Left', pose(.5), 300 + 200 * stamp, stamp)
                    self.assertEqual(shape, 'OPEN')

    def test_release_delay_is_time_based_at_15_30_and_60_fps(self):
        for fps in (15, 30, 60):
            shapes = HandShapeFilter()
            shapes.update('Left', pose(.5), 400, 0.)
            shapes.update('Left', pose(.5), 400, .07)
            for index in range(10):
                stamp = .10 + index / fps
                shape = shapes.update('Left', pose(3), 400, stamp)
                if shape == 'OPEN':
                    self.assertGreaterEqual(stamp, .20 - 1e-9)
                    self.assertLessEqual(stamp, .20 + 1 / fps + 1e-9)
                    break
            else:
                self.fail(f'Release never completed at {fps} FPS')

    def test_world_pose_rotation_does_not_turn_open_hand_into_fist(self):
        for tip_distance, expected in ((3, False), (.5, True)):
            rotated = pose(tip_distance)
            for point in rotated.landmark:
                point.z, point.y = point.y, 0.
            self.assertEqual(evaluate_fist(rotated), expected)

    def test_long_tracking_loss_discards_old_fist(self):
        shapes = HandShapeFilter()
        shapes.update('Left', pose(.5), 400, 0.)
        shapes.update('Left', pose(.5), 400, .07)
        shapes.expire(.30)
        self.assertEqual(shapes.update('Left', pose(3), 400, .31), 'OPEN')


class WebcamPipelineTests(unittest.TestCase):
    def make_tracker(self, records):
        results = []
        for label, y, tip_distance in records:
            pixels = SimpleNamespace(landmark=[SimpleNamespace(x=.125, y=y / 480, z=0.)
                                               for _ in range(21)])
            results.append(SimpleNamespace(
                multi_hand_landmarks=[pixels], multi_hand_world_landmarks=[pose(tip_distance)],
                multi_handedness=[SimpleNamespace(classification=[SimpleNamespace(label=label, score=.9)])],
            ))
        tracker = HandShapeTracker.__new__(HandShapeTracker)
        tracker.hands = Mock()
        tracker.hands.process.side_effect = results
        tracker.mp_hands = SimpleNamespace(HAND_CONNECTIONS=[])
        tracker.mp_draw = Mock()
        tracker.shape_filter = HandShapeFilter()
        tracker.identities = HandIdentityTracker()
        return tracker

    def test_camera_output_preserves_hit_through_label_and_shape_flicker(self):
        tracker = self.make_tracker([('Left', 310, 3), ('Right', 400, .5), ('Right', 445, .5)])
        detector = HandMotionDetector()
        game = GameManager([dict(id=1, type='tap', lane=0, time=1.1)])
        with patch('vision.webcam.monotonic', side_effect=[0., .05, .1]):
            for stamp in (0., .05, .1):
                _, hands = tracker.process(np.zeros((480, 640, 3), dtype=np.uint8))
                self.assertEqual(hands[0]['label'], 'Left')
                self.assertEqual(hands[0]['shape'], 'OPEN')
                actions, _ = detector.update(hands, stamp)
                for kind, lane, label in actions:
                    game.hit(lane, 1 + stamp, kind=kind, hand=label)
        self.assertEqual(game.score, 300)

    def test_camera_output_preserves_hold_through_label_flicker(self):
        stamps = (0., .03, .10, .20, .30, .41)
        tracker = self.make_tracker([('Left', 400, 3)] + [('Right', 400, .5)] * 5)
        detector = HandMotionDetector()
        game = GameManager([dict(id=1, type='hold', lane=0, time=1.1, duration=.3)])
        with patch('vision.webcam.monotonic', side_effect=stamps):
            for stamp in stamps:
                _, hands = tracker.process(np.zeros((480, 640, 3), dtype=np.uint8))
                actions, held = detector.update(hands, stamp)
                game.update(1 + stamp, held.get('Left'))
                for kind, lane, label in actions:
                    game.hit(lane, 1 + stamp, kind=kind, hand=label)
        self.assertEqual(game.success['hold'], 1)
        self.assertEqual(game.counts['MISS'], 0)
