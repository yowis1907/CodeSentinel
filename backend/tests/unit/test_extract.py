"""Malicious archive handling (T-ING-2, T-ING-3, T-ING-4)."""

import tarfile
from pathlib import Path

import pytest

from app.ingestion.errors import ArchiveRejectedError
from app.ingestion.extract import extract_tarball
from tests.fakes import TarEntry, make_tarball, simple_repo_tarball


def write(tmp_path: Path, data: bytes) -> Path:
    archive = tmp_path / "a.tar.gz"
    archive.write_bytes(data)
    return archive


def extract(tmp_path: Path, data: bytes, **limits: int) -> tuple[Path, object]:
    dest = tmp_path / "out"
    result = extract_tarball(
        write(tmp_path, data),
        dest,
        max_files=limits.get("max_files", 100),
        max_total_bytes=limits.get("max_total_bytes", 1_000_000),
    )
    return dest, result


def all_files(root: Path) -> set[str]:
    return {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}


def test_extracts_files_without_github_prefix_and_skips_excluded_dirs(tmp_path: Path) -> None:
    dest, result = extract(tmp_path, simple_repo_tarball())
    assert all_files(dest) == {"src/app.py", "pyproject.toml", "README.md"}
    assert result.skipped["excluded_directory"] == 1  # type: ignore[attr-defined]


def test_path_traversal_is_rejected(tmp_path: Path) -> None:
    data = make_tarball([TarEntry("../../escaped.txt", b"x")], prefix="repo/")
    with pytest.raises(ArchiveRejectedError) as exc:
        extract(tmp_path, data)
    assert exc.value.code == "unsafe_archive_path"
    assert not (tmp_path / "escaped.txt").exists()


def test_traversal_after_prefix_is_rejected(tmp_path: Path) -> None:
    # <prefix>/x/../../outside.txt -> x/../../outside.txt after stripping the prefix
    data = make_tarball([TarEntry("x/../../outside.txt", b"x")])
    with pytest.raises(ArchiveRejectedError):
        extract(tmp_path, data)
    assert not (tmp_path / "outside.txt").exists()


def test_absolute_path_stays_inside_destination(tmp_path: Path) -> None:
    data = make_tarball([TarEntry("/tmp/cs-abs-target.txt", b"x")])
    dest, _ = extract(tmp_path, data)
    assert all_files(dest) == {"tmp/cs-abs-target.txt"}
    assert all(p.resolve().is_relative_to(dest.resolve()) for p in dest.rglob("*"))


def test_symlinks_and_hardlinks_are_skipped(tmp_path: Path) -> None:
    data = make_tarball(
        [
            TarEntry("passwd", type=tarfile.SYMTYPE, linkname="/etc/passwd"),
            TarEntry("up", type=tarfile.SYMTYPE, linkname="../../.."),
            TarEntry("hard", type=tarfile.LNKTYPE, linkname="/etc/shadow"),
            TarEntry("ok.py", b"print(1)\n"),
        ]
    )
    dest, result = extract(tmp_path, data)
    assert all_files(dest) == {"ok.py"}
    assert not any(p.is_symlink() for p in dest.rglob("*"))
    assert result.skipped["link"] == 3  # type: ignore[attr-defined]


def test_device_and_fifo_entries_are_skipped(tmp_path: Path) -> None:
    data = make_tarball(
        [
            TarEntry("dev", type=tarfile.CHRTYPE),
            TarEntry("blk", type=tarfile.BLKTYPE),
            TarEntry("fifo", type=tarfile.FIFOTYPE),
        ]
    )
    dest, result = extract(tmp_path, data)
    assert all_files(dest) == set()
    assert result.skipped["special_file"] == 3  # type: ignore[attr-defined]


def test_too_many_files_is_rejected(tmp_path: Path) -> None:
    data = make_tarball([TarEntry(f"f{i}.txt", b"x") for i in range(11)])
    with pytest.raises(ArchiveRejectedError) as exc:
        extract(tmp_path, data, max_files=10)
    assert exc.value.code == "too_many_files"


def test_extracted_size_limit_is_enforced_from_headers(tmp_path: Path) -> None:
    # 2 MB of zeros compresses to a few KB: a small archive must not expand past the cap.
    data = make_tarball([TarEntry("zeros.bin", b"\0" * 2_000_000)])
    assert len(data) < 50_000
    with pytest.raises(ArchiveRejectedError) as exc:
        extract(tmp_path, data, max_total_bytes=1_000_000)
    assert exc.value.code == "too_large"
    assert not (tmp_path / "out" / "zeros.bin").exists()


def test_corrupt_archive_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ArchiveRejectedError) as exc:
        extract(tmp_path, b"\x1f\x8bnot really gzip")
    assert exc.value.code == "corrupt_archive"
