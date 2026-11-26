import json
from pathlib import Path

LOCALES = Path(__file__).resolve().parents[1] / "frontend" / "src" / "locales"


def test_spanish_and_english_have_the_same_keys():
    spanish = LOCALES / "es"
    english = LOCALES / "en"
    names = sorted(path.name for path in spanish.glob("*.json"))
    assert names == sorted(path.name for path in english.glob("*.json"))
    for name in names:
        es_keys = set(json.loads((spanish / name).read_text()).keys())
        en_keys = set(json.loads((english / name).read_text()).keys())
        assert es_keys == en_keys, name
