"""Decide whether a job title is a GTM signal, using config/match_rules.yaml."""

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from .normalize import normalize_title


@dataclass(frozen=True)
class TitleMatcher:
    include: dict[str, list[re.Pattern[str]]]
    exclude: list[re.Pattern[str]]

    @classmethod
    def from_file(cls, path: Path) -> "TitleMatcher":
        rules = yaml.safe_load(path.read_text(encoding="utf-8"))
        return cls(
            include={
                category: [re.compile(p) for p in patterns]
                for category, patterns in rules["include"].items()
            },
            exclude=[re.compile(p) for p in rules.get("exclude") or []],
        )

    def match(self, title: str) -> list[str]:
        """Return the matching categories, or an empty list when the job is not kept."""
        text = normalize_title(title)
        if any(p.search(text) for p in self.exclude):
            return []
        return [c for c, patterns in self.include.items() if any(p.search(text) for p in patterns)]
