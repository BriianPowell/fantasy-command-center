"""Name normalization and vendor aliases."""

from fcc_model.names import (
    name_match_keys,
    normalize_name,
    strip_generational_suffix,
    vendor_name_lookup_keys,
)


def test_strip_generational_suffix():
    assert strip_generational_suffix("Patrick Mahomes II") == "Patrick Mahomes"
    assert strip_generational_suffix("Kevin Austin Jr.") == "Kevin Austin"
    assert strip_generational_suffix("Jonathan Taylor") == "Jonathan Taylor"


def test_name_match_keys_includes_stripped():
    keys = name_match_keys("Patrick Mahomes II")
    assert normalize_name("Patrick Mahomes II") in keys
    assert normalize_name("Patrick Mahomes") in keys


def test_vendor_alias_lookup_keys():
    keys = vendor_name_lookup_keys("Hollywood Brown")
    assert normalize_name("Marquise Brown") in keys
