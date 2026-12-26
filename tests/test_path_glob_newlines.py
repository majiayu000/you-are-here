"""Path globs must match complete Git paths, including literal newlines."""
import copy
import os
import tempfile
import unittest

from test_pmap import MAP
from test_regressions import Repo, pmap


class PathGlobNewlines(unittest.TestCase):
    def test_glob_rejects_trailing_newline_after_extension(self):
        match = pmap.path_matcher(["src/**/*.ts"])
        self.assertTrue(match("src/main.ts"))
        self.assertTrue(match("src/nested/main.ts"))
        self.assertFalse(match("src/main.ts\n"))
        self.assertFalse(match("src/nested/main.ts\n"))

    def test_recursive_glob_matches_newline_in_directory_and_descendant(self):
        self.assertTrue(pmap.path_matcher(["src/**/*.ts"])("src/line\nbreak/main.ts"))
        # A glob identifying a directory covers its descendants, including LF.
        self.assertTrue(pmap.path_matcher(["src/module*"])("src/module-a/line\nbreak.py"))
        self.assertFalse(pmap.path_matcher(["src/*.ts"])("src/line\nbreak/main.ts"))
        self.assertTrue(pmap.path_matcher(["src/*.ts"])("src/line\nbreak.ts"))

    def test_basename_globs_and_segment_boundaries(self):
        for pattern, paths in (
            ("*.ts", {"line\nbreak.ts": True, "normal.ts": True,
                      "nested/main.ts": False, "normal.tsx": False}),
            ("src/**/main.ts", {"src/main.ts": True, "src/deep/nested/main.ts": True,
                               "src-other/main.ts": False, "src/main.tsx": False}),
            ("src/[ab]?.ts", {"src/a\n.ts": True, "src/ax.ts": True,
                             "src/ab/z.ts": False, "src/cx.ts": False}),
        ):
            match = pmap.path_matcher([pattern])
            for path, expected in paths.items():
                with self.subTest(pattern=pattern, path=path):
                    self.assertEqual(match(path), expected)

    @unittest.skipIf(os.name == "nt", "Windows does not allow LF in file names")
    def test_actual_git_incremental_parts_keep_exact_glob_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Repo(tmp)
            repo.commit("src/main.ts", "baseline", "init")
            model = copy.deepcopy(MAP)
            model["parts"][0]["paths"] = ["src/**/*.ts"]
            repo.cycle(model)
            changed = ["src/line\nbreak/inside.ts", "src/nested/normal.ts",
                       "src/not-a-ts-file.ts\n"]
            for name in changed:
                repo.commit(name, "change", "synthetic change")
            repo.pmap("collect", "--no-gh")
            facts = repo.facts()
            self.assertEqual(facts["git"]["changed_files"], sorted(changed))
            self.assertEqual(facts["delta"]["touched_parts"], {"core": 2})
            self.assertEqual(facts["delta"]["unmapped_files"], [changed[-1]])
