from scraper.robots import RobotsPolicy


def test_robots_policy_disallows_blocked_path(demo_site_url: str) -> None:
    policy = RobotsPolicy()
    assert policy.allowed(f"{demo_site_url}/listing/page-1.html", "*")
    assert not policy.allowed(f"{demo_site_url}/blocked/page.html", "*")


def test_robots_policy_applies_user_agent_specific_rules(demo_site_url: str) -> None:
    policy = RobotsPolicy()
    assert not policy.allowed(f"{demo_site_url}/ua-blocked/page.html", "ReviewBot/2.0")
    assert policy.allowed(f"{demo_site_url}/ua-blocked/page.html", "OtherBot/1.0")
