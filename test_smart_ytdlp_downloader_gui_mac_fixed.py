import os
import re
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock


os.environ.setdefault("SMART_YTDLP_RESTARTED_AFTER_UPDATE", "1")

# The conversion tests do not need a working YouTube connection. Provide the
# small import surface used while the GUI module is loaded so tests remain
# offline and do not trigger the app's package installer.
yt_dlp = types.ModuleType("yt_dlp")
yt_dlp.YoutubeDL = object
postprocessor = types.ModuleType("yt_dlp.postprocessor")
postprocessor_common = types.ModuleType("yt_dlp.postprocessor.common")
postprocessor_common.PostProcessor = object
utils = types.ModuleType("yt_dlp.utils")
utils.sanitize_filename = lambda value, **_kwargs: value
version = types.ModuleType("yt_dlp.version")
version.__version__ = "test"
sys.modules.setdefault("yt_dlp", yt_dlp)
sys.modules.setdefault("yt_dlp.postprocessor", postprocessor)
sys.modules.setdefault("yt_dlp.postprocessor.common", postprocessor_common)
sys.modules.setdefault("yt_dlp.utils", utils)
sys.modules.setdefault("yt_dlp.version", version)

import smart_ytdlp_downloader_gui_mac_fixed as downloader


SAMPLE_VTT = """WEBVTT
Kind: captions
Language: es

cue-one
00:00:01.250 --> 00:00:03.500 align:start position:0%
Hola&nbsp;mundo

00:00:04.000 --> 00:00:06.125
Segunda línea&nbsp;&nbsp;
"""


class OutputFolderTests(unittest.TestCase):
    def test_resume_ignores_subfolders_even_when_all_missing_numbers_exist_there(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp)
            archive = output / "p04"
            archive.mkdir()
            for index in range(1, 148):
                folder = output if index <= 42 else archive
                (folder / f"{index:03} - episode.mp4").write_bytes(b"video")

            gui = object.__new__(downloader.DownloaderGUI)
            gui.queue = mock.Mock()
            gui.queue_log = mock.Mock()
            gui.queue_progress = mock.Mock()
            config = {
                "mode": "playlist", "media_type": "video",
                "url": "https://example.invalid/playlist", "output_dir": tmp,
                "wrap_in_folder": False, "use_cookies": False,
                "want_subs": False, "start_idx": "", "end_idx": "",
            }
            with (
                mock.patch.object(downloader, "maybe_get_playlist_length", return_value=147),
                mock.patch.object(downloader, "get_playlist_indices", return_value=set(range(1, 148))),
                mock.patch.object(downloader, "run_download", return_value=0) as run,
            ):
                success, _ = gui.download_one(config)
            self.assertFalse(success)
            self.assertEqual(run.call_count, downloader.PLAYLIST_REPAIR_ROUNDS)
            for call in run.call_args_list:
                self.assertEqual(call.args[1]["playlist_items"], ",".join(map(str, range(43, 148))))

    def test_folder_off_leaves_nested_files_and_empty_folders_untouched(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp)
            nested = output / "04 - episode"
            nested.mkdir()
            empty = output / "empty"
            empty.mkdir()
            files = {"04 - episode.mp4", "00005 - unsafe title.mp4", "video.part", "video.srt", "video.vtt"}
            for name in files:
                (nested / name).write_bytes(b"content")
            log = mock.Mock()
            self.assertEqual(downloader.existing_playlist_index_width(output), 0)
            self.assertEqual(downloader.snapshot_all_files(output), set())
            self.assertEqual(downloader.snapshot_srt_files(output), set())
            self.assertEqual(downloader.snapshot_vtt_files(output), set())
            self.assertEqual(downloader.find_residue_files_in_directory(output), [])
            downloader.reconcile_portable_safe_artifact_names(output, log)
            downloader.reconcile_download_artifact_layout(output, wrap_in_folder=False, logger=log)
            downloader.normalize_playlist_index_width(output, width=3, logger=log)
            self.assertEqual({path.name for path in nested.iterdir()}, files)
            self.assertTrue(empty.is_dir())

    def test_folder_mode_checks_only_matching_output_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp)
            folder = output / "01 - episode"
            folder.mkdir()
            (folder / "01 - episode.mp4").write_bytes(b"video")
            (folder / "02 - unrelated.mp4").write_bytes(b"other")
            self.assertEqual(downloader.completed_playlist_indices(output, extensions={"mp4"}), set())
            self.assertEqual(
                downloader.completed_playlist_indices(output, extensions={"mp4"}, wrap_in_folder=True),
                {1},
            )
            logger = downloader.GuiLogger(mock.Mock(), output, wrap_in_folder=True)
            vtt = folder / "01 - episode.pt-orig.vtt"
            vtt.write_text(SAMPLE_VTT, encoding="utf-8")
            logger.debug(f"[info] Writing video subtitles to: {vtt}")
            self.assertEqual(downloader.snapshot_vtt_files(output, logger), {vtt.resolve()})


