"""Preview webcam input and the lanes triggered by each fist gesture."""
import cv2

from gesture.gesture_detector import FIST_ZONE_TOP, FistDetector
from vision import webcam


def main():
    camera = cv2.VideoCapture(0)
    detector = FistDetector()
    previous_holds = set()
    try:
        webcam.configure(camera)
        while True:
            frame, hands = webcam.read(camera)
            hits, holds = detector.update(hands)
            for lane in hits:
                print(f'TAP: lane {lane + 1}')
            for lane in sorted(holds - previous_holds):
                print(f'HOLD: lane {lane + 1}')
            previous_holds = holds

            cv2.line(frame, (0, FIST_ZONE_TOP), (639, FIST_ZONE_TOP), (0, 255, 0), 2)
            for x in (160, 320, 480):
                cv2.line(frame, (x, FIST_ZONE_TOP), (x, 479), (0, 255, 0), 1)
            cv2.imshow('Gesture Contact Test', frame)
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
