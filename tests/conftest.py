from __future__ import annotations

from collections.abc import Iterator

import pytest

from tests.helpers.demo_site_server import serve_demo_site


@pytest.fixture
def demo_site_url() -> Iterator[str]:
    with serve_demo_site() as url:
        yield url
