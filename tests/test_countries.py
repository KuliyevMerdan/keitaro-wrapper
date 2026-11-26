import pytest

from app.services.countries import parse_countries
from app.services.errors import ServiceError


def test_parses_mixed_separators_and_case():
    assert parse_countries(" mx, AU;ro  mx ") == ["MX", "AU", "RO"]


def test_accepts_list_and_alias():
    assert parse_countries(["uk", "de"]) == ["GB", "DE"]


@pytest.mark.parametrize("raw", ["", " , ", "ZZ", "MX, Mexico"])
def test_rejects_empty_and_unknown(raw):
    with pytest.raises(ServiceError):
        parse_countries(raw)
