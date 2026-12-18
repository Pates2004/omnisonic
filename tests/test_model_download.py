"""Model download progress, cache fallback and bounded child lifetime."""

import multiprocessing
import sys
import time
import unittest
from pathlib import Path
from types import ModuleType
from unittest.mock import Mock, call, patch

from omnisonic import model_download as download
from omnisonic.operations import OperationCancelled, OperationState
from tests.materials import scratch_directory


_LABELS = {
    "download_model_status": "Connecting to get {name}",
    "download_model_files": "{name}: {done}/{total} files",
    "download_model_bytes": "{name}: {done:.1f}/{total:.1f} MiB",
    "download_model_stalled": "Stalled: {name}",
    "download_worker_exited": "Exited: {name}, {code}",
    "download_failed": "Could not download: {error}",
}


def _translate(key):
    return _LABELS[key]


def _successful_child(send, repo_id, revision):
    with send:
        send.send(("progress", "files", 2, 4))
        send.send(("progress", "bytes", 12 * 1024**2, 24 * 1024**2))
        send.send(("result", "synthetic-snapshot"))


def _stalled_child(send, repo_id, revision):
    with send:
        send.send(("progress", "bytes", 1, 4))
        time.sleep(30)


def _failed_child(send, repo_id, revision):
    with send:
        send.send(("error", "synthetic network error"))


def _no_result_child(send, repo_id, revision):
    send.close()


class DownloadCacheTests(unittest.TestCase):
    def setUp(self):
        self.fake_hub = ModuleType("huggingface_hub")
        self.fake_hub.snapshot_download = Mock()
        self.fake_errors = ModuleType("huggingface_hub.errors")
        self.fake_errors.LocalEntryNotFoundError = type("LocalEntryNotFoundError", (Exception,), {})
        modules = patch.dict(
            sys.modules,
            {"huggingface_hub": self.fake_hub, "huggingface_hub.errors": self.fake_errors},
        )
        modules.start()
        self.addCleanup(modules.stop)

    def test_incomplete_latest_revision_falls_back_to_equivalent_offline_cache(self):
        latest, previous = download.OMNIVOICE_REVISIONS
        self.fake_hub.snapshot_download.side_effect = [
            self.fake_errors.LocalEntryNotFoundError(),
            "older snapshot",
        ]
        with patch.object(download, "_usable_snapshot", return_value=True):
            with patch.object(download.multiprocessing, "get_context") as process_factory:
                result = download.resolve_model_path(
                    download.OMNIVOICE_REPO, OperationState(), _translate
                )
        self.assertEqual(result, "older snapshot")
        process_factory.assert_not_called()
        self.assertEqual(
            self.fake_hub.snapshot_download.call_args_list,
            [
                call(download.OMNIVOICE_REPO, revision=latest, local_files_only=True),
                call(download.OMNIVOICE_REPO, revision=previous, local_files_only=True),
            ],
        )

    def test_missing_offline_index_shard_does_not_count_as_cache_hit(self):
        snapshot = scratch_directory("download-partial-")
        (snapshot / "config.json").write_text("{}", encoding="utf-8")
        (snapshot / "model.safetensors.index.json").write_text(
            '{"weight_map":{"a":"first.safetensors","b":"second.safetensors"}}', encoding="utf-8"
        )
        (snapshot / "first.safetensors").write_bytes(b"synthetic")
        self.fake_hub.snapshot_download.return_value = str(snapshot)
        self.assertIsNone(download.cached_model_path("test/model"))
        (snapshot / "second.safetensors").write_bytes(b"synthetic")
        self.assertEqual(download.cached_model_path("test/model"), str(snapshot))

    def test_pinned_main_cache_does_not_accept_only_the_config_and_tokenizer(self):
        snapshot = scratch_directory("download-missing-main-")
        for path in ("config.json", "tokenizer.json", "audio_tokenizer/config.json"):
            target = snapshot / Path(path)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("{}", encoding="utf-8")
        self.fake_hub.snapshot_download.return_value = str(snapshot)
        self.assertIsNone(download.cached_model_path(download.OMNIVOICE_REPO))


class DownloadWorkerTests(unittest.TestCase):
    def setUp(self):
        cache = patch.object(download, "cached_model_path", return_value=None)
        cache.start()
        self.addCleanup(cache.stop)
        self.state = OperationState()
        self.state.set_progress(3, 5, "Previous batch progress")
        self.active_before = {p.pid for p in multiprocessing.active_children()}

    def tearDown(self):
        self.assertEqual(self.state.get_progress(), (3, 5, "Previous batch progress"))
        self.assertFalse({p.pid for p in multiprocessing.active_children()} - self.active_before)

    def test_reports_file_then_byte_progress_before_success(self):
        with patch.object(self.state, "set_progress", wraps=self.state.set_progress) as progress:
            path = download.resolve_model_path(
                "test/model", self.state, _translate, child=_successful_child, idle_seconds=10
            )
        self.assertEqual(path, "synthetic-snapshot")
        progress.assert_has_calls(
            [
                call(0, 0, "Connecting to get test/model"),
                call(2, 4, "test/model: 2/4 files"),
                call(12 * 1024**2, 24 * 1024**2, "test/model: 12.0/24.0 MiB"),
                call(3, 5, "Previous batch progress"),
            ]
        )

    def test_request_cancel_terminates_stalled_worker(self):
        original = self.state.set_progress

        def cancel_after_first_byte(done, total, message):
            original(done, total, message)
            if done == 1:
                self.state.request_cancel()

        with patch.object(self.state, "set_progress", side_effect=cancel_after_first_byte):
            with self.assertRaises(OperationCancelled):
                download.resolve_model_path(
                    "test/model", self.state, _translate, child=_stalled_child, idle_seconds=10
                )

    def test_idle_deadline_stops_owned_process(self):
        with self.assertRaisesRegex(TimeoutError, "Stalled: test/model"):
            download.resolve_model_path(
                "test/model", self.state, _translate, child=_stalled_child, idle_seconds=0.25
            )

    def test_child_error_and_unexpected_exit_are_visible(self):
        for child, message in (
            (_failed_child, "Could not download: synthetic network error"),
            (_no_result_child, "Exited: test/model, 0"),
        ):
            with self.subTest(child=child.__name__), self.assertRaisesRegex(RuntimeError, message):
                download.resolve_model_path(
                    "test/model", self.state, _translate, child=child, idle_seconds=10
                )


class HubProgressTests(unittest.TestCase):
    def test_progress_bar_closes_when_pythonw_has_no_standard_streams(self):
        report = Mock()
        with patch.object(sys, "stderr", None), patch.object(sys, "stdout", None):
            bar_type = download._progress_class(report)
            with bar_type(total=5, unit="B", desc="Reconstructing") as bar:
                bar.update(2)
        report.assert_any_call("bytes", 2, 5)


if __name__ == "__main__":
    unittest.main()
