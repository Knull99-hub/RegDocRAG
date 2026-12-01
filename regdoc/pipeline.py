"""End-to-end: retrieve -> guard -> generate. CLI for quick manual checks.

Run: python -m regdoc.pipeline "What are the four Consumer Duty outcomes?"
"""

from __future__ import annotations

import sys

from regdoc.config import ExperimentConfig, load_config


def answer(question: str, cfg: ExperimentConfig):
    raise NotImplementedError("Phase 1")


def main() -> None:
    if len(sys.argv) < 2:
        print('usage: python -m regdoc.pipeline "<question>"')
        raise SystemExit(2)
    print(answer(" ".join(sys.argv[1:]), load_config()))


if __name__ == "__main__":
    main()
