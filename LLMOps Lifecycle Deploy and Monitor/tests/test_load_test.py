from scripts.load_test import percentile


def test_percentile_uses_nearest_rank_for_small_samples() -> None:
    assert percentile([10, 20, 30, 40, 50], 0.95) == 50


def test_percentile_handles_fractional_boundaries() -> None:
    assert percentile([10, 20, 30, 40], 0.5) == 20
