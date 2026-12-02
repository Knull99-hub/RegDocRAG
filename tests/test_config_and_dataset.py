import pytest

from regdoc.config import DEFAULT_CONFIG, ROOT, load_config
from regdoc.cost import CallEstimate, CostCapExceeded, MissingPrice, check_budget
from regdoc.evaluation.dataset import EvalItem, load_items, make_counterfactual


def test_default_config_loads():
    cfg = load_config(DEFAULT_CONFIG)
    assert cfg.retrieval.mode == "hybrid"
    assert cfg.evaluation.penalty_k == 4
    assert {s.id for s in cfg.corpus.sources} >= {"PRIN_2A", "FG22_5"}


def test_example_dataset_is_valid():
    items = load_items(ROOT / "eval" / "datasets" / "example.jsonl")
    assert {i.type for i in items} == {"single_rule", "multi_section", "canary", "false_premise"}


def test_canary_with_refs_rejected():
    with pytest.raises(ValueError):
        EvalItem(id="x", type="canary", split="dev", question="q", expected_refs=["PRIN 2A.2.1R"],
                 canary_reason="r")


def test_canary_needs_tier():
    with pytest.raises(ValueError):
        EvalItem(id="x", type="canary", split="dev", question="q", canary_reason="r")


def test_counterfactual_twin():
    items = {i.id: i for i in load_items(ROOT / "eval" / "datasets" / "example.jsonl")}
    cf = make_counterfactual(items["EX-M01"])
    assert cf.is_canary and cf.canary_tier == "counterfactual"
    assert cf.question == items["EX-M01"].question and cf.split == "dev"
    assert cf.excluded_refs == ["PRIN 2A.2.1R", "DISP 1.6.2R"] and cf.twin_of == "EX-M01"
    with pytest.raises(ValueError):
        make_counterfactual(items["EX-C01"])


def test_cost_guard():
    prices = {"chat_input": 1.0, "chat_output": 4.0}
    small = [CallEstimate("chat", 10, 1000, 200)]
    assert check_budget(small, {}, cap_gbp=0.01) == 0.0  # under call threshold: no check
    big = [CallEstimate("chat", 1000, 2000, 500)]  # 2M in + 0.5M out = £4
    assert check_budget(big, prices, cap_gbp=5.0) == pytest.approx(4.0)
    with pytest.raises(CostCapExceeded):
        check_budget(big, prices, cap_gbp=3.0)
    with pytest.raises(MissingPrice):
        check_budget(big, {}, cap_gbp=3.0)
