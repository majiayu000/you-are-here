"""Windows refuses to open a lock file whose deletion is still pending. That is a moment to wait, not a crash."""
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "plugins", "you-are-here", "skills", "you-are-here", "scripts"))
import pmap_storage  # noqa: E402


class LockReleaseRace(unittest.TestCase):
    def take(self, os_name, refusals):
        real, calls = os.open, []

        def refuse(path, *args, **kw):
            if str(path).endswith(".lock"):
                calls.append(path)
                if len(calls) <= refusals:
                    raise PermissionError(13, "Permission denied")
            return real(path, *args, **kw)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(pmap_storage.os, "name", os_name), \
                mock.patch.object(pmap_storage.os, "open", refuse), mock.patch.object(pmap_storage.time, "sleep"):
            with pmap_storage.locked(d):
                self.assertTrue(os.path.exists(os.path.join(d, ".lock")))
            self.assertFalse(os.path.exists(os.path.join(d, ".lock")))

    def test_waits_for_a_pending_delete_on_windows(self):
        self.take("nt", 3)

    def test_a_real_permission_problem_still_shows(self):
        with self.assertRaises(PermissionError):
            self.take("posix", 1)


if __name__ == "__main__":
    unittest.main()
