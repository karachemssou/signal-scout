import pytest

from signal_scout.normalize import normalize_domain, normalize_name


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("acme.com", "acme.com"),
        ("https://www.Acme.com/careers?ref=x", "acme.com"),
        ("HTTP://ACME.COM:443", "acme.com"),
        ("  acme.com.  ", "acme.com"),
        ("careers.acme.com", "acme.com"),
        ("www.jobs.acme.co.uk", "acme.co.uk"),  # not "co.uk"
        ("wwwacme.com", "wwwacme.com"),  # starts with www, but is not a www prefix
        ("acme.ai", "acme.ai"),  # acme.ai and acme.com can be two companies
        ("https://tripactions.com", "navan.com"),  # renamed company
    ],
)
def test_domain(value, expected):
    assert normalize_domain(value) == expected


@pytest.mark.parametrize("value", ["", "   ", "acme", "co.uk", "http://"])
def test_not_a_domain(value):
    with pytest.raises(ValueError, match="not a company domain"):
        normalize_domain(value)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("Acme, Inc.", "acme"),
        ("ACME INC", "acme"),
        ("Acme Co., Ltd.", "acme"),  # two suffixes
        ("Acme S.A.S.", "acme"),
        ("Société Générale SA", "societe generale"),
        ("Weights & Biases", "weights and biases"),
        ("Checkout.com", "checkoutcom"),
        ("Incorporated Labs", "incorporated labs"),  # suffix word at the start stays
        ("Costco", "costco"),  # ends with "co", but not as a word
        ("Limited", "limited"),  # never reduced to nothing
        ("The Company Co", "the"),
    ],
)
def test_name(value, expected):
    assert normalize_name(value) == expected
