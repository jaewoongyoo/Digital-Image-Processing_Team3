"""Play a chart in a keyboard-only Pygame window."""
import sys
from math import ceil
from pathlib import Path
from time import monotonic

import pygame
from interface.display import open_canvas, present

from game.game_manager import GameManager
from interface.audio_manager import AudioManager, create_demo
from interface.game_ui import draw_result
from interface.keyboard_input import LANE_KEYS, poll_pygame
from interface.song_select import select_chart
from interface.title_screen import show as show_title
from settings import HIT_Y, START_CUE_SECONDS

LANE_WIDTH = 160
NOTE_SPEED = 180
NOTE_COLORS = {'tap': (100, 225, 255), 'hold': (255, 215, 85), 'chord': (220, 150, 255)}


def run(chart_path, audio_offset_ms, demo_path):
    audio = None
    try:
        pygame.display.init()
        pygame.font.init()
        screen = open_canvas()
        pygame.display.set_caption('Hand Beat - Keyboard Test')
        if not show_title(screen):
            return 0
        while True:
            chart = select_chart(screen, chart_path, demo_path)
            if chart is None:
                return 0
            if not demo_path.exists() and demo_path.resolve() == Path(chart['audio']).resolve():
                create_demo(demo_path)
            audio = AudioManager(chart['audio'])
            if play(screen, chart['notes'], audio, audio_offset_ms / 1000, auto_start=True) != 'back':
                break
            audio.close()
            audio = None
    except (OSError, ValueError, KeyError, RuntimeError, pygame.error) as exc:
        print(f'Hand Beat error: {exc}', file=sys.stderr)
        return 1
    finally:
        if audio is not None:
            audio.close()
        pygame.quit()
    return 0


def play(screen, notes, audio, audio_offset, *, auto_start=False):
    font = pygame.font.Font(None, 26)
    cue_font = pygame.font.Font(None, 108)
    clock = pygame.time.Clock()
    game = GameManager(notes)
    state, start = 'ready', 0.0
    if auto_start:
        state, start = 'countdown', monotonic() + 3
    while True:
        controls = poll_pygame()
        if controls.quit_requested:
            return
        stamp = monotonic()
        if controls.reset:
            audio.stop()
            game = GameManager(notes)
            state = 'ready'
        if controls.begin and state == 'result':
            return 'back'
        if controls.begin and state == 'ready':
            state, start = 'countdown', stamp + 3
        if state == 'countdown' and stamp >= start:
            audio.play()
            start = stamp = monotonic()
            state = 'playing'

        now = stamp - start
        keys = pygame.key.get_pressed()
        held = {lane for lane, key in enumerate(LANE_KEYS) if keys[key]}
        if state == 'playing':
            now -= audio_offset
            active_lane = game.active['lane'] if game.active else None
            game.update(now, active_lane if active_lane in held else None)
            for lane in dict.fromkeys(controls.pressed):
                game.hit(lane, now)
            if game.finished and not audio.busy():
                state = 'result'

        start_cue = state == 'playing' and stamp - start < START_CUE_SECONDS
        draw(screen, font, game, state, now, held, cue_font, start_cue)
        present(screen)
        clock.tick(60)


def draw(screen, font, game, state, now, held, cue_font, start_cue):
    if state == 'result':
        image = draw_result(game, stamp=now)
        screen.blit(pygame.image.frombuffer(image, (640, 480), 'BGR'), (0, 0))
        return
    screen.fill((0, 0, 0))
    for lane in range(4):
        x = lane * LANE_WIDTH
        pygame.draw.line(screen, (65, 65, 65), (x, 76), (x, 479))
        color = (100, 225, 255) if lane in held else (135, 135, 135)
        pygame.draw.rect(screen, color, (x + 8, HIT_Y - 12, LANE_WIDTH - 16, 24), 2)
        label = font.render(pygame.key.name(LANE_KEYS[lane]).upper(), True, color)
        screen.blit(label, label.get_rect(midtop=(x + LANE_WIDTH // 2, HIT_Y + 18)))

    message = 'SPACE: start'
    if state == 'countdown':
        message = ''
    elif state == 'playing':
        screen.set_clip(pygame.Rect(0, 76, 640, 362))
        for note in game.notes:
            if note['state'] in ('pending', 'holding'):
                draw_note(screen, note, now)
        screen.set_clip(None)
        message = f'{now:.1f}s   {game.feedback}'

    labels = (f'Score {game.score}   Combo {game.combo}   |   R reset   Esc quit', message)
    for index, label in enumerate(labels):
        screen.blit(font.render(label, True, (245, 245, 245)), (12, 12 + index * 28))
    if state == 'countdown' or start_cue:
        label = 'START' if start_cue else str(max(1, ceil(-now)))
        cue = cue_font.render(label, True, (100, 225, 255))
        screen.blit(cue, cue.get_rect(center=screen.get_rect().center))


def draw_note(screen, note, now):
    kind = note['type']
    color = NOTE_COLORS[kind]
    y = round(HIT_Y + NOTE_SPEED * (now - note['time']))
    if kind == 'chord':
        lanes = note['lanes']
        first, second = (lane * LANE_WIDTH + LANE_WIDTH // 2 for lane in lanes)
        pygame.draw.line(screen, color, (first, y), (second, y), 3)
    else:
        lanes = [note['lane']]
    for lane in lanes:
        x = lane * LANE_WIDTH + LANE_WIDTH // 2
        if kind == 'hold':
            end_y = round(y - NOTE_SPEED * note['duration'])
            if note['state'] == 'holding':
                y = HIT_Y
            if end_y < y:
                pygame.draw.rect(screen, color, (x - 12, end_y, 24, y - end_y))
        if note['state'] == 'pending':
            pygame.draw.rect(screen, color, (x - 42, y - 9, 84, 18), border_radius=5)
