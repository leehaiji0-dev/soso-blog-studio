# -*- coding: utf-8 -*-
"""자동 업데이터 시험. 인터넷 없이 돈다.

실행:
  python3 tests/test_updater.py
  python3 -m unittest discover -s tests -p "test_updater.py"
"""
import io
import json
import socket
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock
from urllib.error import URLError

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

import updater  # noqa: E402

ZIP_PREFIX = "soso-blog-studio-main/"


def make_zip(files, prefix=ZIP_PREFIX):
    """시험용 압축 파일을 메모리에서 만든다. files: {경로: 내용}"""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        if prefix == "":
            archive.writestr("top.txt", "x")  # 최상위 폴더가 없으면 그대로 둔다
        for name, content in files.items():
            archive.writestr(prefix + name, content)
        archive.writestr(prefix + "static/", b"")  # 폴더 항목도 섞어 둔다
    return buffer.getvalue()


def make_tree(files):
    """임시 폴더에 파일을 만들고 그 폴더를 돌려준다."""
    root = Path(tempfile.mkdtemp(prefix="soso-upd-"))
    for name, content in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, encoding="utf-8")
    return root


def read(path):
    return Path(path).read_text(encoding="utf-8")


LOCAL_TREE = {
    "version.json": json.dumps({"version": "4.4", "updated": "2026-11-30"}),
    "server.py": "# 예전 서버\n",
    "modules/api.py": "# 예전 api\n",
    "data/config.json": '{"gemini_key": "내키"}',
    "data/posts/2026-11-30-글.json": '{"title": "저장한 글"}',
    "data/style_examples.json": '{"examples": ["내 말투"]}',
    "old_only.txt": "이 파일은 압축에 없다",
}


class VersionTest(unittest.TestCase):
    def test_parse_version(self):
        self.assertEqual(updater.parse_version("4.5.0"), (4, 5, 0))
        self.assertEqual(updater.parse_version("v4.4"), (4, 4, 0))
        self.assertEqual(updater.parse_version(" 4.10.1 "), (4, 10, 1))
        self.assertEqual(updater.parse_version("5"), (5, 0, 0))
        self.assertEqual(updater.parse_version("4.5.0-beta"), (4, 5, 0))
        self.assertEqual(updater.parse_version(""), (0, 0, 0))
        self.assertEqual(updater.parse_version(None), (0, 0, 0))

    def test_is_newer(self):
        self.assertTrue(updater.is_newer("4.5.0", "4.4"))
        self.assertTrue(updater.is_newer("4.5.0", "4.4.9"))
        self.assertTrue(updater.is_newer("v4.10.0", "4.9.9"))
        self.assertFalse(updater.is_newer("4.4", "4.5.0"))
        self.assertFalse(updater.is_newer("4.4.0", "4.4"))
        self.assertFalse(updater.is_newer("4.4", "4.4"))
        self.assertFalse(updater.is_newer("", "4.4"))
        self.assertFalse(updater.is_newer("4.5.0", ""))

    def test_read_local_version(self):
        root = make_tree({"version.json": '{"version": "4.5.0", "updated": "2026-12-02"}'})
        self.assertEqual(updater.read_local_version(root), "4.5.0")

    def test_read_local_version_missing(self):
        root = make_tree({"server.py": "x"})
        self.assertEqual(updater.read_local_version(root), "")

    def test_read_local_version_broken(self):
        root = make_tree({"version.json": "{깨진 파일"})
        self.assertEqual(updater.read_local_version(root), "")


