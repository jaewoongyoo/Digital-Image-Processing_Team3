
"""Run a Hand Beat session and manage its resources."""

import sys
import time
from pathlib import Path

import cv2
import numpy as np
import pygame

from game.game_manager import GameManager
from game.note_manager import load_chart
from interface import keyboard_input
from interface.audio_manager import AudioManager, create_demo
from interface.game_ui import draw, PadEffects
from settings import DISPLAY_WIDTH, DISPLAY_HEIGHT


def run(chart_path, keyboard, camera_index, audio_offset_ms, demo_path):
    camera = audio = None
    webcam = None

    try:
        chart = load_chart(chart_path, single_hand=False)

        if Path(chart['audio']).resolve() == demo_path.resolve() and not demo_path.exists():
            create_demo(demo_path)

        audio = AudioManager(chart['audio'])

        if not keyboard:
            from vision import webcam

            camera = cv2.VideoCapture(camera_index)
            webcam.configure(camera)

        cv2.namedWindow('Hand Beat', cv2.WINDOW_NORMAL | cv2.WINDOW_KEEPRATIO)
        cv2.resizeWindow('Hand Beat', DISPLAY_WIDTH, DISPLAY_HEIGHT)

        if camera is not None:
            webcam.show_settings()

        play(
            chart['notes'],
            audio,
            camera,
            audio_offset_ms / 1000,
            webcam
        )

    except Exception as exc:
        print(f'Hand Beat error: {exc}', file=sys.stderr)
        return 1

    finally:
        if camera is not None:
            camera.release()

        if audio is not None:
            audio.close()

        pygame.quit()
        cv2.destroyAllWindows()

    return 0


def play(notes, audio, camera, audio_offset, webcam=None):
    game = GameManager(notes, single_hand=False)

    state = 'ready'
    start = 0.0
    previous = time.monotonic()

    prev_shapes = {}
    effects = PadEffects()

    while True:
        if camera is None:
            frame = np.zeros((480, 640, 3), dtype=np.uint8)
            hands_data = []
        else:
            frame, hands_data = webcam.read(camera)
            hands_data = hands_data or []

        stamp = time.monotonic()
        fps = 1 / max(stamp - previous, 1e-6)
        previous = stamp

        controls = keyboard_input.poll()

        if controls.quit_requested:
            break

        if controls.reset:
            audio.stop()
            game = GameManager(notes, single_hand=False)
            prev_shapes.clear()
            effects.clear()
            state = 'ready'

        if controls.begin and state == 'ready':
            start = stamp + 3
            state = 'countdown'

        if state == 'countdown' and stamp >= start:
            audio.play()
            start = time.monotonic()
            stamp = start
            state = 'playing'

        now = stamp - start - audio_offset

        held = keyboard_input.held_lanes()
        hits = set(controls.pressed)

        ui_points = []
        current_labels = set()

        for hand in hands_data:
            cx, cy = hand['center']
            shape = hand['shape']
            label = hand['label']

            current_labels.add(label)
            ui_points.append((cx, cy))

            lane = min(3, max(0, cx // 160))
            previous_shape = prev_shapes.get(label)

            # Vertical position is not required for judgement.
            if shape == 'FIST':
                held.add(lane)

                if previous_shape == 'OPEN':
                    hits.add(lane)

            prev_shapes[label] = shape

        # Prevent false TAP events after tracking loss.
        for label in list(prev_shapes):
            if label not in current_labels:
                del prev_shapes[label]

        if state == 'playing':
            game.update(now, held)

            for lane in sorted(hits):
                effects.trigger(lane, stamp)
                game.hit(lane, now)

            if game.finished and not audio.busy():
                state = 'result'

        rendered = draw(
            frame,
            game,
            now,
            state,
            None,
            fps,
            effects=effects,
            held_manes=held if state == 'playing' else set(),
            timestamp=stamp
        )

        # Display every detected hand.
        for point in ui_points:
            cv2.circle(
                rendered,
                point,
                12,
                (0, 255, 255),
                3
            )

        cv2.imshow('Hand Beat', rendered)
