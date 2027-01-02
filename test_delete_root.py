import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import goto


class DeleteRootTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        base = Path(folder.name)
        self.local = base / "local"
        self.shared = base / "global"
        self.local.mkdir()
        self.shared.mkdir()
        self.target = base / "working directory"
        self.target.mkdir()
        (self.target / "file").write_text("keep me")
        config = base / "config.json"
        config.write_text(json.dumps({"current_root": "current"}))
        locations = patch.multiple(
            goto, LOCAL_ROOTS_DIR=str(self.local),
            GLOBAL_ROOTS_DIR=str(self.shared), CONFIG_FILEPATH=str(config)
        )
        locations.start()
        self.addCleanup(locations.stop)

    def save_root(self, folder, name, defaults=()):
        config = folder / (name + ".json")
        config.write_text(json.dumps({
            "root": name, "path": str(self.target),
            "defaults": defaults, "shortcuts": {}
        }))
        return config

    def run_command(self, *args):
        self.errors = io.StringIO()
        with patch("sys.argv", ["goto", *args]), \
                patch("sys.stdout", io.StringIO()), \
                patch("sys.stderr", self.errors):
            goto.main()

    def test_delete_removes_only_the_selected_configuration(self):
        local = self.save_root(self.local, "work")
        shared = self.save_root(self.shared, "work")
        self.run_command("--delete", "work")
        self.assertFalse(local.exists())
        self.assertTrue(shared.exists())
        self.run_command("-g", "-d", "work")
        self.assertFalse(shared.exists())
        self.assertEqual((self.target / "file").read_text(), "keep me")

    def test_local_delete_without_global_roots_directory(self):
        self.shared.rmdir()  # --setup creates only the local roots directory.
        local = self.save_root(self.local, "work")
        self.run_command("--delete", "work")
        self.assertFalse(local.exists())
        self.assertFalse(self.shared.exists())

    def test_active_and_inherited_roots_are_protected(self):
        current = self.save_root(self.local, "current", ["base"])
        inherited = self.save_root(self.shared, "base")
        for args, reason in [
            (("-d", "current"), "Set a different current root"),
            (("-g", "-d", "base"), "still uses base as a default"),
        ]:
            with self.subTest(args=args), self.assertRaises(SystemExit) as error:
                self.run_command(*args)
            self.assertNotEqual(error.exception.code, 0)
            self.assertIn(reason, self.errors.getvalue())
        self.assertTrue(current.exists())
        self.assertTrue(inherited.exists())

    def test_local_delete_never_falls_back_to_global(self):
        shared = self.save_root(self.shared, "work")
        with self.assertRaises(SystemExit):
            self.run_command("-d", "work")
        self.assertIn("No local root named work", self.errors.getvalue())
        self.assertTrue(shared.exists())

    def test_unknown_name_cannot_address_an_arbitrary_file(self):
        shared = self.save_root(self.shared, "work")
        with self.assertRaises(SystemExit) as error:
            self.run_command("-d", "../global/work")
        self.assertNotEqual(error.exception.code, 0)
        self.assertIn("No local root named", self.errors.getvalue())
        self.assertTrue(shared.exists())
