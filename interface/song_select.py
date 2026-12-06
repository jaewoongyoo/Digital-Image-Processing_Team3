"""Shared song selection for the camera and keyboard sessions."""
from math import floor, sin
from pathlib import Path
from time import monotonic

import pygame

from game.difficulty import apply_difficulty
from game.note_manager import load_chart
from interface.audio_manager import create_demo, play_transition_sound
from interface.title_screen import CYAN, PINK, FIST_CONFIRM_SECONDS, TitleArt

PAGE_TURN_SECONDS = 0.38
DISC_COLORS = (CYAN, PINK, (161, 128, 255), (255, 174, 85), (103, 249, 190))
DIFFICULTIES = ('easy', 'normal', 'hard')
BACK_BUTTON = pygame.Rect(18, 29, 44, 36)


def select_chart(screen, chart_path, demo_path, read_hands=None):
    """Return the chosen chart, or None if the player exits."""
    preset = load_chart(chart_path)
    audio = demo_path.parent
    tracks = sorted(
        (path for path in audio.iterdir() if path.is_file()
         and path.suffix.lower() in {'.mp3', '.wav'}
         and path.resolve() != demo_path.resolve()
         and path.resolve() != Path(preset['audio']).resolve()),
        key=lambda path: path.name.casefold(),
    ) if audio.is_dir() else []
    titles = [preset.get('title', chart_path.stem)] + [path.stem for path in tracks]
    art = TitleArt()
    fonts = [pygame.font.Font(None, size) for size in (56, 34, 23)]
    clock = pygame.time.Clock()
    started = monotonic()
    target = 0
    turn_from = 0.0
    turn_started = started
    gestures = MenuGestures()
    previewed = None
    preview_error = False

    while True:
        controls = poll_menu(gestures, read_hands)
        if controls is None:
            return None
        now, direction, confirm, held, _ = controls
        progress = min(1, (now - turn_started) / PAGE_TURN_SECONDS)
        position = turn_from + (target - turn_from) * (1 - (1 - progress) ** 3)
        if direction and len(titles) > 1:
            turn_from, turn_started = position, now
            target += direction
        selected = target % len(titles)
        if confirm or held >= FIST_CONFIRM_SECONDS:
            if pygame.mixer.get_init():
                pygame.mixer.music.stop()
            play_transition_sound()
            difficulty = choose_difficulty(screen, art, fonts, titles[selected], selected, read_hands)
            if pygame.mixer.get_init():
                pygame.mixer.quit()
            if difficulty == 'back':
                turn_from = target
                turn_started = monotonic()
                gestures = MenuGestures()
                previewed = None
                continue
            if difficulty is None:
                return None
            if selected == 0:
                return apply_difficulty(preset, difficulty)
            draw(screen, art, fonts, titles, target, target, now - started, 'Preparing chart...')
            from tools.auto_chart import load_audio, make_chart

            track = tracks[selected - 1]
            chart = make_chart(load_audio(track), difficulty='normal')
            chart.update(title=titles[selected], audio=str(track))
            return apply_difficulty(chart, difficulty)

        if selected != previewed:
            previewed = selected
            track = Path(preset['audio']) if selected == 0 else tracks[selected - 1]
            try:
                if track.resolve() == demo_path.resolve() and not demo_path.exists():
                    create_demo(demo_path)
                pygame.mixer.init()
                pygame.mixer.music.load(str(track))
                pygame.mixer.music.play(fade_ms=180)
                preview_error = False
            except (OSError, pygame.error):
                if pygame.mixer.get_init():
                    pygame.mixer.music.stop()
                preview_error = True

        status = 'Preview unavailable' if preview_error else ''
        draw(screen, art, fonts, titles, target, position, now - started, status, held)
        clock.tick(60)


