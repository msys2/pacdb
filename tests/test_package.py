"""Tests for Package properties, comparison, from_file, and reverse dependencies."""

from __future__ import annotations

import datetime
import sys
from pathlib import Path

import pytest

import pacdb
from builders import build_package_archive, build_sync_db


def test_package_properties() -> None:
    ts = 1_700_000_000
    buf = build_sync_db(
        [
            {
                "desc": {
                    "NAME": ["pkg-a"],
                    "BASE": ["pkg"],
                    "VERSION": ["1.2.3-4"],
                    "FILENAME": ["pkg-a-1.2.3-4-x86_64.pkg.tar.zst"],
                    "ARCH": ["x86_64"],
                    "PGPSIG": ["deadbeef"],
                    "BUILDDATE": [str(ts)],
                    "DESC": ["Sample description"],
                    "CSIZE": ["1024"],
                    "ISIZE": ["4096"],
                    "GROUPS": ["grp1", "grp2"],
                    "LICENSE": ["MIT"],
                    "MD5SUM": ["abc"],
                    "SHA256SUM": ["def"],
                    "PACKAGER": ["Tester <test@example.org>"],
                    "URL": ["https://example.org"],
                },
                "depends": {
                    "DEPENDS": ["dep1"],
                    "MAKEDEPENDS": ["mdep1"],
                    "CHECKDEPENDS": ["cdep1"],
                    "OPTDEPENDS": ["odep1: optional"],
                    "CONFLICTS": ["conf1"],
                    "PROVIDES": ["prov1=1.2"],
                    "REPLACES": ["old1"],
                },
                "files": {
                    "FILES": ["usr/", "usr/bin/", "usr/bin/pkg-a"],
                },
            }
        ]
    )
    db = pacdb.Database("test", fileobj=buf)
    pkg = db.get_package("pkg-a")
    assert pkg is not None

    assert pkg.name == "pkg-a"
    assert pkg.base == "pkg"
    assert pkg.version == pacdb.Version("1.2.3-4")
    assert str(pkg) == "pkg-a-1.2.3-4"
    assert "pkg-a-1.2.3-4" in repr(pkg)
    assert pkg.filename == "pkg-a-1.2.3-4-x86_64.pkg.tar.zst"
    assert pkg.arch == "x86_64"
    assert pkg.signature == "deadbeef"
    assert pkg.build_date == datetime.datetime.fromtimestamp(ts, tz=datetime.UTC)
    assert pkg.description == "Sample description"
    assert pkg.download_size == 1024
    assert pkg.installed_size == 4096
    assert pkg.groups == ["grp1", "grp2"]
    assert pkg.licenses == ["MIT"]
    assert pkg.md5sum == "abc"
    assert pkg.sha256sum == "def"
    assert pkg.packager == "Tester <test@example.org>"
    assert pkg.url == "https://example.org"
    assert pkg.files == ["usr/", "usr/bin/", "usr/bin/pkg-a"]

    assert set(pkg.depends) == {"dep1"}
    assert set(pkg.makedepends) == {"mdep1"}
    assert set(pkg.checkdepends) == {"cdep1"}
    assert set(pkg.optdepends) == {"odep1"}
    assert set(pkg.conflicts) == {"conf1"}
    assert set(pkg.provides) == {"prov1"}
    assert set(pkg.replaces) == {"old1"}


def test_package_from_file_zstd(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "zstandard", None)
    pkginfo = [
        ("pkgname", "demo"),
        ("pkgbase", "demo-base"),
        ("pkgver", "1.0-1"),
        ("pkgdesc", "multi   space   desc"),
        ("arch", "x86_64"),
        ("size", "2048"),
        ("depend", "dep-a>=1.0"),
        ("depend", "dep-b"),
        ("makedepend", "mk-a"),
        ("provides", "demo-virtual"),
    ]
    archive = build_package_archive(
        pkginfo,
        dirs=["usr", "usr/bin"],
        files={"usr/bin/demo": b"binary", "usr/share/demo.txt": b"hi"},
        extra_dotfiles={".BUILDINFO": b"ignored", ".MTREE": b"ignored"},
        compression="zst",
    )
    pkg_path = tmp_path / "demo-1.0-1-x86_64.pkg.tar.zst"
    pkg_path.write_bytes(archive.getvalue())

    pkg = pacdb.Package.from_file(pkg_path)
    assert pkg.db is None
    assert pkg.name == "demo"
    assert pkg.base == "demo-base"
    assert pkg.filename == "demo-1.0-1-x86_64.pkg.tar.zst"
    assert pkg.version == pacdb.Version("1.0-1")
    assert pkg.description == "multi space desc"
    assert pkg.arch == "x86_64"
    assert pkg.installed_size == 2048
    assert set(pkg.depends) == {"dep-a", "dep-b"}
    assert set(pkg.makedepends) == {"mk-a"}
    assert set(pkg.provides) == {"demo-virtual"}
    assert pkg.files == ["usr/", "usr/bin/", "usr/bin/demo", "usr/share/demo.txt"]


