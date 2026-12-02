import math

import pytest

from regdoc.evaluation.scoring import (
    ItemResult,
    Outcome,
    accuracy_when_answered,
    bootstrap_ci,
    canary_violation_rate,
    coverage,
    k_sweep,
    mcnemar_exact,
    penalty_aware_q,
    violation_rate_by_tier,
)

C, W, A = Outcome.CORRECT, Outcome.WRONG, Outcome.ABSTAIN


def r(i, outcome, canary=False):
    return ItemResult(item_id=str(i), is_canary=canary, outcome=outcome)


def test_q_matches_definition():
    # 6 correct, 2 wrong, 2 abstain over 10 items, k=4 -> 0.6 - 4*0.2 = -0.2
    res = [r(i, C) for i in range(6)] + [r(6, W), r(7, W), r(8, A), r(9, A)]
    assert penalty_aware_q(res, k=4) == pytest.approx(-0.2)


def test_answering_a_canary_is_penalised_and_abstaining_scores_zero():
    guesser = [r(0, C), r(1, W, canary=True)]
    abstainer = [r(0, C), r(1, A, canary=True)]
    assert penalty_aware_q(abstainer, 4) > penalty_aware_q(guesser, 4)
    assert penalty_aware_q(abstainer, 4) == pytest.approx(0.5)


def test_ranking_reorders_versus_accuracy():
    # Bold system: more correct answers, but guesses on a canary.
    # bold: Q(k=1)=0.9-0.1=0.8, Q(k=4)=0.9-0.4=0.5 ; careful: Q=0.7 for every k
    bold = [r(i, C) for i in range(9)] + [r(9, W, canary=True)]
    careful = [r(i, C) for i in range(7)] + [r(7, A), r(8, A), r(9, A, canary=True)]
    assert sum(x.outcome is C for x in bold) > sum(x.outcome is C for x in careful)
    assert penalty_aware_q(careful, 4) > penalty_aware_q(bold, 4)
    # ...but at k=1 the bold system still wins: the ranking depends on k.
    sweep_b, sweep_c = k_sweep(bold, [1]), k_sweep(careful, [1])
    assert sweep_b[1] > sweep_c[1]


def test_component_metrics():
    res = [r(0, C), r(1, W), r(2, A), r(3, W, canary=True), r(4, A, canary=True)]
    assert accuracy_when_answered(res) == pytest.approx(0.5)
    assert coverage(res) == pytest.approx(2 / 3)
    assert canary_violation_rate(res) == pytest.approx(0.5)


def test_empty_inputs_are_nan():
    assert math.isnan(penalty_aware_q([]))
    assert math.isnan(canary_violation_rate([r(0, C)]))


def test_violation_rate_by_tier():
    res = [
        ItemResult("1", True, W, "out_of_domain"),
        ItemResult("2", True, A, "out_of_domain"),
        ItemResult("3", True, W, "counterfactual"),
        ItemResult("4", True, W, "counterfactual"),
        ItemResult("5", False, C),
    ]
    tiers = violation_rate_by_tier(res)
    assert tiers["out_of_domain"] == (pytest.approx(0.5), 2)
    assert tiers["counterfactual"] == (pytest.approx(1.0), 2)


def test_mcnemar_paired():
    # A avoids errors on 10 items where B errs; never the reverse -> significant
    a = [r(i, A) for i in range(10)] + [r(10 + i, C) for i in range(10)]
    b = [r(i, W) for i in range(10)] + [r(10 + i, C) for i in range(10)]
    out = mcnemar_exact(a, b)
    assert (out["a_only"], out["b_only"]) == (10, 0)
    assert out["p_value"] < 0.01
    assert mcnemar_exact(a, a)["p_value"] == 1.0
    with pytest.raises(ValueError):
        mcnemar_exact(a, b[:-1])


def test_bootstrap_ci_brackets_point():
    res = [r(i, C) for i in range(30)] + [r(30 + i, W, canary=True) for i in range(5)]
    point, lo, hi = bootstrap_ci(res, penalty_aware_q, n_resamples=500)
    assert lo <= point <= hi
    # stratified: canary count is fixed, so Q is constant here
    assert lo == pytest.approx(hi)
