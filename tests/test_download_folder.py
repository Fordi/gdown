import logging
import os.path as osp
import sys
import tempfile
import unittest.mock
from pathlib import Path

import pytest

from gdown.download_folder import _download_and_parse_google_drive_link
from gdown.download_folder import _GoogleDriveFile
from gdown.download_folder import _parse_embedded_folder_view
from gdown.download_folder import _path_matches_glob
from gdown.download_folder import download_folder
from gdown.exceptions import DownloadError

here = osp.dirname(osp.abspath(__file__))


@pytest.mark.network
def test_download_folder_google_slides_without_extension(tmp_path: Path) -> None:
    # The folder contains a Google Slides file named "gdown" with no extension in
    # Google Drive. Previously, download_folder() passed this extensionless name as
    # the output path to download(), which saved the file without .pptx extension.
    # The fix passes the directory instead, letting download() resolve the filename
    # (including extension) from the Content-Disposition header.
    url = "https://drive.google.com/drive/folders/12zxlvJtuHFV6awc3AINaNHnfvRttPv0i"
    files = download_folder(url=url, output=str(tmp_path), quiet=True)
    assert len(files) == 1
    assert isinstance(files[0], str)
    assert files[0].endswith(".pptx")


def _make_folder_root(
    name: str = "folder", child_name: str = "file.txt"
) -> _GoogleDriveFile:
    return _GoogleDriveFile(
        id="root_id",
        name=name,
        type=_GoogleDriveFile.TYPE_FOLDER,
        children=[
            _GoogleDriveFile(
                id="child_id",
                name=child_name,
                type="text/plain",
            ),
        ],
    )


def test_root_folder_name_path_traversal_is_sanitized(tmp_path: Path) -> None:
    root = _make_folder_root(name="../../evil", child_name="safe_file.txt")
    output_dir = str(tmp_path) + osp.sep

    with unittest.mock.patch.object(
        sys.modules["gdown.download_folder"],
        "_download_and_parse_google_drive_link",
        return_value=root,
    ):
        listing = download_folder(
            url="https://drive.google.com/drive/folders/dummy",
            output=output_dir,
            skip_download=True,
            quiet=True,
        )

    for file in listing.files:
        assert not isinstance(file, str)
        resolved = osp.realpath(file.local_path)
        assert resolved.startswith(osp.realpath(output_dir))


@pytest.mark.parametrize(
    "path, pattern, expected",
    [
        ("a.txt", "*.txt", True),
        ("a.jpg", "*.txt", False),
        ("sub/a.txt", "*.txt", False),
        ("sub/a.txt", "sub/*.txt", True),
        ("sub/a.txt", "sub/*", True),
        ("sub/a.txt", "*", False),
        ("deep/sub/a.txt", "sub/*.txt", False),
        ("a.txt", "a.txt", True),
        # globstar ('**' matches zero or more whole path segments)
        ("a.txt", "**/*.txt", True),
        ("sub/a.txt", "**/*.txt", True),
        ("deep/sub/a.txt", "**/*.txt", True),
        ("a.jpg", "**/*.txt", False),
        ("sub/a.txt", "**", True),
        ("deep/sub/a.txt", "**", True),
        ("album/x/y/readme.txt", "album/**/readme.txt", True),
        ("album/readme.txt", "album/**/readme.txt", True),
        ("album2/readme.txt", "album/**/readme.txt", False),
        ("a/b/x", "a/**/c", False),
    ],
)
def test_path_matches_glob(path: str, pattern: str, expected: bool) -> None:
    assert _path_matches_glob(path, pattern) == expected


def _make_mixed_folder_root() -> _GoogleDriveFile:
    return _GoogleDriveFile(
        id="root_id",
        name="folder",
        type=_GoogleDriveFile.TYPE_FOLDER,
        children=[
            _GoogleDriveFile(
                id="txt_id",
                name="notes.txt",
                type="text/plain",
            ),
            _GoogleDriveFile(
                id="jpg_id",
                name="photo.jpg",
                type="image/jpeg",
            ),
            _GoogleDriveFile(
                id="sub_id",
                name="album",
                type=_GoogleDriveFile.TYPE_FOLDER,
                children=[
                    _GoogleDriveFile(
                        id="nested_txt_id",
                        name="readme.txt",
                        type="text/plain",
                    ),
                ],
            ),
        ],
    )