def test_package_from_file_missing_pkginfo(tmp_path: Path) -> None:
    archive = build_package_archive(None, files={"usr/bin/orphan": b"x"}, compression="zst")
    pkg_path = tmp_path / "bad.pkg.tar.zst"
    pkg_path.write_bytes(archive.getvalue())

    with pytest.raises(RuntimeError, match=r"No \.PKGINFO"):
        pacdb.Package.from_file(pkg_path)


def test_package_ordering_equality_and_hashing() -> None:
    buf = build_sync_db(
        [
            {"desc": {"NAME": ["a"], "VERSION": ["1.0-1"], "FILENAME": ["a1"]}},
            {"desc": {"NAME": ["a"], "VERSION": ["1.0-2"], "FILENAME": ["a2"]}},
            {"desc": {"NAME": ["b"], "VERSION": ["0.9-1"], "FILENAME": ["b1"]}},
        ]
    )
    db1 = pacdb.Database("db1", fileobj=buf)
    buf.seek(0)
    db2 = pacdb.Database("db2", fileobj=buf)

    a1_a = db1.get_package("a")
    assert a1_a is not None
    # Construct separate Package entries with same name/version vs newer version.
    p_a1 = pacdb.Package(db1, {"%NAME%": ["a"], "%VERSION%": ["1.0-1"], "%FILENAME%": ["a1"]})
    p_a1_dup = pacdb.Package(db2, {"%NAME%": ["a"], "%VERSION%": ["1.0-1"], "%FILENAME%": ["a1"]})
    p_a2 = pacdb.Package(db1, {"%NAME%": ["a"], "%VERSION%": ["1.0-2"], "%FILENAME%": ["a2"]})
    p_b1 = pacdb.Package(db1, {"%NAME%": ["b"], "%VERSION%": ["0.9-1"], "%FILENAME%": ["b1"]})

    assert p_a1 == p_a1_dup
    assert hash(p_a1) == hash(p_a1_dup)
    assert p_a1 != p_a2
    assert p_a1 < p_a2 < p_b1
    assert p_a1 <= p_a1_dup <= p_a2
    assert p_b1 > p_a2 > p_a1
    assert p_a2 >= p_a1_dup >= p_a1
    assert p_a1 != "a-1.0-1"
    assert a1_a in {p_a1, p_a2, p_b1}


def test_compute_rdepends_semantics() -> None:
    buf = build_sync_db(
        [
            {
                "desc": {"NAME": ["libcore"], "VERSION": ["1.0-1"], "FILENAME": ["libcore"]},
                "depends": {"PROVIDES": ["libcore-virtual=1.0", "alt-core"]},
            },
            {
                "desc": {"NAME": ["consumer-direct"], "VERSION": ["1.0-1"], "FILENAME": ["c1"]},
                # Deliberately require a higher version to confirm version constraints are ignored.
                "depends": {"DEPENDS": ["libcore>=99.0"]},
            },
            {
                "desc": {"NAME": ["consumer-prov"], "VERSION": ["1.0-1"], "FILENAME": ["c2"]},
                "depends": {"DEPENDS": ["libcore-virtual>=2.0"]},
            },
            {
                "desc": {"NAME": ["consumer-make"], "VERSION": ["1.0-1"], "FILENAME": ["c3"]},
                "depends": {"MAKEDEPENDS": ["alt-core"]},
            },
            {
                "desc": {"NAME": ["consumer-opt"], "VERSION": ["1.0-1"], "FILENAME": ["c4"]},
                "depends": {"OPTDEPENDS": ["libcore: optional acceleration"]},
            },
            {
                "desc": {"NAME": ["unrelated"], "VERSION": ["1.0-1"], "FILENAME": ["u"]},
                "depends": {"DEPENDS": ["other"]},
            },
        ]
    )
    db = pacdb.Database("test", fileobj=buf)
    libcore = db.get_package("libcore")
    assert libcore is not None

    assert set(libcore.required_by()) == {"consumer-direct", "consumer-prov"}
    assert set(libcore.reverse_depends("makedepends")) == {"consumer-make"}
    assert set(libcore.optional_for()) == {"consumer-opt"}

    subset = [p for p in db if p.name in {"consumer-direct", "unrelated"}]
    assert set(libcore.required_by(subset)) == {"consumer-direct"}

    standalone = pacdb.Package(None, {"%NAME%": ["libcore"], "%VERSION%": ["1.0-1"], "%FILENAME%": ["libcore"]})
    with pytest.raises(ValueError, match="must not be None"):
        standalone.required_by()
    assert set(standalone.required_by(db)) == {"consumer-direct"}


