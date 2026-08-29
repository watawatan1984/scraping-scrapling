from scraper.robots import RobotsPolicy


def test_robots_policy_disallows_blocked_path(demo_site_url: str) -> None:
    policy = RobotsPolicy()
    assert policy.allowed(f"{demo_site_url}/listing/page-1.html", "*")
    assert not policy.allowed(f"{demo_site_url}/blocked/page.html", "*")