def test_path_glob_filters_matching_files_only(tmp_path: Path) -> None:
    root = _make_mixed_folder_root()

    with unittest.mock.patch.object(
        sys.modules["gdown.download_folder"],
        "_download_and_parse_google_drive_link",
        return_value=root,
    ):
        listing = download_folder(
            url="https://drive.google.com/drive/folders/dummy",
            output=str(tmp_path) + osp.sep,
            skip_download=True,
            quiet=True,
            path_glob="*.txt",
        )

    paths = sorted(file.path for file in listing.files)
    assert paths == ["notes.txt"]


def test_path_glob_matches_nested_paths(tmp_path: Path) -> None:
    root = _make_mixed_folder_root()

    with unittest.mock.patch.object(
        sys.modules["gdown.download_folder"],
        "_download_and_parse_google_drive_link",
        return_value=root,
    ):
        listing = download_folder(
            url="https://drive.google.com/drive/folders/dummy",
            output=str(tmp_path) + osp.sep,
            skip_download=True,
            quiet=True,
            path_glob="album/*",
        )

    paths = sorted(file.path.replace(osp.sep, "/") for file in listing.files)
    assert paths == ["album/readme.txt"]


def test_path_glob_globstar_matches_any_depth(tmp_path: Path) -> None:
    root = _make_mixed_folder_root()

    with unittest.mock.patch.object(
        sys.modules["gdown.download_folder"],
        "_download_and_parse_google_drive_link",
        return_value=root,
    ):
        listing = download_folder(
            url="https://drive.google.com/drive/folders/dummy",
            output=str(tmp_path) + osp.sep,
            skip_download=True,
            quiet=True,
            path_glob="**/*.txt",
        )

    paths = sorted(file.path.replace(osp.sep, "/") for file in listing.files)
    assert paths == ["album/readme.txt", "notes.txt"]


def test_path_glob_none_downloads_everything(tmp_path: Path) -> None:
    root = _make_mixed_folder_root()

    with unittest.mock.patch.object(
        sys.modules["gdown.download_folder"],
        "_download_and_parse_google_drive_link",
        return_value=root,
    ):
        listing = download_folder(
            url="https://drive.google.com/drive/folders/dummy",
            output=str(tmp_path) + osp.sep,
            skip_download=True,
            quiet=True,
        )

    assert len(listing.files) == 3


def test_download_folder_propagates_download_error(tmp_path: Path) -> None:
    root = _make_folder_root()

    with (
        unittest.mock.patch.object(
            sys.modules["gdown.download_folder"],
            "_download_and_parse_google_drive_link",
            return_value=root,
        ),
        unittest.mock.patch.object(
            sys.modules["gdown.download_folder"],
            "download",
            side_effect=DownloadError("access denied"),
        ),
        pytest.raises(DownloadError, match="access denied"),
    ):
        download_folder(
            url="https://drive.google.com/drive/folders/dummy",
            output=str(tmp_path) + osp.sep,
            quiet=True,
        )


def test_download_folder_closes_session_when_parsing_raises() -> None:
    session = unittest.mock.Mock()

    with (
        unittest.mock.patch.object(
            sys.modules["gdown.download_folder"],
            "_get_session",
            return_value=(session, "cookies.txt"),
        ),
        unittest.mock.patch.object(
            sys.modules["gdown.download_folder"],
            "_download_and_parse_google_drive_link",
            side_effect=DownloadError("parse failed"),
        ),
        pytest.raises(DownloadError, match="parse failed"),
    ):
        download_folder(id="folder_id", quiet=True)

    session.close.assert_called_once_with()


