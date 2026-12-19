"""Accessible contact, voluntary support and report dialogs."""

from __future__ import annotations

import os
import threading

import wx

from .config import APP_DATA_DIR, PROGRAM_DIR
from .help_dialogs import _restore_focus
from .support import (
    AUTHOR_EMAIL,
    MAX_MESSAGE,
    MAX_SUBJECT,
    SUPPORT_LINKS,
    TOPICS,
    Delivery,
    SupportError,
    issue_draft,
    load_delivery,
    mail_url,
    prepare_report,
    read_startup_log,
    send_report,
)
from .theme import apply_theme, theme_for_window


def _show(dialog):
    previous = wx.Window.FindFocus()
    try:
        return dialog.ShowModal()
    finally:
        dialog.Destroy()
        wx.CallAfter(_restore_focus, previous)


def _button(parent, label, handler, *, key=wx.ID_ANY):
    control = wx.Button(parent, key, label)
    control.SetName(label)
    control.Bind(wx.EVT_BUTTON, handler)
    return control


def _message(owner, translate, key, *, error=False, **values):
    wx.MessageBox(
        translate(key).format(**values),
        translate("error_title" if error else "support_contact"),
        wx.OK | (wx.ICON_ERROR if error else wx.ICON_INFORMATION),
        parent=owner,
    )


def _problem(owner, translate, exc):
    _message(owner, translate, exc.key, error=True, status=exc.status)


def _launch_target(target):
    if os.name == "nt":
        # Use the registered URL handler. wx's failure log can include the
        # entire mailto URL and therefore the private text of a report.
        os.startfile(target)
        return True
    with wx.LogNull():
        return wx.LaunchDefaultBrowser(target)


def _open_external(owner, translate, target):
    try:
        if _launch_target(target):
            return True
    except (OSError, RuntimeError):
        pass
    _message(owner, translate, "support_external_failed", error=True)
    return False


def _copy(owner, translate, value):
    if not wx.TheClipboard.Open():
        _message(owner, translate, "clipboard_failed", error=True)
        return False
    try:
        copied = wx.TheClipboard.SetData(wx.TextDataObject(value))
        if copied:
            wx.TheClipboard.Flush()
    finally:
        wx.TheClipboard.Close()
    if not copied:
        _message(owner, translate, "clipboard_failed", error=True)
    return copied


def show_supporters(owner, translate, font_size):
    dialog = _TextReview(
        owner,
        translate("supporters_title"),
        translate("supporters_text").format(email=AUTHOR_EMAIL),
        font_size,
    )
    for provider, key in (("PayPal", "support_paypal"), ("Patreon", "support_patreon")):
        dialog.add_button(
            translate(key),
            lambda event, provider=provider: support_author(dialog, translate, provider, font_size),
        )
    dialog.add_button(
        translate("btn_close"), lambda event: dialog.EndModal(wx.ID_CANCEL), key=wx.ID_CANCEL
    ).SetDefault()
    _show(dialog)


class _TextReview(wx.Dialog):
    def __init__(self, owner, title, text, font_size):
        super().__init__(
            owner, title=title, size=(710, 545), style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER
        )
        self.SetMinSize((500, 300))
        self.panel = wx.Panel(self)
        layout = wx.BoxSizer(wx.VERTICAL)
        self.text = wx.TextCtrl(self.panel, value=text, style=wx.TE_READONLY | wx.TE_MULTILINE)
        self.text.SetName(title)
        font = wx.Font(self.text.GetFont())
        font.SetPointSize(font_size)
        self.text.SetFont(font)
        layout.Add(self.text, 1, wx.EXPAND | wx.ALL, 10)
        self.actions = wx.BoxSizer(wx.HORIZONTAL)
        layout.Add(self.actions, 0, wx.ALL | wx.ALIGN_RIGHT, 10)
        self.panel.SetSizer(layout)
        outer = wx.BoxSizer(wx.VERTICAL)
        outer.Add(self.panel, 1, wx.EXPAND)
        self.SetSizer(outer)
        self.SetAffirmativeId(wx.ID_OK)
        self.SetEscapeId(wx.ID_CANCEL)
        self.CentreOnParent()
        self.Bind(wx.EVT_SHOW, self._focus_when_shown)
        apply_theme(self, theme_for_window(owner))

    def add_button(self, label, handler, *, key=wx.ID_ANY):
        control = _button(self.panel, label, handler, key=key)
        self.actions.Add(control, 0, wx.LEFT, 5)
        minimum = self.GetMinSize()
        self.SetMinSize((max(minimum.width, self.actions.GetMinSize().width + 40), minimum.height))
        apply_theme(control, theme_for_window(self))
        return control

    def _focus_when_shown(self, event):
        if event.IsShown():
            wx.CallAfter(self._focus_text)
        event.Skip()

    def _focus_text(self):
        if self and self.IsShownOnScreen():
            self.text.SetInsertionPoint(0)
            self.text.SetFocus()


