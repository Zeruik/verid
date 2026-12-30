"""E7 independent exhaustive permutation oracle (prospective; no execution).
Finite n=4 public synthetic graph study. The objective is the exact integer
sum of paired products, not covariance; the caller applies the fixed marginal
conversion. No candidate/reference imports, shared helpers or expected data.
"""
from itertools import permutations

N = 4
MASK = (1 << N) - 1


def solve(rows: tuple[int, ...], x: tuple[int, ...], y: tuple[int, ...]):
    """Return None if no perfect matching, otherwise (lo, hi, arglo, arghi).

    rows[i] has bit j precisely when row i may pair with column j.
    Both witnesses are the lexicographically least optimal full assignments.
    Invalid shapes are not infeasible graphs: they raise ValueError.
    """
    if any(type(v) is not tuple or len(v) != N for v in (rows, x, y)):
        raise ValueError("exact four-element tuple inputs required")
    if any(type(r) is not int or not 0 <= r <= MASK for r in rows):
        raise ValueError("invalid adjacency row mask")
    if any(type(v) is not int for v in (*x, *y)):
        raise ValueError("integer marginal values required")

    lo = hi = None
    arglo = arghi = None
    for assignment in permutations(range(N)):
        if any((rows[i] & (1 << j)) == 0 for i, j in enumerate(assignment)):
            continue
        value = sum(x[i] * y[j] for i, j in enumerate(assignment))
        if lo is None or value < lo or (value == lo and assignment < arglo):
            lo, arglo = value, assignment
        if hi is None or value > hi or (value == hi and assignment < arghi):
            hi, arghi = value, assignment

    if lo is None:
        if hi is not None or arglo is not None or arghi is not None:
            raise RuntimeError("inconsistent infeasibility state")
        return None

    if hi is None or arglo is None or arghi is None or lo > hi:
        raise RuntimeError("inconsistent endpoint state")
    for value, assignment in ((lo, arglo), (hi, arghi)):
        if (type(assignment) is not tuple or len(assignment) != N
                or sorted(assignment) != list(range(N))):
            raise RuntimeError("non-bijection endpoint witness")
        if any(not (rows[i] & (1 << assignment[i])) for i in range(N)):
            raise RuntimeError("endpoint witness outside graph")
        if sum(x[i] * y[assignment[i]] for i in range(N)) != value:
            raise RuntimeError("endpoint witness objective mismatch")
    return lo, hi, arglo, arghi
