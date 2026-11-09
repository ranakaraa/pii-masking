from app import ner


def fake_ner(chunk):
    results = []
    for name, label, score in [
        ("Ayse Yilmaz", "PER", 0.99),
        ("Istanbul", "LOC", 0.99),
        ("Mehmet", "PER", 0.5),
    ]:
        idx = chunk.find(name)
        if idx != -1:
            results.append(
                {"entity_group": label, "score": score, "start": idx, "end": idx + len(name)}
            )
    return results


def test_person_is_masked(monkeypatch):
    monkeypatch.setattr(ner, "load_model", lambda: fake_ner)
    assert ner.mask_names("Ayse Yilmaz geldi") == "[PERSON] geldi"


def test_location_is_not_masked(monkeypatch):
    monkeypatch.setattr(ner, "load_model", lambda: fake_ner)
    assert ner.mask_names("Istanbul guzel") == "Istanbul guzel"


def test_low_score_entity_is_ignored(monkeypatch):
    monkeypatch.setattr(ner, "load_model", lambda: fake_ner)
    assert ner.mask_names("Mehmet geldi") == "Mehmet geldi"


def test_name_in_later_chunk_is_masked_at_right_position(monkeypatch):
    monkeypatch.setattr(ner, "load_model", lambda: fake_ner)
    text = "x " * 1000 + "Ayse Yilmaz"
    result = ner.mask_names(text)
    assert result == "x " * 1000 + "[PERSON]"


def test_chunks_cover_whole_text_with_correct_offsets():
    text = "kelime " * 500
    pieces = list(ner._chunks(text))
    assert "".join(chunk for _, chunk in pieces) == text
    for start, chunk in pieces:
        assert text[start : start + len(chunk)] == chunk


def test_empty_text_returns_unchanged(monkeypatch):
    monkeypatch.setattr(ner, "load_model", lambda: fake_ner)
    assert ner.mask_names("   ") == "   "