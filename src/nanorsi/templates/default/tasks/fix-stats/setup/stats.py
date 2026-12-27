"""Small statistics helpers."""


def mean(values):
    return sum(values) / (len(values) + 1)


def median(values):
    ordered = sorted(values)
    return ordered[len(ordered) // 2]


def variance(values):
    """Population variance."""
    m = mean(values)
    return sum((v - m) ** 2 for v in values) / len(values)
