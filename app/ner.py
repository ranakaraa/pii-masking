import logging
from functools import lru_cache

from app.config import NER_MIN_SCORE, NER_MODEL

log = logging.getLogger("ner")

CHUNK_SIZE = 800
MASKED_LABELS = {"PER"}


@lru_cache(maxsize=1)
def load_model():
    from transformers import pipeline  # ağır import, sadece gerektiğinde

    log.info("loading NER model %s", NER_MODEL)
    return pipeline("ner", model=NER_MODEL, aggregation_strategy="first")


def _chunks(text: str, size: int = CHUNK_SIZE):
    """(başlangıç_konumu, parça) çiftleri üretir, parçaları mümkünse boşlukta ya da satır sonunda keser."""
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            cut = max(text.rfind(" ", start, end), text.rfind("\n", start, end))
            if cut > start:
                end = cut
        yield start, text[start:end]
        start = end


def mask_names(text: str) -> str:
    if not text.strip():
        return text
    ner = load_model()
    spans = []
    for offset, chunk in _chunks(text):
        for ent in ner(chunk):
            if ent["entity_group"] in MASKED_LABELS and ent["score"] >= NER_MIN_SCORE:
                spans.append((offset + ent["start"], offset + ent["end"]))
    for start, end in sorted(spans, reverse=True):  # sondan başa, konumlar kaymasın
        text = text[:start] + "[PERSON]" + text[end:]
    return text