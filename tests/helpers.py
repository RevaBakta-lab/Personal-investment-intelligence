"""Bantuan tes: database sementara untuk setiap tes."""
import os
import tempfile
import unittest
from pathlib import Path

from database.db import init_db


class DbTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old = os.environ.get("DB_PATH")
        os.environ["DB_PATH"] = str(Path(self._tmp.name) / "test.db")
        init_db()

    def tearDown(self):
        if self._old is None:
            os.environ.pop("DB_PATH", None)
        else:
            os.environ["DB_PATH"] = self._old
        self._tmp.cleanup()
