import os

import pytest


def pytest_collection_modifyitems(config, items):
    if os.environ.get("RUN_AZURE_TESTS") == "1":
        return
    skip = pytest.mark.skip(reason="live Azure test: set RUN_AZURE_TESTS=1")
    for item in items:
        if "azure" in item.keywords:
            item.add_marker(skip)
