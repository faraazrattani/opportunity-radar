"""Configuration loading. Profile may come from a file or the PROFILE_YAML secret."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"
DATA_DIR = ROOT / "data"
CACHE_DIR = ROOT / ".cache"


def _read_yaml(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


@dataclass
class Profile:
    graduation_month: int = 5
    graduation_year: int = 2029
    enrollment_fall_year: int = 2025
    degree_level: str = "undergraduate"
    interests: dict[str, float] = field(default_factory=dict)
    skills: list[str] = field(default_factory=list)
    experience_keywords: list[str] = field(default_factory=list)
    location_boosts: dict[str, float] = field(default_factory=dict)
    remote_boost: float = 5.0

    @classmethod
    def load(cls) -> "Profile":
        raw_env = os.environ.get("PROFILE_YAML")
        if raw_env:
            raw = yaml.safe_load(raw_env) or {}
        else:
            path = CONFIG_DIR / "profile.yaml"
            if not path.exists():
                path = CONFIG_DIR / "profile.example.yaml"
            raw = _read_yaml(path)
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in raw.items() if k in known})


@dataclass
class Settings:
    target_year: int = 2027
    feeds: list[dict[str, Any]] = field(default_factory=list)
    feed_repos: list[str] = field(default_factory=list)   # legacy form
    accepted_terms: list[str] = field(default_factory=list)
    http: dict[str, Any] = field(default_factory=dict)
    optional_sources: dict[str, bool] = field(default_factory=dict)
    investor_portfolios: list[dict[str, Any]] = field(default_factory=list)
    sec: dict[str, Any] = field(default_factory=dict)
    llm: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def load(cls) -> "Settings":
        raw = _read_yaml(CONFIG_DIR / "settings.yaml")
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in raw.items() if k in known})

    def feed_urls(self) -> list[tuple[str, str]]:
        """(name, url) for each enabled feed."""
        out: list[tuple[str, str]] = []
        for entry in self.feeds or []:
            if entry.get("enabled", True) and entry.get("url"):
                out.append((entry.get("name") or "feed",
                            entry["url"].format(year=self.target_year)))
        for url in self.feed_repos or []:
            out.append(("feed", url.format(year=self.target_year)))
        return out


def load_companies() -> list[dict[str, Any]]:
    path = CONFIG_DIR / "companies.yaml"
    if not path.exists():
        return []
    raw = _read_yaml(path)
    out: list[dict[str, Any]] = []
    for entry in raw.get("companies", []) or []:
        if entry.get("enabled", True):
            out.append(entry)
    return out
