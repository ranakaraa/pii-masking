import pytest

from app.masking import is_valid_tckn, mask_text


def test_email_is_masked():
    assert mask_text("Mail: ayse@example.com") == "Mail: [EMAIL]"


def test_tckn_is_masked():
    assert mask_text("TC 10000000146") == "TC [TCKN]"


@pytest.mark.parametrize(
    "phone",
    [
        "0532 123 45 67",
        "05321234567",
        "+90 532 123 45 67",
        "(532) 123-45-67",
    ],
)
def test_phone_formats_are_masked(phone):
    assert mask_text(f"Tel: {phone}") == "Tel: [PHONE]"


@pytest.mark.parametrize(
    "iban",
    [
        "TR33 0006 1005 1978 6457 8413 26",
        "TR330006100519786457841326",
    ],
)
def test_iban_formats_are_masked(iban):
    assert mask_text(f"IBAN: {iban}") == "IBAN: [IBAN]"


def test_mixed_sentence():
    text = "Ayse Yilmaz, ayse@example.com, 0532 123 45 67, TC 10000000146"
    assert mask_text(text) == "Ayse Yilmaz, [EMAIL], [PHONE], TC [TCKN]"


def test_text_without_pii_is_unchanged():
    assert mask_text("Bugun hava cok guzel.") == "Bugun hava cok guzel."


def test_names_are_not_masked_yet():
    # Bilinen sinir: regex isimleri yakalayamaz, NER eklenince bu test degisecek
    assert mask_text("Ayse Yilmaz geldi") == "Ayse Yilmaz geldi"


def test_12_digit_number_is_not_treated_as_tckn():
    assert mask_text("No: 123456789012") == "No: 123456789012"

def test_11_digit_number_with_invalid_checksum_is_not_masked():
    assert mask_text("No: 12345678901") == "No: 12345678901"


def test_is_valid_tckn():
    assert is_valid_tckn("10000000146") is True
    assert is_valid_tckn("12345678901") is False  # kontrol hanesi yanlış
    assert is_valid_tckn("00000000000") is False  # 0 ile başlayamaz
    assert is_valid_tckn("1000000014") is False  # 10 hane