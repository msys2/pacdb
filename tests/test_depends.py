"""Tests for dependency parsing and DependEntry behavior."""

from __future__ import annotations

import pytest

import pacdb
from builders import build_sync_db


def test_depend_entry_splitting() -> None:
    buf = build_sync_db(
        [
            {
                "desc": {
                    "NAME": ["app"],
                    "VERSION": ["1.0-1"],
                    "FILENAME": ["app-1.0-1-any.pkg.tar.zst"],
                },
                "depends": {
                    "DEPENDS": [
                        "plain",
                        "ge>=2.0-1",
                        "le<=3.0",
                        "lt<4.0",
                        "gt>1.0",
                        "eq=5.0-2",
                    ],
                    "OPTDEPENDS": [
                        "optpkg: enables extra feature",
                        "optver>=1.2: with colon: inside desc",
                        "optplain",
                    ],
                },
            }
        ]
    )
    db = pacdb.Database("test", fileobj=buf)
    pkg = db.get_package("app")
    assert pkg is not None

    deps = pkg.depends
    assert set(deps.keys()) == {"plain", "ge", "le", "lt", "gt", "eq"}

    plain = next(iter(deps["plain"]))
    assert (plain.name, plain.mod, plain.version_str, plain.desc) == ("plain", None, None, None)
    assert plain.operator is None
    assert plain.description is None
    assert plain.version is None
    # Accessing cached property a second time returns the same result.
    assert plain.version is None

    expected = {
        "ge": (">=", "2.0-1"),
        "le": ("<=", "3.0"),
        "lt": ("<", "4.0"),
        "gt": (">", "1.0"),
        "eq": ("=", "5.0-2"),
    }
    for name, (mod, ver_str) in expected.items():
        entry = next(iter(deps[name]))
        assert (entry.name, entry.mod, entry.version_str, entry.desc) == (name, mod, ver_str, None)
        assert entry.operator == mod
        assert entry.description is None
        assert entry.version == pacdb.Version(ver_str)
        assert entry.version is entry.version

    optdeps = pkg.optdepends
    optpkg = next(iter(optdeps["optpkg"]))
    assert (optpkg.name, optpkg.mod, optpkg.version_str, optpkg.desc) == (
        "optpkg",
        None,
        None,
        "enables extra feature",
    )
    assert optpkg.description == "enables extra feature"

    optver = next(iter(optdeps["optver"]))
    assert (optver.name, optver.mod, optver.version_str, optver.desc) == (
        "optver",
        ">=",
        "1.2",
        "with colon: inside desc",
    )

    optplain = next(iter(optdeps["optplain"]))
    assert (optplain.name, optplain.mod, optplain.version_str, optplain.desc) == (
        "optplain",
        None,
        None,
        None,
    )


def test_duplicate_dependency_names_grouped() -> None:
    buf = build_sync_db(
        [
            {
                "desc": {
                    "NAME": ["app"],
                    "VERSION": ["1.0-1"],
                    "FILENAME": ["app-1.0-1-any.pkg.tar.zst"],
                },
                "depends": {
                    "DEPENDS": ["libfoo>=1.0", "libfoo<2.0"],
                },
            }
        ]
    )
    db = pacdb.Database("test", fileobj=buf)
    pkg = db.get_package("app")
    assert pkg is not None

    entries = pkg.depends["libfoo"]
    assert len(entries) == 2
    assert {(e.mod, e.version_str) for e in entries} == {("<", "2.0"), (">=", "1.0")}


def test_version_misc_behavior() -> None:
    empty = pacdb.Version(None)
    assert not empty
    assert empty.canonicalize() is None
    assert empty == pacdb.Version(None)
    assert empty < pacdb.Version("0.1")
    assert pacdb.Version("0.1") > empty

    v1 = pacdb.Version("1~01.02-03")
    assert bool(v1)
    assert pacdb.Version(v1).ver == v1.ver
    assert v1.canonicalize() == "1:1.2-3"
    assert v1.canonicalize(epochsep="~") == "1~1.2-3"
    assert v1 == "1:1.2-3"
    assert hash(v1) == hash(pacdb.Version("1:1.2-3"))
    assert v1 != object()
    with pytest.raises(TypeError):
        _ = v1 < 123
    with pytest.raises(TypeError):
        _ = v1 <= 123
    with pytest.raises(TypeError):
        _ = v1 > 123
    with pytest.raises(TypeError):
        _ = v1 >= 123


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [
        ("00:1.0-1", "1.0-1", "1.0-1"),
        ("00~1.0-1", "1.0-1", "1.0-1"),
        ("01:1.0-1", "1:1.0-1", "1:1.0-1"),
        ("1.0-1.01", "1.0-1.1", "1.0-1.1"),
        ("1.0-1_01", "1.0-1.1", "1.0-1.1"),
        ("1.0-00", "1.0-0", "1.0-0"),
        (":1.0-1", "1.0-1", "1.0-1"),
        ("~1.0-1", "1.0-1", "1.0-1"),
    ],
)
def test_version_canonicalize_hash_and_empty_epoch(a: str, b: str, expected: str) -> None:
    va, vb = pacdb.Version(a), pacdb.Version(b)
    assert va == vb
    assert va.canonicalize() == expected
    assert vb.canonicalize() == expected
    assert hash(va) == hash(vb)
    sentinel = pacdb.Version("999.0")
    assert vb in {va, sentinel}
    assert va in {vb, sentinel}
