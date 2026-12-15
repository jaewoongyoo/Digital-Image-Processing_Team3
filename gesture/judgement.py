GOOD_WINDOW = 0.20
CAMERA_HOLD_WINDOW = 0.26


def judge(delta, *, good_window=GOOD_WINDOW):
    error = abs(delta)
    if error <= 0.1 + 1e-9:
        return "PERFECT"
    if error <= good_window + 1e-9:
        return "GOOD"
    return "MISS"
