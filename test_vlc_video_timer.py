import os
import struct

import vlc_video_timer as app


def test_format_remaining():
    assert app.format_remaining(0) == "0 min 00 sec"
    assert app.format_remaining(61.1) == "1 min 02 sec"
    assert app.format_remaining(3661) == "1 hr 01 min 01 sec"


def test_mp4_duration(tmp_path):
    mvhd_payload = b"\0\0\0\0" + (b"\0" * 8) + struct.pack(">II", 1_000, 12_345)
    mvhd = struct.pack(">I4s", len(mvhd_payload) + 8, b"mvhd") + mvhd_payload
    moov = struct.pack(">I4s", len(mvhd) + 8, b"moov") + mvhd
    video = tmp_path / "video.mp4"
    video.write_bytes(moov)
    assert app.mp4_duration(video) == 12.345


def test_sorted_video_entries_oldest_first(tmp_path):
    newest = tmp_path / "newest.mp4"
    ignored = tmp_path / "ignored.txt"
    folder = tmp_path / "folder"
    nested = folder / "nested.mp4"
    oldest = tmp_path / "oldest.mp4"
    for path in (newest, ignored, oldest):
        path.touch()
    folder.mkdir()
    nested.touch()
    oldest.touch()
    os.utime(oldest, (100, 100))
    os.utime(folder, (200, 200))
    os.utime(nested, (250, 250))
    os.utime(newest, (300, 300))

    assert app.sorted_video_entries(tmp_path) == [oldest, nested, newest]


def test_sorted_video_entries_merge_folders(tmp_path):
    local_dir = tmp_path / "local"
    wd_dir = tmp_path / "wd"
    local_dir.mkdir()
    wd_dir.mkdir()
    local_video = local_dir / "episode.mp4"
    wd_video = wd_dir / "episode.mp4"
    local_video.touch()
    wd_video.touch()
    os.utime(local_video, (200, 200))
    os.utime(wd_video, (100, 100))

    assert app.sorted_video_entries(local_dir, wd_dir) == [wd_video, local_video]
    assert app.sorted_video_entries(local_dir, tmp_path / "disconnected") == [local_video]
