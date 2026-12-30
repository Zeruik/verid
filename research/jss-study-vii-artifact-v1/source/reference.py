"""E7 strong same-information exact global assignment reference."""
from functools import lru_cache

def solve(rows, x, y):
    n = len(rows)
    if not 1 <= n <= 16 or len(x) != n or len(y) != n:
        raise ValueError("invalid dimensions")
    if any(type(v) is not int for v in (*x, *y, *rows)):
        raise ValueError("noninteger input")
    if any(r < 0 or r >= 1 << n for r in rows):
        raise ValueError("invalid row mask")
    @lru_cache(None)
    def best(i, used):
        if i == n:
            return (0, 0, (), ())
        lo = hi = None
        lo_w = hi_w = None
        for j in range(n):
            if used & (1 << j) or not rows[i] & (1 << j):
                continue
            tail = best(i + 1, used | (1 << j))
            if tail is None:
                continue
            a = x[i] * y[j] + tail[0]
            b = x[i] * y[j] + tail[1]
            ap, bp = (j,) + tail[2], (j,) + tail[3]
            if lo is None or (a, ap) < (lo, lo_w):
                lo, lo_w = a, ap
            if hi is None or b > hi or (b == hi and bp < hi_w):
                hi, hi_w = b, bp
        if lo is None:
            return None
        return lo, hi, lo_w, hi_w
    return best(0, 0)
