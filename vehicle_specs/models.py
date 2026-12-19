from dataclasses import dataclass


@dataclass(frozen=True)
class Passage:
    page: int
    section: str
    text: str


@dataclass(frozen=True)
class Specification:
    component: str
    spec_type: str
    value: str
    unit: str
    page: int
    section: str
    evidence: str


@dataclass(frozen=True)
class Answer:
    status: str
    message: str
    results: list[Specification]
