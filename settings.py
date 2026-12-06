"""Shared layout in camera coordinates; display scales independently."""

DISPLAY_WIDTH = 960
DISPLAY_HEIGHT = 720
START_CUE_SECONDS = 0.55
HIT_Y = 425
RESET_Y = 345
TAP_INPUT_Y = 365  # Physical hand stroke; visual notes still land on HIT_Y.
HOLD_TOP = 405
FIST_ZONE_TOP = 350
PALM_HIT_SPEED = 240  # 8 pixels per frame at 30 FPS
CHORD_WINDOW = 0.10  # Max time between the two strikes, in seconds
HAND_TIMING_GRACE = .10  # Extra GOOD window for camera gestures only.
HAND_CHORD_WINDOW = .16
