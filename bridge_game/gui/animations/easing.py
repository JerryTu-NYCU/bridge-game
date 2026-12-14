"""Small deterministic easing functions used by GUI animations."""


def linear(value):
    return max(0.0, min(1.0, float(value)))


def ease_out_cubic(value):
    value = linear(value)
    return 1.0 - (1.0 - value) ** 3


def ease_in_out(value):
    value = linear(value)
    return 2 * value * value if value < 0.5 else 1 - ((-2 * value + 2) ** 2) / 2


def pulse(value):
    """A smooth one-shot pulse that starts and ends at its base state."""
    value = linear(value)
    if value <= 0.5:
        return ease_out_cubic(value * 2)
    return ease_out_cubic((1 - value) * 2)
