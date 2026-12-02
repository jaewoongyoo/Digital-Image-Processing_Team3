"""Capture camera frames; keep tracking independent of calibration windows."""
import cv2

from vision.hand_pointer import HandPointer

_pointer = None


def configure(camera):
    global _pointer
    camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    if not camera.isOpened():
        raise RuntimeError('Cannot open webcam. Try keyboard_main.py or --camera 1.')
    _pointer = HandPointer()


def close():
    global _pointer
    if _pointer is not None:
        _pointer.close()
        _pointer = None


def show_settings():
    cv2.namedWindow('HSV settings')
    for name, value, limit in [('H low', 35, 179), ('H high', 85, 179),
                               ('S low', 80, 255), ('S high', 255, 255),
                               ('V low', 60, 255), ('V high', 255, 255)]:
        cv2.createTrackbar(name, 'HSV settings', value, limit, lambda _: None)


def read(camera):
    ok, frame = camera.read()
    if not ok:
        raise RuntimeError('Webcam disconnected or frame unavailable.')
    frame = cv2.resize(cv2.flip(frame, 1), (640, 480))
    if _pointer is None:
        raise RuntimeError('Camera hand tracker is not initialized.')
    point = _pointer.locate(frame)
    return frame, point
