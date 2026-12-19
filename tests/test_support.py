"""Support report privacy, compatibility and validation without external delivery."""

import base64
import io
import json
import unittest
from pathlib import Path
from unittest.mock import Mock
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit
from zipfile import ZipFile

from omnisonic import __version__, support
from omnisonic.config import normalize_config
from tests.materials import scratch_directory


class SupportTests(unittest.TestCase):
    def test_new_feedback_shortcut_does_not_replace_an_existing_assignment(self):
        config = normalize_config(
            {"shortcut_bindings": {"generate": "Ctrl+F2"}, "shortcut_enabled": {}}
        )
        self.assertEqual(config["shortcut_bindings"]["generate"], "Ctrl+F2")
        self.assertTrue(config["shortcut_enabled"]["generate"])
        self.assertFalse(config["shortcut_enabled"]["report_issue"])
        self.assertTrue(normalize_config({})["shortcut_enabled"]["report_issue"])

    def report(self, **overrides):
        fields = dict(
            topic="bug",
            subject="Błąd & przykład",
            message="Opis \n &?subject=nie",
            email="user@example.invalid",
            language="pl",
        )
        return support.prepare_report(**(fields | overrides))

    def test_seeded_mail_is_an_omnisonic_draft_not_a_network_request(self):
        delivery = support.load_delivery(scratch_directory("support-mail-") / "missing.json")
        self.assertEqual(delivery, support.Delivery())
        report = self.report(attachments=[("session.log", "reviewed diagnostic")])
        uri, complete = support.mail_url(delivery, report, "Attach manually", "Paste")
        self.assertTrue(complete)
        url = urlsplit(uri)
        self.assertEqual((url.scheme, url.path), ("mailto", support.AUTHOR_EMAIL))
        query = parse_qs(url.query)
        self.assertEqual(query["subject"], [f"[OmniSonic {__version__}] Błąd & przykład"])
        self.assertIn(report.message, query["body"][0])
        self.assertIn("Attach manually", query["body"][0])
        self.assertNotIn("reviewed diagnostic", query["body"][0])
        self.assertEqual(set(query), {"subject", "body"})

    def test_overlong_mail_uses_a_bounded_draft_without_destroying_report(self):
        report = self.report(subject="💡" * 160, message="czynność " * 400)
        uri, complete = support.mail_url(support.Delivery(), report, "", "Paste the report")
        self.assertFalse(complete)
        self.assertLessEqual(len(uri), support.MAX_MAIL_URI)
        self.assertIn("Paste the report", parse_qs(urlsplit(uri).query)["body"][0])
        self.assertIn(report.message, report.text())

    def test_issue_draft_contains_only_public_fields(self):
        report = self.report(
            attachments=[
                ("diagnostics.txt", "private diagnostics"),
                ("desktop-startup.log", "private startup"),
                ("session.log", "private session"),
            ],
        )
        draft = support.issue_draft(report)
        url = urlsplit(draft.url)
        self.assertEqual((url.scheme, url.netloc), ("https", "github.com"))
        self.assertEqual(url.path, "/Pates2004/omnisonic/issues/new")
        self.assertFalse(url.fragment)
        self.assertTrue(draft.prefilled)
        self.assertEqual(draft.title, report.subject)
        self.assertIn(f"OmniSonic: {__version__}", draft.body)
        self.assertIn("Type: bug\nLanguage: pl\n", draft.body)
        self.assertTrue(draft.body.endswith(report.message))
        self.assertEqual(
            parse_qs(url.query),
            {
                "template": [support.ISSUE_TEMPLATE],
                "title": [draft.title],
                support.ISSUE_REPORT_FIELD: [draft.body],
            },
        )
        private_values = [value for attachment in report.attachments for value in attachment]
        for value in (report.email, report.created_utc, *private_values):
            self.assertNotIn(value, draft.body)
        template = Path(__file__).resolve().parents[1] / ".github" / "ISSUE_TEMPLATE"
        source = (template / support.ISSUE_TEMPLATE).read_text(encoding="utf-8")
        self.assertIn(f"    id: {support.ISSUE_REPORT_FIELD}\n", source)

    def test_oversize_urls_keep_original_text_available_for_manual_copy(self):
        for title, title_fits in [("Issue", True), ("💡" * support.MAX_SUBJECT, False)]:
            with self.subTest(title_fits=title_fits):
                report = self.report(subject=title, message="ą" * support.MAX_MESSAGE)
                draft = support.issue_draft(report)
                self.assertFalse(draft.prefilled)
                self.assertLessEqual(len(draft.url), support.MAX_ISSUE_URL)
                self.assertEqual(draft.title, report.subject)
                self.assertTrue(draft.body.endswith(report.message))
                expected = {"template": [support.ISSUE_TEMPLATE]}
                if title_fits:
                    expected["title"] = [title]
                self.assertEqual(parse_qs(urlsplit(draft.url).query), expected)

    def test_optional_email_validation_and_message_validation(self):
        self.assertEqual(self.report(email="").email, "")
        for kwargs, key in [
            ({"topic": "unrecognized"}, "support_topic_required"),
            ({"topic": "other", "subject": " "}, "support_subject_required"),
            ({"message": " "}, "support_message_required"),
            ({"subject": "forged\r\nheader"}, "support_subject_required"),
            ({"email": "reporter@example.invalid\r\nBCC: someone"}, "support_email_invalid"),
        ]:
            with self.subTest(kwargs=kwargs), self.assertRaisesRegex(support.SupportError, key):
                self.report(**kwargs)

    def test_payload_contains_only_reviewed_data_and_same_zip_bytes(self):
        self.assertEqual(self.report().payload()["attachments"], [])
        report = self.report(
            attachments=[
                ("diagnostics.txt", "driver"),
                ("desktop-startup.log", "startup"),
                ("session.log", "session"),
            ]
        )
        payload = report.payload()
        self.assertEqual(payload["app_name"], "OmniSonic")
        self.assertTrue(payload["include_error_log"] and payload["include_program_log"])
        (attachment,) = payload["attachments"]
        with ZipFile(io.BytesIO(base64.b64decode(attachment["content_base64"]))) as zipped:
            self.assertEqual(
                [(name, zipped.read(name).decode()) for name in zipped.namelist()],
                list(report.attachments),
            )
        with ZipFile(io.BytesIO(report.archive(include_report=True))) as saved:
            self.assertEqual(saved.read("report.txt").decode(), report.text())
        with self.assertRaisesRegex(support.SupportError, "support_log_unavailable"):
            self.report(attachments=[("config/settings.json", "private")])

    def test_only_recent_fixed_startup_log_can_be_read(self):
        root = scratch_directory("support-log-")
        with self.assertRaisesRegex(support.SupportError, "support_log_unavailable"):
            support.read_startup_log(root)
        log_path = root / support.STARTUP_LOG
        log_path.parent.mkdir(parents=True)
        log_path.write_bytes(b"head" + b"x" * support.MAX_LOG_BYTES + b"recent")
        result = support.read_startup_log(root)
        self.assertEqual(len(result), support.MAX_LOG_BYTES)
        self.assertTrue(result.endswith("recent"))
        self.assertNotIn("head", result)

    def test_endpoint_config_is_local_bounded_and_https_only(self):
        path = scratch_directory("support-config-") / "support.json"
        for endpoint in (
            "http://example.invalid/report",
            "https://user:password@example.invalid/report",
            "https://example.invalid/report?key=private",
            "https://example.invalid:22/report",
            "https://example.invalid/ab\\cd",
        ):
            with self.subTest(endpoint=endpoint):
                path.write_text(json.dumps({"endpoint_url": endpoint}), encoding="utf-8")
                with self.assertRaisesRegex(support.SupportError, "support_config_error"):
                    support.load_delivery(path)
        path.write_text(
            json.dumps({"endpoint_url": "https://example.invalid/report"}), encoding="utf-8"
        )
        self.assertEqual(support.load_delivery(path).recipient, "example.invalid")

    def test_direct_delivery_uses_one_post_requires_ack_and_rejects_redirects(self):
        opener = Mock()
        opener.open.return_value = io.BytesIO(b'{"ok":true}')
        delivery = support.Delivery(endpoint="https://example.invalid/report")
        report = self.report()
        support.send_report(delivery, report, opener=opener)
        request = opener.open.call_args.args[0]
        self.assertEqual((request.full_url, request.get_method()), (delivery.endpoint, "POST"))
        self.assertEqual(json.loads(request.data), report.payload())
        self.assertEqual(opener.open.call_args.kwargs["timeout"], 15)
        self.assertIsNone(
            support._NoRedirect().redirect_request(
                request, None, 307, "Redirect", {}, "https://other.invalid/"
            )
        )
        for response, key in [
            (io.BytesIO(b'{"ok":false}'), "support_no_ack"),
            (io.BytesIO(b"X" * 8193), "support_no_ack"),
            (URLError("offline"), "support_network_error"),
            (
                HTTPError(delivery.endpoint, 503, "not available", {}, io.BytesIO()),
                "support_http_error",
            ),
        ]:
            opener.reset_mock(return_value=True, side_effect=True)
            if isinstance(response, Exception):
                opener.open.side_effect = response
            else:
                opener.open.return_value = response
            with self.subTest(key=key), self.assertRaisesRegex(support.SupportError, key):
                support.send_report(delivery, report, opener=opener)
            self.assertEqual(opener.open.call_count, 1)


if __name__ == "__main__":
    unittest.main()
