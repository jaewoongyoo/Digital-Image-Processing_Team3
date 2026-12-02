import unittest

from gesture.gesture_detector import PointerInput, panel_lane


class PointerTests(unittest.TestCase):
    def test_panel_bounds(self):
        for lane in range(4):
            self.assertEqual(panel_lane((lane * 160 + 80, 425)), lane)
        for point in (None, (-1, 425), (640, 425), (160, 425), (80, 400), (80, 450)):
            self.assertIsNone(panel_lane(point))

    def test_entry_stay_exit_and_lane_change(self):
        pointer = PointerInput()
        self.assertEqual(pointer.update((80, 425)), 0)
        self.assertIsNone(pointer.update((85, 426)))
        self.assertEqual(pointer.update((240, 425)), 1)
        self.assertIsNone(pointer.update((240, 300)))
        self.assertEqual(pointer.update((240, 425)), 1)
        self.assertIsNone(pointer.update(None))
        self.assertEqual(pointer.update((240, 425)), 1)
