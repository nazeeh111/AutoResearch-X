from scripts.horizons import ORDERS, alignment, predict


def test_horizons_compare_equal_spend_and_skip_targets_that_tie():
    plan = {"objective": {"direction": "min"}}

    def forecast(value):
        return predict(plan, [], {"recipe": {}, "final": {i: value for i in range(5)}})

    proposals = {"0": {"x": forecast([5, 1, 1, 1, 1, 1]), "y": forecast([3, 3, 3, 3, 3, 3])}}

    def labels(n):
        return {"final": {i: n for i in range(5)}, "transfer": {i: 3 for i in range(5)}}

    tests = {"0": {"x": labels(1), "y": labels(2)}}
    delta = alignment(proposals, tests, "final")
    assert delta["blocks"]["0"]["comparisons"] == len(ORDERS) == 20
    assert delta["contrasts"]["extend-replicate"]["accuracy"]["mean"] == 1
    assert delta["accuracy"]["prior"]["mean"] == 0.5
    shifted = alignment(proposals, tests, "transfer")
    assert shifted["blocks"]["0"]["target_ties"] == 20
    assert shifted["accuracy"]["extend"]["mean"] is None


def test_selector_never_scores_the_same_two_training_seeds():
    p = {"objective": {"direction": "min"}}
    one = {"recipe": {}, "final": {i: [float(i == 0) * 10] * 6 for i in range(5)}}
    two = {"recipe": {}, "final": {i: [1.0] * 6 for i in range(5)}}
    proposals = {"0": {"x": predict(p, [], one), "y": predict(p, [], two)}}
    target = {
        "0": {
            "x": {"final": {i: one["final"][i][0] for i in range(5)}},
            "y": {"final": {i: 1.0 for i in range(5)}},
        }
    }
    # A is the outlier in four rotations and B in four. Only when B is
    # the outlier does a short reading on A order the remaining seeds correctly.
    assert alignment(proposals, target, "final")["accuracy"]["short"]["mean"] == 0.2
