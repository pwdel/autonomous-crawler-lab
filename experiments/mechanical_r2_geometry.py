"""Deterministic millimetre geometry checks for Mechanical R2."""

from collections.abc import Sequence
from fractions import Fraction
import math
from numbers import Real


def _finite(value, name):
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{name} must be a finite real number")
    try:
        value = float(value)
    except OverflowError:
        raise ValueError(f"{name} must be a finite real number") from None
    if not math.isfinite(value):
        raise ValueError(f"{name} must be a finite real number")
    return value


def _dimensions(values, count, name):
    if (
        not isinstance(values, Sequence)
        or isinstance(values, (str, bytes, bytearray))
        or len(values) != count
    ):
        raise ValueError(f"{name} must contain {count} dimensions")
    return tuple(_finite(value, f"{name}[{index}]") for index, value in enumerate(values))


def _nonnegative(value, name):
    value = _finite(value, name)
    if value < 0:
        raise ValueError(f"{name} must be nonnegative")
    return value


def _bounds(box, name):
    if not isinstance(box, Sequence) or len(box) != 2:
        raise ValueError(f"{name} must contain lower and upper corners")
    low = _dimensions(box[0], 3, f"{name} lower corner")
    high = _dimensions(box[1], 3, f"{name} upper corner")
    if any(lo >= hi or not math.isfinite(hi - lo) for lo, hi in zip(low, high)):
        raise ValueError(f"{name} must have finite, positive side lengths")
    return low, high


def _expanded_axis(origin, length, tolerance):
    origin = Fraction(origin)
    lower = origin - tolerance
    upper = origin + Fraction(length) + tolerance
    low = _finite(lower, "expanded lower bound")
    high = _finite(upper, "expanded upper bound")
    if low >= high:
        raise ValueError("expanded bounds must have distinct finite endpoints")
    if low > lower:
        low = math.nextafter(low, -math.inf)
    if high < upper:
        high = math.nextafter(high, math.inf)
    return low, high


def bounds_min_max(origin, size, tolerance_mm=0.0):
    """Return (lower, upper) XYZ corners, expanding each face by the tolerance."""
    origin = _dimensions(origin, 3, "origin")
    size = _dimensions(size, 3, "size")
    tolerance = _nonnegative(tolerance_mm, "tolerance_mm")
    if any(length <= 0 for length in size):
        raise ValueError("size must have positive side lengths")
    tolerance = Fraction(tolerance)
    axes = [_expanded_axis(axis, length, tolerance) for axis, length in zip(origin, size)]
    low, high = zip(*axes)
    return _bounds((low, high), "expanded bounds")


def overlap_mm3(a, b):
    """Return the axis-aligned intersection volume in mm³. Touching has zero volume."""
    low_a, high_a = _bounds(a, "a")
    low_b, high_b = _bounds(b, "b")
    edges = [
        min(hi_a, hi_b) - max(lo_a, lo_b)
        for lo_a, hi_a, lo_b, hi_b in zip(low_a, high_a, low_b, high_b)
    ]
    if any(edge <= 0 for edge in edges):
        return 0.0
    volume = _finite(math.prod(edges), "overlap volume")
    if volume == 0:
        raise ValueError("positive overlap volume is below the floating-point range")
    return volume


def contains(outer, inner, margin_mm=0.0):
    """Require at least the given clearance at each of the six outer faces."""
    outer_low, outer_high = _bounds(outer, "outer")
    inner_low, inner_high = _bounds(inner, "inner")
    margin = _nonnegative(margin_mm, "margin_mm")
    return all(
        Fraction(in_low) - Fraction(out_low) >= margin
        and Fraction(out_high) - Fraction(in_high) >= margin
        for out_low, out_high, in_low, in_high in zip(
            outer_low, outer_high, inner_low, inner_high
        )
    )


def screw_stack(
    spacer_length_mm,
    thread_depth_each_mm,
    screw_lengths_mm,
    stack_thicknesses_mm,
    min_engagement_mm,
    min_tip_gap_mm,
):
    """Check two coaxial screws facing into a spacer from opposite ends.

    Engagement reports how far each screw would enter at full head seating,
    including penetration beyond the stated depth on a bottoming failure.
    """
    spacer = _finite(spacer_length_mm, "spacer_length_mm")
    depth = _finite(thread_depth_each_mm, "thread_depth_each_mm")
    screws = _dimensions(screw_lengths_mm, 2, "screw_lengths_mm")
    stacks = _dimensions(stack_thicknesses_mm, 2, "stack_thicknesses_mm")
    minimum_engagement = _nonnegative(min_engagement_mm, "min_engagement_mm")
    minimum_gap = _nonnegative(min_tip_gap_mm, "min_tip_gap_mm")
    if not 0 < depth <= spacer:
        raise ValueError("thread depth must be positive and fit within the spacer length")
    if any(screw <= 0 for screw in screws) or any(stack < 0 for stack in stacks):
        raise ValueError("screw lengths must be positive and stack thicknesses nonnegative")

    engagement = tuple(
        max(0, Fraction(screw) - Fraction(stack)) for screw, stack in zip(screws, stacks)
    )
    tip_gap = Fraction(spacer) - sum(engagement)
    failures = []
    for end, penetration in enumerate(engagement, start=1):
        if penetration == 0 or penetration < minimum_engagement:
            failures.append(f"end_{end}_insufficient_engagement")
        if penetration >= depth:
            failures.append(f"end_{end}_thread_bottoming")
    if tip_gap <= 0:
        failures.append("opposing_tip_contact")
    elif tip_gap < minimum_gap:
        failures.append("insufficient_tip_gap")
    return {
        "engagement_mm": tuple(map(float, engagement)),
        "tip_gap_mm": _finite(tip_gap, "opposing screw tip gap"),
        "passed": not failures,
        "failures": tuple(failures),
    }


def _segment_upper_bound(a, b):
    squared = sum((Fraction(start) - Fraction(end)) ** 2 for start, end in zip(a, b))
    if not squared:
        raise ValueError("route segments must have positive length")

    numerator = math.isqrt(squared.numerator)
    denominator = math.isqrt(squared.denominator)
    if numerator ** 2 == squared.numerator and denominator ** 2 == squared.denominator:
        return Fraction(numerator, denominator)

    # A norm can round inward. Check the squared length before accepting it as a bound.
    upper = _finite(math.dist(a, b), "route segment length")
    while Fraction(upper) ** 2 < squared:
        upper = _finite(math.nextafter(upper, math.inf), "route segment length")
    return Fraction(upper)


def route_budget(points_mm, available_mm, slack_allowance_mm=0):
    """Budget Euclidean segment lengths plus slack, bounding irrational lengths above."""
    available = _nonnegative(available_mm, "available_mm")
    slack = _nonnegative(slack_allowance_mm, "slack_allowance_mm")
    if not isinstance(points_mm, Sequence) or len(points_mm) < 2:
        raise ValueError("points_mm must contain at least two XYZ points")
    points = tuple(
        _dimensions(point, 3, f"points_mm[{index}]") for index, point in enumerate(points_mm)
    )
    path_length = sum(_segment_upper_bound(a, b) for a, b in zip(points, points[1:]))
    required = path_length + Fraction(slack)
    remaining = Fraction(available) - required
    return {
        "path_length_mm": _finite(path_length, "route path length"),
        "required_mm": _finite(required, "required cable length"),
        "remaining_mm": _finite(remaining, "remaining cable length"),
        "passed": remaining >= 0,
    }
