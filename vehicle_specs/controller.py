from pathlib import Path

from vehicle_specs.services.extraction import extract
from vehicle_specs.services.search import build_index, retrieve


def index(pdf):
    if not Path(pdf).is_file():
        raise ValueError(f"Manual not found: {pdf}")
    return build_index(pdf)


def ask(question):
    if not question.strip():
        raise ValueError("Enter a question about a vehicle specification.")
    passages = retrieve(question)
    return extract(question, passages)
