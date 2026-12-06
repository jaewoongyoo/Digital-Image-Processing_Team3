"""Synthetic landmark tests for the teammate's pose stabilization policy."""
from types import SimpleNamespace
import unittest

from gesture.gesture_detector import HandMotionDetector
from vision.hand_shape import HandShapeFilter, evaluate_fist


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
        for y, landmarks, stamp in ((310, pose(3), 0.), (400, pose(.5), .05),
                                     (445, pose(.5), .1)):
            shape = shapes.update('Left', landmarks, y)
            self.assertEqual(shape, 'OPEN')
            actions, _ = detector.update([dict(label='Left', center=(80, y), shape=shape)], stamp)
        self.assertEqual(actions, [('tap', 0, 'Left')])

    def test_fist_needs_four_open_frames_to_release(self):
        shapes = HandShapeFilter()
        self.assertEqual(shapes.update('Left', pose(.5), 400), 'FIST')
        for _ in range(3):
            self.assertEqual(shapes.update('Left', pose(3), 400), 'FIST')
        self.assertEqual(shapes.update('Left', pose(3), 400), 'OPEN')

    def test_recovered_fist_cancels_release_streak(self):
        shapes = HandShapeFilter()
        shapes.update('Left', pose(.5), 400)
        for _ in range(3):
            shapes.update('Left', pose(3), 400)
        self.assertEqual(shapes.update('Left', pose(1.6), 400), 'FIST')
        self.assertEqual(shapes.update('Left', pose(3), 400), 'FIST')