class ApplyZipTest(unittest.TestCase):
    def test_data_folder_is_kept(self):
        root = make_tree(LOCAL_TREE)
        data = make_zip({
            "version.json": '{"version": "4.5.0", "updated": "2026-12-02"}',
            "server.py": "# 새 서버\n",
            "modules/api.py": "# 새 api\n",
            "modules/new_module.py": "# 새 기능\n",
            "static/index.html": "<html>새 화면</html>",
            # 아래 셋은 절대 적용되면 안 된다.
            "data/config.json": '{"gemini_key": "덮어쓴키"}',
            "data/posts/2026-11-30-글.json": '{"title": "지워진 글"}',
            "data/attack.json": '{"new": "폴더 밖에서 만든 파일"}',
        })
        written = updater.apply_zip(data, root)

        self.assertEqual(read(root / "server.py"), "# 새 서버\n")
        self.assertEqual(read(root / "modules/api.py"), "# 새 api\n")
        self.assertEqual(read(root / "modules/new_module.py"), "# 새 기능\n")
        self.assertEqual(read(root / "static/index.html"), "<html>새 화면</html>")
        self.assertTrue(read(root / "version.json").startswith('{"version": "4.5.0"'),
                        read(root / "version.json"))

        # data 폴더는 손대지 않는다.
        self.assertEqual(read(root / "data/config.json"), '{"gemini_key": "내키"}')
        self.assertEqual(read(root / "data/posts/2026-11-30-글.json"), '{"title": "저장한 글"}')
        self.assertEqual(read(root / "data/style_examples.json"), '{"examples": ["내 말투"]}')
        self.assertFalse((root / "data/attack.json").exists())

        self.assertFalse([name for name in written if name.lower().startswith("data/")])
        self.assertIn("modules/new_module.py", written)

    def test_nothing_is_deleted(self):
        root = make_tree(LOCAL_TREE)
        data = make_zip({"server.py": "# 새 서버\n"})
        updater.apply_zip(data, root)
        self.assertEqual(read(root / "old_only.txt"), "이 파일은 압축에 없다")
        self.assertEqual(read(root / "data/posts/2026-11-30-글.json"), '{"title": "저장한 글"}')

    def test_protected_name_is_case_insensitive(self):
        root = make_tree(LOCAL_TREE)
        data = make_zip({"DATA/config.json": '{"gemini_key": "덮어쓴키"}',
                         "Server.py": "# 대문자 서버\n"})
        updater.apply_zip(data, root)
        self.assertEqual(read(root / "data/config.json"), '{"gemini_key": "내키"}')
        self.assertFalse((root / "DATA").exists())

    def test_version_json_goes_last(self):
        root = make_tree(LOCAL_TREE)
        data = make_zip({
            "server.py": "# 새 서버\n",
            "version.json": '{"version": "4.5.0"}',
            "modules/a.py": "# a\n",
        })
        written = updater.apply_zip(data, root)
        self.assertEqual(written[-1], "version.json")

    def test_top_folder_is_stripped(self):
        root = make_tree(LOCAL_TREE)
        data = make_zip({"server.py": "# 새 서버\n"}, prefix="soso-blog-studio-main/")
        updater.apply_zip(data, root)
        self.assertTrue((root / "server.py").is_file())
        self.assertFalse((root / "soso-blog-studio-main").exists())

    def test_zip_slip_is_ignored(self):
        root = make_tree(LOCAL_TREE)
        data = make_zip({"server.py": "# 새 서버\n", "../바깥.txt": "나가면 안 됨"})
        updater.apply_zip(data, root)
        self.assertFalse((root.parent / "바깥.txt").exists())

    def test_pycache_is_skipped_and_cleared(self):
        root = make_tree(LOCAL_TREE)
        (root / "modules/__pycache__").mkdir(parents=True)
        (root / "modules/__pycache__/api.cpython-312.pyc").write_bytes(b"old")
        data = make_zip({"modules/__pycache__/api.pyc": b"from zip"})
        updater.apply_zip(data, root)
        self.assertFalse((root / "modules/__pycache__/api.pyc").exists())
        cleared = updater.clear_pycache(root)
        self.assertEqual(cleared, 1)
        self.assertFalse((root / "modules/__pycache__").exists())

    def test_data_pycache_is_kept(self):
        root = make_tree({"data/cache/__pycache__/x.pyc": b"keep"})
        self.assertEqual(updater.clear_pycache(root), 0)
        self.assertTrue((root / "data/cache/__pycache__/x.pyc").is_file())

    def test_broken_zip_raises(self):
        root = make_tree(LOCAL_TREE)
        with self.assertRaises(zipfile.BadZipFile):
            updater.apply_zip(b"this is not a zip", root)


