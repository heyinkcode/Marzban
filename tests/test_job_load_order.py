"""A database-first glob order must not import partially initialized ORM models."""
from pathlib import Path
import subprocess
import sys
import unittest


class JobLoadOrderTests(unittest.TestCase):
    def test_database_job_listed_first(self):
        # Bootstrap uses an isolated test configuration and mock Xray executable.
        result = subprocess.run([sys.executable, "-B", "-c", """
import glob, os, sys
sys.path[:0] = [os.getcwd(), os.path.abspath('tests')]
real_glob = glob.glob
def database_first(pattern, *args, **kwargs):
    paths = real_glob(pattern, *args, **kwargs)
    if os.path.basename(os.path.dirname(str(pattern))) == 'jobs':
        return sorted(paths, key=lambda p: os.path.basename(p) != 'remove_expired_users.py')
    return paths
glob.glob = database_first
import test_user_device_limit
from app.db.models import NodeEgress
"""], cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True, timeout=40)
        self.assertEqual(result.returncode, 0, result.stderr)
