import json
import os
import re
from dataclasses import asdict
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np

from vehicle_specs.services.query import normalize, subjects, tokens
from vehicle_specs.models import Passage
from vehicle_specs.services.manual import read_manual

MODEL = "sentence-transformers/all-MiniLM-L6-v2"
INDEX = Path(".manual_index/manual.npz")


@lru_cache(maxsize=1)
def encoder():
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(MODEL, device="cpu")


def build_index(pdf):
    passages = list(read_manual(pdf))
    if not passages:
        raise ValueError("No readable passages found in the manual.")
    documents = [f"{p.section}\n{p.text}" for p in passages]
    vectors = encoder().encode(documents, normalize_embeddings=True, show_progress_bar=True)
    INDEX.parent.mkdir(exist_ok=True)
    # Replace the previous index only after both vectors and passages are saved.
    with NamedTemporaryFile(dir=INDEX.parent, suffix=".npz", delete=False) as tmp:
        try:
            records = json.dumps([asdict(p) for p in passages], ensure_ascii=False)
            np.savez_compressed(tmp, records=records, vectors=vectors, model=MODEL)
            tmp.flush()
            os.replace(tmp.name, INDEX)
        finally:
            Path(tmp.name).unlink(missing_ok=True)
    return len(passages)


def words(text):
    return set(re.findall(r"[a-z0-9]+", text.lower())) - {
        "the", "is", "what", "for", "a", "of", "in", "and", "to"
    }


def retrieve(question):
    if not INDEX.is_file():
        raise ValueError("Build the index first with: python -m vehicle_specs index")
    with np.load(INDEX, allow_pickle=False) as data:
        if str(data["model"]) != MODEL:
            raise ValueError("Embedding model changed. Rebuild the index.")
        passages = [Passage(**p) for p in json.loads(str(data["records"]))]
        query = encoder().encode(question, normalize_embeddings=True)
        scores = data["vectors"] @ query
    terms = words(normalize(question))
    required = subjects(question)
    for i, passage in enumerate(passages):
        overlap = terms & words(passage.section + " " + passage.text)
        if required and required <= tokens(passage.section + " " + passage.text):
            scores[i] += 0.8 if " | " in passage.text else 0.25
        scores[i] += 0.25 * len(overlap) / max(1, len(terms))
    return [passages[i] for i in np.argsort(-scores)[:5]]
