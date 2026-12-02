"""Screen-space brush sampling with bounded work for off-canvas gestures."""
import math


def clipped_samples(a, b, width, height):
    """Yield points at most one pixel apart on the viewport-clipped segment."""
    x, y = a; dx, dy = b[0]-x, b[1]-y
    lo, hi = 0., 1.
    for origin, delta, limit in ((x, dx, width), (y, dy, height)):
        if not delta:
            if not 0 <= origin <= limit:return
            continue
        t, u = sorted((-origin/delta, (limit-origin)/delta))
        lo, hi = max(lo, t), min(hi, u)
        if lo > hi:return
    n = math.ceil(math.hypot(dx, dy)*(hi-lo))
    if n == 0:
        yield x+lo*dx, y+lo*dy
        return
    for i in range(n+1):
        t = lo+(hi-lo)*i/n
        yield x+t*dx, y+t*dy