def test_compute_rdepends_index_parity() -> None:
    buf = build_sync_db(
        [
            {
                "desc": {"NAME": ["a"], "VERSION": ["1.0-1"], "FILENAME": ["a"]},
                "depends": {"PROVIDES": ["virt-a=1.0", "shared"], "DEPENDS": ["b>=2.0"]},
            },
            {
                "desc": {"NAME": ["b"], "VERSION": ["1.0-1"], "FILENAME": ["b"]},
                "depends": {
                    "PROVIDES": ["virt-b"],
                    "MAKEDEPENDS": ["virt-a"],
                    "CHECKDEPENDS": ["shared"],
                    "OPTDEPENDS": ["a: extra"],
                },
            },
            {
                "desc": {"NAME": ["c"], "VERSION": ["1.0-1"], "FILENAME": ["c"]},
                "depends": {
                    "DEPENDS": ["virt-a<9.0", "virt-b"],
                    "MAKEDEPENDS": ["a"],
                    "OPTDEPENDS": ["virt-b: opt"],
                },
            },
            {
                "desc": {"NAME": ["d"], "VERSION": ["1.0-1"], "FILENAME": ["d"]},
                "depends": {"DEPENDS": ["shared"]},
            },
        ]
    )
    db = pacdb.Database("test", fileobj=buf)
    all_pkgs = list(db)
    kinds: tuple[pacdb.DependKind, ...] = ("depends", "makedepends", "checkdepends", "optdepends")
    for attr in kinds:
        for pkg in all_pkgs:
            indexed = set(pkg.reverse_depends(attr))
            scanned = set(pkg.reverse_depends(attr, all_pkgs))
            assert indexed == scanned, (attr, pkg.name, indexed, scanned)


def test_package_from_file_fileobj_only() -> None:
    archive = build_package_archive([("pkgname", "stream-pkg"), ("pkgver", "1.0-1")], compression="zst")
    pkg = pacdb.Package.from_file(fileobj=archive)
    assert pkg.db is None
    assert pkg.name == "stream-pkg"
    assert pkg.version == pacdb.Version("1.0-1")

    with pytest.raises(ValueError, match="must not be None"):
        pacdb.Package.from_file()


def test_compute_rdepends_other_fields_and_invalid_attr() -> None:
    buf = build_sync_db(
        [
            {"desc": {"NAME": ["base"], "VERSION": ["1.0-1"], "FILENAME": ["base"]}},
            {
                "desc": {"NAME": ["alt"], "VERSION": ["1.0-1"], "FILENAME": ["alt"]},
                "depends": {"CONFLICTS": ["base"], "PROVIDES": ["base"], "REPLACES": ["base"]},
            },
        ]
    )
    db = pacdb.Database("test", fileobj=buf)
    base = db.get_package("base")
    assert base is not None
    other_kinds: tuple[pacdb.DependKind, ...] = ("conflicts", "provides", "replaces")
    for attr in other_kinds:
        assert base.reverse_depends(attr) == ["alt"]

    with pytest.raises(AttributeError):
        base.reverse_depends("not_a_field")  # ty: ignore[invalid-argument-type]
