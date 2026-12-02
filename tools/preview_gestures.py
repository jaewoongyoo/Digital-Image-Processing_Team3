"""Preview the hand motions and lanes used by the game."""
from time import monotonic

import cv2

from gesture.gesture_detector import HandMotionDetector
from settings import FIST_ZONE_TOP, HIT_Y, RESET_Y
from vision import webcam


def main():
    camera = cv2.VideoCapture(0)
    detector = HandMotionDetector()
    try:
        webcam.configure(camera)
        while True:
            frame, hands = webcam.read(camera)
            if frame is None:
                raise RuntimeError('Webcam disconnected or frame unavailable.')
            actions, holds = detector.update(hands, monotonic())
            strikes = set()
            for kind, lane, hand in actions:
                action = 'HIT' if kind == 'tap' else 'HOLD'
                print(f'{hand} {action}: lane {lane + 1}')
                if kind == 'tap':
                    strikes.add(hand)

            cv2.line(frame, (0, RESET_Y), (639, RESET_Y), (255, 255, 0), 1)
            cv2.line(frame, (0, HIT_Y), (639, HIT_Y), (0, 255, 0), 2)
            for x in (160, 320, 480):
                cv2.line(frame, (x, FIST_ZONE_TOP), (x, 479), (0, 255, 0), 1)
            for hand in hands:
                x, y = hand['center']
                label = hand['label']
                action = 'HIT!' if label in strikes else hand['shape']
                if label in holds:
                    action = f'HOLD / Lane {holds[label] + 1}'
                cv2.circle(frame, (x, y), 10, (0, 255, 255), 2, cv2.LINE_AA)
                cv2.putText(frame, f'{label}: {action}', (max(0, x - 55), max(16, y - 18)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1, cv2.LINE_AA)
            cv2.imshow('Hand Beat - Motion Test', frame)
            if cv2.waitKey(1) & 0xFF == 27:
                break
    except (RuntimeError, cv2.error) as exc:
        print(exc)
    finally:
        camera.release()
        webcam.close()
        cv2.destroyAllWindows()


if __name__ == '__main__':
    main()
