"""Shared Hand Beat title screen for camera and keyboard sessions."""
from math import cos, exp, pi, sin, tau
from random import Random
from time import monotonic

import pygame
from interface.display import present

from interface.audio_manager import play_transition_sound
from gesture.menu_gestures import MenuGestures
from interface.keyboard_input import poll_pygame

FIST_CONFIRM_SECONDS = 0.8     # 주먹을 이 시간 동안 유지하면 선택 (엄지 제스처 중 주먹으로 오인식되는 것을 줄이려고 0.25 -> 0.8)
TRANSITION_SECONDS = 0.59
BEATS_PER_MINUTE = 144
SIZE = (640, 480)
CENTER = (320, 198)
CYAN = (81, 227, 255)
PINK = (255, 75, 162)


class TitleArt:
    def __init__(self):
        self.canvas = pygame.Surface(SIZE)
        self.background = self.make_background()
        self.lights = pygame.Surface(SIZE, pygame.SRCALPHA)
        font = pygame.font.Font(None, 118)
        font.set_bold(True)
        font.set_italic(True)
        self.logo = font.render('HAND BEAT', True, (242, 250, 255))
        self.logo_cyan = font.render('HAND BEAT', True, CYAN)
        self.logo_pink = font.render('HAND BEAT', True, PINK)
        font = pygame.font.Font(None, 27)
        self.prompts = {
            True: font.render('Make a fist to continue', True, (235, 248, 255)),
            False: font.render('Press SPACE to continue', True, (235, 248, 255)),
        }
        rng = Random(28)
        self.particles = [
            (rng.uniform(0, tau), rng.random(), rng.uniform(0.12, 0.42), rng.randrange(3))
            for _ in range(115)
        ]

    @staticmethod
    def make_background():
        background = pygame.Surface(SIZE)
        background.fill((5, 7, 20))
        for center, tint in (((155, 173), (14, 62, 129)), ((479, 228), (108, 16, 66))):
            glow = pygame.Surface(SIZE)
            for radius in range(260, 0, -4):
                strength = (1 - radius / 264) ** 2
                pygame.draw.circle(glow, tuple(round(c * strength) for c in tint), center, radius)
            background.blit(glow, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
        return background

    def draw_stage(self, elapsed):
        beat_count = elapsed * BEATS_PER_MINUTE / 60
        phase = beat_count % 1
        impact = exp(-phase * 7)
        canvas, lights = self.canvas, self.lights
        canvas.blit(self.background, (0, 0))
        lights.fill((0, 0, 0, 0))

        horizon = 279
        for x in range(-640, 1281, 96):
            pygame.draw.aaline(lights, (51, 100, 169, 105), (320, horizon), (x, 480))
        for index in range(12):
            depth = ((index + phase) / 12) ** 2
            y = round(horizon + depth * 210)
            pygame.draw.line(lights, (50, 130, 193, round(25 + depth * 100)),
                             (0, y), (640, y))

        for band, color in enumerate((CYAN, PINK)):
            ripple = (phase + band * 0.44) % 1
            width = 235 + round(480 * ripple)
            height = 92 + round(260 * ripple)
            ring = pygame.Rect(0, 0, width, height)
            ring.center = CENTER
            pygame.draw.ellipse(lights, (*color, round(138 * (1 - ripple))), ring, 2)

        for angle, offset, speed, color_index in self.particles:
            depth = (offset + elapsed * speed) % 1
            radius = 18 + 370 * depth
            dx, dy = cos(angle), sin(angle) * 0.73
            x = CENTER[0] + dx * radius
            y = CENTER[1] + dy * radius
            trail = 4 + depth * (9 + 28 * impact)
            color = (CYAN, PINK, (255, 202, 125))[color_index]
            alpha = round(210 * sin(pi * depth))
            pygame.draw.line(lights, (*color, alpha),
                             (x - dx * trail, y - dy * trail), (x, y), 1 + int(depth > 0.65))
        canvas.blit(lights, (0, 0))
        return beat_count, impact

    def draw(self, screen, elapsed, camera_live, held):
        beat_count, impact = self.draw_stage(elapsed)
        canvas = self.canvas
        for index in range(35):
            x = 52 + index * 15
            wave = (1 + sin(index * 1.19 - beat_count * tau)) / 2
            bar_height = 5 + round((9 + 24 * impact) * wave)
            color = CYAN if index < 18 else PINK
            color = tuple(round(channel * (0.34 + 0.35 * impact)) for channel in color)
            pygame.draw.rect(canvas, color, (x, 320 - bar_height, 8, bar_height), border_radius=3)

        self.draw_logo(impact)
        label = self.prompts[camera_live]
        opacity = (1 + cos(tau * elapsed / 1.8)) / 2
        label.set_alpha(255 if held else round(255 * opacity))
        canvas.blit(label, label.get_rect(center=(320, 376)))
        if held:
            progress = round(180 * held / FIST_CONFIRM_SECONDS)
            pygame.draw.rect(canvas, CYAN, (230, 397, progress, 3))

        if screen.get_size() == SIZE:
            screen.blit(canvas, (0, 0))
        else:
            pygame.transform.smoothscale(canvas, screen.get_size(), screen)

    def draw_logo(self, impact):
        scale = 1 + 0.085 * impact
        size = tuple(round(length * scale) for length in self.logo.get_size())
        offset = 2 + round(4 * impact)
        for layer, center in (
            (self.logo_pink, (CENTER[0] + offset, CENTER[1] + offset + 2)),
            (self.logo_cyan, (CENTER[0] - offset, CENTER[1] + offset)),
            (self.logo, CENTER),
        ):
            scaled = pygame.transform.smoothscale(layer, size)
            self.canvas.blit(scaled, scaled.get_rect(center=center))

    def draw_transition(self, screen, progress):
        width, height = screen.get_size()
        self.lights.fill((0, 0, 0, 0))
        pygame.draw.rect(self.lights, (5, 7, 20, round(255 * progress ** 2)), self.lights.get_rect())
        for color, spacing in ((CYAN, 0), (PINK, 68)):
            radius = round(105 + 530 * progress) - spacing
            ring = pygame.Rect(0, 0, 2 * radius, round(1.2 * radius))
            ring.center = CENTER
            pygame.draw.ellipse(self.lights, (*color, round(220 * (1 - progress))),
                                ring, max(1, round(7 * (1 - progress))))
        overlay = self.lights if (width, height) == SIZE else pygame.transform.smoothscale(
            self.lights, (width, height)
        )
        screen.blit(overlay, (0, 0))


def show(screen, read_hands=None):
    clock = pygame.time.Clock()
    art = TitleArt()
    started = monotonic()
    gestures = MenuGestures(require_open=False)   # 시작 화면은 열린 손을 먼저 보일 필요 없음
    confirmed_at = None
    camera_live = False

    while True:
        controls = poll_pygame()
        if controls.quit_requested:
            return False
        held = 0
        if confirmed_at is None:
            camera_live, hands = read_hands() if read_hands else (False, [])
            now = monotonic()
            _, held = gestures.update(hands, now)     # 주먹을 쥐고 유지한 시간 (한두 프레임 흔들려도 이어서 셈)
            if held >= FIST_CONFIRM_SECONDS or controls.begin:
                confirmed_at = now
                held = min(held, FIST_CONFIRM_SECONDS)
                play_transition_sound()
        else:
            now = monotonic()
        art.draw(screen, now - started, camera_live, held)
        if confirmed_at is not None:
            progress = min(1, (now - confirmed_at) / TRANSITION_SECONDS)
            art.draw_transition(screen, progress)
            if progress == 1:
                present(screen)
                return True
        present(screen)
        clock.tick(60)
