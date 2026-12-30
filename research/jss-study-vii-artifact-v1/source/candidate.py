"""Exact dot-product extrema over feasible bipartite perfect matchings.

The population covariance transform is external. All arithmetic here is integer.
"""

from functools import lru_cache


def _bits(mask: int):
    while mask:
        bit = mask & -mask
        yield bit.bit_length() - 1
        mask ^= bit


def _component_extrema(rows, x, y, row_ids, col_ids):
    """Solve one balanced connected component, keeping exact witnesses."""
    size = len(row_ids)
    local_masks = tuple(
        sum(1 << k for k, j in enumerate(col_ids) if rows[i] & (1 << j))
        for i in row_ids
    )
    full = (1 << size) - 1

    @lru_cache(maxsize=None)
    def dp(used):
        if used == full:
            return 0, 0, (), ()
        k = used.bit_count()
        i = row_ids[k]
        free = local_masks[k] & ~used
        best_lo = best_hi = None
        for local_j in _bits(free):
            tail = dp(used | (1 << local_j))
            if tail is None:
                continue
            j = col_ids[local_j]
            weight = x[i] * y[j]
            lo, hi, lo_tail, hi_tail = tail
            lo_candidate = (weight + lo, (j,) + lo_tail)
            hi_candidate = (weight + hi, (j,) + hi_tail)
            if best_lo is None or lo_candidate < best_lo:
                best_lo = lo_candidate
            if best_hi is None or (-hi_candidate[0], hi_candidate[1]) < (
                -best_hi[0], best_hi[1]
            ):
                best_hi = hi_candidate
        if best_lo is None:
            return None
        return best_lo[0], best_hi[0], best_lo[1], best_hi[1]

    result = dp(0)
    dp.cache_clear()
    return result


def solve(rows: tuple[int, ...], x: tuple[int, ...], y: tuple[int, ...]):
    """Return None iff no perfect matching exists, or exact extrema/witnesses.

    Row i permits column j iff rows[i] has bit j set. For each extremum,
    a witness is the tuple of original zero-based column IDs in original row
    order. Ties choose the lexicographically smallest full assignment.
    Malformed inputs raise ValueError; the empty valid graph has an empty
    matching with both dot sums zero.
    """
    if type(rows) is not tuple or type(x) is not tuple or type(y) is not tuple:
        raise ValueError("rows, x, and y must be tuples")
    n = len(rows)
    if len(x) != n or len(y) != n:
        raise ValueError("graph and vectors must have equal lengths")
    all_bits = (1 << n) - 1
    if any(type(r) is not int or r < 0 or r > all_bits for r in rows):
        raise ValueError("row masks must be n-bit nonnegative integers")
    if any(type(v) is not int for v in x + y):
        raise ValueError("values must be integers")

    # Construct column-to-row incidence; both sides participate in the
    # connected-component search (an isolated vertex is not silently ignored).
    col_rows = [0] * n
    for i, mask in enumerate(rows):
        for j in _bits(mask):
            col_rows[j] |= 1 << i

    remaining_rows = all_bits
    remaining_cols = all_bits
    lo_total = hi_total = 0
    lo_assignment = [-1] * n
    hi_assignment = [-1] * n
    while remaining_rows:
        seed = remaining_rows & -remaining_rows
        component_rows = seed
        component_cols = 0
        pending_rows = seed
        while pending_rows:
            bit = pending_rows & -pending_rows
            pending_rows ^= bit
            i = bit.bit_length() - 1
            new_cols = rows[i] & ~component_cols
            component_cols |= new_cols
            for j in _bits(new_cols):
                new_rows = col_rows[j] & ~component_rows
                component_rows |= new_rows
                pending_rows |= new_rows
        remaining_rows &= ~component_rows
        remaining_cols &= ~component_cols
        if component_rows.bit_count() != component_cols.bit_count():
            return None
        row_ids = tuple(_bits(component_rows))
        col_ids = tuple(_bits(component_cols))
        result = _component_extrema(rows, x, y, row_ids, col_ids)
        if result is None:
            # Balance alone is insufficient (a Hall-deficient component).
            return None
        lo, hi, lo_cols, hi_cols = result
        lo_total += lo
        hi_total += hi
        for i, low_j, high_j in zip(row_ids, lo_cols, hi_cols):
            lo_assignment[i] = low_j
            hi_assignment[i] = high_j
    if remaining_cols:
        return None

    # Components do not share columns or costs. Optimizing each independently
    # and choosing its lexicographically least optimum in sorted row order
    # yields the lexicographically least full optimum, even if rows interleave.
    return lo_total, hi_total, tuple(lo_assignment), tuple(hi_assignment)
