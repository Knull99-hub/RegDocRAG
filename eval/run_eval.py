"""Run the full scorecard for one config on one split.

Phase 2. Run: python eval/run_eval.py --config configs/default.yaml --split dev
Writes results/runs/<timestamp>_<config-name>/{config.yaml, answers.jsonl, judge.jsonl, scorecard.json}
and appends a summary row to results/tables/scorecards.csv.
"""

from __future__ import annotations


def main() -> None:
    raise NotImplementedError("Phase 2")


if __name__ == "__main__":
    main()