class UpdateFlowTest(unittest.TestCase):
    def setUp(self):
        self.root = make_tree(LOCAL_TREE)
        self.lines = []

    def out(self, text=""):
        self.lines.append(text)

    def text(self):
        return "\n".join(self.lines)

    def test_updates_when_remote_is_newer(self):
        data = make_zip({"version.json": '{"version": "4.5.0"}', "server.py": "# 새 서버\n",
                         "data/config.json": '{"gemini_key": "덮어쓴키"}'})
        with mock.patch.object(updater, "fetch_remote_version", return_value="4.5.0"), \
             mock.patch.object(updater, "download_zip", return_value=data) as download:
            code = updater.update(root=self.root, out=self.out)
        self.assertEqual(code, 0)
        self.assertEqual(download.call_count, 1)
        self.assertEqual(read(self.root / "server.py"), "# 새 서버\n")
        self.assertEqual(read(self.root / "data/config.json"), '{"gemini_key": "내키"}')
        self.assertIn("업데이트 완료: v4.5.0", self.text())
        self.assertIn("data 폴더", self.text())

    def test_skips_when_same_version(self):
        with mock.patch.object(updater, "fetch_remote_version", return_value="4.4"), \
             mock.patch.object(updater, "download_zip", side_effect=AssertionError("내려받으면 안 됨")):
            code = updater.update(root=self.root, out=self.out)
        self.assertEqual(code, 0)
        self.assertEqual(read(self.root / "server.py"), "# 예전 서버\n")
        self.assertIn("최신 버전입니다", self.text())

    def test_skips_when_remote_is_older(self):
        with mock.patch.object(updater, "fetch_remote_version", return_value="4.3.9"), \
             mock.patch.object(updater, "download_zip", side_effect=AssertionError("내려받으면 안 됨")):
            code = updater.update(root=self.root, out=self.out)
        self.assertEqual(code, 0)
        self.assertIn("최신 버전입니다", self.text())

    def test_network_error_falls_back_safely(self):
        with mock.patch.object(updater, "fetch_remote_version",
                               side_effect=URLError(socket.timeout("timed out"))):
            code = updater.update(root=self.root, out=self.out)
        self.assertEqual(code, 0)
        self.assertIn("확인하지 못했어요", self.text())
        self.assertIn("그대로 실행합니다", self.text())
        self.assertEqual(read(self.root / "server.py"), "# 예전 서버\n")

    def test_timeout_and_http_error_fall_back(self):
        for error in (TimeoutError("timeout"), OSError("net down"), ValueError("bad json"), RuntimeError("boom")):
            self.lines = []
            with mock.patch.object(updater, "fetch_remote_version", side_effect=error):
                code = updater.update(root=self.root, out=self.out)
            self.assertEqual(code, 0, error.__class__.__name__)
            self.assertIn("그대로 실행합니다", self.text())

    def test_download_failure_keeps_local(self):
        with mock.patch.object(updater, "fetch_remote_version", return_value="4.5.0"), \
             mock.patch.object(updater, "download_zip", side_effect=URLError("no zip")):
            code = updater.update(root=self.root, out=self.out)
        self.assertEqual(code, 0)
        self.assertIn("내려받지 못했어요", self.text())
        self.assertEqual(read(self.root / "server.py"), "# 예전 서버\n")

    def test_broken_download_keeps_local(self):
        with mock.patch.object(updater, "fetch_remote_version", return_value="4.5.0"), \
             mock.patch.object(updater, "download_zip", return_value=b"not a zip"):
            code = updater.update(root=self.root, out=self.out)
        self.assertEqual(code, 0)
        self.assertIn("풀지 못했어요", self.text())
        self.assertEqual(read(self.root / "server.py"), "# 예전 서버\n")

    def test_missing_local_version_does_nothing(self):
        root = make_tree({"server.py": "# 서버\n"})
        with mock.patch.object(updater, "fetch_remote_version", return_value="4.5.0"), \
             mock.patch.object(updater, "download_zip", side_effect=AssertionError("내려받으면 안 됨")):
            code = updater.update(root=root, out=self.out)
        self.assertEqual(code, 0)
        self.assertIn("version.json 이 없어", self.text())
        self.assertEqual(read(root / "server.py"), "# 서버\n")

    def test_main_never_raises(self):
        with mock.patch.object(updater, "update", side_effect=RuntimeError("예상 못 한 오류")):
            code = updater.main([])
        self.assertEqual(code, 0)

    def test_check_mode_only_looks(self):
        with mock.patch.object(updater, "fetch_remote_version", return_value="4.5.0"), \
             mock.patch.object(updater, "download_zip", side_effect=AssertionError("내려받으면 안 됨")):
            code = updater.main(["--check"])
        self.assertEqual(code, 0)


