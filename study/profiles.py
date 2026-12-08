"""Load the study profiles written by ``python -m fixture.profiles`` (FICTIONAL data)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROFILES_DIR = ROOT / "fixture" / "profiles"


@dataclass
class ProfileData:
    pid: str
    dir: Path
    source: dict
    truth: dict
    meta: dict

    @property
    def labels(self) -> dict:
        return self.truth["labels"]

    @property
    def source_path(self) -> Path:
        return self.dir / "sandbox_bank.json"

    def account_id(self, label: str) -> str:
        return {v: k for k, v in self.meta["account_labels"].items()}[label]


@lru_cache(maxsize=32)
def load(pid: str) -> ProfileData:
    d = PROFILES_DIR / pid
    return ProfileData(pid, d, json.loads((d / "sandbox_bank.json").read_text()),
                       json.loads((d / "ground_truth.json").read_text()),
                       json.loads((d / "profile.json").read_text()))


def all_ids() -> list[str]:
    return sorted(p.name for p in PROFILES_DIR.glob("p[0-9][0-9]") if (p / "profile.json").exists())


def load_all(ids: list[str] | None = None) -> list[ProfileData]:
    return [load(i) for i in (ids or all_ids())]
