"""Turn the many spellings of a company into one key."""

import re
import unicodedata
from urllib.parse import urlsplit

import tldextract

# suffix_list_urls=() uses the public suffix list bundled with the package: no network call.
_extract = tldextract.TLDExtract(suffix_list_urls=())

LEGAL_SUFFIXES = frozenset(
    [
        "inc",
        "incorporated",
        "ltd",
        "limited",
        "llc",
        "llp",
        "lp",
        "corp",
        "corporation",
        "co",
        "company",
        "plc",
        "gmbh",
        "ag",
        "sa",
        "sas",
        "sarl",
        "bv",
        "nv",
        "ab",
        "oy",
        "as",
        "srl",
        "spa",
        "pty",
        "pte",
        "kk",
    ]
)

# Different domains owned by the same company. The old domain points to the current one.
DOMAIN_ALIASES = {
    "abnormalsecurity.com": "abnormal.ai",
    "notion.com": "notion.so",
    "scaleai.com": "scale.com",
    "tripactions.com": "navan.com",
}


def normalize_domain(value: str) -> str:
    """'https://www.Careers.Acme.co.uk/jobs?x=1' -> 'acme.co.uk'."""
    text = value.strip().lower()
    if "://" not in text:
        text = "//" + text.lstrip("/")
    try:
        host = (urlsplit(text).hostname or "").rstrip(".")
    except ValueError:
        host = ""
    domain = _extract(host).top_domain_under_public_suffix
    if not domain:
        raise ValueError(f"not a company domain: {value!r}")
    return DOMAIN_ALIASES.get(domain, domain)


def _ascii_lower(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value.casefold())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def normalize_name(value: str) -> str:
    """'The Acme Company, Inc.' -> 'the acme'. A name is never reduced to nothing."""
    text = _ascii_lower(value).replace("&", " and ")
    text = re.sub(r"[.'’]", "", text)  # "S.A.S." -> "sas", "Lay's" -> "lays"
    words = re.sub(r"[\W_]+", " ", text).split()
    while len(words) > 1 and words[-1] in LEGAL_SUFFIXES:
        words.pop()
    return " ".join(words)


def normalize_title(value: str) -> str:
    """Simplify a job title for the patterns in config/match_rules.yaml."""
    text = _ascii_lower(value).replace("&", " and ")
    return " ".join(re.sub(r"[\W_]+", " ", text).split())
