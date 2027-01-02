"""Failed builds and failed promotions must preserve the last good output pair."""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

module_path = Path(__file__).resolve().parents[1] / 'automation/national-venturing-dashboard/build_national_venturing_dashboard.py'
spec = importlib.util.spec_from_file_location('dashboard_builder', module_path)
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class BuildStagingTests(unittest.TestCase):
    def seed(self, root, value, timestamp='original'):
        root.mkdir(exist_ok=True)
        (root / 'dashboard-data.json').write_text(json.dumps({'meta': {'generatedAt': timestamp}, 'value': value}))
        (root / 'crews.csv').write_text(str(value))

    def test_validation_failure_never_replaces_existing_outputs(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.seed(root / 'data', 'last-good')
            before = {p.name: p.read_bytes() for p in (root / 'data').iterdir()}
            with patch.object(builder, 'REPO', root), patch.object(builder.subprocess, 'run'), patch.object(builder, 'validate_snapshot', side_effect=ValueError('invalid source')), patch('sys.argv', ['builder', '--source', str(root / 'source.xlsx')]):
                with self.assertRaisesRegex(ValueError, 'invalid source'):
                    builder.main()
            self.assertEqual({p.name: p.read_bytes() for p in (root / 'data').iterdir()}, before)
            self.assertFalse(list(root.glob('.venturing-build-*')))

    def test_timestamp_only_rebuild_preserves_identical_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.seed(root / 'data', 'same')
            self.seed(root / 'stage', 'same', 'new timestamp')
            before = (root / 'data/dashboard-data.json').read_bytes()
            self.assertFalse(builder.promote_outputs(root / 'stage', root / 'data'))
            self.assertEqual((root / 'data/dashboard-data.json').read_bytes(), before)

    def test_second_replace_failure_rolls_back_first_file(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.seed(root / 'data', 'last-good')
            self.seed(root / 'stage', 'changed')
            before = {p.name: p.read_bytes() for p in (root / 'data').iterdir()}
            replace = os.replace
            def fail_second(source, destination):
                if source == root / 'stage/crews.csv':
                    raise OSError('simulated replacement failure')
                replace(source, destination)
            with patch.object(builder.os, 'replace', side_effect=fail_second):
                with self.assertRaisesRegex(OSError, 'replacement failure'):
                    builder.promote_outputs(root / 'stage', root / 'data')
            self.assertEqual({p.name: p.read_bytes() for p in (root / 'data').iterdir()}, before)