def test_parse_embedded_folder_view() -> None:
    html_file = osp.join(here, "data/embedded-folder-view-sample.html")
    with open(html_file) as f:
        content = f.read()

    mock_response = unittest.mock.Mock()
    mock_response.status_code = 200
    mock_response.text = content

    mock_sess = unittest.mock.Mock()
    mock_sess.get.return_value = mock_response

    result = _parse_embedded_folder_view(sess=mock_sess, folder_id="test_folder_id")

    assert result is not None
    folder_name, children = result
    assert folder_name == "files_100"
    assert len(children) == 4

    ids = [r[0] for r in children]
    names = [r[1] for r in children]
    types = [r[2] for r in children]

    assert ids == [
        "108RHF3bQb6dgOByv_KMGzHuktJOwU_jL",
        "1Sul7bhaimPjncS2GE73nVloSPQbtyzu-",
        "1xYz2AbCdEfGhIjKlMnOpQrStUvWxYz3A",
        "1aMZqPaU03E7XOQNXtjSCdguRHBaIQ82m",
    ]
    assert names == ["file_00.txt", "file_01.txt", "photo.jpg", "subfolder"]
    assert types == [
        "application/octet-stream",
        "application/octet-stream",
        "application/octet-stream",
        _GoogleDriveFile.TYPE_FOLDER,
    ]


def test_parse_embedded_folder_view_http_error() -> None:
    mock_response = unittest.mock.Mock()
    mock_response.status_code = 404

    mock_sess = unittest.mock.Mock()
    mock_sess.get.return_value = mock_response

    with pytest.raises(DownloadError, match="status code 404"):
        _parse_embedded_folder_view(sess=mock_sess, folder_id="nonexistent")


def test_parse_embedded_folder_view_malformed_html() -> None:
    mock_response = unittest.mock.Mock()
    mock_response.status_code = 200
    mock_response.text = "<html><body>no title</body></html>"

    mock_sess = unittest.mock.Mock()
    mock_sess.get.return_value = mock_response

    with pytest.raises(DownloadError, match="page structure may have changed"):
        _parse_embedded_folder_view(sess=mock_sess, folder_id="test")


def _redirecting_response() -> unittest.mock.Mock:
    response = unittest.mock.Mock()
    response.status_code = 200
    response.url = "https://drive.google.com/drive/folders/dummy"
    response.history = []
    response.headers = {"Content-Type": "text/html; charset=utf-8"}
    response.text = "<html><head><title>Redirecting...</title></head><body/></html>"
    return response


def test_redirecting_folder_warns(caplog: pytest.LogCaptureFixture) -> None:
    mock_sess = unittest.mock.Mock()
    mock_sess.get.return_value = _redirecting_response()

    with caplog.at_level(logging.WARNING, logger="gdown"):
        gdrive_file = _download_and_parse_google_drive_link(
            sess=mock_sess, folder_id="dummy", quiet=True
        )

    assert gdrive_file.name == "Redirecting..."
    assert gdrive_file.children == []
    assert any(
        "resolved to a 'Redirecting...' page" in record.message
        for record in caplog.records
    )


def test_parse_embedded_folder_view_debug_logging_does_not_crash(
    caplog: pytest.LogCaptureFixture,
) -> None:
    html_file = osp.join(here, "data/embedded-folder-view-sample.html")
    with open(html_file) as f:
        content = f.read()

    mock_response = unittest.mock.Mock()
    mock_response.status_code = 200
    mock_response.url = "https://drive.google.com/embeddedfolderview?id=test"
    mock_response.history = []
    mock_response.headers = {"Content-Type": "text/html; charset=utf-8"}
    mock_response.text = content

    mock_sess = unittest.mock.Mock()
    mock_sess.get.return_value = mock_response

    with caplog.at_level(logging.DEBUG, logger="gdown"):
        folder_name, children = _parse_embedded_folder_view(
            sess=mock_sess, folder_id="test_folder_id"
        )

    assert folder_name == "files_100"
    assert len(children) == 4
    assert any("Requesting folder view" in r.message for r in caplog.records)
    assert any("yielded 4 child" in r.message for r in caplog.records)


@pytest.mark.network
def test_download_folder_dry_run() -> None:
    url = "https://drive.google.com/drive/folders/1KpLl_1tcK0eeehzN980zbG-3M2nhbVks"
    tmp_dir = tempfile.mkdtemp()
    listing = download_folder(url=url, output=tmp_dir, skip_download=True)
    assert isinstance(listing.name, str)
    assert len(listing.files) == 6
    for file in listing.files:
        assert hasattr(file, "id")
        assert hasattr(file, "path")
        assert hasattr(file, "local_path")
