"""NEON PULSE presentation tokens; gesture help is replaceable independently."""
from settings import HIT_Y


def bgr(hex_color):
    return tuple(bytes.fromhex(hex_color.lstrip('#'))[::-1])


COLORS = {name: bgr(value) for name, value in {
    'background': '#080D1C', 'panel': '#121C32', 'lane': '#3B5070',
    'text': '#F4F8FF', 'muted': '#A8B8D0', 'tap': '#28E7FF',
    'hold': '#48F59A', 'tail': '#FFD45A', 'chord': '#BE83FF',
    'PERFECT': '#FFFFFF', 'GOOD': '#72E7FF', 'MISS': '#FF5776',
    'Left': '#FFFFFF', 'Right': '#FFB8E4',
}.items()}

GESTURE_HELP = {
    'tap': dict(display_name='HIT', icon_type='down',
                help_text='Strike through cyan line', keyboard='Press a lane key'),
    'hold': dict(display_name='HOLD', icon_type='fist',
                 help_text='Close fist and keep lane', keyboard='Keep the key down'),
    'chord': dict(display_name='CHORD', icon_type='link',
                  help_text='Strike with both hands', keyboard='Press two linked keys'),
}

LANE_KEYS = ('D', 'F', 'J', 'K')
# Keep the previous top-to-pad travel time, then accelerate within that interval.
NOTE_HORIZON_Y = 74
NOTE_APPROACH_SECONDS = (HIT_Y - NOTE_HORIZON_Y) / 180
NOTE_ACCELERATION = .55
NOTE_FAR_SCALE = .40
