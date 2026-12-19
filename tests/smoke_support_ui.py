"""Real wx PL/EN contact dialogs, with no browser, mail or network side effects."""

from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit


def main():
    import wx

    from omnisonic import app as desktop
    from omnisonic import support, support_ui as ui
    from omnisonic.config import DEFAULT_CONFIG

    application = wx.App(False)

    def click(control):
        event = wx.CommandEvent(wx.EVT_BUTTON.typeId, control.GetId())
        event.SetEventObject(control)
        control.GetEventHandler().ProcessEvent(event)

    def next_modal(button_id, *, after_open=None):
        errors = []
        deadline = 0

        def finish():
            nonlocal deadline
            dialogs = [
                w for w in wx.GetTopLevelWindows() if isinstance(w, wx.Dialog) and w.IsModal()
            ]
            if not dialogs:
                deadline += 1
                if deadline < 100:
                    wx.CallLater(20, finish)
                return
            dialog = dialogs[-1]
            try:
                if after_open is not None:
                    after_open(dialog)
                click(wx.Window.FindWindowById(button_id, dialog))
            except Exception as exc:
                errors.append(exc)
                dialog.EndModal(wx.ID_CANCEL)

        wx.CallLater(70, finish)
        return errors

    for language, theme in (("pl", "dark"), ("en", "light")):
        cfg = dict(DEFAULT_CONFIG, language=language, theme=theme)
        with (
            patch.object(desktop, "ensure_user_directories"),
            patch.object(desktop, "format_diagnostics", return_value="Synthetic diagnostics"),
            patch.object(desktop.OmniVoiceFrame, "ApplyConsoleState"),
            patch.object(desktop.OmniVoiceFrame, "RefreshPresets"),
            patch.object(ui, "_launch_target", return_value=True) as launch,
            patch.object(ui, "load_delivery", return_value=support.Delivery()),
            patch.object(wx, "MessageBox", side_effect=AssertionError("unexpected message box")),
        ):
            frame = desktop.OmniVoiceFrame(cfg, None)
            frame._autoload_timer.Stop()
            frame.Show()
            application.Yield()
            try:
                with patch.object(desktop, "show_report") as report_action:
                    help_menu = frame.GetMenuBar().GetMenu(frame.GetMenuBar().GetMenuCount() - 1)
                    menu_item = next(
                        item
                        for item in help_menu.GetMenuItems()
                        if item.GetItemLabel().startswith(frame._("support_report"))
                    )
                    assert "Ctrl+F2" in menu_item.GetItemLabel()
                    event = wx.CommandEvent(wx.EVT_MENU.typeId, menu_item.GetId())
                    frame.ProcessEvent(event)
                    assert report_action.call_args.args[2] == language
                    assert report_action.call_count == 1
                    settings = desktop.SettingsDialog(frame, current_cfg=cfg)
                    try:
                        notebook = next(
                            child
                            for child in settings.GetChildren()[0].GetChildren()
                            if isinstance(child, wx.Notebook)
                        )
                        contact = notebook.GetPage(notebook.GetPageCount() - 1)
                        assert notebook.GetPageText(notebook.GetPageCount() - 1) == frame._(
                            "support_contact"
                        )
                        contacts = contact.GetChildren()
                        field = next(child for child in contacts if isinstance(child, wx.TextCtrl))
                        assert not field.IsEditable() and field.GetValue() == support.AUTHOR_EMAIL
                        click(
                            next(
                                child
                                for child in contacts
                                if child.GetName() == frame._("support_report")
                            )
                        )
                        assert report_action.call_count == 2
                        assert report_action.call_args.args[0] is settings
                    finally:
                        settings.Destroy()
                dialog = ui.ReportDialog(
                    frame, frame._, language, lambda: "diagnostics", lambda: "session", 11
                )
                print(f"{language}: report controls", flush=True)
                try:
                    assert not dialog.subject.IsShown()
                    assert not any(box.IsChecked() for box, _, _ in dialog.attachments)
                    assert dialog.github_button.GetName() == frame._("support_github")
                    assert dialog.review_button.GetName() == frame._("support_mail_choice")
                    assert dialog.relay_button is None
                    dialog.topic.SetSelection(support.TOPICS.index("other"))
                    dialog._topic_changed(None)
                    assert dialog.subject.IsShown()
                    with patch.object(ui, "_message") as feedback:
                        dialog._review(None)
                        assert feedback.call_args.args[2] == "support_subject_required"
                    dialog.subject.SetValue("Synthetic custom subject")
                    dialog.message.SetValue("Synthetic report")
                    dialog.attachments[-1][0].SetValue(True)

                    def check_review(review, theme=theme):
                        assert isinstance(review, ui.ReportReviewDialog)
                        assert not review.text.IsEditable()
                        assert "=== session.log ===\nsession" in review.text.GetValue()
                        assert "Synthetic report" in review.text.GetValue()
                        assert support.AUTHOR_EMAIL in review.text.GetValue()
                        assert review._omnisonic_theme == theme
                        launch.assert_not_called()

                    errors = next_modal(wx.ID_CANCEL, after_open=check_review)
                    click(dialog.review_button)
                    assert not errors, errors
                    launch.assert_not_called()
                    dialog.email.SetValue("deliberately invalid private address")
                    dialog.attachments[1][0].SetValue(True)

                    def check_public(review, dialog=dialog, theme=theme):
                        assert isinstance(review, ui.IssueReviewDialog)
                        assert not review.text.IsEditable()
                        visible = review.text.GetValue()
                        assert dialog.subject.GetValue() in visible
                        assert dialog.message.GetValue() in visible
                        assert dialog.email.GetValue() not in visible
                        assert "session.log" not in visible
                        assert review._omnisonic_theme == theme
                        launch.assert_not_called()

                    def open_public(review, check_public=check_public):
                        check_public(review)
                        click(wx.Window.FindWindowById(wx.ID_OK, review))
                        assert review.IsModal()

                    with patch.object(
                        ui, "read_startup_log", side_effect=AssertionError("private log read")
                    ):
                        errors = next_modal(wx.ID_CANCEL, after_open=check_public)
                        click(dialog.github_button)
                        assert not errors, errors
                        launch.assert_not_called()
                        errors = next_modal(wx.ID_CANCEL, after_open=open_public)
                        click(dialog.github_button)
                        assert not errors, errors
                    assert launch.call_count == 1
                    url = urlsplit(launch.call_args.args[0])
                    assert url.netloc == "github.com"
                    query = parse_qs(url.query)
                    assert query["title"] == [dialog.subject.GetValue()]
                    assert query[support.ISSUE_REPORT_FIELD][0].endswith(dialog.message.GetValue())
                    assert "private address" not in query[support.ISSUE_REPORT_FIELD][0]
                    assert dialog.email.GetValue() == "deliberately invalid private address"
                    launch.reset_mock()

                    dialog.message.SetValue("ą" * support.MAX_MESSAGE)

                    def check_fallback(review, frame=frame, dialog=dialog):
                        assert frame._("support_github_too_long") in review.text.GetValue()
                        assert not review.draft.prefilled
                        assert review.draft.body.endswith(dialog.message.GetValue())
                        with (
                            patch.object(ui, "_copy", return_value=True) as copy,
                            patch.object(ui, "_message"),
                        ):
                            for key, value in (
                                ("support_github_copy_title", review.draft.title),
                                ("support_copy", review.draft.body),
                            ):
                                button = next(
                                    child
                                    for child in review.panel.GetChildren()
                                    if child.GetName() == frame._(key)
                                )
                                click(button)
                                assert copy.call_args.args[2] == value
                        with (
                            patch.object(ui, "_launch_target", side_effect=OSError),
                            patch.object(ui, "_message") as feedback,
                        ):
                            click(wx.Window.FindWindowById(wx.ID_OK, review))
                            assert feedback.call_args.args[2] == "support_external_failed"
                            assert review.IsModal()

                    errors = next_modal(wx.ID_CANCEL, after_open=check_fallback)
                    click(dialog.github_button)
                    assert not errors, errors
                    launch.assert_not_called()
                finally:
                    dialog.Destroy()

                for delivery, expected_email in (
                    (
                        support.Delivery(
                            "custom@example.invalid", "https://relay.example.invalid/report"
                        ),
                        "custom@example.invalid",
                    ),
                    (support.SupportError("support_config_error"), support.AUTHOR_EMAIL),
                ):
                    with patch.object(ui, "load_delivery") as load:
                        if isinstance(delivery, support.Delivery):
                            load.return_value = delivery
                        else:
                            load.side_effect = delivery
                        configured = ui.ReportDialog(
                            frame, frame._, language, lambda: "", lambda: "", 11
                        )
                    try:
                        configured.message.SetValue("Synthetic mail choice")
                        configured.email.SetValue("reply@example.invalid")
                        assert (configured.relay_button is not None) == isinstance(
                            delivery, support.Delivery
                        )

                        def check_private_mail(review, expected_email=expected_email):
                            assert isinstance(review, ui.ReportReviewDialog)
                            assert review.delivery == support.Delivery(email=expected_email)
                            assert "reply@example.invalid" in review.text.GetValue()
                            assert "relay.example.invalid" not in review.text.GetValue()

                        with (
                            patch.object(configured, "EndModal") as end,
                            patch.object(ui, "send_report") as send,
                        ):
                            errors = next_modal(wx.ID_OK, after_open=check_private_mail)
                            click(configured.review_button)
                            assert not errors, errors
                            end.assert_called_once_with(wx.ID_OK)
                            send.assert_not_called()
                        mail = urlsplit(launch.call_args.args[0])
                        assert (mail.scheme, mail.path) == ("mailto", expected_email)
                        assert parse_qs(mail.query)["subject"][0].startswith("[OmniSonic ")
                        launch.reset_mock()
                    finally:
                        configured.Destroy()

                for provider, uri in support.SUPPORT_LINKS.items():
                    errors = next_modal(wx.ID_CANCEL)
                    ui.support_author(frame, frame._, provider, 11)
                    assert not errors, errors
                    launch.assert_not_called()
                    errors = next_modal(wx.ID_OK)
                    ui.support_author(frame, frame._, provider, 11)
                    assert not errors, errors
                    launch.assert_called_once_with(uri)
                    launch.reset_mock()

                def check_supporters(page):
                    assert not page.text.IsEditable()

                errors = next_modal(wx.ID_CANCEL, after_open=check_supporters)
                ui.show_supporters(frame, frame._, 11)
                assert not errors, errors
                launch.assert_not_called()
                print(f"{language}/{theme}: contact, GitHub, mail and donation consent OK")
            finally:
                frame.Destroy()
                application.Yield()
    application.Destroy()


if __name__ == "__main__":
    main()
