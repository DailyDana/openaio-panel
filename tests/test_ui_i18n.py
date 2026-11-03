"""Paneldeki her çeviri anahtarının sözlükte iki dilde de bulunduğunu denetler."""
import re
from pathlib import Path

HTML = (Path(__file__).resolve().parents[1] / "aio_panel" / "static" / "index.html").read_text(encoding="utf-8")


def _dict_keys():
    body = re.search(r"const I = \{(.*?)\n\};", HTML, re.S).group(1)
    return dict(re.findall(r"(\w+):\[('(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\"),", body))


def test_all_keys_defined():
    keys = set(_dict_keys())
    used = set(re.findall(r'data-it?="(\w+)"', HTML)) | set(re.findall(r"\bT\('(\w+)'[,)]", HTML))
    # sensör tipleri T('t'+s.type) ile kurulur
    used |= {"t" + x for x in ("Temperature", "Fan", "Control", "Load", "Clock", "Power", "Data", "SmallData")}
    missing = sorted(used - keys)
    assert not missing, missing


def test_every_entry_has_two_languages():
    body = re.search(r"const I = \{(.*?)\n\};", HTML, re.S).group(1)
    for m in re.finditer(r"(\w+):\[(.*?)\](?=,|\s*$)", body, re.S):
        parts = re.findall(r"'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\"", m.group(2))
        assert len(parts) == 2, m.group(1)