def support_author(owner, translate, provider, font_size):
    target = SUPPORT_LINKS[provider]
    dialog = _TextReview(
        owner,
        translate("support_author"),
        translate("support_thanks").format(provider=provider),
        font_size,
    )
    dialog.add_button(
        translate("support_open_provider"), lambda event: dialog.EndModal(wx.ID_OK), key=wx.ID_OK
    ).SetDefault()
    dialog.add_button(
        translate("btn_cancel"), lambda event: dialog.EndModal(wx.ID_CANCEL), key=wx.ID_CANCEL
    )
    if _show(dialog) == wx.ID_OK:
        _open_external(owner, translate, target)


class ReportReviewDialog(_TextReview):
    def __init__(self, parent, translate, delivery, report, font_size):
        self._ = translate
        self.report = report
        self.delivery = delivery
        self.mail = (
            None
            if delivery.endpoint
            else mail_url(
                delivery,
                report,
                translate("support_mail_attachment"),
                translate("support_mail_paste"),
            )
        )
        report_text = report.text()
        self.clipboard_text = report_text
        if self.mail and report.attachments:
            self.clipboard_text += "\n\n" + translate("support_mail_attachment")
        # Show the exact text of every log that would leave the machine.
        preview = "\n\n".join(
            [translate("support_recipient").format(recipient=delivery.recipient), report_text]
            + [f"=== {name} ===\n{value}" for name, value in report.attachments]
        )
        if self.mail:
            preview += "\n\n" + translate("support_mail_manual")
            if not self.mail[1]:
                preview += "\n" + translate("support_mail_too_long")
        super().__init__(parent, translate("support_review"), preview, font_size)
        self.add_button(translate("support_copy"), self._copy)
        self.add_button(translate("support_export"), self._export)
        key = "support_open_mail" if self.mail else "support_send"
        self.add_button(translate(key), self._confirm, key=wx.ID_OK)
        self.add_button(
            translate("support_back"), lambda event: self.EndModal(wx.ID_CANCEL), key=wx.ID_CANCEL
        ).SetDefault()

    def _copy(self, event):
        if _copy(self, self._, self.clipboard_text):
            _message(self, self._, "support_copied")

    def _export(self, event):
        with wx.FileDialog(
            self,
            self._("support_export"),
            defaultFile="omnisonic-report.zip",
            wildcard=f"{self._('support_zip_type')} (*.zip)|*.zip",
            style=wx.FD_SAVE,
        ) as file_dialog:
            if file_dialog.ShowModal() != wx.ID_OK:
                return
            path = file_dialog.GetPath()
        try:
            archive = self.report.archive(include_report=True)
            with open(path, "xb") as stream:
                stream.write(archive)
        except OSError:
            _message(self, self._, "support_export_failed", error=True)
        else:
            _message(self, self._, "support_exported")

    def _confirm(self, event):
        if self.mail:
            if not self.mail[1] and not _copy(self, self._, self.clipboard_text):
                return
            # Opening a draft does not mean an e-mail has been sent.
            if not _open_external(self, self._, self.mail[0]):
                return
        self.EndModal(wx.ID_OK)


class IssueReviewDialog(_TextReview):
    def __init__(self, parent, translate, draft, font_size):
        self._ = translate
        self.draft = draft
        preview = "\n\n".join(
            [
                translate("support_github_public"),
                translate("support_github_manual"),
                *([] if draft.prefilled else [translate("support_github_too_long")]),
                translate("support_github_title").format(title=draft.title),
                draft.body,
            ]
        )
        super().__init__(parent, translate("support_github_review"), preview, font_size)
        self.add_button(translate("support_github_open"), self._open, key=wx.ID_OK)
        self.add_button(
            translate("support_github_copy_title"),
            lambda event: self._copy(draft.title, "support_github_title_copied"),
        )
        self.add_button(translate("support_copy"), lambda event: self._copy(draft.body))
        self.add_button(
            translate("support_back"), lambda event: self.EndModal(wx.ID_CANCEL), key=wx.ID_CANCEL
        ).SetDefault()

    def _copy(self, text, confirmation="support_copied"):
        if _copy(self, self._, text):
            _message(self, self._, confirmation)

    def _open(self, event):
        # Leave the preview available if sign-in or a browser drops a prefill.
        _open_external(self, self._, self.draft.url)


