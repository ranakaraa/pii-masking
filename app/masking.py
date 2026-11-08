import re


def is_valid_tckn(value: str) -> bool:
    if len(value) != 11 or not value.isdigit() or value[0] == "0":
        return False
    d = [int(c) for c in value]
    if (sum(d[0:9:2]) * 7 - sum(d[1:8:2])) % 10 != d[9]:
        return False
    return sum(d[:10]) % 10 == d[10]


# (etiket, kalıp, doğrulayıcı). Doğrulayıcı None ise kalıba uyan her şey maskelenir.
PATTERNS = [
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), None),
    ("IBAN", re.compile(r"\bTR\d{2}(?:\s?\d{4}){5}\s?\d{2}\b"), None),
    ("TCKN", re.compile(r"(?<!\d)[1-9]\d{10}(?!\d)"), is_valid_tckn),
    ("PHONE", re.compile(r"(?<!\d)(?:(?:\+90|0)\s?)?\(?5\d{2}\)?[\s-]?\d{3}[\s-]?\d{2}[\s-]?\d{2}(?!\d)"), None),
]


def mask_text(text: str) -> str:
    for label, pattern, validator in PATTERNS:

        def replace(match, label=label, validator=validator):
            if validator is not None and not validator(match.group()):
                return match.group()  # kalıba uyuyor ama doğrulamadan geçmedi, dokunma
            return f"[{label}]"

        text = pattern.sub(replace, text)
    return text