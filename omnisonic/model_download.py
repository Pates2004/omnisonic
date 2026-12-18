"""Cache-first Hugging Face model resolution with cancellable download progress."""

from __future__ import annotations

import io
import json
import multiprocessing
import threading
import time
from pathlib import Path


OMNIVOICE_REPO = "k2-fsa/OmniVoice"
# The second revision has identical inference files; only the audio tokenizer
# README changed. An interrupted download of the first must not waste that cache.
OMNIVOICE_REVISIONS = (
    "3fc979d1cd72492cd679c5ac2611e0d7ac047ba1",
    "c5fdb5ccb189668d56333f77ba2629f4cd7535f4",
)
DOWNLOAD_IDLE_SECONDS = 180
_MIB = 1024**2


def _has_weights(path):
    def exists(file):
        return file.is_file() and file.stat().st_size > 0

    for filename in ("model.safetensors", "pytorch_model.bin"):
        if exists(path / filename):
            return True
        index = path / (filename + ".index.json")
        if exists(index):
            try:
                weights = json.loads(index.read_text(encoding="utf-8"))["weight_map"]
                shards = set(weights.values())
                if shards and all(
                    isinstance(name, str) and Path(name).name == name and exists(path / name)
                    for name in shards
                ):
                    return True
            except (TypeError, ValueError, KeyError, AttributeError):
                pass
    return False


def _usable_snapshot(path, repo_id):
    path = Path(path)
    if not (path / "config.json").is_file() or not _has_weights(path):
        return False
    if repo_id == OMNIVOICE_REPO:
        # A partial embedded tokenizer would fail later without using the
        # engine's official external fallback (it checks directory existence).
        codec = path / "audio_tokenizer"

        def exact_size(file, expected):
            return file.is_file() and file.stat().st_size == expected

        return (
            (path / "tokenizer.json").is_file()
            and (codec / "config.json").is_file()
            and (codec / "preprocessor_config.json").is_file()
            and exact_size(path / "model.safetensors", 2_450_344_112)
            and exact_size(codec / "model.safetensors", 805_665_628)
        )
    return True


def cached_model_path(repo_id):
    if Path(repo_id).is_dir():
        return repo_id

    from huggingface_hub import snapshot_download
    from huggingface_hub.errors import LocalEntryNotFoundError

    revisions = OMNIVOICE_REVISIONS if repo_id == OMNIVOICE_REPO else (None,)
    for revision in revisions:
        try:
            path = snapshot_download(repo_id, revision=revision, local_files_only=True)
        except LocalEntryNotFoundError:
            continue
        if _usable_snapshot(path, repo_id):
            return path
    return None


def _progress_class(report):
    from tqdm.auto import tqdm

    class HubProgress(tqdm):
        def __init__(self, *args, **kwargs):
            unit = kwargs.get("unit")
            description = kwargs.get("desc", "").casefold()
            self.metric = (
                "transfer"
                if unit == "B" and description.startswith("downloading")
                else "bytes"
                if unit == "B"
                else "files"
            )
            # Keep tqdm's accumulator and iterator, not its console output.
            # A pythonw child can have no stderr, even when the GUI has a log.
            kwargs["file"] = io.StringIO()
            kwargs["disable"] = False
            kwargs.pop("name", None)
            super().__init__(*args, **kwargs)

        def display(self, msg=None, pos=None):
            report(self.metric, int(self.n), int(self.total or 0))

        def update(self, n=1):
            result = super().update(n)
            self.display()
            return result

    return HubProgress


def _download_child(send, repo_id, revision):
    # Keep imports/native Hub/Xet threads out of the GUI process. In particular,
    # a transport that never returns from a native call can still be stopped.
    with send:
        try:
            from huggingface_hub import snapshot_download

            lock = threading.Lock()
            last_report = 0.0
            last_values = {}

            def report(metric, done, total):
                nonlocal last_report
                with lock:
                    old = last_values.get(metric)
                    now = time.monotonic()
                    if old == (done, total) or (old and now - last_report < 0.15):
                        return
                    send.send(("progress", metric, done, total))
                    last_values[metric] = (done, total)
                    last_report = now

            path = snapshot_download(repo_id, revision=revision, tqdm_class=_progress_class(report))
            if not _usable_snapshot(path, repo_id):
                raise ValueError("The downloaded checkpoint is missing required model files.")
            send.send(("result", path))
        except Exception as exc:
            send.send(("error", f"{type(exc).__name__}: {exc}"))


def _watch_download(process, receive, state, repo_id, translate, idle_seconds):
    last_progress = time.monotonic()
    counts = {}
    while True:
        state.check_cancelled()
        if receive.poll(0.1):
            try:
                event, *values = receive.recv()
            except EOFError:
                event = "eof"
            state.check_cancelled()
            if event == "result":
                return values[0]
            if event == "error":
                raise RuntimeError(translate("download_failed").format(error=values[0]))
            if event == "eof":
                break
            if event == "progress":
                metric, done, total = values
                # Counts can expand when Hugging Face discovers further files;
                # repeated redraws or a changed estimate aren't bytes received.
                prior = counts.get(metric, (0, 0))
                counts[metric] = (max(prior[0], done), total)
                if done > prior[0]:
                    last_progress = time.monotonic()
                if counts.get("bytes", (0, 0))[0]:
                    completed, size = counts["bytes"]
                    message = translate("download_model_bytes").format(
                        name=repo_id, done=completed / _MIB, total=max(completed, size) / _MIB
                    )
                else:
                    completed, size = counts.get("files", (0, 0))
                    message = (
                        translate("download_model_files").format(
                            name=repo_id, done=completed, total=size
                        )
                        if size
                        else translate("download_model_status").format(name=repo_id)
                    )
                state.set_progress(completed, size, message)
        elif not process.is_alive():
            break
        if time.monotonic() - last_progress >= idle_seconds:
            raise TimeoutError(translate("download_model_stalled").format(name=repo_id))
    process.join(0.5)
    raise RuntimeError(
        translate("download_worker_exited").format(name=repo_id, code=process.exitcode)
    )


def resolve_model_path(
    repo_id, state, translate, *, idle_seconds=DOWNLOAD_IDLE_SECONDS, child=_download_child
):
    state.check_cancelled()
    cached = cached_model_path(repo_id)
    state.check_cancelled()
    if cached is not None:
        return cached

    revision = OMNIVOICE_REVISIONS[0] if repo_id == OMNIVOICE_REPO else None
    previous = state.get_progress()
    state.set_progress(0, 0, translate("download_model_status").format(name=repo_id))
    try:
        ctx = multiprocessing.get_context("spawn")
        receive, send = ctx.Pipe(duplex=False)
        with receive, send:
            process = ctx.Process(target=child, args=(send, repo_id, revision), daemon=True)
            try:
                process.start()
                send.close()
                return _watch_download(process, receive, state, repo_id, translate, idle_seconds)
            finally:
                if process.pid is not None:
                    # A result/error normally arrives just before natural exit.
                    process.join(0 if state.cancel_flag else 0.25)
                    if process.is_alive():
                        process.terminate()
                        process.join(2)
                    if process.is_alive():
                        process.kill()
                        process.join(2)
                process.close()
    finally:
        state.set_progress(*previous)