class ReportDialog(wx.Dialog):
    def __init__(self, owner, translate, language, diagnostics, session_log, font_size):
        super().__init__(
            owner,
            title=translate("support_report"),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self._ = translate
        self.language = language
        self.diagnostics = diagnostics
        self.session_log = session_log
        self.font_size = font_size
        self.sending = False
        invalid_config = False
        try:
            self.delivery = load_delivery(APP_DATA_DIR / "support.json")
        except SupportError:
            self.delivery = Delivery()
            invalid_config = True
        panel = wx.Panel(self)
        self.layout = wx.BoxSizer(wx.VERTICAL)
        self.panel = panel
        self.topic = wx.Choice(panel, choices=[self._(f"support_topic_{key}") for key in TOPICS])
        self.topic.SetSelection(0)
        self._field("support_topic", self.topic)
        self.topic.Bind(wx.EVT_CHOICE, self._topic_changed)
        self.subject = wx.TextCtrl(panel)
        self.subject.SetMaxLength(MAX_SUBJECT)
        self.subject_label = self._field("support_subject", self.subject)
        self.message = wx.TextCtrl(panel, style=wx.TE_MULTILINE, size=(460, 110))
        self.message.SetMaxLength(MAX_MESSAGE)
        self._field("support_message", self.message, expand=True)
        self.email = wx.TextCtrl(panel)
        self.email.SetMaxLength(180)
        self._field("support_email_optional", self.email)
        logs = [
            ("diagnostics.txt", "support_attach_diagnostics", self.diagnostics),
            (
                "desktop-startup.log",
                "support_attach_startup",
                lambda: read_startup_log(PROGRAM_DIR),
            ),
            ("session.log", "support_attach_session", self.session_log),
        ]
        self.attachments = []
        for name, key, get_content in logs:
            checkbox = wx.CheckBox(panel, label=self._(key))
            checkbox.SetName(self._(key))
            self.attachments.append((checkbox, name, get_content))
            self.layout.Add(checkbox, 0, wx.LEFT | wx.RIGHT | wx.TOP, 8)

        privacy = wx.StaticText(panel, label=self._("support_privacy"))
        privacy.Wrap(460)
        self.layout.Add(privacy, 0, wx.ALL | wx.EXPAND, 8)
        if invalid_config:
            warning = wx.StaticText(panel, label=self._("support_config_using_default"))
            warning.Wrap(460)
            self.layout.Add(warning, 0, wx.ALL | wx.EXPAND, 8)
        self.status = wx.StaticText(panel)
        self.layout.Add(self.status, 0, wx.LEFT | wx.RIGHT, 8)
        actions = wx.BoxSizer(wx.HORIZONTAL)
        self.github_button = _button(panel, self._("support_github"), self._review_github)
        self.review_button = _button(
            panel, self._("support_mail_choice"), self._review, key=wx.ID_OK
        )
        self.relay_button = (
            _button(
                panel, self._("support_relay_choice"), lambda event: self._review(event, relay=True)
            )
            if self.delivery.endpoint
            else None
        )
        self.cancel_button = _button(panel, self._("btn_cancel"), self._close, key=wx.ID_CANCEL)
        self.delivery_buttons = [self.github_button, self.review_button]
        if self.relay_button is not None:
            self.delivery_buttons.append(self.relay_button)
        for button in self.delivery_buttons:
            actions.Add(button, 0, wx.RIGHT, 5)
        actions.Add(self.cancel_button)
        self.layout.Add(actions, 0, wx.ALL | wx.ALIGN_RIGHT, 8)
        panel.SetSizer(self.layout)
        outer = wx.BoxSizer(wx.VERTICAL)
        outer.Add(panel, 1, wx.EXPAND)
        self.SetSizer(outer)
        self.SetAffirmativeId(wx.ID_OK)
        self.SetEscapeId(wx.ID_CANCEL)
        self.review_button.SetDefault()
        self.Bind(wx.EVT_CLOSE, self._close)
        self.Fit()
        self.SetMinSize(self.GetSize())
        self._topic_changed(None)
        self.CentreOnParent()
        self.topic.SetFocus()
        apply_theme(self, theme_for_window(owner))

    def _field(self, key, control, *, expand=False):
        label = wx.StaticText(self.panel, label=self._(key))
        self.layout.Add(label, 0, wx.LEFT | wx.RIGHT | wx.TOP, 8)
        control.SetName(self._(key))
        self.layout.Add(control, int(expand), wx.LEFT | wx.RIGHT | wx.BOTTOM | wx.EXPAND, 8)
        return label

    def _topic_changed(self, event):
        custom = self.topic.GetSelection() == TOPICS.index("other")
        self.subject_label.Show(custom)
        self.subject.Show(custom)
        self.panel.Layout()

    def _close(self, event):
        if self.sending:
            if isinstance(event, wx.CloseEvent):
                event.Veto()
            return
        self.EndModal(wx.ID_CANCEL)

    def _prepare(self, *, public=False):
        if self.sending:
            return
        index = self.topic.GetSelection()
        if not 0 <= index < len(TOPICS):
            _message(self, self._, "support_topic_required", error=True)
            self.topic.SetFocus()
            return
        topic = TOPICS[index]
        subject = self.subject.GetValue() if topic == "other" else self._(f"support_topic_{topic}")
        email = "" if public else self.email.GetValue()
        values = (topic, subject, self.message.GetValue(), email, self.language)
        try:
            return prepare_report(*values)
        except SupportError as exc:
            _problem(self, self._, exc)
            {
                "support_subject_required": self.subject,
                "support_email_invalid": self.email,
            }.get(exc.key, self.message).SetFocus()

    def _review_github(self, event):
        report = self._prepare(public=True)
        if report is not None:
            _show(IssueReviewDialog(self, self._, issue_draft(report), self.font_size))

    def _review(self, event, *, relay=False):
        report = self._prepare()
        if report is None:
            return
        files = []
        try:
            for checkbox, name, get_content in self.attachments:
                if checkbox.IsChecked():
                    # Do not silently drop a log that the user chose to include.
                    contents = get_content()
                    if not contents.strip():
                        raise SupportError("support_log_unavailable")
                    files.append((name, contents))
            if files:
                report = prepare_report(
                    report.topic,
                    report.subject,
                    report.message,
                    report.email,
                    report.language,
                    attachments=files,
                )
        except SupportError as exc:
            _problem(self, self._, exc)
            return
        except (OSError, RuntimeError):
            _message(self, self._, "support_log_unavailable", error=True)
            return
        delivery = self.delivery if relay else Delivery(email=self.delivery.email)
        if _show(ReportReviewDialog(self, self._, delivery, report, self.font_size)) != wx.ID_OK:
            return
        if delivery.endpoint:
            self._send(delivery, report)
        else:
            self.EndModal(wx.ID_OK)

    def _send(self, delivery, report):
        self.sending = True
        self.status.SetLabel(self._("support_sending"))
        for button in self.delivery_buttons:
            button.Disable()
        self.cancel_button.Disable()

        def send():
            error = None
            try:
                send_report(delivery, report)
            except SupportError as exc:
                error = exc
            except Exception:
                error = SupportError("support_network_error")
            wx.CallAfter(self._send_finished, error)

        try:
            threading.Thread(target=send, daemon=True).start()
        except RuntimeError:
            self._send_finished(SupportError("support_network_error"))

    def _send_finished(self, error):
        if not self:
            return
        self.sending = False
        self.status.SetLabel("")
        for button in self.delivery_buttons:
            button.Enable()
        self.cancel_button.Enable()
        if error is not None:
            _problem(self, self._, error)
            return
        _message(self, self._, "support_sent")
        self.EndModal(wx.ID_OK)


def show_report(owner, translate, language, diagnostics, session_log, font_size):
    return _show(ReportDialog(owner, translate, language, diagnostics, session_log, font_size))


def contact_panel(panel, owner, translate, report, font_size):
    layout = wx.BoxSizer(wx.VERTICAL)
    label = wx.StaticText(panel, label=translate("support_contact_email"))
    layout.Add(label, 0, wx.ALL, 5)
    contact = wx.TextCtrl(panel, value=AUTHOR_EMAIL, style=wx.TE_READONLY)
    contact.SetName(translate("support_contact_email"))
    layout.Add(contact, 0, wx.ALL | wx.EXPAND, 5)
    actions = (
        (
            "support_contact_open_mail",
            lambda event: _open_external(owner, translate, f"mailto:{AUTHOR_EMAIL}"),
        ),
        ("support_report", lambda event: report()),
        ("support_paypal", lambda event: support_author(owner, translate, "PayPal", font_size())),
        ("support_patreon", lambda event: support_author(owner, translate, "Patreon", font_size())),
        ("supporters_title", lambda event: show_supporters(owner, translate, font_size())),
    )
    for key, handler in actions:
        layout.Add(_button(panel, translate(key), handler), 0, wx.ALL | wx.EXPAND, 5)
    panel.SetSizer(layout)
