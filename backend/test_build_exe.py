"""The release archive of the built program: one zip with the program folder at its top."""

import tempfile
import unittest
import zipfile
from pathlib import Path

from backend import build_exe


class ReleaseArchiveTests(unittest.TestCase):
    def test_archive_holds_the_program_folder_with_all_its_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            dist = Path(tmp)
            program = dist / "API-Lab"
            (program / "_internal").mkdir(parents=True)
            (program / "API-Lab.exe").write_bytes(b"exe")
            (program / "_internal" / "data.bin").write_bytes(b"data")
            archive = dist / "API-Lab-release.zip"
            build_exe.make_release_archive(program, archive)
            with zipfile.ZipFile(archive) as zipped:
                names = sorted(zipped.namelist())
            self.assertEqual(names, ["API-Lab/API-Lab.exe", "API-Lab/_internal/data.bin"])

    def test_an_old_archive_is_replaced(self):
        with tempfile.TemporaryDirectory() as tmp:
            dist = Path(tmp)
            program = dist / "API-Lab"
            program.mkdir()
            (program / "API-Lab.exe").write_bytes(b"new")
            archive = dist / "API-Lab-release.zip"
            archive.write_bytes(b"old, not a zip")
            build_exe.make_release_archive(program, archive)
            with zipfile.ZipFile(archive) as zipped:
                self.assertEqual(zipped.read("API-Lab/API-Lab.exe"), b"new")


if __name__ == "__main__":
    unittest.main()
