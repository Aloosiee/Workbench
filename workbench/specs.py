from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Opt:
    key: str
    label: str
    kind: str = "text"
    default: Any = None
    choices: list = field(default_factory=list)
    min: float = 0
    max: float = 100
    step: float = 1
    suffix: str = ""
    placeholder: str = ""
    help: str = ""
    show_if: tuple | None = None


@dataclass
class Spec:
    run: str
    accepts: list
    action: str
    options: list = field(default_factory=list)
    multiple: bool = True
    min_files: int = 1
    reorderable: bool = False
    drop_hint: str = ""


@dataclass
class Tool:
    id: str
    name: str
    category: str
    blurb: str
    spec: Spec | None = None
    page: str | None = None
    keywords: str = ""
