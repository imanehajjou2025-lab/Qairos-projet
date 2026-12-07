"""Prompts versionnés : un fichier `<assistant>.v<N>.md` par assistant, plus le socle commun."""

import hashlib
from dataclasses import dataclass
from pathlib import Path

_DIR = Path(__file__).parent


@dataclass(frozen=True)
class PromptSpec:
    assistant: str
    version: str
    text: str  # texte avec marqueurs {nonce} {language} {today} {role}

    @property
    def label(self) -> str:
        return f"{self.assistant}.{self.version}"

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.text.encode()).hexdigest()


def load(assistant: str, version: str = "v1") -> PromptSpec:
    common = (_DIR / "_common.md").read_text(encoding="utf-8")
    specific = (_DIR / f"{assistant}.{version}.md").read_text(encoding="utf-8")
    return PromptSpec(assistant, version, f"{common}\n{specific}")