def poll_menu(gestures, read_hands, back_button=None):
    direction = 0
    confirm = False
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            return None
        if (back_button is not None and event.type == pygame.MOUSEBUTTONDOWN
                and event.button == 1 and back_button.collidepoint(event.pos)):
            return monotonic(), 0, False, 0, True
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                return None if back_button is None else (monotonic(), 0, False, 0, True)
            if back_button is not None and event.key == pygame.K_BACKSPACE:
                return monotonic(), 0, False, 0, True
            if event.key in (pygame.K_LEFT, pygame.K_UP):
                direction -= 1
            elif event.key in (pygame.K_RIGHT, pygame.K_DOWN):
                direction += 1
            elif event.key in (pygame.K_SPACE, pygame.K_RETURN):
                confirm = True
    _, hands = read_hands() if read_hands else (False, [])
    now = monotonic()
    swipe, held = gestures.update(hands, now)
    return now, direction + swipe, confirm or held >= FIST_CONFIRM_SECONDS, held, False


def choose_difficulty(screen, art, fonts, title, track, read_hands):
    gestures = MenuGestures()
    clock = pygame.time.Clock()
    started = monotonic()
    selected = DIFFICULTIES.index('normal')
    while True:
        controls = poll_menu(gestures, read_hands, BACK_BUTTON)
        if controls is None:
            return None
        now, direction, confirm, held, back = controls
        if back:
            return 'back'
        selected = (selected + direction) % len(DIFFICULTIES)
        if confirm:
            return DIFFICULTIES[selected]

        elapsed = now - started
        _, impact = art.draw_stage(elapsed)
        canvas = art.canvas
        heading, option, detail = fonts
        text(canvas, 'SELECT DIFFICULTY', heading, (240, 249, 255), (320, 64))
        x, y = BACK_BUTTON.center
        pygame.draw.line(canvas, CYAN, (x - 9, y), (x + 10, y), 3)
        pygame.draw.lines(canvas, CYAN, False, ((x - 1, y - 8), (x - 9, y), (x - 1, y + 8)), 3)
        draw_disc(canvas, track, 0, impact, elapsed)
        text(canvas, title, detail, (225, 236, 253), (320, 343))
        for index, difficulty in enumerate(DIFFICULTIES):
            active = index == selected
            color = (103, 249, 190) if index == 0 else (CYAN if index == 1 else PINK)
            x = 116 + index * 204
            card = pygame.Rect(0, 0, 182 if active else 162, 66 if active else 56)
            card.center = (x, 402 if active else 410)
            left, top, right, bottom = card.left, card.top, card.right, card.bottom
            cut = 17
            points = (
                (left + cut, top), (right, top), (right, bottom - cut),
                (right - cut, bottom), (left, bottom), (left, top + cut),
            )
            pygame.draw.polygon(canvas, (19, 39, 65) if active else (12, 21, 41), points)
            edge = tuple(round(channel * (0.83 + 0.17 * impact)) for channel in color)
            pygame.draw.lines(canvas, edge if active else (59, 81, 119), True, points,
                              3 if active else 1)
            if active:
                pygame.draw.line(canvas, edge, (left + 15, bottom - 7), (right - 24, bottom - 7), 2)
            text(canvas, difficulty.upper(), option, color, card.center)
        if held:
            pygame.draw.rect(canvas, CYAN, (230, 463, round(180 * held / FIST_CONFIRM_SECONDS), 3))
        screen.blit(canvas, (0, 0))
        pygame.display.flip()
        clock.tick(60)


