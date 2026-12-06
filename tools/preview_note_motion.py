"""Render a camera-free motion study, not a playable chart or recorded gameplay.

Usage: python -m tools.preview_note_motion --output .design-preview/note-motion
Requires Pillow (installed with the project's MediaPipe/matplotlib dependencies).
"""
import argparse
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from game.game_manager import GameManager
from interface.game_ui import draw, ink
from interface.ui_theme import NOTE_APPROACH_SECONDS


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    # Simultaneous types deliberately compare the same depth; not a real chart.
    arrival = NOTE_APPROACH_SECONDS
    game = GameManager([
        dict(id=1, type='tap', lane=0, time=arrival),
        dict(id=2, type='hold', lane=1, time=arrival, duration=.8),
        dict(id=3, type='chord', lanes=[2, 3], time=arrival),
    ])
    yy, xx = np.mgrid[:480, :640]
    frame = np.stack([55 + xx // 8, 38 + yy // 9, 35 + xx // 16], axis=2).astype(np.uint8)

    def render(now):
        image = draw(frame, game, now, 'playing', [], 60, timestamp=now,
                     camera_status='unavailable')
        ink(image, 'MOTION STUDY', 320, 105, .38, centered=True)
        ink(image, f'{max(0., arrival - now):.2f}s TO PAD', 320, 125, .32, centered=True)
        return image

    count = round(arrival * 30)
    frames = [Image.fromarray(cv2.cvtColor(render(now), cv2.COLOR_BGR2RGB))
              for now in np.linspace(0., arrival, count + 1)]
    durations = [round(arrival * 1000 / count)] * len(frames)
    durations[0] = 350
    durations[-1] = 500
    frames[0].save(args.output / 'approach.gif', save_all=True, append_images=frames[1:],
                   duration=durations, loop=0, disposal=2)
    strip = np.hstack([cv2.resize(render(arrival * p), (480, 360))
                       for p in (0., 1 / 3, 2 / 3, 1.)])
    cv2.imencode('.png', strip)[1].tofile(str(args.output / 'approach-stages.png'))
    print(f'Saved motion GIF and four-stage comparison to {args.output}')


if __name__ == '__main__':
    main()
