"""Live menu preview and feedback from the same frames used for navigation."""
from time import monotonic

import cv2
import pygame

from gesture.menu_gestures import FIST_CONFIRM_SECONDS, THUMB_HOLD_SEC, MenuGestures

CYAN = (81, 227, 255)
PINK = (255, 100, 166)
GREEN = (103, 249, 190)
MUTED = (172, 191, 219)
VIEW = pygame.Rect(496, 14, 128, 96)
PANEL = pygame.Rect(VIEW.x - 2, VIEW.y - 2, VIEW.width + 4, VIEW.height + 28)


class MenuCamera:
    def __init__(self, reader, stage):
        self.reader = reader
        self.stage = stage
        self.gestures = MenuGestures(require_open=stage != 'title')
        # Don't carry a thumbs-down from difficulty or gameplay through the song list.
        self.gestures.back_latched = stage == 'song'
        self.frame = None
        self.font = pygame.font.Font(None, 18)
        self.move_until = 0.
        self.move = 0
        self.label, self.progress, self.color = 'CAM OFF', 0., MUTED

    def poll(self):
        if self.reader is None:
            return monotonic(), 0, 0.
        self.frame, hands = self.reader()
        now = monotonic()
        if self.frame is None:
            self.gestures.reset()
            self.label, self.progress, self.color = 'CAM OFF', 0., MUTED
            return now, 0, 0.
        swipe, _ = self.gestures.update(hands, now)
        # Allow tracking grace, but only confirm a fist visible in this frame.
        visible = [self.gestures.fist_since[h['label']] for h in hands
                   if h['shape'] == 'FIST' and h['label'] in self.gestures.fist_since]
        held = now - min(visible) if visible else 0.
        if swipe:
            self.move, self.move_until = swipe, now + .30
        self.label, self.progress, self.color = self._feedback(hands, held, now, bool(visible))
        return now, swipe, held

    def _feedback(self, hands, held, now, fist_visible):
        g = self.gestures
        if not hands:
            return 'SHOW HAND', 0., MUTED
        if self.stage != 'title' and 'DOWN' in g.thumb_dir.values():
            if g.back_latched and not g.back:
                return 'RELEASE THUMB', 0., MUTED
            return 'BACK', g.back_progress, PINK
        if fist_visible:
            action = {'title': 'START', 'song': 'SELECT SONG', 'difficulty': 'PLAY'}[self.stage]
            return action, min(1., held / FIST_CONFIRM_SECONDS), GREEN
        if self.stage != 'title':
            if now < self.move_until:
                return ('NEXT' if self.move > 0 else 'PREVIOUS'), 1., CYAN
            for label, direction in g.thumb_dir.items():
                if direction in ('LEFT', 'RIGHT'):
                    progress = (now - g.thumb_since[label]) / THUMB_HOLD_SEC
                    return ('NEXT' if direction == 'RIGHT' else 'PREVIOUS'), min(1., max(0., progress)), CYAN
        if any(h['shape'] != 'OPEN' for h in hands):
            return 'OPEN HAND', 0., MUTED
        return 'READY', 0., CYAN

    def draw(self, canvas, difficulty=None):
        if not self.reader:
            return
        pygame.draw.rect(canvas, (7, 15, 34), PANEL, border_radius=5)
        pygame.draw.rect(canvas, self.color, PANEL, 1, border_radius=5)
        if self.frame is not None:
            # Frames are already mirrored and include the tracked hand landmarks.
            small = cv2.resize(self.frame, VIEW.size, interpolation=cv2.INTER_AREA)
            canvas.blit(pygame.image.frombuffer(small, VIEW.size, 'BGR'), VIEW)
            pygame.draw.circle(canvas, (7, 15, 34), (VIEW.left + 9, VIEW.top + 9), 5)
            pygame.draw.circle(canvas, GREEN, (VIEW.left + 9, VIEW.top + 9), 3)
        else:
            help_text = self.font.render('Use keyboard', True, MUTED)
            canvas.blit(help_text, help_text.get_rect(center=VIEW.center))
        text = f'PLAY {difficulty.upper()}' if self.label == 'PLAY' and difficulty else self.label
        label = self.font.render(text, True, self.color)
        y = VIEW.bottom + 10
        if self.progress:
            percent = self.font.render(f'{int(100 * self.progress)}%', True, self.color)
            canvas.blit(label, label.get_rect(midleft=(VIEW.left + 4, y)))
            canvas.blit(percent, percent.get_rect(midright=(VIEW.right - 4, y)))
            bar = pygame.Rect(VIEW.left + 3, PANEL.bottom - 6, VIEW.width - 6, 3)
            pygame.draw.rect(canvas, (45, 62, 91), bar)
            bar.width = round(bar.width * self.progress)
            pygame.draw.rect(canvas, self.color, bar)
        else:
            canvas.blit(label, label.get_rect(center=(VIEW.centerx, y + 2)))

    def draw_guide(self, canvas):
        if self.frame is None:
            return
        for x, gesture, action, color in ((123, 'SWIPE', 'Move', CYAN),
                                          (304, 'FIST', 'Select', GREEN),
                                          (496, 'THUMB DOWN', 'Back', PINK)):
            hint = self.font.render(gesture, True, color)
            caption = self.font.render(action, True, (237, 244, 255))
            left = x - (hint.get_width() + caption.get_width() + 10) // 2
            canvas.blit(hint, (left, 453))
            canvas.blit(caption, (left + hint.get_width() + 10, 453))
