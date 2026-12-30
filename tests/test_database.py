"""Tests for Database loading, parsing, and lookup."""

from __future__ import annotations

import io
import sys
import tarfile
from pathlib import Path
from types import TracebackType
from typing import Self
from urllib import request

import pytest

import pacdb
from builders import Compression, build_sync_db, write_sync_db

SAMPLE_PACKAGES = [
    {
        "desc": {
            "NAME": ["libfoo"],
            "BASE": ["foo"],
            "VERSION": ["1.2.3-1"],
            "FILENAME": ["libfoo-1.2.3-1-x86_64.pkg.tar.zst"],
            "DESC": ["Example library"],
            "ARCH": ["x86_64"],
        },
        "depends": {
            "DEPENDS": ["glibc>=2.0"],
            "PROVIDES": ["libfoo.so=1-64"],
        },
        "files": {
            "FILES": ["usr/", "usr/lib/", "usr/lib/libfoo.so"],
        },
    },
    {
        "desc": {
            "NAME": ["bar"],
            "VERSION": ["2.0-1"],
            "FILENAME": ["bar-2.0-1-any.pkg.tar.zst"],
        },
    },
]


@pytest.mark.parametrize("compression", ["zst", "gz", ""])
def test_load_sync_db_from_fileobj(compression: Compression) -> None:
    buf = build_sync_db(SAMPLE_PACKAGES, compression=compression)
    db = pacdb.Database("mingw64", fileobj=buf)

    assert db.name == "mingw64"
    assert db.url is None
    assert len(db) == 2
    assert set(db.by_name) == {"libfoo", "bar"}
    assert "mingw64" in repr(db)

    foo = db.get_package("libfoo")
    assert foo is not None
    assert foo.name == "libfoo"
    assert foo.base == "foo"
    assert foo.filename == "libfoo-1.2.3-1-x86_64.pkg.tar.zst"
    assert foo.files == ["usr/", "usr/lib/", "usr/lib/libfoo.so"]
    assert foo.db is db

    bar = db.get_package("bar")
    assert bar is not None
    assert bar.base is None
    assert bar.files == []

    assert db.get_package("missing") is None
    assert "libfoo" in db
    assert foo in db
    assert "missing" not in db
    assert {p.name for p in db} == {"libfoo", "bar"}


def test_load_sync_db_from_filename(tmp_path: Path) -> None:
    db_path = write_sync_db(tmp_path / "ucrt64.files", SAMPLE_PACKAGES, compression="zst")
    db = pacdb.Database("ucrt64", filename=db_path)

    assert set(db.by_name) == {"libfoo", "bar"}
    pkg = db.get_package("libfoo")
    assert pkg is not None
    assert pkg.files == ["usr/", "usr/lib/", "usr/lib/libfoo.so"]


def test_load_zstd_sync_db_without_zstandard_module(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "zstandard", None)
    buf = build_sync_db(SAMPLE_PACKAGES, compression="zst")
    db = pacdb.Database("ucrt64", fileobj=buf)

    assert set(db.by_name) == {"libfoo", "bar"}


def test_corrupt_sync_db_raises_read_error() -> None:
    with pytest.raises(tarfile.ReadError):
        pacdb.Database("broken", fileobj=io.BytesIO(b"not a valid tar archive"))


def test_from_url_normalizes_base_url(monkeypatch: pytest.MonkeyPatch) -> None:
    requested: list[str] = []
    payload = build_sync_db(SAMPLE_PACKAGES, compression="zst").getvalue()

    class FakeResponse(io.BytesIO):
        def __enter__(self) -> Self:
            return self

        def __exit__(
            self,
            exc_type: type[BaseException] | None,
            exc_val: BaseException | None,
            exc_tb: TracebackType | None,
        ) -> None:
            self.close()

    def fake_urlopen(url: str) -> FakeResponse:
        requested.append(url)
        return FakeResponse(payload)

    monkeypatch.setattr(request, "urlopen", fake_urlopen)

    db = pacdb.Database.from_url("ucrt64", "https://mirror.example.org/mingw/ucrt64", db_type="files")
    assert requested == ["https://mirror.example.org/mingw/ucrt64/ucrt64.files"]
    assert db.url == "https://mirror.example.org/mingw/ucrt64/"
    assert "libfoo" in db


def test_msys2_helper_urls(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, str, str]] = []

    def fake_from_url(cls: type[pacdb.Database], name: str, url: str, db_type: str = "db") -> pacdb.Database:
        calls.append((name, url, db_type))
        return cls(name, fileobj=build_sync_db(SAMPLE_PACKAGES, compression="zst"))

    monkeypatch.setattr(pacdb.Database, "from_url", classmethod(fake_from_url))

    pacdb.fetch_mingw_db("clang64", "files")
    pacdb.fetch_msys_db("x86_64", "files")

    assert calls == [
        ("clang64", "https://mirror.msys2.org/mingw/clang64", "files"),
        ("msys", "https://mirror.msys2.org/msys/x86_64", "files"),
    ]


def test_parse_desc_edge_cases() -> None:
    raw = "%NAME%\nfoo\n\n%GROUPS%\ng1\ng2\n\n%EMPTY%\n\n%TRAILING%\nlast"
    parsed = pacdb.Database._parse_desc(raw)
    assert parsed == {
        "%NAME%": ["foo"],
        "%GROUPS%": ["g1", "g2"],
        "%EMPTY%": [],
        "%TRAILING%": ["last"],
    }