class MenuGestures:
    def __init__(self):
        self.ready = False
        self.fist_since = {}
        self.anchors = {}
        self.next_swipe = 0.0

    def update(self, hands, now):
        # Require an open hand so a fist carried over from the previous screen cannot confirm.
        if any(hand['shape'] == 'OPEN' for hand in hands) and not any(
            hand['shape'] == 'FIST' for hand in hands
        ):
            self.ready = True
        self.fist_since = {
            hand['label']: self.fist_since.get(hand['label'], now)
            for hand in hands if self.ready and hand['shape'] == 'FIST'
        }
        held = max((now - start for start in self.fist_since.values()), default=0)
        anchors = {}
        swipe = 0
        for hand in hands:
            if hand['shape'] != 'OPEN':
                continue
            label = hand['label']
            x, y = hand['center']
            previous = self.anchors.get(label, (x, y, now))
            old_x, old_y, start = previous
            elapsed = now - start
            dx = x - old_x
            if 0 < elapsed <= 0.24 and abs(dx) >= 65 and abs(dx) > 1.5 * abs(y - old_y):
                if now >= self.next_swipe:
                    swipe = 1 if dx > 0 else -1
                    self.next_swipe = now + 0.45
                previous = (x, y, now)
            elif elapsed > 0.24:
                previous = (x, y, now)
            anchors[label] = previous
        self.anchors = anchors
        return swipe, held


def text(canvas, label, font, color, center, max_width=600):
    while font.size(label)[0] > max_width:
        label = label.rstrip('.')[:-1] + '...'
    surface = font.render(label, True, color)
    canvas.blit(surface, surface.get_rect(center=center))


def draw(screen, art, fonts, titles, target, position, elapsed, status, held=0):
    _, impact = art.draw_stage(elapsed)
    canvas = art.canvas
    heading, song_font, detail = fonts

    text(canvas, 'SELECT MUSIC', heading, (240, 249, 255), (320, 59))
    pages = range(floor(position) - 2, floor(position) + 4) if len(titles) > 1 else (0,)
    for index in sorted(pages, key=lambda page: abs(page - position), reverse=True):
        offset = index - position
        if abs(offset) >= 2.4:
            continue
        draw_disc(canvas, index % len(titles), offset, impact, elapsed)

    if len(titles) > 1:
        pygame.draw.polygon(canvas, CYAN, ((33, 251), (48, 241), (48, 261)))
        pygame.draw.polygon(canvas, CYAN, ((607, 251), (592, 241), (592, 261)))
    selected = target % len(titles)
    text(canvas, titles[selected], song_font, (245, 250, 255), (320, 385), max_width=560)
    text(canvas, f'{selected + 1} / {len(titles)}', detail, CYAN, (580, 59))
    if status:
        text(canvas, status, detail, (225, 236, 253), (320, 433))
    if held:
        pygame.draw.rect(canvas, CYAN, (230, 452, round(180 * held / FIST_CONFIRM_SECONDS), 3))
    screen.blit(canvas, (0, 0))
    pygame.display.flip()


def draw_disc(canvas, track, offset, impact, elapsed):
    focus = max(0, 1 - abs(offset))
    radius = round(max(47, 75 - 12 * abs(offset)) + 29 * focus)
    center = (round(320 + 182 * offset), round(217 + 32 * abs(offset)))
    color = DISC_COLORS[track % len(DISC_COLORS)]
    brightness = 0.46 + focus * (0.43 + 0.11 * impact)
    accent = tuple(round(channel * brightness) for channel in color)
    pygame.draw.circle(canvas, (5, 8, 20), center, radius + 6)
    pygame.draw.circle(canvas, accent, center, radius + 5, 2)
    pygame.draw.circle(canvas, (12, 20, 39), center, radius)
    for groove in range(radius - 5, 20, -7):
        pygame.draw.circle(canvas, (29, 43, 66), center, groove, 1)

    # Each track gets an original label pattern based on its position in the list.
    label_radius = round(radius * 0.45)
    pygame.draw.circle(canvas, accent, center, label_radius)
    label = pygame.Rect(0, 0, 2 * label_radius, 2 * label_radius)
    label.center = center
    phase = elapsed * (0.8 + 0.8 * focus) + track * 0.7
    for band in range(3):
        arc = label.inflate(-8 * (band + 1), -8 * (band + 1))
        start = phase + band + track * 0.25
        pygame.draw.arc(canvas, (16, 29, 57), arc, start, start + 2.8, 3)
    pygame.draw.circle(canvas, (8, 13, 28), center, 6)
