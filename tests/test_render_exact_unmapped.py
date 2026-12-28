"""A map's rendered stray paths agree with collection and current ownership."""
import copy
import os
import re
import tempfile
import unittest
from pathlib import Path

from test_pmap import MAP
from test_regressions import Repo


class ExactUnmapped(unittest.TestCase):
    @unittest.skipIf(os.name == "nt", "Windows forbids trailing spaces and quotes in filenames")
    def test_incremental_render_uses_literal_paths_and_globs(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = Repo(tmp)
            r.commit("src/core.py", "base", "init")
            model = copy.deepcopy(MAP)
            model["parts"][0]["paths"] = ["src/**/*.py"]
            r.cycle(model)
            for path in ["src/covered.py", "misc/old -> report.py", "misc/edge ", '"quote"']:
                r.commit(path, "new", "synthetic change")
            r.pmap("collect", "--no-gh")
            facts = r.facts()
            self.assertEqual(facts["delta"]["unmapped_files"],
                             ['"quote"', "misc/edge ", "misc/old -> report.py"])
            # A covered worktree change should not appear as unmapped either.
            Path(r.dir, "src/covered.py").write_text("modified")
            r.pmap("collect", "--no-gh")
            r.write_map(model)
            r.pmap("render")
            page = Path(r.out, "index.html").read_text()
            chips = re.findall(r"<li><code>(.*?)</code></li>", page)
            self.assertEqual(chips, ["&quot;quote&quot;", "misc/edge ", "misc/old -&gt; report.py"])
