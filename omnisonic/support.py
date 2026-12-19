"""Prepare, review and deliver user-authorized OmniSonic support reports."""

from __future__ import annotations

import base64
import io
import json
import os
import re
import stat
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zipfile import ZIP_DEFLATED, ZipFile

from . import __version__
from .validation import is_path_link


AUTHOR_EMAIL = "pates2klip@gmail.com"
SUPPORT_LINKS = {
    "PayPal": "https://paypal.me/shadowpates",
    "Patreon": "https://patreon.com/pates2004",
}
TOPICS = (
    "bug",
    "suggestion",
    "change",
    "critical_bug",
    "update_problem",
    "accessibility_problem",
    "translation_problem",
    "other",
)
MAX_MESSAGE = 4000
MAX_SUBJECT = 160
MAX_LOG_BYTES = 48 * 1024
MAX_MAIL_URI = 1900
MAX_ISSUE_URL = 1900
ISSUE_URL = "https://github.com/Pates2004/omnisonic/issues/new"
ISSUE_TEMPLATE = "omnisonic-desktop.yml"
ISSUE_REPORT_FIELD = "desktop-report"
STARTUP_LOG = Path("Workspace", "launcher-logs", "desktop-startup.log")
_EMAIL = re.compile(r"[A-Za-z0-9._+%-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+\Z")


class SupportError(Exception):
    def __init__(self, key, *, status=None):
        super().__init__(key)
        self.key = key
        self.status = status


@dataclass(frozen=True)
class Delivery:
    email: str = AUTHOR_EMAIL
    endpoint: str = ""

    @property
    def recipient(self):
        return urlsplit(self.endpoint).hostname if self.endpoint else self.email


def _validate_endpoint(endpoint):
    if not isinstance(endpoint, str) or not endpoint or len(endpoint) > 1024:
        raise ValueError("invalid endpoint")
    url = urlsplit(endpoint)
    if (
        url.scheme != "https"
        or not url.hostname
        or url.username is not None
        or url.password is not None
        or url.query
        or url.fragment
        or any(c.isspace() or ord(c) < 32 or c == "\\" for c in endpoint)
        or url.port not in (443, None)
    ):
        raise ValueError("HTTPS endpoint required")


def load_delivery(config_path):
    """Local opt-in for a relay. Do not fetch a mutable network configuration."""
    config_path = Path(config_path)
    if not os.path.lexists(config_path):
        return Delivery()
    try:
        if is_path_link(config_path):
            raise ValueError("linked configuration")
        with config_path.open("rb") as stream:
            raw = stream.read(4097)
        if len(raw) > 4096:
            raise ValueError("oversized configuration")
        data = json.loads(raw)
        email = data.get("support_email", AUTHOR_EMAIL)
        endpoint = data.get("endpoint_url", "")
        if not isinstance(email, str) or not _EMAIL.fullmatch(email) or len(email) > 180:
            raise ValueError("invalid e-mail")
        if not isinstance(endpoint, str):
            raise ValueError("invalid endpoint")
        if endpoint:
            _validate_endpoint(endpoint)
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        raise SupportError("support_config_error") from exc
    return Delivery(email, endpoint)


def _tail(text):
    return text.encode("utf-8", errors="replace")[-MAX_LOG_BYTES:].decode("utf-8", "replace")


def read_startup_log(program_dir):
    """Read only the fixed application log, not user-chosen paths or links."""
    root = Path(program_dir).resolve()
    path = root / STARTUP_LOG
    try:
        if any(is_path_link(root / Path(*STARTUP_LOG.parts[:i])) for i in range(1, 4)):
            raise OSError("linked log path")
        info = path.stat()
        if not stat.S_ISREG(info.st_mode):
            raise OSError("not an application log")
        with path.open("rb") as stream:
            stream.seek(max(0, info.st_size - MAX_LOG_BYTES))
            log = stream.read(MAX_LOG_BYTES).decode("utf-8", "replace")
    except OSError as exc:
        raise SupportError("support_log_unavailable") from exc
    if not log.strip():
        raise SupportError("support_log_unavailable")
    return log


