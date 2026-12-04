"""The bar of `case upload` names the file being sent, before it is sent."""

from unittest.mock import MagicMock

from src.commands.case.download_impl.command import CaseUploadCommand


def test_the_bar_names_the_file_before_sending_and_follows_its_bytes(tmp_path):
    (tmp_path / "riser.100.plt").write_text("x" * 10)
    events = []
    progress = MagicMock()
    progress.update.side_effect = lambda task, **kw: events.append(kw)

    uploader = CaseUploadCommand()

    def send(ssh, local, remote, callback=None):
        events.append("send")
        callback(4, 10)

    uploader._send = send
    done = uploader._send_shown(None, progress, 0, str(tmp_path / "riser.100.plt"),
                                "/r/riser.100.plt", "Sending riser.100.plt (2/3)", 100)

    assert done == 110
    assert events == [{"completed": 100, "description": "Sending riser.100.plt (2/3)"},
                      "send", {"completed": 104}, {"completed": 110}]
