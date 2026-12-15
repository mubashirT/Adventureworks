"""Checks that invalid reset bundles cannot start a destructive operation."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from database_reset import reset_adventureworks, BASELINE


class ResetAssetTests(unittest.TestCase):
    def test_bad_checksum_rejected_before_database_connection(self):
        with tempfile.TemporaryDirectory() as folder:
            directory=Path(folder)
            (directory/'manifest.json').write_bytes((BASELINE/'manifest.json').read_bytes())
            (directory/'original-sqlite.zip').write_bytes(b'not the original snapshot')
            with patch('database_reset.managed_database') as connect:
                with self.assertRaisesRegex(ValueError,'checksum'):
                    reset_adventureworks(backend='sqlite',baseline=directory)
                connect.assert_not_called()

    def test_missing_bundle_rejected_before_database_connection(self):
        with tempfile.TemporaryDirectory() as folder, patch('database_reset.managed_database') as connect:
            with self.assertRaisesRegex(ValueError,'reset assets are unavailable'):
                reset_adventureworks(backend='postgres',baseline=folder)
            connect.assert_not_called()