@dataclass(frozen=True)
class Report:
    topic: str
    subject: str
    message: str
    email: str
    language: str
    attachments: tuple[tuple[str, str], ...] = ()
    created_utc: str = ""

    def text(self):
        parts = [
            f"[OmniSonic {__version__}] {self.subject}",
            f"Type: {self.topic}",
            f"Language: {self.language}",
            f"Contact: {self.email or '—'}",
            f"UTC: {self.created_utc}",
            "",
            self.message,
        ]
        return "\n".join(parts)

    def archive(self, *, include_report=False):
        stream = io.BytesIO()
        with ZipFile(stream, "w", ZIP_DEFLATED) as archive:
            if include_report:
                archive.writestr("report.txt", self.text())
            for name, value in self.attachments:
                archive.writestr(name, value)
        return stream.getvalue()

    def payload(self):
        files = {name for name, _ in self.attachments}
        attachments = []
        if files:
            attachments.append(
                {
                    "file_name": "omnisonic-logs.zip",
                    "content_type": "application/zip",
                    "content_base64": base64.b64encode(self.archive()).decode("ascii"),
                }
            )
        return {
            "app_name": "OmniSonic",
            "app_version": __version__,
            "language": self.language,
            "issue_type": self.topic,
            "sender_name": "OmniSonic user",
            "sender_email": self.email,
            "subject": self.subject,
            "message": self.message,
            "created_utc": self.created_utc,
            "include_error_log": "desktop-startup.log" in files,
            "include_program_log": "session.log" in files,
            "attachments": attachments,
        }


def prepare_report(topic, subject, message, email, language, attachments=()):
    subject, message, email = subject.strip(), message.strip(), email.strip()
    if topic not in TOPICS:
        raise SupportError("support_topic_required")
    if not subject or len(subject) > MAX_SUBJECT or any(ord(c) < 32 for c in subject):
        raise SupportError("support_subject_required")
    if not message or len(message) > MAX_MESSAGE:
        raise SupportError("support_message_required")
    if email and (len(email) > 180 or not _EMAIL.fullmatch(email)):
        raise SupportError("support_email_invalid")
    allowed = {"diagnostics.txt", "desktop-startup.log", "session.log"}
    files = []
    for name, text in attachments:
        if name not in allowed or any(existing == name for existing, _ in files):
            raise SupportError("support_log_unavailable")
        if text.strip():
            files.append((name, _tail(text)))
    return Report(
        topic,
        subject,
        message,
        email,
        language,
        tuple(files),
        datetime.now(timezone.utc).isoformat(),
    )


def mail_url(delivery, report, attachment_note, draft_note):
    """Return a bounded mail draft. A mail client never receives hidden attachments."""
    subject = f"[OmniSonic {__version__}] {report.subject}"
    body = report.text()
    if report.attachments:
        body += "\n\n" + attachment_note

    def make_url(body, subject=subject):
        query = urlencode({"subject": subject, "body": body}, quote_via=quote)
        return f"mailto:{quote(delivery.email, safe='@')}?{query}"

    uri = make_url(body)
    if len(uri) <= MAX_MAIL_URI:
        return uri, True
    # Do not silently truncate the user's text. The review dialog can copy it
    # in full; in this case open only the correctly addressed and titled draft.
    draft = make_url(draft_note)
    if len(draft) > MAX_MAIL_URI:
        draft = make_url(draft_note, f"[OmniSonic {__version__}]")
    return draft, False


@dataclass(frozen=True)
class IssueDraft:
    title: str
    body: str
    url: str
    prefilled: bool


def issue_draft(report):
    """Build a browser draft from public fields only, never from Report.text()."""
    body = (
        f"OmniSonic: {__version__}\n"
        f"Type: {report.topic}\n"
        f"Language: {report.language}\n\n"
        f"{report.message}"
    )

    def make_url(**fields):
        query = urlencode({"template": ISSUE_TEMPLATE, **fields}, quote_via=quote)
        return f"{ISSUE_URL}?{query}"

    url = make_url(title=report.subject, **{ISSUE_REPORT_FIELD: body})
    if len(url) <= MAX_ISSUE_URL:
        return IssueDraft(report.subject, body, url, prefilled=True)
    url = make_url(title=report.subject)
    if len(url) > MAX_ISSUE_URL:
        url = make_url()
    return IssueDraft(report.subject, body, url, prefilled=False)


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def send_report(delivery, report, *, opener=None):
    try:
        _validate_endpoint(delivery.endpoint)
    except ValueError as exc:
        raise SupportError("support_config_error") from exc
    request = Request(
        delivery.endpoint,
        data=json.dumps(report.payload(), ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "OmniSonic-support"},
        method="POST",
    )
    opener = opener or build_opener(_NoRedirect())
    try:
        with opener.open(request, timeout=15) as result:
            response = result.read(8193)
            if len(response) > 8192 or json.loads(response).get("ok") is not True:
                raise SupportError("support_no_ack")
    except HTTPError as exc:
        exc.close()
        raise SupportError("support_http_error", status=exc.code) from exc
    except (TimeoutError, URLError, OSError) as exc:
        raise SupportError("support_network_error") from exc
    except (ValueError, AttributeError) as exc:
        raise SupportError("support_no_ack") from exc
