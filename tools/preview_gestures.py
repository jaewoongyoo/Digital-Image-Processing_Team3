"""Preview the hand motions and lanes used by the game."""
import argparse
from time import monotonic

import cv2

from gesture.gesture_detector import HandMotionDetector
from settings import FIST_ZONE_TOP, TAP_INPUT_Y, PALM_HIT_SPEED, RESET_Y
from vision import webcam


class MotionPreview:
    """Observe the real input detector; counters do not represent note scores."""
    def __init__(self):
        self.detector = HandMotionDetector()
        self.recent_hits = {}
        self.hit_counts = {}
        self.motion = {}
        self.previous = {}

    def update(self, hands, timestamp):
        self.motion = {}
        for hand in hands:
            label = hand['label']
            if label in self.previous:
                old_y, old_time = self.previous[label]
                dt = timestamp - old_time
                if dt > 0:
                    self.motion[label] = ((hand['center'][1] - old_y) / dt, dt)
        self.previous = {h['label']: (h['center'][1], timestamp) for h in hands}
        actions, holds = self.detector.update(hands, timestamp)
        for kind, lane, label in actions:
            if kind == 'tap':
                self.recent_hits[label] = (timestamp, lane)
                self.hit_counts[label] = self.hit_counts.get(label, 0) + 1
        return actions, holds

    def status(self, hand, timestamp):
        label = hand['label']
        recent = self.recent_hits.get(label)
        if recent is not None and 0 <= timestamp - recent[0] < .6:
            return f'HIT DETECTED / Lane {recent[1] + 1}'
        gesture = self.detector.open_hands.get(label)
        if gesture is not None:
            return 'READY - strike down' if gesture.ready else 'OPEN - lift above READY line'
        return hand['shape']


def main():
    parser = argparse.ArgumentParser(description='Check actual hand inputs without notes or scoring.')
    parser.add_argument('--camera', type=int, default=0)
    args = parser.parse_args()
    camera = cv2.VideoCapture(args.camera)
    preview = MotionPreview()
    try:
        webcam.configure(camera)
        while True:
            frame, hands = webcam.read(camera)
            if frame is None:
                raise RuntimeError('Webcam disconnected or frame unavailable.')
            stamp = monotonic()
            actions, holds = preview.update(hands, stamp)
            for kind, lane, hand in actions:
                action = 'HIT' if kind == 'tap' else 'HOLD'
                print(f'{hand} {action}: lane {lane + 1}', flush=True)

            cv2.line(frame, (0, RESET_Y), (639, RESET_Y), (255, 255, 0), 1)
            cv2.line(frame, (0, TAP_INPUT_Y), (639, TAP_INPUT_Y), (255, 230, 40), 2)
            cv2.rectangle(frame, (0, 0), (639, 100), (18, 22, 30), -1)
            cv2.putText(frame, 'INPUT TEST ONLY / no note scoring / ESC exit', (12, 22),
                        cv2.FONT_HERSHEY_SIMPLEX, .48, (255, 255, 255), 1, cv2.LINE_AA)
            cv2.putText(frame, f'OPEN palm: lift above y={RESET_Y}, cross y={TAP_INPUT_Y} downward',
                        (12, 44), cv2.FONT_HERSHEY_SIMPLEX, .43, (255, 255, 255), 1, cv2.LINE_AA)
            counts = ' / '.join(f'{label} HITs: {preview.hit_counts.get(label, 0)}'
                                for label in ('Left', 'Right'))
            cv2.putText(frame, counts, (12, 67), cv2.FONT_HERSHEY_SIMPLEX, .48,
                        (80, 255, 160), 1, cv2.LINE_AA)
            cv2.putText(frame, f'Speed >= {PALM_HIT_SPEED}px/s; frame interval <= 150ms',
                        (12, 89), cv2.FONT_HERSHEY_SIMPLEX, .40, (200, 200, 200), 1, cv2.LINE_AA)
            for name, y in (('READY', RESET_Y), ('TAP', TAP_INPUT_Y)):
                cv2.putText(frame, name, (575, y - 7), cv2.FONT_HERSHEY_SIMPLEX,
                            .43, (255, 255, 255), 1, cv2.LINE_AA)
            for x in (160, 320, 480):
                cv2.line(frame, (x, FIST_ZONE_TOP), (x, 479), (0, 255, 0), 1)
            for hand in hands:
                x, y = hand['center']
                label = hand['label']
                action = preview.status(hand, stamp)
                if label in holds and not action.startswith('HIT DETECTED'):
                    action = f'HOLD / Lane {holds[label] + 1}'
                cv2.circle(frame, (x, y), 10, (0, 255, 255), 2, cv2.LINE_AA)
                line = f'{label}: {action}'
                reported = hand.get('reported_label', label)
                if reported != label:
                    line += f' (model: {reported})'
                width = cv2.getTextSize(line, cv2.FONT_HERSHEY_SIMPLEX, .40, 1)[0][0]
                tx = min(max(5, x - 55), 634 - width)
                ty = max(120, y - 18)
                cv2.putText(frame, line, (tx, ty), cv2.FONT_HERSHEY_SIMPLEX,
                            .40, (0, 255, 255), 1, cv2.LINE_AA)
                speed, dt = preview.motion.get(label, (0., 0.))
                cv2.putText(frame, f'down {speed:.0f}px/s / {dt * 1000:.0f}ms', (tx, ty + 15),
                            cv2.FONT_HERSHEY_SIMPLEX, .36, (255, 255, 255), 1, cv2.LINE_AA)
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
