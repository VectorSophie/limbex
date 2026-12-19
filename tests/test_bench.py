import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))


def test_busy_cores_use_a_one_second_window_and_never_exceed_the_cpus():
    """GetSystemTimes moves in ~15.6 ms ticks: over 0.2 s that jitter read as 8.9 busy cores on an 8-thread laptop."""
    import bench
    samples = [(0.0, 0.0), (0.2, 1.6), (0.4, 3.4), (0.6, 4.8), (0.8, 6.4), (1.0, 8.0), (1.2, 9.79)]  # 8.95 over 0.2 s
    assert bench.busy_cores(samples, cpus=8) <= 8.0
    assert abs(bench.busy_cores(samples[:6], cpus=8) - 8.0) < 1e-9
    assert bench.busy_cores([(0.0, 0.0), (0.5, 1.0)], cpus=8) == 0.0  # under a second: no reading yet
