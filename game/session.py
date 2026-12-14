"""Run a Hand Beat session and manage its resources."""
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import pygame

from game.game_manager import GameManager
from gesture.gesture_detector import HandMotionDetector
from gesture.menu_gestures import BackHold
from interface import keyboard_input
from interface.audio_manager import AudioManager, create_demo
from interface.game_ui import draw, PadEffects
from interface.song_select import select_chart
from interface.title_screen import show as show_title
from vision import webcam
from interface.display import open_canvas, present, window_layout
from settings import START_CUE_SECONDS


def run(chart_path, keyboard, camera_index, audio_offset_ms, demo_path):
    camera = audio = None
    try:
        if not keyboard:
            try:
                camera = cv2.VideoCapture(camera_index)
                webcam.configure(camera)
            except (ImportError, RuntimeError, cv2.error) as exc:
                print(f'Hand Beat camera: {exc}', file=sys.stderr)
                if camera is not None:
                    camera.release()
                    camera = None
        pygame.display.init()
        pygame.font.init()
        title = open_canvas()
        pygame.display.set_caption('Hand Beat')

        def read_title_hands():
            frame, hands = webcam.read(camera)
            return frame is not None, hands

        read_hands = read_title_hands if camera is not None else None
        if camera is not None:
            webcam.enable_thumb(True)        # 메뉴: 엄지 좌우 이동 / 엄지 아래 = 뒤로가기
        if not show_title(title, read_hands):
            return 0
        while True:
            chart = select_chart(title, chart_path, demo_path, read_hands)
            if chart is None:
                return 0
            if Path(chart['audio']).resolve() == demo_path.resolve() and not demo_path.exists():
                create_demo(demo_path)
            audio = AudioManager(chart['audio'])
            if keyboard:
                play(chart['notes'], audio, None, audio_offset_ms / 1000,
                     auto_start=True, screen=title)
                break
            size, position = window_layout()
            pygame.display.quit()
            cv2.namedWindow('Hand Beat', cv2.WINDOW_NORMAL | cv2.WINDOW_KEEPRATIO)
            cv2.resizeWindow('Hand Beat', *size)
            cv2.moveWindow('Hand Beat', *position)
            if camera is not None:
                webcam.enable_thumb('play')  # 플레이 중: 엄지 아래(뒤로가기)만 인식, 주먹 HOLD는 그대로
            result = play(chart['notes'], audio, camera, audio_offset_ms / 1000,
                          camera_requested=not keyboard, auto_start=True)
            if result != 'back':
                break
            # 엄지 아래로 뒤로가기: 곡 선택 화면으로 돌아간다
            audio.close()
            audio = None
            cv2.destroyWindow('Hand Beat')
            pygame.display.init()
            title = open_canvas()
            pygame.display.set_caption('Hand Beat')
            if camera is not None:
                webcam.enable_thumb(True)
    except (OSError, ValueError, KeyError, RuntimeError, cv2.error, pygame.error) as exc:
        print(f'Hand Beat error: {exc}', file=sys.stderr)
        return 1
    finally:
        if camera is not None:
            camera.release()
        if not keyboard:
            webcam.close()
        if audio is not None:
            audio.close()
        pygame.quit()
        if not keyboard:
            cv2.destroyAllWindows()
    return 0


def play(notes, audio, camera, audio_offset, *, camera_requested=False, auto_start=False, screen=None):
    game, detector = GameManager(notes), HandMotionDetector()
    state, start, previous = 'ready', 0.0, time.monotonic()
    if auto_start:
        state, start = 'countdown', previous + 3
    effects = PadEffects()
    back_hold = BackHold()
    blank = np.zeros((480, 640, 3), dtype=np.uint8)
    camera_mode = camera_requested or camera is not None
    clock = pygame.time.Clock() if screen is not None else None
    while True:
        frame, hands = webcam.read(camera) if camera is not None else (None, [])
        keyboard_enabled = frame is None
        controls = (keyboard_input.poll_pygame() if screen is not None
                    else keyboard_input.poll(keyboard=keyboard_enabled))
        if controls.quit_requested:
            break
        stamp = time.monotonic()
        fps = 1 / max(stamp - previous, 1e-6)
        previous = stamp

        camera_status = None
        if camera_mode:
            camera_status = 'live' if frame is not None else 'unavailable'
        if frame is None:
            frame = blank
        if controls.reset:
            audio.stop()
            game, detector = GameManager(notes), HandMotionDetector()
            effects.clear()
            state = 'ready'
        if controls.begin and state == 'ready':
            start, state = stamp + 3, 'countdown'
        if state == 'countdown' and stamp >= start:
            audio.play()
            start = time.monotonic()
            stamp = start
            state = 'playing'

        if back_hold.update(hands, stamp):
            audio.stop()
            return 'back'

        now = stamp - start
        hand_actions, held_fists = detector.update(hands, stamp)
        keyboard_actions = [(None, lane, None) for lane in controls.pressed]
        actions = keyboard_actions + hand_actions
        down = pygame.key.get_pressed() if keyboard_enabled and state == 'playing' else None
        pressed_lanes = {lane for lane, key in enumerate(keyboard_input.LANE_KEYS)
                         if down is not None and down[key]}
        input_lanes = set()
        if state != 'result' and not controls.reset:
            input_lanes = pressed_lanes | set(held_fists.values())
            for _, lane, _ in actions:
                effects.input(lane, stamp)
        held_lanes = set()
        if state == 'playing':
            now -= audio_offset
            held_inputs = set(held_fists.items())
            held_inputs.update((None, lane) for lane in pressed_lanes)
            held_lane, released = None, False
            if game.active is not None:
                hand, lane = game.active['hand'], game.active['lane']
                if (hand, lane) in held_inputs:
                    held_lane = lane
                elif hand is not None:
                    released = any(observation['label'] == hand for observation in hands)
            game.update(now, held_lane, hold_released=released)

            hit_lanes = set()
            for kind, lane, hand in actions:
                if lane not in hit_lanes and game.hit(lane, now, kind=kind, hand=hand):
                    hit_lanes.add(lane)
            if game.active is not None:
                hand, lane = game.active['hand'], game.active['lane']
                if (hand, lane) in held_inputs:
                    held_lanes.add(lane)
            if game.finished and not audio.busy():
                state = 'result'
        start_cue = state == 'playing' and stamp - start < START_CUE_SECONDS
        ready_hands = {label for label, gesture in detector.open_hands.items() if gesture.ready}
        image = draw(frame, game, now, state, hands, fps,
                     effects, held_lanes, stamp, camera_status=camera_status,
                     start_cue=start_cue, input_lanes=input_lanes, ready_hands=ready_hands)
        if back_hold.progress > 0:
            # 엄지 아래를 유지하는 동안 '뒤로가기' 진행 상황 표시
            cv2.putText(image, f'BACK {round(back_hold.progress * 100)}%', (260, 95),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, (120, 200, 255), 2, cv2.LINE_AA)
        if screen is not None:
            surface = pygame.image.frombuffer(image, (640, 480), 'BGR')
            screen.blit(surface, (0, 0))
            present(screen)
            clock.tick(90)
        else:
            cv2.imshow('Hand Beat', image)
