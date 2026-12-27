"""Keep post-hoc checks apart from the registered comparisons."""

import gzip
from collections import Counter
from math import comb
from statistics import median

import pytest

from arx.common import decode, read
from study.rescue_sensitivity import PUBLIC, calculate


def test_exclusion_does_not_replace_the_registered_target_or_hide_singletons():
    checked = calculate()
    assert read(PUBLIC / "sensitivity.json") == checked
    original = read(PUBLIC / "rare/results.json")["report"]
    post = checked["sensitivity"]
    assert original["primary"]["delta"] == pytest.approx(16.2756405854)
    assert post["delta"] == pytest.approx(47.3445507318)
    assert (post["fewer"], post["more"]) == (1, 5)
    assert set(checked["second"]["groups"]) == {"chess/6", "segmentation/3"}
    assert not {s.split("/")[0] for s in checked["second"]["groups"]} & set(post["retained"])
    cases = checked["first"]["groups"]
    assert len(cases) == 16
    assert cases["backache/5"]["failures"] == [1, 17, 1, 1, 0, 0, 0]
    assert cases["backache/7"]["failures"] == [1, 16, 2, 1, 0, 0, 0]
    assert all(v["full"] == 0.6 and v["sequential"] >= 0.95 for v in cases.values())
    assert min(v["sequential"] for v in cases.values()) == pytest.approx(0.97209608)


def test_primary_median_interval_matches_the_exact_bootstrap_distribution():
    raw = decode(gzip.decompress((PUBLIC / "worker-repeat.json.gz").read_bytes()))
    clocks = Counter()
    for r in raw["rows"]:
        for arm in ("fifo", "sync-fifo"):
            clocks[r["spec"]["key"].split("/")[0], arm] += r["arms"][arm]["timer"]["wall_ns"]
    ratios = sorted(v / clocks[k, "sync-fifo"] for (k, a), v in clocks.items() if a == "fifo")
    n = len(ratios)
    assert n == 27

    # At the jth ordered ratio, the median falls below or at it iff a majority
    # of replacement draws selected an entry in the first j positions.
    def quantile(percent):
        for j, value in enumerate(ratios, 1):
            ways = sum(comb(n, k) * j**k * (n - j) ** (n - k) for k in range(n // 2 + 1, n + 1))
            if ways * 1000 >= percent * n**n:
                return value
        raise AssertionError("incomplete CDF")

    assert raw["summary"]["primary"] == dict(
        median=median(ratios), faster=23, interval=[quantile(25), quantile(975)]
    )
    reduced = [
        v / clocks[k, "sync-fifo"]
        for (k, a), v in clocks.items()
        if a == "fifo" and k not in ("chess", "segmentation")
    ]
    post = read(PUBLIC / "sensitivity.json")["sensitivity"]
    assert post["time_ratio"] == median(reduced)
    assert post["faster"] == sum(r < 1 for r in reduced)
