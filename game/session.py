"""Run a Hand Beat session and manage its resources."""
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import pygame

from game.game_manager import GameManager
from game.note_manager import load_chart
from gesture.gesture_detector import PointerInput, panel_lane
from interface import keyboard_input
from interface.audio_manager import AudioManager, create_demo
from interface.game_ui import draw, PadEffects
from vision import webcam
from settings import DISPLAY_WIDTH, DISPLAY_HEIGHT


def run(chart_path, keyboard, camera_index, audio_offset_ms, demo_path):
    camera = audio = None
    try:
        chart = load_chart(chart_path)
        if Path(chart['audio']).resolve() == demo_path.resolve() and not demo_path.exists():
            create_demo(demo_path)
        audio = AudioManager(chart['audio'])
        if not keyboard:
            camera = cv2.VideoCapture(camera_index)
            webcam.configure(camera)
        cv2.namedWindow('Hand Beat', cv2.WINDOW_NORMAL | cv2.WINDOW_KEEPRATIO)
        cv2.resizeWindow('Hand Beat', DISPLAY_WIDTH, DISPLAY_HEIGHT)
        play(chart['notes'], audio, camera, audio_offset_ms / 1000)
    except (OSError, ValueError, KeyError, RuntimeError, cv2.error, pygame.error) as exc:
        print(f'Hand Beat error: {exc}', file=sys.stderr)
        return 1
    finally:
        if camera is not None:
            camera.release()
            webcam.close()
        if audio is not None:
            audio.close()
        pygame.quit()
        cv2.destroyAllWindows()
    return 0


def play(notes, audio, camera, audio_offset):
    game, detector = GameManager(notes), PointerInput()
    state, start, previous = 'ready', 0.0, time.monotonic()
    effects = PadEffects()
    while True:
        stamp = time.monotonic()
        fps = 1 / max(stamp - previous, 1e-6)
        previous = stamp
        if camera is None:
            frame, point = np.zeros((480, 640, 3), dtype=np.uint8), None
        else:
            frame, point = webcam.read(camera)

        controls = keyboard_input.poll(keyboard=camera is None)
        if controls.quit_requested:
            break
        if controls.reset:
            audio.stop()
            game, detector = GameManager(notes), PointerInput()
            effects.clear()
            state = 'ready'
        if controls.begin and state == 'ready':
            start, state = stamp + 3, 'countdown'
        if state == 'countdown' and stamp >= start:
            audio.play()
            start = time.monotonic()
            stamp = start
            state = 'playing'

        now = stamp - start - audio_offset
        held_lanes = set()
        if state == 'playing':
            if camera is None:
                down = pygame.key.get_pressed()
                held_lanes = {i for i, key in enumerate(keyboard_input.LANE_KEYS) if down[key]}
            held = None
            if camera is not None:
                held = panel_lane(point)
                if held is not None:
                    held_lanes.add(held)
            lane = detector.update(point)
            hits = controls.pressed if camera is None else ([] if lane is None else [lane])
            for hit_lane in hits:
                effects.trigger(hit_lane, stamp)
                game.hit(hit_lane, now)
            if game.active is not None and game.active['lane'] in held_lanes:
                held = game.active['lane']
            game.update(now, held)
            if game.active is not None and held == game.active['lane']:
                held_lanes.add(held)
            if game.finished and not audio.busy():
                state = 'result'
        cv2.imshow('Hand Beat', draw(frame, game, now, state, point, fps,
                                       effects, held_lanes, stamp, keyboard_mode=camera is None))
