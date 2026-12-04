"""The bar of `case download` names the file being fetched, before it comes."""

from unittest.mock import MagicMock

from src.commands.case.download_impl.command import CaseUploadCommand


def test_the_bar_names_the_file_before_fetching_and_follows_its_bytes():
    events = []
    progress = MagicMock()
    progress.update.side_effect = lambda task, **kw: events.append(kw)
    ssh = MagicMock()

    def download(remote, local, callback=None):
        events.append("fetch")
        callback(4, 10)
        callback(10, 10)

    ssh.download_file.side_effect = download
    done = CaseUploadCommand()._fetch_shown(ssh, progress, 0, "/r/a.plt", "a.plt",
                                            "Fetching a.plt (2/3)", 100)

    assert done == 110
    assert events == [{"completed": 100, "description": "Fetching a.plt (2/3)"},
                      "fetch", {"completed": 104}, {"completed": 110}]


def test_a_whole_directory_counts_files_of_equal_size(tmp_path):
    uploader = CaseUploadCommand()
    ssh = MagicMock()
    seen = []

    def walk(remote_dir, local_dir, callback=None, on_file=None):
        for name in ("a", "b"):
            on_file(name)
            callback(10, 10)
        return 2

    ssh.download_directory.side_effect = walk
    import src.commands.case.download_impl.command as command

    class Bar(MagicMock):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def update(self, task, **kw):
            seen.append(kw)

    real, command.Progress = command.Progress, lambda *a, **k: Bar()
    try:
        assert uploader.download_case_directory(ssh, "/r", str(tmp_path), "binary")
    finally:
        command.Progress = real
    assert seen[-1] == {"completed": 20}
    assert {"description": "Fetching binary/b"} in seen