class PlaylistRangeTests(unittest.TestCase):
    @unittest.skipIf(sys.platform == "win32", "Existing folder names use native Windows rules")
    def test_download_preserves_existing_output_folder_names(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "series " / "season"
            output.mkdir(parents=True)
            gui = object.__new__(downloader.DownloaderGUI)
            gui.queue = mock.Mock()
            gui.queue_log = mock.Mock()
            gui.queue_progress = mock.Mock()
            gui.make_progress_hook = lambda: (lambda _data: None)
            config = {
                "mode": "playlist", "media_type": "video",
                "url": "https://example.invalid/playlist", "output_dir": str(output),
                "wrap_in_folder": False, "use_cookies": False,
                "want_subs": False, "start_idx": "18", "end_idx": "",
            }

            def download(_urls, opts, **_kwargs):
                self.assertFalse(opts["windowsfilenames"])
                self.assertEqual(opts["paths"]["home"], str(output))
                (output / "18 - episode.mp4").write_bytes(b"completed video")
                return 0

            with (
                mock.patch.object(downloader, "maybe_get_playlist_length", return_value=18),
                mock.patch.object(downloader, "get_playlist_indices", return_value={18}),
                mock.patch.object(downloader, "run_download", side_effect=download) as run,
            ):
                success, _summary = gui.download_one(config)
            self.assertTrue(success)
            run.assert_called_once()
            self.assertEqual(downloader.completed_playlist_indices(output, extensions={"mp4"}), {18})

    def test_preserves_requested_bounds(self) -> None:
        for start, end, expected in (
            ("18", "", (18, None)),
            ("", "", (None, None)),
            ("", "6", (None, 6)),
            ("18", "18", (18, 18)),
            ("18", "24", (18, 24)),
        ):
            with self.subTest(start=start, end=end):
                self.assertEqual(downloader.parse_playlist_range(start, end), expected)

    def test_rejects_reversed_and_invalid_bounds(self) -> None:
        for start, end in (("18", "6"), ("0", ""), ("", "-1"), ("abc", ""), ("", "1.5")):
            with self.subTest(start=start, end=end):
                with self.assertRaises(ValueError):
                    downloader.parse_playlist_range(start, end)

    def test_reversed_range_does_not_start_worker(self) -> None:
        gui = object.__new__(downloader.DownloaderGUI)
        gui.downloading = False
        gui.planned_jobs = mock.Mock(return_value=[{"mode": "playlist"}])
        gui.start_idx_var = mock.Mock(get=lambda: "18")
        gui.end_idx_var = mock.Mock(get=lambda: "6")
        with (
            mock.patch.object(downloader.messagebox, "showwarning") as warning,
            mock.patch.object(downloader.threading, "Thread") as worker,
        ):
            gui.start_download()
        warning.assert_called_once()
        self.assertIn("Leave To video # blank", warning.call_args.args[1])
        worker.assert_not_called()

    def test_worker_rejects_reversed_range_before_preparing_download(self) -> None:
        gui = object.__new__(downloader.DownloaderGUI)
        gui.queue_log = mock.Mock()
        gui.queue = mock.Mock()
        with (
            mock.patch.object(downloader, "check_ffmpeg") as preparation,
            mock.patch.object(downloader, "run_download") as download,
        ):
            success, summary = gui.download_one({"mode": "playlist", "start_idx": "18", "end_idx": "6"})
        self.assertFalse(success)
        self.assertIn("To video # (6)", summary)
        preparation.assert_not_called()
        download.assert_not_called()


class SubtitleLanguageSelectionTests(unittest.TestCase):
    def test_arabic_is_available_as_a_subtitle_language_choice(self) -> None:
        self.assertIn("ar", downloader.SUPPORTED_SUBTITLE_LANGUAGES)
        self.assertEqual(downloader.subtitle_languages_for_choice("ar"), ["ar"])

    def test_original_is_available_as_a_subtitle_language_choice(self) -> None:
        self.assertIn("original", downloader.SUPPORTED_SUBTITLE_LANGUAGES)
        self.assertEqual(
            downloader.subtitle_languages_for_choice("original"),
            [downloader.ORIGINAL_SUBTITLE_PATTERN],
        )

    def test_original_choice_downloads_originals_in_predefined_languages_too(self) -> None:
        opts = downloader.build_subtitle_opts(
            langs=downloader.subtitle_languages_for_choice("original"),
            auto=True,
        )

        self.assertEqual(opts["subtitleslangs"], [downloader.ORIGINAL_SUBTITLE_PATTERN])
        for language in ("fr-orig", "en-orig", "es-orig", "ar-orig"):
            with self.subTest(language=language):
                self.assertIsNotNone(re.fullmatch(opts["subtitleslangs"][0], language))

    def test_auto_subtitles_include_originals_outside_predefined_languages(self) -> None:
        opts = downloader.build_subtitle_opts(langs=["en"], auto=True)

        self.assertEqual(opts["subtitleslangs"][0], "en")
        original_pattern = opts["subtitleslangs"][1]
        self.assertIsNotNone(re.fullmatch(original_pattern, "de-orig"))
        self.assertIsNotNone(re.fullmatch(original_pattern, "ja-orig"))
        self.assertIsNone(re.fullmatch(original_pattern, "ar-orig"))

    def test_auto_subtitle_original_fallback_excludes_predefined_languages(self) -> None:
        original_pattern = downloader.ORIGINAL_SUBTITLE_FALLBACK_PATTERN

        for language in ("fr-orig", "en-orig", "es-orig", "ar-orig", "fr-CA-orig", "es-419-orig"):
            with self.subTest(language=language):
                self.assertIsNone(re.fullmatch(original_pattern, language))
        self.assertIsNone(re.fullmatch(original_pattern, "de"))

    def test_each_language_uses_manual_then_same_language_generated_track(self) -> None:
        for language in downloader.PREDEFINED_SUBTITLE_LANGUAGES:
            with self.subTest(language=language):
                manual_opts = downloader.build_subtitle_opts(
                    langs=[language],
                    auto=False,
                )
                generated_languages = downloader.matching_original_subtitle_languages(
                    [language]
                )

                self.assertEqual(manual_opts["subtitleslangs"], [language])
                self.assertTrue(manual_opts["writesubtitles"])
                self.assertFalse(manual_opts["writeautomaticsub"])
                self.assertEqual(generated_languages, [f"{language}-orig"])

    def test_original_choice_does_not_become_a_specific_language(self) -> None:
        self.assertEqual(
            downloader.matching_original_subtitle_languages(
                [downloader.ORIGINAL_SUBTITLE_PATTERN]
            ),
            [],
        )

    def test_original_auto_subtitles_do_not_wait_for_translation_rate_limit(self) -> None:
        opts = downloader.build_subtitle_opts(
            langs=[downloader.ORIGINAL_SUBTITLE_PATTERN],
            auto=True,
        )

        self.assertNotIn("sleep_interval_subtitles", opts)

    def test_player_client_override_preserves_other_extractor_args(self) -> None:
        original = {"youtube": {"player_skip": ["configs"]}, "generic": {"foo": ["bar"]}}

        result = downloader.with_youtube_player_client(original, "web_embedded")

        self.assertEqual(result["youtube"]["player_client"], ["web_embedded"])
        self.assertEqual(result["youtube"]["player_skip"], ["configs"])
        self.assertEqual(result["generic"], {"foo": ["bar"]})
        self.assertNotIn("player_client", original["youtube"])


class SubtitleFallbackTests(unittest.TestCase):
    def test_arabic_falls_back_to_original_captions_when_absent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp)
            calls: list[dict] = []

            def fake_run_download(_urls, opts, **_kwargs) -> int:
                calls.append(opts)
                if len(calls) == 2:
                    (output_dir / "video.ja-orig.srt").write_text(
                        "1\n00:00:01,000 --> 00:00:02,000\nCaption\n",
                        encoding="utf-8",
                    )
                return 0

            with mock.patch.object(downloader, "run_download", side_effect=fake_run_download):
                downloader.run_optional_auto_sub_fallback(
                    ["https://example.invalid/video"],
                    {
                        "paths": {"home": str(output_dir)},
                        "subtitleslangs": ["ar"],
                    },
                    output_dir=output_dir,
                    retry_without_cookies=False,
                    logger=lambda _message: None,
                )

            self.assertEqual(len(calls), 2)
            self.assertEqual(calls[0]["subtitleslangs"], ["ar-orig"])
            self.assertEqual(
                calls[1]["subtitleslangs"],
                [downloader.ORIGINAL_SUBTITLE_PATTERN],
            )

    def test_matching_original_caption_skips_translation_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp)
            calls: list[dict] = []

            def fake_run_download(_urls, opts, **_kwargs) -> int:
                calls.append(opts)
                (output_dir / "video.fr-orig.srt").write_text(
                    "1\n00:00:01,000 --> 00:00:02,000\nLégende\n",
                    encoding="utf-8",
                )
                return 0

            with mock.patch.object(
                downloader,
                "run_download",
                side_effect=fake_run_download,
            ):
                downloader.run_optional_auto_sub_fallback(
                    ["https://example.invalid/video"],
                    {
                        "paths": {"home": str(output_dir)},
                        "subtitleslangs": ["fr"],
                    },
                    output_dir=output_dir,
                    retry_without_cookies=False,
                    logger=lambda _message: None,
                )

            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0]["subtitleslangs"], ["fr-orig"])
            self.assertNotIn("sleep_interval_subtitles", calls[0])

    def test_playlist_matching_original_captions_remove_overlaps(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp)
            gui = object.__new__(downloader.DownloaderGUI)
            gui.queue = mock.Mock()
            gui.queue_log = lambda _message: None
            gui.queue_progress = lambda *_args, **_kwargs: None
            gui.make_progress_hook = lambda: (lambda _data: None)
            config = {
                "mode": "playlist",
                "media_type": "srt",
                "url": "https://example.invalid/playlist",
                "output_dir": tmp,
                "wrap_in_folder": False,
                "use_cookies": False,
                "browser": "chrome",
                "want_subs": True,
                "subs_lang": "fr",
                "start_idx": "",
                "end_idx": "",
                "reverse_playlist": False,
            }

            def fake_run_download(_urls, opts, **_kwargs) -> int:
                if opts.get("subtitleslangs") == ["fr-orig"]:
                    (output_dir / "01 - episode.fr-orig.srt").write_text(
                        "1\n00:00:01,000 --> 00:00:03,000\nPremiere\n\n"
                        "2\n00:00:02,000 --> 00:00:04,000\nDeuxieme\n",
                        encoding="utf-8",
                    )
                return 0

            with (
                mock.patch.object(downloader, "check_ffmpeg"),
                mock.patch.object(downloader, "check_js_runtime"),
                mock.patch.object(downloader, "check_yt_dlp_version"),
                mock.patch.object(downloader, "build_youtube_extractor_args", return_value={}),
                mock.patch.object(downloader, "maybe_get_playlist_length", return_value=1),
                mock.patch.object(downloader, "get_playlist_indices", return_value={1}),
                mock.patch.object(downloader, "run_download", side_effect=fake_run_download),
            ):
                success, _summary = gui.download_one(config)

            self.assertTrue(success)
            cues = downloader.parse_srt_content(
                (output_dir / "01 - episode.fr-orig.srt").read_text(encoding="utf-8")
            )
            self.assertEqual(cues[0].end_ms, cues[1].start_ms - 1)

    def test_single_srt_job_fails_when_no_valid_subtitle_was_created(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            gui = object.__new__(downloader.DownloaderGUI)
            gui.queue = mock.Mock()
            gui.queue_log = lambda _message: None
            gui.queue_progress = lambda *_args, **_kwargs: None
            gui.make_progress_hook = lambda: (lambda _data: None)
            config = {
                "mode": "single",
                "media_type": "srt",
                "url": "https://www.youtube.com/watch?v=5WDBhdPprqw",
                "output_dir": tmp,
                "wrap_in_folder": False,
                "use_cookies": False,
                "browser": "chrome",
                "want_subs": True,
                "subs_lang": "original",
            }

            with (
                mock.patch.object(downloader, "run_download", return_value=0),
                mock.patch.object(
                    downloader,
                    "run_optional_auto_sub_fallback",
                    return_value=downloader.SubtitleCleanupStats(),
                ),
            ):
                success, summary = gui.download_one(config)

            self.assertFalse(success)
            self.assertIn("Subtitle download failed", summary)

    def test_playlist_completion_ignores_invalid_srt_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp)
            (output_dir / "01 - broken.en.srt").write_text("not subtitles", encoding="utf-8")
            (output_dir / "02 - valid.en.srt").write_text(
                "1\n00:00:01,000 --> 00:00:02,000\nCaption\n",
                encoding="utf-8",
            )

            completed = downloader.completed_playlist_indices(
                output_dir,
                extensions={"srt"},
            )

            self.assertEqual(completed, {2})

    def test_retries_with_embedded_client_when_defaults_create_no_srt(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp)
            calls: list[dict] = []

            def fake_run_download(_urls, opts, **_kwargs) -> int:
                calls.append(opts)
                if len(calls) == 2:
                    (output_dir / "video.ja-orig.srt").write_text(
                        "1\n00:00:01,000 --> 00:00:02,000\nCaption\n",
                        encoding="utf-8",
                    )
                return 0

            logs: list[str] = []
            base_opts = {
                "paths": {"home": str(output_dir)},
                "subtitleslangs": [downloader.ORIGINAL_SUBTITLE_PATTERN],
                "extractor_args": {},
            }
            with mock.patch.object(downloader, "run_download", side_effect=fake_run_download):
                stats = downloader.run_optional_auto_sub_fallback(
                    ["https://example.invalid/video"],
                    base_opts,
                    output_dir=output_dir,
                    retry_without_cookies=False,
                    logger=logs.append,
                )

            self.assertEqual(len(calls), 2)
            self.assertEqual(
                calls[1]["extractor_args"]["youtube"]["player_client"],
                ["web_embedded"],
            )
            self.assertTrue(calls[1]["ignore_no_formats_error"])
            self.assertEqual(stats.scanned_files, 1)
            self.assertTrue(any("embedded client" in message for message in logs))

    def test_does_not_use_embedded_client_when_default_fallback_succeeds(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp)

            def fake_run_download(_urls, _opts, **_kwargs) -> int:
                (output_dir / "video.en.srt").write_text(
                    "1\n00:00:01,000 --> 00:00:02,000\nCaption\n",
                    encoding="utf-8",
                )
                return 0

            with mock.patch.object(downloader, "run_download", side_effect=fake_run_download) as run_mock:
                downloader.run_optional_auto_sub_fallback(
                    ["https://example.invalid/video"],
                    {
                        "paths": {"home": str(output_dir)},
                        "subtitleslangs": ["en"],
                    },
                    output_dir=output_dir,
                    retry_without_cookies=False,
                    logger=lambda _message: None,
                )

            self.assertEqual(run_mock.call_count, 1)

    def test_gui_logger_confirms_only_parseable_srt_destinations(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp)
            valid_path = output_dir / "valid.en.srt"
            invalid_path = output_dir / "invalid.en.srt"
            valid_path.write_text(
                "1\n00:00:01,000 --> 00:00:02,000\nCaption\n",
                encoding="utf-8",
            )
            invalid_path.write_text("not subtitles", encoding="utf-8")
            logger = downloader.GuiLogger(lambda _message: None)

            logger.info(f"[info] Writing video subtitles to: {valid_path}")
            logger.info(f"[info] Writing video subtitles to: {invalid_path}")

            self.assertEqual(logger.valid_srt_destinations(), {valid_path.resolve()})

    def test_gui_logger_confirms_relative_srt_that_is_already_present(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp)
            valid_path = output_dir / "video.en.srt"
            valid_path.write_text(
                "1\n00:00:01,000 --> 00:00:02,000\nCaption\n",
                encoding="utf-8",
            )
            logger = downloader.GuiLogger(lambda _message: None, output_dir)

            logger.info("[info] video.en.srt is already present")

            self.assertEqual(logger.valid_srt_destinations(), {valid_path.resolve()})

    def test_gui_logger_tracks_subtitle_rate_limits(self) -> None:
        logger = downloader.GuiLogger(lambda _message: None)

        logger.warning(
            "Unable to download video subtitles for 'fr': HTTP Error 429: Too Many Requests"
        )

        self.assertEqual(logger.subtitle_rate_limit_failures, 1)

    def test_single_video_resume_accepts_existing_valid_subtitle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp)
            (output_dir / "video.en.srt").write_text(
                "1\n00:00:01,000 --> 00:00:02,000\nCaption\n",
                encoding="utf-8",
            )
            gui = object.__new__(downloader.DownloaderGUI)
            gui.queue = mock.Mock()
            gui.queue_log = lambda _message: None
            gui.queue_progress = lambda *_args, **_kwargs: None
            gui.make_progress_hook = lambda: (lambda _data: None)
            config = {
                "mode": "single",
                "media_type": "video",
                "url": "https://www.youtube.com/watch?v=2Jn2iAvFg-U",
                "output_dir": tmp,
                "wrap_in_folder": False,
                "use_cookies": False,
                "browser": "chrome",
                "want_subs": True,
                "subs_lang": "en",
            }

            def fake_run_download(_urls, opts, **_kwargs) -> int:
                opts["logger"].info("[info] video.en.srt is already present")
                return 0

            with (
                mock.patch.object(downloader, "run_download", side_effect=fake_run_download),
                mock.patch.object(
                    downloader,
                    "run_optional_auto_sub_fallback",
                    return_value=downloader.SubtitleCleanupStats(),
                ),
            ):
                success, summary = gui.download_one(config)

            self.assertTrue(success)
            self.assertIn("All done", summary)


