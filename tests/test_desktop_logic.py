from __future__ import annotations

import ast
import json
import os
import string
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tests.materials import scratch_directory

from omnisonic.accelerator import (
    AcceleratorUnavailable,
    DeviceChoiceRequired,
    detect_accelerator,
    format_diagnostics,
    validate_accelerator,
)
from omnisonic.config import (
    APP_DATA_DIR,
    CONFIG_FILE,
    DEFAULT_CONFIG,
    PRESETS_DIR,
    PROJECT_ROOT,
    default_audio_directory,
    load_config,
    normalize_config,
    save_config,
)
from omnisonic.i18n import load_locales, missing_keys, translate
from omnisonic.operations import OperationState, execute_worker
from omnisonic.shortcuts import (
    SHORTCUT_DEFINITIONS,
    find_shortcut_conflicts,
    normalize_shortcut,
)
from omnisonic.validation import (
    FilenameValidationError,
    preset_filename,
    safe_child_path,
    validate_filename_component,
)


class ConfigTests(unittest.TestCase):
    def test_recording_paths_are_distinct_across_application_processes(self):
        import subprocess
        import sys

        command = [
            sys.executable,
            "-B",
            "-c",
            "from omnisonic.config import RECORDED_AUDIO_FILE; print(RECORDED_AUDIO_FILE)",
        ]
        paths = [
            Path(subprocess.check_output(command, cwd=PROJECT_ROOT, text=True).strip())
            for _ in range(2)
        ]
        self.assertNotEqual(paths[0], paths[1])
        self.assertEqual(paths[0].parent, paths[1].parent)
        self.assertEqual(paths[0].suffix, ".wav")

    def test_each_setting_normalizes_to_finite_json_idempotently(self):
        values = (
            None,
            True,
            False,
            0,
            -1000000,
            1e30,
            float("nan"),
            float("inf"),
            [],
            {},
            ["x"],
            {"x": False},
            "",
            "   ",
            "NaN",
            "F24",
            "Polish",
            "\0",
        )
        for key in DEFAULT_CONFIG:
            for index, value in enumerate(values):
                with self.subTest(key=key, value_index=index):
                    result = normalize_config({key: value})
                    self.assertEqual(result, normalize_config(result))
                    json.dumps(result, allow_nan=False)

    def test_configuration_is_portable_and_auto_transcription_is_opt_in(self):
        self.assertEqual(APP_DATA_DIR, PROJECT_ROOT / "config")
        self.assertEqual(CONFIG_FILE, PROJECT_ROOT / "config/settings.json")
        self.assertFalse(normalize_config({})["auto_transcribe_reference"])
        self.assertFalse(
            normalize_config({"auto_transcribe_reference": False})["auto_transcribe_reference"]
        )
        self.assertTrue(
            normalize_config({"auto_transcribe_reference": True})["auto_transcribe_reference"]
        )

    @unittest.skipUnless(os.name == "nt", "Windows known-folder API")
    def test_redirected_documents_folder_is_used_for_audio(self):
        def redirected(_window, _folder, _token, _flags, buffer):
            buffer.value = r"C:\TestUser\OneDrive\Documents"
            return 0

        with patch("ctypes.windll.shell32.SHGetFolderPathW", side_effect=redirected):
            self.assertEqual(
                default_audio_directory("generated"),
                Path(r"C:\TestUser\OneDrive\Documents\OmniSonic\generated"),
            )

    def test_presets_are_portable_and_live_next_to_the_program(self):
        self.assertEqual(PRESETS_DIR, PROJECT_ROOT / "presets")

    def test_audio_output_directories_have_expected_defaults(self):
        self.assertEqual(
            DEFAULT_CONFIG["generated_audio_directory"],
            str(default_audio_directory("generated")),
        )
        self.assertEqual(
            DEFAULT_CONFIG["recorded_audio_directory"],
            str(default_audio_directory("record")),
        )
        self.assertEqual(Path(DEFAULT_CONFIG["generated_audio_directory"]).name, "generated")
        self.assertEqual(Path(DEFAULT_CONFIG["recorded_audio_directory"]).name, "record")

    def test_invalid_audio_output_directories_fall_back_to_defaults(self):
        result = normalize_config(
            {
                "generated_audio_directory": None,
                "recorded_audio_directory": "   ",
            }
        )
        self.assertEqual(
            result["generated_audio_directory"], DEFAULT_CONFIG["generated_audio_directory"]
        )
        self.assertEqual(
            result["recorded_audio_directory"], DEFAULT_CONFIG["recorded_audio_directory"]
        )

    def test_normalize_config_repairs_invalid_values(self):
        result = normalize_config(
            {
                "font_size": 999,
                "ai_steps": "bad",
                "theme": "unknown",
                "show_progress": "yes",
                "obsolete_option": True,
            }
        )
        self.assertEqual(result["font_size"], 24)
        self.assertEqual(result["ai_steps"], DEFAULT_CONFIG["ai_steps"])
        self.assertEqual(result["theme"], "light")
        self.assertIs(result["show_progress"], DEFAULT_CONFIG["show_progress"])
        self.assertNotIn("obsolete_option", result)

    def test_normalize_config_repairs_full_generation_settings(self):
        result = normalize_config(
            {
                "ai_t_shift": 0,
                "ai_layer_penalty_factor": -1,
                "ai_position_temperature": 1000,
                "ai_class_temperature": "bad",
                "ai_audio_chunk_duration": -5,
                "ai_audio_chunk_threshold": 9999,
                "ai_pad_duration": -1,
                "ai_fade_duration": 99,
                "ai_preprocess_prompt": "yes",
                "ai_postprocess_output": None,
                "clone_instruct": 123,
                "design_instruct": ["whisper"],
            }
        )
        self.assertEqual(result["ai_t_shift"], 0.001)
        self.assertEqual(result["ai_layer_penalty_factor"], 0.0)
        self.assertEqual(result["ai_position_temperature"], 100.0)
        self.assertEqual(result["ai_class_temperature"], 0.0)
        self.assertEqual(result["ai_audio_chunk_duration"], 0.0)
        self.assertEqual(result["ai_audio_chunk_threshold"], 3600.0)
        self.assertEqual(result["ai_pad_duration"], 0.0)
        self.assertEqual(result["ai_fade_duration"], 10.0)
        self.assertTrue(result["ai_preprocess_prompt"])
        self.assertTrue(result["ai_postprocess_output"])
        self.assertEqual(result["clone_instruct"], "")
        self.assertEqual(result["design_instruct"], "")

    def test_config_round_trip_is_valid_json(self):
        temp_dir = scratch_directory("desktop-logic-")
        path = Path(temp_dir) / "settings.json"
        save_config({"language": "pl", "ai_cfg": 3.5}, path)
        persisted = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(persisted["language"], "pl")
        self.assertEqual(load_config(path)["ai_cfg"], 3.5)

    def test_malformed_enum_values_use_defaults_without_losing_valid_settings(self):
        for key in ("theme", "preset_display_mode"):
            for value in ([], {}, None, True, 123, "unknown"):
                with self.subTest(key=key, value=value):
                    result = normalize_config({key: value, "language": "pl", "ai_cfg": 3.5})
                    self.assertEqual(result[key], DEFAULT_CONFIG[key])
                    self.assertEqual(result["language"], "pl")
                    self.assertEqual(result["ai_cfg"], 3.5)

    def test_generation_languages_require_nonempty_strings(self):
        for key in ("clone_lang", "design_lang", "auto_lang"):
            for value in ([], {}, None, True, 123, "", "   "):
                with self.subTest(key=key, value=value):
                    self.assertEqual(normalize_config({key: value})[key], "Auto")
            for value in ("Auto", "Polish", "pl", "English"):
                with self.subTest(key=key, value=value):
                    self.assertEqual(normalize_config({key: f" {value} "})[key], value)

    def test_valid_enum_settings_are_preserved(self):
        for key, choices in (
            ("theme", ("light", "dark")),
            ("preset_display_mode", ("name", "path", "name_path")),
        ):
            for value in choices:
                with self.subTest(key=key, value=value):
                    self.assertEqual(normalize_config({key: value})[key], value)

    def test_nonfinite_or_overflowing_numbers_use_defaults(self):
        for key in ("font_size", "ai_steps", "ai_cfg", "duration_val"):
            for value in (10**1000, -(10**1000), float("nan"), float("inf"), "-Infinity"):
                with self.subTest(key=key, value=value):
                    self.assertEqual(normalize_config({key: value})[key], DEFAULT_CONFIG[key])

    def test_valid_json_with_malformed_values_loads_and_preserves_other_settings(self):
        temp_dir = scratch_directory("desktop-logic-")
        path = Path(temp_dir) / "settings.json"
        path.write_text(
            json.dumps(
                {
                    "theme": [],
                    "preset_display_mode": {},
                    "clone_lang": None,
                    "design_lang": ["Polish"],
                    "auto_lang": 123,
                    "ai_steps": 10**1000,
                    "ai_cfg": "NaN",
                    "language": "pl",
                    "hide_console": False,
                }
            ),
            encoding="utf-8",
        )
        result = load_config(path)
        for key in (
            "theme",
            "preset_display_mode",
            "clone_lang",
            "design_lang",
            "auto_lang",
            "ai_steps",
            "ai_cfg",
        ):
            self.assertEqual(result[key], DEFAULT_CONFIG[key])
        self.assertEqual(result["language"], "pl")
        self.assertFalse(result["hide_console"])

    def test_broken_config_falls_back_to_defaults(self):
        temp_dir = scratch_directory("desktop-logic-")
        path = Path(temp_dir) / "settings.json"
        for payload in ("not json", "[1, 2]", "null", "123"):
            with self.subTest(payload=payload):
                path.write_text(payload, encoding="utf-8")
                with self.assertLogs("omnisonic.config", level="WARNING"):
                    self.assertEqual(load_config(path), DEFAULT_CONFIG)

    def test_utf8_settings_with_or_without_bom_preserve_user_values(self):
        path = scratch_directory("config-encoding-") / "settings.json"
        settings = {
            "language": "pl",
            "theme": "dark",
            "ai_steps": 48,
            "clone_instruct": "Żółty głos — próba",
        }
        for encoding in ("utf-8", "utf-8-sig"):
            with self.subTest(encoding=encoding):
                path.write_text(json.dumps(settings, ensure_ascii=False), encoding=encoding)
                original = path.read_bytes()
                loaded = load_config(path)
                for key, value in settings.items():
                    self.assertEqual(loaded[key], value)
                self.assertEqual(path.read_bytes(), original)

    def test_shortcut_config_is_normalized_and_unknown_actions_are_removed(self):
        result = normalize_config(
            {
                "shortcut_bindings": {
                    "generate": "control + shift + g",
                    "save_result": "not-a-shortcut",
                    "unknown": "Ctrl+U",
                },
                "shortcut_enabled": {"generate": False, "save_result": "no"},
            }
        )
        self.assertEqual(result["shortcut_bindings"]["generate"], "Ctrl+Shift+G")
        self.assertEqual(result["shortcut_bindings"]["save_result"], "Ctrl+S")
        self.assertNotIn("unknown", result["shortcut_bindings"])
        self.assertFalse(result["shortcut_enabled"]["generate"])
        self.assertTrue(result["shortcut_enabled"]["save_result"])

    def test_default_shortcut_config_is_not_shared_between_loads(self):
        temp_dir = scratch_directory("desktop-logic-")
        missing_path = Path(temp_dir) / "missing.json"
        first = load_config(missing_path)
        second = load_config(missing_path)
        first["shortcut_bindings"]["generate"] = "Ctrl+Alt+G"
        self.assertEqual(second["shortcut_bindings"]["generate"], "Ctrl+G")
        self.assertEqual(DEFAULT_CONFIG["shortcut_bindings"]["generate"], "Ctrl+G")


