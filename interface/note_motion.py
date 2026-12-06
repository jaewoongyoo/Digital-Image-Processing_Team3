"""Song-time projection only: the game still owns all input and judgement times."""
from interface.ui_theme import (
    NOTE_ACCELERATION, NOTE_APPROACH_SECONDS, NOTE_FAR_SCALE, NOTE_HORIZON_Y,
)
from settings import HIT_Y


def note_scale(y):
    depth = min(1.12, max(0., (y - NOTE_HORIZON_Y) / (HIT_Y - NOTE_HORIZON_Y)))
    return NOTE_FAR_SCALE + (1 - NOTE_FAR_SCALE) * depth


def project_x(pad_x, y):
    """Project a pad-space X into the same depth as the note at Y.

    Below the judgement line the input deck stays full width. Camera landmarks
    and gesture coordinates are never projected.
    """
    return round(320 + (pad_x - 320) * note_scale(min(y, HIT_Y)))


def project_note(seconds_until_hit):
    """Return center Y and scale; zero remaining time lands exactly on the pad.

    The quadratic has positive, increasing velocity throughout approach. Extend
    linearly before spawn so distant future notes cannot turn back into view.
    Late pending notes keep travelling forward through the judgement window.
    """
    progress = 1 - seconds_until_hit / NOTE_APPROACH_SECONDS
    depth = (1 - NOTE_ACCELERATION) * progress
    if progress > 0:
        depth += NOTE_ACCELERATION * progress * progress
    y = NOTE_HORIZON_Y + (HIT_Y - NOTE_HORIZON_Y) * depth
    return y, note_scale(y)
