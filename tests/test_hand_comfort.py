"""Physical hand reach and assisted timing must stay separate from keyboard."""
import unittest

from gesture.gesture_detector import HandMotionDetector
from settings import HIT_Y, RESET_Y, TAP_INPUT_Y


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
