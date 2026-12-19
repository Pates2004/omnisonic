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

                    with patch.object(ui, "load_delivery", return_value=support.Delivery()):
                        errors = next_modal(wx.ID_CANCEL, after_open=check_review)
                        dialog._review(None)
                    assert not errors, errors
                    launch.assert_not_called()
                finally:
                    dialog.Destroy()

                report = support.prepare_report("bug", "Synthetic", "Report", "", language)
                print(f"{language}: mail and author support", flush=True)
                review = ui.ReportReviewDialog(frame, frame._, support.Delivery(), report, 11)
                errors = next_modal(wx.ID_OK)
                assert ui._show(review) == wx.ID_OK
                assert not errors, errors
                address = urlsplit(launch.call_args.args[0])
                assert address.scheme == "mailto" and address.path == support.AUTHOR_EMAIL
                assert parse_qs(address.query)["subject"][0].startswith("[OmniSonic ")
                launch.reset_mock()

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
                print(f"{language}/{theme}: contact, report review, mail and donation consent OK")
            finally:
                frame.Destroy()
                application.Yield()
    application.Destroy()


if __name__ == "__main__":
    main()
