"""organizer 归档逻辑测试（纯函数，无网络）。"""

from pathlib import Path

from tools.ftp.organizer import (
    CATEGORY_OTHER,
    CATEGORY_PHOTO,
    CATEGORY_VIDEO,
    MODE_FLAT,
    MODE_TYPE,
    MODE_TYPE_DATE,
    classify,
    organize_file,
    quarantine_incomplete,
    unique_path,
)

import datetime


def _make(root: Path, name: str, content: bytes = b"x") -> Path:
    p = root / name
    p.write_bytes(content)
    return p


def test_classify():
    assert classify(Path("DSC01234.JPG")) == CATEGORY_PHOTO
    assert classify(Path("DSC01234.ARW")) == CATEGORY_PHOTO
    assert classify(Path("C0001.MP4")) == CATEGORY_VIDEO
    assert classify(Path("m03.MOV")) == CATEGORY_VIDEO
    assert classify(Path("log.xml")) == CATEGORY_OTHER


def test_organize_flat(tmp_path: Path):
    incoming = _make(tmp_path, "DSC00001.JPG")
    dest = organize_file(incoming, tmp_path / "recv", MODE_FLAT)
    assert dest == tmp_path / "recv" / "DSC00001.JPG"
    assert dest.exists() and not incoming.exists()


def test_organize_type(tmp_path: Path):
    root = tmp_path / "recv"
    photo = organize_file(_make(tmp_path, "DSC00001.JPG"), root, MODE_TYPE)
    video = organize_file(_make(tmp_path, "C0001.MP4"), root, MODE_TYPE)
    other = organize_file(_make(tmp_path, "note.txt"), root, MODE_TYPE)
    assert photo.parent == root / "photos"
    assert video.parent == root / "videos"
    assert other.parent == root / "others"


def test_organize_type_date(tmp_path: Path):
    root = tmp_path / "recv"
    today = datetime.date.today().isoformat()
    dest = organize_file(_make(tmp_path, "C0001.MP4"), root, MODE_TYPE_DATE)
    assert dest == root / "videos" / today / "C0001.MP4"


def test_unique_path_no_overwrite(tmp_path: Path):
    existing = _make(tmp_path, "DSC00001.JPG")
    dest = unique_path(existing)
    assert dest.name == "DSC00001_1.JPG"


def test_organize_collision_appends_index(tmp_path: Path):
    root = tmp_path / "recv"
    first = organize_file(_make(tmp_path, "DSC00001.JPG", b"a"), root, MODE_TYPE)
    second = organize_file(_make(tmp_path, "DSC00001.JPG", b"b"), root, MODE_TYPE)
    assert first.name == "DSC00001.JPG"
    assert second.name == "DSC00001_1.JPG"
    assert second.read_bytes() == b"b"


def test_quarantine_incomplete(tmp_path: Path):
    incoming = _make(tmp_path, "C0001.MP4")
    dest = quarantine_incomplete(incoming, tmp_path / "recv")
    assert dest.parent == tmp_path / "recv" / ".partial"
    assert dest.exists()