class VersionFileTest(unittest.TestCase):
    def test_version_json_matches_code(self):
        """version.json · modules/version.py · 화면 배지가 같은 번호를 보여 줘야 한다."""
        from modules import version
        root = json.loads((BASE / "version.json").read_text(encoding="utf-8"))
        self.assertEqual(root["version"], "4.7.0")
        self.assertEqual(version.VERSION, "4.7.0")
        self.assertEqual(version.DEFAULT_VERSION, "4.7.0")
        self.assertIn("v4.7.0", (BASE / "static" / "index.html").read_text(encoding="utf-8"))
        self.assertIn("updater.py", (BASE / "실행하기.bat").read_text(encoding="utf-8"))

    def test_update_keeps_data_and_brings_fonts(self):
        """자동 업데이트가 data 폴더는 두고 글꼴 파일은 새로 받아 와야 한다."""
        root = make_tree({"version.json": json.dumps({"version": "4.5.0"}),
                          "server.py": "# 예전 서버\n",
                          "data/config.json": '{"gemini_api_key": "지켜야 함"}'})
        data = make_zip({"server.py": "# 새 서버\n",
                         "fonts/Jua-Regular.woff2": "wOF2",
                         "static/fonts.css": "@font-face{}",
                         "data/config.json": '{"gemini_api_key": "새 키"}'})
        written = updater.apply_zip(data, root=root)
        self.assertEqual(read(root / "server.py"), "# 새 서버\n")
        self.assertTrue((root / "fonts" / "Jua-Regular.woff2").is_file())
        self.assertTrue((root / "static" / "fonts.css").is_file())
        self.assertNotIn("data/config.json", written)
        self.assertEqual(read(root / "data" / "config.json"), '{"gemini_api_key": "지켜야 함"}')

    def test_updater_has_no_third_party_import(self):
        """표준 라이브러리만 써야 한다 (pip install 없이 실행)."""
        source = (BASE / "updater.py").read_text(encoding="utf-8")
        for name in ("import requests", "import git", "from packaging", "import yaml"):
            self.assertNotIn(name, source)

    def test_gitignore_covers_user_data(self):
        ignored = (BASE / ".gitignore").read_text(encoding="utf-8")
        for pattern in ("data/", "__pycache__/", "*.py[cod]", ".DS_Store", "*.log"):
            self.assertIn(pattern, ignored)

    def test_version_url_points_at_repo(self):
        self.assertEqual(updater.VERSION_URL,
                         "https://raw.githubusercontent.com/leehaiji0-dev/soso-blog-studio/main/version.json")
        self.assertEqual(updater.ZIP_URL,
                         "https://github.com/leehaiji0-dev/soso-blog-studio/archive/refs/heads/main.zip")


if __name__ == "__main__":
    unittest.main(verbosity=2)
