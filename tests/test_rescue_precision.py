"""A JSON conversion may never turn an insufficient margin into a pass."""

from decimal import Decimal

import pytest

from arx.cli import execute, parser
from arx.common import atomic


def run(*args):
    return execute(parser().parse_args(["rescue", *map(str, args)]))


def test_precision_at_live_ticket_and_rule_boundaries(tmp_path):
    src, rule, folder, response = [tmp_path / n for n in ("source", "rule", "state", "answer")]
    atomic(src, ["one"])
    args = ("plan", src, "--rule", rule, "--out", folder, "--misses", 1)
    base = "1.00000000000000012"
    score = "0.99000000000000012"
    # The true gain is exactly 0.01, less than one percent of this reference.
    assert Decimal(base) - Decimal(score) < Decimal(base) * Decimal("0.01")
    # Precision limits apply to the margin, too. No draw before validation.
    spec = '{"test":"frozen","direction":"min","checks":["A"],"relative":'
    rule.write_text(spec + "0.01000000000000000001}")
    with pytest.raises(ValueError, match="precision"):
        run(*args)
    assert not folder.exists()
    rule.write_text(spec + "1e-2}")
    order = run(*args)
    ticket = order["next"]["ticket"]
    journal = folder / "audit.json"
    initial = journal.read_bytes()

    def send(b, c):
        response.write_text(
            '{"ticket":"' + ticket + '","baseline":' + b + ',"candidate":' + c + "}"
        )
        return run("record", folder, response)

    boundary = "0.9900000000000001188"
    inverse = "0.98999999999999999"
    assert Decimal(base) * Decimal("0.99") == Decimal(boundary)
    assert Decimal(inverse) < Decimal("0.99")
    for pair in [(base, score), (base, boundary), ("1", inverse), ("1", score), ("1", "1e-5000")]:
        with pytest.raises(ValueError, match="precision"):
            send(*pair)
        assert journal.read_bytes() == initial
        assert run("status", folder) == order
    # Use exact integers at a shared scale without repeating any measurement.
    final = send(base.replace(".", ""), score.replace(".", "").lstrip("0"))
    assert final["state"] == "complete" and final["qualified"] == []
    assert final["failed"] == ["one"] and final["used"] == 1
    assert run("status", folder) == final


@pytest.mark.parametrize(
    "base,score,original,changed",
    [
        (
            "1.0000000000000002",
            "0.9900000000000001",
            True,
            ("1.00000000000000012", "0.9900000000000001188"),
        ),
        ("1", "0.99", False, ("1", "0.98999999999999999")),
    ],
)
def test_replay_refuses_rewritten_unrepresentable_scores(tmp_path, base, score, original, changed):
    src, rule, folder, response = [tmp_path / n for n in ("source", "rule", "state", "answer")]
    atomic(src, ["one"])
    atomic(rule, dict(test="fixed", direction="min", relative=0.01, checks=["a"]))
    order = run("plan", src, "--rule", rule, "--out", folder, "--misses", 1)
    ticket = order["next"]["ticket"]
    response.write_text(
        '{"ticket":"' + ticket + '","baseline":' + base + ',"candidate":' + score + "}"
    )
    final = run("record", folder, response)
    assert bool(final["qualified"]) is original
    assert run("status", folder, "--expect", final["head"]) == final
    path = folder / "audit.json"
    raw = path.read_text()
    # These tokens cast to identical binary floats. A digest over rounded JSON
    # alone would miss the substitution in a receipt.
    assert list(map(float, changed)) == [float(base), float(score)]
    text = raw.replace('"baseline":' + base + ",", '"baseline":' + changed[0] + ",")
    text = text.replace('"candidate":' + score + ",", '"candidate":' + changed[1] + ",")
    assert text != raw
    path.write_text(text)
    with pytest.raises(ValueError, match="precision"):
        run("status", folder, "--expect", final["head"])
