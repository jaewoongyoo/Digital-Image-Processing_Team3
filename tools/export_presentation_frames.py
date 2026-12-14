"""Export real frames from the Hand Beat pipeline for the offline HTML slides."""
import argparse
from math import hypot
from pathlib import Path
from shutil import copyfile

import cv2
import numpy as np

from game.difficulty import apply_difficulty
from game.game_manager import GameManager
from game.note_manager import load_chart
from interface.game_ui import PadEffects, draw
from interface.ui_lighting import portrait_background, portrait_lighting
from vision import webcam


ROOT = Path(__file__).resolve().parents[1]


class ExampleTracker(webcam.HandShapeTracker):
    def update_shape(self, label, hand_landmarks, dy):
        points = hand_landmarks.landmark

        def distance_to_base(index):
            return hypot(points[index].x - points[5].x, points[index].y - points[5].y)

        print(label, "index A", round(distance_to_base(8) / max(distance_to_base(6), 1e-6), 3))
        return super().update_shape(label, hand_landmarks, dy)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("photos", type=Path, nargs=3, help="JPEGs: open palms, mixed, fists")
    parser.add_argument("--out", type=Path, default=ROOT / "docs/presentation/assets/vision")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    def save(name, frame):
        ok, data = cv2.imencode(".png", frame)
        if not ok:
            raise RuntimeError(name)
        (args.out / (name + ".png")).write_bytes(data.tobytes())

    webcam.enable_thumb("play")
    for name, photo in zip(("open", "mixed", "fists"), args.photos):
        original = cv2.imdecode(np.frombuffer(photo.read_bytes(), np.uint8), cv2.IMREAD_COLOR)
        if original is None:
            raise ValueError(photo)
        # A fresh tracker avoids transferring gesture state between unrelated stills.
        tracker = ExampleTracker()
        try:
            frame, hands = tracker.process(original)
        finally:
            tracker.hands.close()
        save(name, frame)
        for hand in sorted(hands, key=lambda h: h["center"][0]):
            print(name, hand["label"], hand["shape"], hand["center"])
        if name != "open":
            continue

        copyfile(photo, args.out / "source.jpg")
        display = cv2.resize(cv2.flip(original, 1), (webcam.FRAME_W, webcam.FRAME_H))
        save("display", display)
        small = cv2.resize(display, (webcam.INFER_W, webcam.INFER_H), interpolation=cv2.INTER_LINEAR)
        # The PNG encoder takes BGR. The game converts these pixels to RGB for Hands.
        save("small", small)
        visibility, _ = portrait_lighting()
        save("dimmed", cv2.multiply(frame, visibility, dtype=cv2.CV_8U))
        save("tinted", portrait_background(frame))

        # Illustrate a pad flash at song time 3 s without inferring a tap from a still.
        chart = apply_difficulty(load_chart(ROOT / "charts/test_music.json"), "hard")
        game = GameManager([n for n in chart["notes"] if n["time"] >= 3])
        effects = PadEffects()
        effects.input(1, 3.)
        save("game", draw(frame, game, 3., "playing", hands, fps=0, effects=effects,
                          timestamp=3., camera_status="live"))


if __name__ == "__main__":
    main()
