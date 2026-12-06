def judge(delta, *, good_grace=0.):
    error = abs(delta)
    if error <= 0.1 + 1e-9:
        return "PERFECT"
    if error <= 0.2 + good_grace + 1e-9:
        return "GOOD"
    return "MISS"
