"""Smoke tests: python3 -m unittest discover -s tests"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

PMAP = os.path.join(os.path.dirname(__file__), "..", "plugins", "you-are-here", "skills", "you-are-here", "scripts", "pmap.py")


def put(path, text, mode="w"):
    with open(path, mode, encoding="utf-8") as f:
        f.write(text)


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def sh(*cmd, cwd=None, env=None, check=True):
    p = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and p.returncode:
        raise AssertionError(f"{cmd} failed:\n{p.stdout}\n{p.stderr}")
    return p


MAP = {
    "project": {"name": "demo", "summary": "demo repo"},
    "milestones": [{"name": "v0.1", "status": "done", "date": "2026-10-01"},
                   {"name": "v0.2", "status": "current", "proposed": True},
                   {"name": "v1", "status": "future"}],
    "remaining": [{"id": "parser", "label": "parser", "status": "in_progress"},
                  {"id": "docs", "label": "docs", "status": "not_started"}],
    "chain": {"nodes": [{"id": "a", "label": "parser", "status": "in_progress", "bottleneck": True},
                        {"id": "b", "label": "release", "status": "not_started"}],
              "edges": [{"from": "a", "to": "b", "kind": "inferred"}]},
    "parts": [{"id": "core", "name": "Core <script>", "status": "in_progress", "summary": "x",
               "progress": {"done": 0, "total": 4, "label": "tasks"}, "evidence": ["`src/core.py`"],
               "paths": ["src"]},
              {"id": "docs", "name": "Docs", "status": "not_started", "inferred": True, "paths": ["docs"]}],
    "next_step": {"title": "finish parser", "why": "blocks release"},
    "decisions": [{"question": "ship?", "default": "no", "deadline": "10-08 10:00", "reversible": True}],
}


class PmapTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = os.path.join(self.tmp.name, "repo")
        self.out = os.path.join(self.tmp.name, "out")
        self.env = {**os.environ, "XDG_CONFIG_HOME": os.path.join(self.tmp.name, "cfg")}
        os.makedirs(os.path.join(self.repo, "src"))
        sh("git", "init", "-q", self.repo)
        for k, v in (("user.email", "t@example.com"), ("user.name", "t")):
            sh("git", "-C", self.repo, "config", k, v)
        put(os.path.join(self.repo, "README.md"), "# demo\n")
        put(os.path.join(self.repo, "src", "core.py"), "x = 1\n")
        sh("git", "-C", self.repo, "add", ".")
        sh("git", "-C", self.repo, "commit", "-qm", "init")

    def tearDown(self):
        self.tmp.cleanup()

    def pmap(self, *args, check=True):
        return sh(sys.executable, PMAP, *args, self.repo, "--out", self.out, env=self.env, check=check)

    def write_map(self, m):
        put(os.path.join(self.out, "map.json"), json.dumps(m))

    def test_full_cycle(self):
        r = self.pmap("collect", "--no-gh")
        self.assertIn("mode: initial", r.stdout)
        facts = json.loads(read(os.path.join(self.out, "facts.json")))
        self.assertEqual(facts["git"]["commits"][0]["subject"], "init")
        self.assertIn("README.md", facts["git"]["doc_hints"])
        self.assertIn("collected_at", facts["git"])
        self.assertFalse(os.path.exists(os.path.join(self.repo, ".project-map")))

        self.write_map(MAP)
        r = self.pmap("render")
        self.assertIn("first render", r.stdout)
        page = read(os.path.join(self.out, "index.html"))
        self.assertNotIn("<script>Core", page.replace("Core &lt;script&gt;", ""))  # escaped
        self.assertIn("Core &lt;script&gt;", page)
        self.assertIn('style="width:0%"', page)  # 0/4 draws an empty bar

        # second round: new commit in src/, part status changes
        put(os.path.join(self.repo, "src", "core.py"), "y = 2\n", "a")
        sh("git", "-C", self.repo, "commit", "-qam", "parser done")
        r = self.pmap("collect", "--no-gh")
        self.assertIn("mode: incremental", r.stdout)
        facts = json.loads(read(os.path.join(self.out, "facts.json")))
        self.assertEqual(facts["delta"]["touched_parts"], {"core": 1})
        self.assertIn("docs", facts["delta"]["untouched_parts"])

        m2 = json.loads(json.dumps(MAP))
        m2["parts"][0].update(status="done", progress={"done": 4, "total": 4, "label": "tasks"})
        self.write_map(m2)
        r = self.pmap("render")
        self.assertIn("changes since previous content update: 1", r.stdout)
        page = read(os.path.join(self.out, "index.html"))
        self.assertIn('class="part done pt-done changed linkable"', page)
        self.assertIn("0/4 → 4/4", page)

    def test_checklist_with_utf8_bom_keeps_first_item(self):
        put(os.path.join(self.repo, "tasks.md"), "\ufeff- [x] Build\n- [ ] Test\ufeff suite\n")
        self.pmap("collect", "--no-gh")
        plans = json.loads(read(os.path.join(self.out, "facts.json")))["plans"]
        self.assertEqual([(p["done"], p["total"], p["open"]) for p in plans],
                         [(1, 2, ["Test\ufeff suite"])])

    def test_taskmaster_with_utf8_bom_keeps_plan(self):
        tasks = os.path.join(self.repo, ".taskmaster", "tasks")
        os.makedirs(tasks)
        data = {"master": {"tasks": [{"id": 1, "status": "done"},
                                     {"id": 2, "title": "Test\ufeff suite", "status": "pending"}]}}
        put(os.path.join(tasks, "tasks.json"), "\ufeff" + json.dumps(data, ensure_ascii=False))
        self.pmap("collect", "--no-gh")
        plans = json.loads(read(os.path.join(self.out, "facts.json")))["plans"]
        self.assertEqual([(p["done"], p["total"], p["open"]) for p in plans],
                         [(1, 2, ["#2 Test\ufeff suite (pending)"])])

    def test_checklists_ignore_fenced_examples(self):
        put(os.path.join(self.repo, "tasks.md"), (
            "- [x] Real done\n"
            "````markdown\n"
            "- [ ] Not a task\n"
            "```\n"
            "- [x] Still inside the fence\n"
            "````\n"
            "~~~markdown\n"
            "### Task 12: example heading\n"
            "~~~\n"
            "- [ ] Real remaining\n"
        ))
        self.pmap("collect", "--no-gh")
        facts = json.loads(read(os.path.join(self.out, "facts.json")))
        plan = next(p for p in facts["plans"] if p["path"] == "tasks.md")
        self.assertEqual((plan["done"], plan["total"], plan["open"]), (1, 2, ["Real remaining"]))

    def test_checklist_backtick_info_must_be_valid(self):
        put(os.path.join(self.repo, "tasks.md"), (
            "- [x] Completed\n"
            "```invalid `annotation`\n"
            "- [ ] Actual task\n"
            "~~~label `annotation`\n"
            "- [ ] Example, not a task\n"
            "~~~\n"
        ))
        self.pmap("collect", "--no-gh")
        facts = json.loads(read(os.path.join(self.out, "facts.json")))
        plan = next(p for p in facts["plans"] if p["path"] == "tasks.md")
        self.assertEqual((plan["done"], plan["total"], plan["open"]),
                         (1, 2, ["Actual task"]), "invalid backtick fence hid a task")

    def test_recent_commits_keep_distinct_shas_with_the_same_subject(self):
        for _ in range(7):
            sh("git", "-C", self.repo, "commit", "--allow-empty", "-qm", "Refresh examples")
        result = sh("git", "-C", self.repo, "log", "-7", "--format=%h")
        shas = [s[:7] for s in result.stdout.splitlines()]
        self.assertEqual(len(set(shas)), 7)

        self.pmap("collect", "--no-gh")
        self.write_map(MAP)
        self.pmap("render")
        page = read(os.path.join(self.out, "index.html"))
        recent = page.split('<ul class="commits">', 1)[1].split("</ul>", 1)[0]
        shown = [item.partition("</span> ")[2].split(" ", 1)[0] for item in recent.split("</li>")[:-1]]
        self.assertEqual(shown, shas[:6])


    def test_status(self):
        r = self.pmap("status")
        self.assertTrue(r.stdout.startswith("none"))
        self.pmap("collect", "--no-gh")
        self.write_map(MAP)
        self.pmap("render")
        self.assertTrue(self.pmap("status").stdout.startswith("fresh"))
        sh("git", "-C", self.repo, "commit", "-q", "--allow-empty", "-m", "c2",
           env={**self.env, "GIT_COMMITTER_DATE": "2099-01-01T00:00:00+00:00"})
        self.assertTrue(self.pmap("status").stdout.startswith("stale"))  # one commit can change the next step
        sh("git", "-C", self.repo, "tag", "v9")
        r = self.pmap("status", "--json")
        st = json.loads(r.stdout)
        self.assertEqual(st["status"], "stale")
        self.assertEqual(st["scope"], "git")
        self.assertIsNone(st["github_collected_at"])
        self.assertIn("git only", self.pmap("status").stdout)
        self.assertEqual(st["new_tags"], ["v9"])

    def test_worktree_and_chain_delta(self):
        self.pmap("collect", "--no-gh")
        self.write_map(MAP)
        self.pmap("render")
        put(os.path.join(self.repo, "src", "new.py"), "z = 3\n")   # uncommitted edit under part "core"
        self.pmap("collect", "--no-gh")
        dl = json.loads(read(os.path.join(self.out, "facts.json")))["delta"]
        self.assertEqual(dl["worktree_changed"], ["src/new.py"])
        self.assertEqual(dl["touched_parts"], {"core": 1})
        m2 = json.loads(json.dumps(MAP))
        m2["chain"]["nodes"][0]["bottleneck"] = False
        m2["chain"]["nodes"][1].update(bottleneck=True, status="stuck")
        m2["remaining"][0]["status"] = "done"
        self.write_map(m2)
        out = self.pmap("render").stdout
        self.assertIn("parser → release", out)        # bottleneck moved
        self.assertIn("release: 未开始 → 卡住", out)   # chain node status
        self.assertIn("parser: 进行中 → 完成", out)     # explicit completion
        self.pmap("collect", "--no-gh")                # baseline promoted: no worktree change now
        dl = json.loads(read(os.path.join(self.out, "facts.json")))["delta"]
        self.assertEqual(dl["worktree_changed"], [])

    def test_staged_rename_touches_source_and_destination_modules(self):
        self.pmap("collect", "--no-gh")
        self.write_map(MAP)
        self.pmap("render")
        os.makedirs(os.path.join(self.repo, "docs"))
        sh("git", "-C", self.repo, "config", "status.renames", "true")
        sh("git", "-C", self.repo, "mv", "src/core.py", "docs/core.py")
        self.pmap("collect", "--no-gh")

        facts = json.loads(read(os.path.join(self.out, "facts.json")))
        worktree = facts["git"]["worktree"]
        self.assertEqual(worktree["modified"], 1)
        self.assertEqual(worktree["paths"], ["docs/core.py"])
        self.assertEqual(facts["delta"]["worktree_changed"], ["docs/core.py", "src/core.py"])
        self.assertEqual(facts["delta"]["touched_parts"], {"core": 1, "docs": 1})

    def test_github_delta(self):
        sys.path.insert(0, os.path.dirname(PMAP))
        import pmap
        old = {"prs": [{"number": 1, "title": "a", "checks": {"pass": 1, "fail": 0, "pending": 2}},
                       {"number": 2, "title": "b", "checks": {}}],
               "issues": [{"number": 5, "title": "x"}], "default_branch_runs": [{"id": 9}]}
        new = {"prs": [{"number": 1, "title": "a", "checks": {"pass": 3, "fail": 0, "pending": 0}},
                       {"number": 3, "title": "c", "checks": {}}],
               "issues": [{"number": 6, "title": "y"}],
               "default_branch_runs": [{"id": 10, "workflow": "CI", "sha": "abc1234", "conclusion": "success", "status": "completed"}, {"id": 9}]}
        d = pmap.github_delta(old, new)
        self.assertEqual(d["prs_opened"], ["#3 c"])
        self.assertEqual(d["prs_no_longer_listed"], ["#2 b"])
        self.assertIn("checks", d["prs_changed"][0])
        self.assertEqual(d["issues_no_longer_listed"], ["#5"])
        self.assertEqual(d["new_ci_runs"], ["CI abc1234: success"])
        self.assertEqual(pmap.github_delta(new, new), "no changes")

    def test_validation_errors(self):
        self.pmap("collect", "--no-gh")
        bad = json.loads(json.dumps(MAP))
        bad["parts"][0]["status"] = "stuck"           # stuck without waiting_on
        bad["parts"][1].pop("inferred")                # no evidence, not inferred
        bad["milestones"][2]["status"] = "current"     # two current
        bad["chain"]["edges"][0]["kind"] = "evidence"  # evidence without why
        self.write_map(bad)
        r = self.pmap("render", check=False)
        self.assertEqual(r.returncode, 1)
        for frag in ("waiting_on", "evidence[] or mark inferred", "at most one", "edges[0].why"):
            self.assertIn(frag, r.stdout)

    def test_validate_checks_local_decision_deadlines(self):
        self.pmap("collect", "--no-gh")
        m = json.loads(json.dumps(MAP))
        m["generated_at"] = "2026-10-01T10:00:00+00:00"
        for value in ("2026-10-09T12:00:00Z", "10-09 12:00", "12:00", "",
                      "tomorrow", "02-30 12:00", "29:00", "   "):
            with self.subTest(deadline=value):
                m["decisions"][0]["deadline"] = value
                self.write_map(m)
                result = self.pmap("validate", check=False)
                if value in ("2026-10-09T12:00:00Z", "10-09 12:00", "12:00", ""):
                    self.assertEqual(result.returncode, 0, result.stdout)
                else:
                    self.assertEqual(result.returncode, 1, result.stdout)
                    self.assertIn("deadline: use an ISO timestamp", result.stdout)

    def test_page_interactions(self):
        self.pmap("collect", "--no-gh")
        m = json.loads(json.dumps(MAP))
        m["parts"][0].update(status="stuck", waiting_on="the parser")
        m["parts"][1].update(status="done")
        m["decisions"] = [{
            "id": "ship", "question": "ship?", "default": "no",
            "options": ["no", "yes"], "deadline": "2026-10-08T10:00:00+08:00", "reversible": True,
        }]
        m["chain"]["nodes"][0]["part"] = "core"
        m["chain"]["nodes"].append({
            "id": "alt", "label": "hold", "status": "not_started",
            "if": {"decision": "ship", "option": 1}, "part": "docs",
        })
        m["remaining"][0]["part"] = "core"
        self.write_map(m)
        facts = json.loads(read(os.path.join(self.out, "facts.json")))
        facts["delta"] = {"unmapped_files": ["notes/x.md"], "touched_parts": {}, "worktree_changed": [],
                          "untouched_parts": []}
        put(os.path.join(self.out, "facts.json"), json.dumps(facts))
        self.pmap("render")
        page = read(os.path.join(self.out, "index.html"))
        self.assertIn('data-link="core"', page)
        self.assertIn('data-filter="changed"', page)
        self.assertIn('class="act accept"', page)
        self.assertIn('id="pin"', page)
        self.assertIn("notes/x.md", page)
        self.assertIn("chain-alt", page)
        self.assertIn("prefers-reduced-motion", page)
        self.assertIn('<p class="wait">the parser</p>', page)
        self.assertIn('id="part-dialog"', page)
        self.assertNotIn('class="done-row"', page)
        self.assertIn('data-kind="file"', page)
        self.assertRegex(page, r'<time data-deadline="2026-10-08T10:00:00\+08:00">10-08 \d\d:00</time>')  # local time
        m["parts"][1]["status"] = "in_progress"  # a second, different snapshot in the same second
        self.write_map(m)
        self.pmap("render")
        page = read(os.path.join(self.out, "index.html"))
        self.assertIn('id="scrub"', page)

    def test_irreversible_decision_waits(self):
        self.pmap("collect", "--no-gh")
        m = json.loads(json.dumps(MAP))
        m["decisions"] = [{"question": "merge #140?", "default": "merge", "deadline": "10:00"}]
        self.write_map(m)
        r = self.pmap("render", check=False)
        self.assertEqual(r.returncode, 1)
        self.assertIn("only for reversible choices", r.stdout)
        m["decisions"][0].pop("deadline")
        self.write_map(m)
        self.pmap("render")
        self.assertIn('class="tag waits"', read(os.path.join(self.out, "index.html")))

    def test_identical_snapshots_collapse(self):
        self.pmap("collect", "--no-gh")
        self.write_map(MAP)
        self.pmap("render")
        self.pmap("render")
        self.assertNotIn('id="scrub"', read(os.path.join(self.out, "index.html")))

    def test_render_table_keeps_zero_and_false_distinct_from_blank(self):
        self.pmap("collect", "--no-gh")
        self.write_map({**MAP, "panels": [{
            "title": "Checklist totals",
            "kind": "table",
            "columns": ["Count", "Enabled", "Not collected", "Note"],
            "rows": [[0, False, None, ""], [2, True, None, "Ready"]],
        }]})
        self.pmap("render")
        page = read(os.path.join(self.out, "index.html"))
        body = page.split("</thead><tbody>", 1)[1].split("</tbody>", 1)[0]
        self.assertEqual(
            body,
            "<tr><td>0</td><td>False</td><td></td><td></td></tr>"
            "<tr><td>2</td><td>True</td><td></td><td>Ready</td></tr>",
        )


    def test_fork_validation(self):
        self.pmap("collect", "--no-gh")
        bad = json.loads(json.dumps(MAP))
        bad["decisions"] = [{"id": "ship", "question": "ship?", "default": "maybe", "options": ["no", "yes"]}]
        bad["chain"]["nodes"][0]["if"] = {"decision": "ship", "option": 3}
        bad["chain"]["nodes"][0]["part"] = "missing"
        self.write_map(bad)
        r = self.pmap("render", check=False)
        self.assertEqual(r.returncode, 1)
        for frag in ("must be one of options", "out of range", "unknown part id"):
            self.assertIn(frag, r.stdout)

    def test_style_persists(self):
        sh(sys.executable, PMAP, "style", "--theme", "light", "--accent", "#ff8800", env=self.env)
        self.pmap("collect", "--no-gh")
        self.write_map(MAP)
        self.pmap("render")
        page = read(os.path.join(self.out, "index.html"))
        self.assertIn('data-theme="light"', page)
        self.assertIn("--accent:#ff8800", page)


if __name__ == "__main__":
    unittest.main()
