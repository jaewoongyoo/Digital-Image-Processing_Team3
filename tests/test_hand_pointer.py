import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np

from vision.hand_pointer import HandPointer


class HandPointerTests(unittest.TestCase):
    def test_index_tip_coordinates_and_loss(self):
        pointer = HandPointer.__new__(HandPointer)
        landmarks = [SimpleNamespace(x=0.1, y=0.1) for _ in range(21)]
        landmarks[8] = SimpleNamespace(x=0.375, y=0.875)
        pointer.hands = Mock()
        pointer.hands.process.return_value = SimpleNamespace(
            multi_hand_landmarks=[SimpleNamespace(landmark=landmarks)])
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        self.assertEqual(pointer.locate(frame), (240, 420))
        pointer.hands.process.return_value = SimpleNamespace(multi_hand_landmarks=None)
        self.assertIsNone(pointer.locate(frame))

    def test_coordinates_are_clamped(self):
        pointer = HandPointer.__new__(HandPointer)
        pointer.hands = Mock()
        pointer.hands.process.return_value = SimpleNamespace(multi_hand_landmarks=[
            SimpleNamespace(landmark=[SimpleNamespace(x=-0.1, y=1.1)] * 21)])
        self.assertEqual(pointer.locate(np.zeros((480, 640, 3), dtype=np.uint8)), (0, 479))