class VttSubtitleRecoveryTests(unittest.TestCase):
    def test_converts_vtt_to_normalized_srt_and_removes_source(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            vtt_path = Path(tmp) / "video.es.vtt"
            vtt_path.write_text(SAMPLE_VTT, encoding="utf-8")

            srt_path = downloader.convert_vtt_to_srt_file(vtt_path)

            self.assertFalse(vtt_path.exists())
            self.assertTrue(srt_path.exists())
            content = srt_path.read_text(encoding="utf-8")
            self.assertIn("00:00:01,250 --> 00:00:03,500", content)
            self.assertIn("Hola mundo", content)
            self.assertIn("Segunda línea", content)
            self.assertNotIn("\\h", content)
            self.assertNotIn("&nbsp;", content)
            self.assertFalse(any(line.endswith(" ") for line in content.splitlines()))
            self.assertEqual(len(downloader.parse_srt_content(content)), 2)

    def test_run_download_converts_only_vtt_created_by_that_operation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp)
            existing_vtt = output_dir / "unrelated.vtt"
            existing_vtt.write_text(SAMPLE_VTT, encoding="utf-8")

            def fake_download(*_args, **_kwargs) -> int:
                (output_dir / "downloaded.es.vtt").write_text(SAMPLE_VTT, encoding="utf-8")
                return 0

            logs: list[str] = []
            with mock.patch.object(downloader, "_run_download", side_effect=fake_download):
                result = downloader.run_download(
                    ["https://example.invalid/video"],
                    {"paths": {"home": str(output_dir)}},
                    retry_without_cookies=False,
                    logger=logs.append,
                )

            self.assertEqual(result, 0)
            self.assertTrue(existing_vtt.exists())
            self.assertFalse((output_dir / "unrelated.srt").exists())
            self.assertFalse((output_dir / "downloaded.es.vtt").exists())
            self.assertTrue((output_dir / "downloaded.es.srt").exists())
            self.assertTrue(any("Converted subtitle" in message for message in logs))

    def test_failed_conversion_keeps_original_vtt(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            vtt_path = Path(tmp) / "video.es.vtt"
            vtt_path.write_text(SAMPLE_VTT, encoding="utf-8")
            failed = subprocess.CompletedProcess(
                args=["ffmpeg"],
                returncode=1,
                stdout="",
                stderr="conversion failed",
            )

            with mock.patch.object(downloader.subprocess, "run", return_value=failed):
                with self.assertRaisesRegex(RuntimeError, "conversion failed"):
                    downloader.convert_vtt_to_srt_file(vtt_path)

            self.assertTrue(vtt_path.exists())
            self.assertFalse(vtt_path.with_suffix(".srt").exists())

    def test_new_redundant_vtt_is_removed_when_valid_srt_exists(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp)
            srt_path = output_dir / "downloaded.es.srt"
            srt_path.write_text(
                "1\n00:00:01,250 --> 00:00:03,500\nManual subtitle\n",
                encoding="utf-8",
            )

            def fake_download(*_args, **_kwargs) -> int:
                (output_dir / "downloaded.es.vtt").write_text(SAMPLE_VTT, encoding="utf-8")
                return 0

            logs: list[str] = []
            with mock.patch.object(downloader, "_run_download", side_effect=fake_download):
                result = downloader.run_download(
                    ["https://example.invalid/video"],
                    {"paths": {"home": str(output_dir)}},
                    retry_without_cookies=False,
                    logger=logs.append,
                )

            self.assertEqual(result, 0)
            self.assertFalse((output_dir / "downloaded.es.vtt").exists())
            self.assertIn("Manual subtitle", srt_path.read_text(encoding="utf-8"))
            self.assertTrue(any("Removed redundant VTT" in message for message in logs))


if __name__ == "__main__":
    unittest.main()
