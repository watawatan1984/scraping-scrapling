from __future__ import annotations

import urllib.robotparser
from dataclasses import dataclass, field
from urllib.parse import urlsplit, urlunsplit


class RobotsDeniedError(RuntimeError):
    pass


@dataclass(slots=True)
class RobotsPolicy:
    _parsers: dict[str, urllib.robotparser.RobotFileParser] = field(default_factory=dict)

    def allowed(self, url: str, user_agent: str) -> bool:
        parser = self._parser_for(url)
        return parser.can_fetch(user_agent, url)

    def ensure_allowed(self, url: str, user_agent: str) -> None:
        if not self.allowed(url, user_agent):
            raise RobotsDeniedError(f"robots.txt disallows fetching {url}")

    def _parser_for(self, url: str) -> urllib.robotparser.RobotFileParser:
        split = urlsplit(url)
        origin = urlunsplit((split.scheme, split.netloc, "", "", ""))
        if origin not in self._parsers:
            parser = urllib.robotparser.RobotFileParser()
            parser.set_url(f"{origin}/robots.txt")
            parser.read()
            self._parsers[origin] = parser
        return self._parsers[origin]