class ValidationTests(unittest.TestCase):
    def test_windows_superscript_device_names_are_rejected(self):
        for prefix in ("COM", "LPT"):
            for digit in ("\u00b9", "\u00b2", "\u00b3"):
                for suffix in ("", ".pt", ".extra.wav"):
                    name = prefix.lower() + digit + suffix
                    with self.subTest(name=name):
                        with self.assertRaises(FilenameValidationError) as caught:
                            validate_filename_component(name)
                        self.assertEqual(caught.exception.message_key, "filename_reserved")
        for name in ("COM0", "COM10", "COM\u2074", "COM\u00b9_voice", "LPT\u00b2 recording"):
            with self.subTest(valid_name=name):
                self.assertEqual(validate_filename_component(name), name)

    def test_preset_name_gets_one_extension(self):
        self.assertEqual(preset_filename("My voice.pt"), "My voice.pt")

    def test_rejects_traversal_and_reserved_names(self):
        for value in ("../voice", "voice/name", "CON", "bad?.wav"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate_filename_component(value)

    def test_safe_child_path_cannot_escape(self):
        temp_dir = scratch_directory("desktop-logic-")
        root = Path(temp_dir)
        self.assertEqual(safe_child_path(root, "voice.pt"), root.resolve() / "voice.pt")
        with self.assertRaises(ValueError):
            safe_child_path(root, "../outside.pt")


class OperationTests(unittest.TestCase):
    def test_success_result_is_preserved(self):
        state = execute_worker(OperationState("success"), lambda operation: 42)
        self.assertTrue(state.succeeded)
        self.assertEqual(state.result, 42)

    def test_worker_error_is_preserved(self):
        def fail(_operation):
            raise RuntimeError("boom")

        with self.assertLogs("omnisonic.operations", level="ERROR"):
            state = execute_worker(OperationState("failure"), fail)
        self.assertFalse(state.succeeded)
        self.assertIsInstance(state.error, RuntimeError)

    def test_cancelled_worker_cannot_report_success(self):
        state = OperationState("cancel")

        def cancel(operation):
            operation.request_cancel()
            return "stale result"

        execute_worker(state, cancel)
        self.assertFalse(state.succeeded)
        self.assertTrue(state.cancel_flag)


class _FakeTensor:
    def __init__(self, device):
        self.device = SimpleNamespace(type=device.split(":", 1)[0])
        self.is_cuda = self.device.type == "cuda"

    def __matmul__(self, other):
        return _FakeTensor(self.device.type)

    def all(self):
        return self

    def item(self):
        return True


class _FakeDeviceApi:
    def __init__(self, available, name):
        self._available = available
        self._name = name
        self.synchronized = False
        self.cache_emptied = False

    def is_available(self):
        return self._available

    def get_device_name(self, index):
        return self._name

    def synchronize(self, device=None):
        self.synchronized = True

    def empty_cache(self):
        self.cache_emptied = True


class _FakeTorch:
    __version__ = "2.test"
    float16 = "float16"
    float32 = "float32"

    def __init__(self, *, cuda=None, hip=None, xpu=False):
        self.version = SimpleNamespace(cuda=cuda, hip=hip, xpu="oneAPI" if xpu else None)
        self.cuda = _FakeDeviceApi(cuda is not None or hip is not None, "Test CUDA/HIP GPU")
        self.xpu = _FakeDeviceApi(xpu, "Test Intel Arc")

    @staticmethod
    def randn(shape, device, dtype):
        return _FakeTensor(device)

    @staticmethod
    def isfinite(tensor):
        return tensor


class AcceleratorTests(unittest.TestCase):
    def test_copyable_diagnostics_include_model_loading_package_versions(self):
        with patch(
            "omnisonic.accelerator.importlib.metadata.version",
            side_effect=lambda name: name + "-test",
        ):
            report = format_diagnostics("test-app", _FakeTorch())
        for name in ("transformers", "huggingface-hub", "safetensors", "tokenizers"):
            with self.subTest(name=name):
                self.assertIn(f"{name}: {name}-test", report)

    def test_cuda_and_rocm_share_cuda_device_api_but_keep_distinct_backends(self):
        cuda = detect_accelerator(_FakeTorch(cuda="13.0"))
        rocm = detect_accelerator(_FakeTorch(hip="7.2.1"))
        self.assertEqual((cuda.backend, cuda.device), ("cuda", "cuda:0"))
        self.assertEqual((rocm.backend, rocm.device), ("rocm", "cuda:0"))

    def test_xpu_and_cpu_have_native_device_names(self):
        xpu = detect_accelerator(_FakeTorch(xpu=True))
        cpu = detect_accelerator(_FakeTorch())
        self.assertEqual((xpu.backend, xpu.device), ("xpu", "xpu:0"))
        self.assertEqual((cpu.backend, cpu.device), ("cpu", "cpu"))

    def test_each_runtime_executes_and_synchronizes_its_smoke_test(self):
        cuda_torch = _FakeTorch(cuda="13.0")
        rocm_torch = _FakeTorch(hip="7.2.1")
        xpu_torch = _FakeTorch(xpu=True)
        self.assertEqual(validate_accelerator("cuda", cuda_torch).backend, "cuda")
        self.assertEqual(validate_accelerator("rocm", rocm_torch).backend, "rocm")
        self.assertEqual(validate_accelerator("xpu", xpu_torch).backend, "xpu")
        self.assertEqual(validate_accelerator("cpu", _FakeTorch()).backend, "cpu")
        self.assertTrue(cuda_torch.cuda.synchronized)
        self.assertTrue(rocm_torch.cuda.synchronized)
        self.assertTrue(xpu_torch.xpu.synchronized)

    def test_runtime_build_mismatch_is_rejected(self):
        with self.assertRaisesRegex(RuntimeError, "not a valid AMD ROCm"):
            validate_accelerator("rocm", _FakeTorch(cuda="13.0"))

    def test_xpu_build_without_intel_gpu_is_not_a_cpu_build(self):
        runtime = _FakeTorch()
        runtime.__version__ = "2.11.0+xpu"
        with self.assertRaisesRegex(RuntimeError, "not CPU-only"):
            validate_accelerator("cpu", runtime)

    def test_selected_rocm_device_is_not_inferred_from_the_windows_order(self):
        torch = _FakeTorch(hip="7.2.1")
        torch.cuda.device_count = lambda: 2
        torch.cuda.get_device_name = ["Radeon RX 7900 XTX", "Radeon RX 9060 XT"].__getitem__
        with patch.object(torch.cuda, "synchronize") as synchronize:
            result = validate_accelerator(
                "rocm", torch, choose_device=True, name="AMD Radeon(TM) RX 9060 XT"
            )
        self.assertEqual((result.device, result.name), ("cuda:1", "Radeon RX 9060 XT"))
        synchronize.assert_called_once_with("cuda:1")
        with patch.dict("os.environ", {"OMNISONIC_ACTIVE_DEVICE": "cuda:1"}):
            self.assertIn("Device name: Radeon RX 9060 XT", format_diagnostics("test", torch))

    def test_duplicate_or_changed_devices_require_explicit_runtime_choice(self):
        torch = _FakeTorch(cuda="12.8")
        torch.cuda.device_count = lambda: 2
        torch.cuda.get_device_name = lambda _: "NVIDIA GeForce RTX 5070"
        with self.assertRaises(DeviceChoiceRequired) as ambiguous:
            validate_accelerator("cuda", torch, choose_device=True, name="NVIDIA GeForce RTX 5070")
        self.assertEqual(
            [item["device"] for item in ambiguous.exception.devices], ["cuda:0", "cuda:1"]
        )
        with self.assertRaises(DeviceChoiceRequired):
            validate_accelerator(
                "cuda", torch, choose_device=True, device="cuda:1", name="Different GPU"
            )
        self.assertEqual(
            validate_accelerator(
                "cuda", torch, choose_device=True, device="cuda:1", name="NVIDIA GeForce RTX 5070"
            ).device,
            "cuda:1",
        )

    def test_unavailable_gpu_is_distinct_from_the_wrong_installed_build(self):
        torch = _FakeTorch(xpu=True)
        torch.xpu._available = False
        with self.assertRaises(AcceleratorUnavailable):
            validate_accelerator("xpu", torch, choose_device=True)
        with self.assertRaises(AcceleratorUnavailable):
            detect_accelerator(torch, "xpu:1")
        with self.assertRaises(RuntimeError) as wrong_build:
            validate_accelerator("rocm", torch, choose_device=True)
        self.assertNotIsInstance(wrong_build.exception, AcceleratorUnavailable)

    def test_driver_error_reading_one_device_does_not_hide_the_chosen_one(self):
        torch = _FakeTorch(cuda="12.8")
        torch.cuda.device_count = lambda: 2

        def faulty_first(index):
            if index == 0:
                raise RuntimeError("Driver could not read device zero")
            return "Working GPU"

        torch.cuda.get_device_name = faulty_first
        info = validate_accelerator("cuda", torch, choose_device=True, name="Working GPU")
        self.assertEqual(info.device, "cuda:1")
        with self.assertRaises(DeviceChoiceRequired) as choice:
            validate_accelerator("cuda", torch, choose_device=True, name="Unavailable GPU")
        self.assertEqual(choice.exception.devices, [{"device": "cuda:1", "name": "Working GPU"}])

    def test_failed_compute_suggests_only_other_visible_devices(self):
        torch = _FakeTorch(hip="7.2.1")
        torch.cuda.device_count = lambda: 2
        torch.cuda.get_device_name = ["First Radeon", "Second Radeon"].__getitem__
        with patch.object(torch, "randn", side_effect=RuntimeError("Could not run a GPU kernel")):
            with self.assertRaises(AcceleratorUnavailable) as failure:
                validate_accelerator("rocm", torch, choose_device=True, name="First Radeon")
        self.assertEqual(failure.exception.failed_device, "cuda:0")
        self.assertEqual(
            failure.exception.alternatives, [{"device": "cuda:1", "name": "Second Radeon"}]
        )


class ShortcutTests(unittest.TestCase):
    def test_shortcuts_are_canonicalized(self):
        self.assertEqual(normalize_shortcut("control + shift + g"), "Ctrl+Shift+G")
        self.assertEqual(normalize_shortcut("alt+f12"), "Alt+F12")
        self.assertEqual(normalize_shortcut("Ctrl + page down"), "Ctrl+PageDown")

    def test_plain_letters_and_unsupported_keys_are_rejected(self):
        for shortcut in ("G", "Shift+G", "Ctrl++G", "Ctrl+VolumeUp"):
            with self.subTest(shortcut=shortcut), self.assertRaises(ValueError):
                normalize_shortcut(shortcut)

    def test_conflicts_only_include_enabled_shortcuts(self):
        bindings = {definition.key: definition.default for definition in SHORTCUT_DEFINITIONS}
        enabled = {definition.key: True for definition in SHORTCUT_DEFINITIONS}
        bindings["save_result"] = bindings["generate"]
        self.assertEqual(
            find_shortcut_conflicts(bindings, enabled),
            [("generate", "save_result", "Ctrl+G")],
        )
        enabled["save_result"] = False
        self.assertEqual(find_shortcut_conflicts(bindings, enabled), [])


class LocaleTests(unittest.TestCase):
    @staticmethod
    def _load_project_locales():
        root = Path(__file__).resolve().parents[1]
        return root, load_locales((root / "langs",))

    def test_utf8_locales_with_or_without_bom_remain_available(self):
        directory = scratch_directory("locale-encoding-")
        for encoding in ("utf-8", "utf-8-sig"):
            with self.subTest(encoding=encoding):
                for code, value in (("en", "English test title"), ("pl", "Polska próba żółci")):
                    (directory / f"{code}.lng").write_text(
                        json.dumps({"title": value}, ensure_ascii=False), encoding=encoding
                    )
                locales = load_locales((directory,))
                self.assertEqual(locales["en"]["title"], "English test title")
                self.assertEqual(locales["pl"]["title"], "Polska próba żółci")

    def test_project_locales_are_valid_and_complete(self):
        _root, locales = self._load_project_locales()
        self.assertIn("en", locales)
        self.assertIn("pl", locales)
        self.assertEqual(missing_keys(locales)["pl"], set())
        self.assertEqual(translate(locales, "pl", "title"), "OmniSonic")
        self.assertEqual(translate(locales, "pl", "menu_help_tags"), "Lista znaczników głosu")
        self.assertEqual(translate(locales, "en", "menu_help_tags"), "Voice tag list")
        for definition in SHORTCUT_DEFINITIONS:
            with self.subTest(shortcut=definition.key):
                self.assertIn(definition.label_key, locales["en"])
                self.assertIn(definition.label_key, locales["pl"])

    def test_locale_placeholders_and_unicode_are_consistent(self):
        _root, locales = self._load_project_locales()
        formatter = string.Formatter()

        def placeholders(value):
            return {
                field_name
                for _literal, field_name, _format_spec, _conversion in formatter.parse(value)
                if field_name
            }

        for key, english in locales["en"].items():
            with self.subTest(key=key):
                self.assertEqual(placeholders(locales["pl"][key]), placeholders(english))
                self.assertNotIn("\ufffd", locales["pl"][key])

    def test_every_literal_ui_translation_key_exists(self):
        root, locales = self._load_project_locales()
        tree = ast.parse((root / "omnisonic" / "app.py").read_text(encoding="utf-8"))
        used_keys = set()

        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            function_name = getattr(node.func, "attr", getattr(node.func, "id", None))
            if function_name == "_" and node.args and isinstance(node.args[0], ast.Constant):
                used_keys.add(node.args[0].value)
            elif function_name == "translate" and len(node.args) >= 3:
                if isinstance(node.args[2], ast.Constant):
                    used_keys.add(node.args[2].value)
            elif function_name == "RunOperation" and len(node.args) >= 2:
                for argument in node.args[:2]:
                    if isinstance(argument, ast.Constant):
                        used_keys.add(argument.value)

        categories = {}
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(
                isinstance(target, ast.Name) and target.id == "_CATEGORIES"
                for target in node.targets
            ):
                categories = ast.literal_eval(node.value)
                break

        used_keys.update(f"cat_{category}" for category in categories)
        used_keys.update(f"val_{value}" for values in categories.values() for value in values)
        self.assertEqual(used_keys - set(locales["en"]), set())


class DesktopSourceTests(unittest.TestCase):
    @staticmethod
    def _app_tree():
        root = Path(__file__).resolve().parents[1]
        source = (root / "omnisonic" / "app.py").read_text(encoding="utf-8")
        return source, ast.parse(source)

    def test_reference_audio_picker_exposes_supported_formats(self):
        _source, tree = self._app_tree()
        wildcard = None
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(
                isinstance(target, ast.Name) and target.id == "_AUDIO_FILE_WILDCARD"
                for target in node.targets
            ):
                wildcard = ast.literal_eval(node.value).lower()
                break
        self.assertIsNotNone(wildcard)
        for extension in ("*.wav", "*.flac", "*.ogg", "*.opus", "*.mp3", "*.aiff", "*.caf"):
            with self.subTest(extension=extension):
                self.assertIn(extension, wildcard)

    def test_clone_tab_binds_its_own_selected_preset_delete_handler(self):
        _source, tree = self._app_tree()
        frame = next(
            node
            for node in tree.body
            if isinstance(node, ast.ClassDef) and node.name == "OmniVoiceFrame"
        )
        clone_setup = next(
            node
            for node in frame.body
            if isinstance(node, ast.FunctionDef) and node.name == "SetupCloneTab"
        )
        called_handlers = {
            argument.attr
            for node in ast.walk(clone_setup)
            if isinstance(node, ast.Call)
            for argument in node.args
            if isinstance(argument, ast.Attribute)
        }
        self.assertNotIn("OnDelPreset", called_handlers)
        self.assertNotIn("OnDelAllPresets", called_handlers)
        self.assertNotIn("OnPresetManagerKeyDown", called_handlers)
        self.assertIn("OnClonePresetKeyDown", called_handlers)
        self.assertIn("OnSavePresetPrompt", called_handlers)

    def test_gui_forwards_every_generation_config_field(self):
        _source, tree = self._app_tree()
        frame = next(
            node
            for node in tree.body
            if isinstance(node, ast.ClassDef) and node.name == "OmniVoiceFrame"
        )
        get_config = next(
            node
            for node in frame.body
            if isinstance(node, ast.FunctionDef) and node.name == "GetGenConfig"
        )
        constructor = next(
            node
            for node in ast.walk(get_config)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "OmniVoiceGenerationConfig"
        )
        self.assertEqual(
            {keyword.arg for keyword in constructor.keywords},
            {
                "num_step",
                "guidance_scale",
                "t_shift",
                "layer_penalty_factor",
                "position_temperature",
                "class_temperature",
                "denoise",
                "preprocess_prompt",
                "postprocess_output",
                "audio_chunk_duration",
                "audio_chunk_threshold",
                "pad_duration",
                "fade_duration",
            },
        )

    def test_settings_dialog_has_standard_keyboard_buttons(self):
        source, tree = self._app_tree()
        settings = next(
            node
            for node in tree.body
            if isinstance(node, ast.ClassDef) and node.name == "SettingsDialog"
        )
        init_ui = next(
            node
            for node in settings.body
            if isinstance(node, ast.FunctionDef) and node.name == "InitUI"
        )
        button_ids = {
            ast.unparse(call.args[1])
            for call in ast.walk(init_ui)
            if isinstance(call, ast.Call)
            and isinstance(call.func, ast.Attribute)
            and call.func.attr == "Button"
            and len(call.args) >= 2
        }
        self.assertIn("wx.ID_OK", button_ids)
        self.assertIn("wx.ID_CANCEL", button_ids)
        self.assertIn("self.btn_ok.SetDefault()", source)
        self.assertIn("self.SetEscapeId(wx.ID_CANCEL)", source)

    def test_audio_saving_uses_configured_directories(self):
        _source, tree = self._app_tree()
        frame = next(
            node
            for node in tree.body
            if isinstance(node, ast.ClassDef) and node.name == "OmniVoiceFrame"
        )
        save_audio = next(
            node
            for node in frame.body
            if isinstance(node, ast.FunctionDef) and node.name == "PerformSaveAudio"
        )
        constants = {
            node.value
            for node in ast.walk(save_audio)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
        }
        self.assertIn("generated_audio_directory", constants)
        self.assertIn("recorded_audio_directory", constants)

    def test_model_loading_uses_backend_neutral_accelerator_and_sdpa(self):
        source, tree = self._app_tree()
        self.assertNotIn("get_best_device()", source)
        frame = next(
            node
            for node in tree.body
            if isinstance(node, ast.ClassDef) and node.name == "OmniVoiceFrame"
        )
        load_model = next(
            node
            for node in frame.body
            if isinstance(node, ast.FunctionDef) and node.name == "_LoadModelWorker"
        )
        function_source = ast.unparse(load_model)
        self.assertIn("accelerator_info.device", function_source)
        self.assertIn("'attn_implementation': 'sdpa'", function_source)
        self.assertIn("'asr_device': device", function_source)

    def test_bundled_inference_entry_points_use_portable_dtype_and_sdpa(self):
        root = Path(__file__).resolve().parents[1]
        for relative_path in ("cli/demo.py", "cli/infer.py", "cli/infer_batch.py"):
            with self.subTest(relative_path=relative_path):
                tree = ast.parse((root / "omnivoice" / relative_path).read_text(encoding="utf-8"))
                model_loads = [
                    node
                    for node in ast.walk(tree)
                    if isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "from_pretrained"
                    and any(keyword.arg == "device_map" for keyword in node.keywords)
                ]
                self.assertTrue(model_loads)
                keywords = {keyword.arg: keyword.value for keyword in model_loads[0].keywords}
                self.assertIsInstance(keywords["dtype"], ast.Call)
                self.assertEqual(ast.unparse(keywords["dtype"].func), "get_preferred_dtype")
                self.assertEqual(ast.literal_eval(keywords["attn_implementation"]), "sdpa")

    def test_installer_backend_matrix_is_complete_and_detached_from_pyproject(self):
        root = Path(__file__).resolve().parents[1]
        matrix = json.loads((root / "installer_backends.json").read_text(encoding="utf-8"))
        self.assertEqual(set(matrix["profiles"]), {"cuda", "cuda_legacy", "rocm", "xpu", "cpu"})
        metadata = (root / "pyproject.toml").read_text(encoding="utf-8")
        self.assertNotIn("[tool.uv.sources]", metadata)
        self.assertNotIn("download.pytorch.org/whl/cu", metadata)
        requirements = (root / "requirements-desktop.txt").read_text(encoding="utf-8")
        dependency_lines = [
            line.strip().lower()
            for line in requirements.splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        ]
        self.assertFalse(any(line.startswith("torch") for line in dependency_lines))
        self.assertEqual(matrix["profiles"]["rocm"]["python_min"], "3.12")
        self.assertEqual(
            matrix["profiles"]["xpu"]["index_url"], "https://download.pytorch.org/whl/xpu"
        )

    def test_settings_exposes_copyable_accelerator_diagnostics(self):
        source, _tree = self._app_tree()
        self.assertIn("format_diagnostics(__version__, torch)", source)
        self.assertIn("def OnCopyDiagnostics", source)
        self.assertIn("wx.TheClipboard.SetData", source)

    def test_gui_exposes_every_engine_generation_config_field(self):
        root = Path(__file__).resolve().parents[1]
        engine = ast.parse((root / "omnivoice/models/omnivoice.py").read_text(encoding="utf-8"))
        config_class = next(
            node
            for node in engine.body
            if isinstance(node, ast.ClassDef) and node.name == "OmniVoiceGenerationConfig"
        )
        fields = {node.target.id for node in config_class.body if isinstance(node, ast.AnnAssign)}
        _, app = self._app_tree()
        method = next(
            node
            for node in ast.walk(app)
            if isinstance(node, ast.FunctionDef) and node.name == "GetGenConfig"
        )
        constructor = next(node for node in ast.walk(method) if isinstance(node, ast.Return)).value
        self.assertEqual(fields, {keyword.arg for keyword in constructor.keywords})

    def test_settings_cancel_checks_for_unsaved_changes(self):
        _source, tree = self._app_tree()
        settings = next(
            node
            for node in tree.body
            if isinstance(node, ast.ClassDef) and node.name == "SettingsDialog"
        )
        handle_cancel = next(
            node
            for node in settings.body
            if isinstance(node, ast.FunctionDef) and node.name == "HandleCancel"
        )
        cancel_source = ast.unparse(handle_cancel)
        self.assertIn("self._has_unsaved_changes()", cancel_source)
        self.assertIn("self._restore_parent_ai_state()", cancel_source)
        self.assertIn("self._('discard_settings_confirm')", cancel_source)


if __name__ == "__main__":
    unittest.main()
