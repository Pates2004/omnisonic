"""Verify real wx download progress and optionally fetch a small public fixture."""

import argparse
import os
import time
from pathlib import Path
from unittest.mock import patch

from tests.materials import scratch_directory


def _progress_child(send, repo_id, revision):
    with send:
        send.send(("progress", "files", 1, 4))
        send.send(("progress", "bytes", 8 * 1024**2, 16 * 1024**2))
        time.sleep(1)
        send.send(("result", "synthetic cache path"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--network", action="store_true", help="Download a small public fixture")
    args = parser.parse_args()
    if args.network:
        scratch = scratch_directory("model-download-smoke-")
        os.environ["HF_HOME"] = str(scratch)
        os.environ["HF_HUB_CACHE"] = str(scratch / "hub")
        os.environ["HF_HUB_DISABLE_IMPLICIT_TOKEN"] = "1"

    import wx

    from omnisonic import app as desktop
    from omnisonic import model_download as download

    application = wx.App(False)
    desktop.LoadRuntimeDependencies()
    cfg = {"language": "pl", "use_native_dialogs": False}

    def translate(key):
        return desktop.translate(desktop.LOCALE, cfg["language"], key)

    def run(native, network=False):
        cfg["use_native_dialogs"] = native
        repo = "hf-internal-testing/tiny-random-bert" if network else "test/model"
        checks = {}

        def worker(state):
            kwargs = {} if network else {"child": _progress_child}
            return download.resolve_model_path(repo, state, translate, idle_seconds=30, **kwargs)

        dlg = desktop.OperationDialog(None, cfg, "op_load_title", "op_load_msg", worker)

        def observe():
            if dlg.state.finished:
                return
            done, total, message = dlg.state.get_progress()
            if done and total:
                checks["progress"] = message
                if native and not network:
                    checks["displayed"] = dlg.dialog.GetValue() == 50 or checks.get("displayed")
                if not native:
                    checks["displayed"] = "MiB" in dlg.label.GetLabel() or checks.get("displayed")
            wx.CallLater(50, observe)

        wx.CallLater(50, observe)
        if network:
            result = dlg.ShowModal()
            assert result.succeeded, result.error
            assert Path(result.result).is_dir()
            assert download.cached_model_path(repo) == result.result
            print(f"Small public fixture download and offline cache reuse: {scratch}", flush=True)
        else:
            with patch.object(download, "cached_model_path", return_value=None):
                result = dlg.ShowModal()
            assert result.succeeded, result.error
            assert result.result == "synthetic cache path"
            assert "MiB" in checks.get("progress", ""), checks
            assert checks.get("displayed"), checks
            print(
                f"{cfg['language']} wx {'native' if native else 'custom'} progress: OK", flush=True
            )
        application.Yield()

    try:
        for language in ("pl", "en"):
            cfg["language"] = language
            run(False)
            run(True)
        if args.network:
            run(False, network=True)
    finally:
        application.Destroy()


if __name__ == "__main__":
    main()
