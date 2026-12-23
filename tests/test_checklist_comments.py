"""Visible Markdown plan tasks remain distinct from hidden block comments."""
import tempfile
import unittest

from test_regressions import Repo


class ChecklistComments(unittest.TestCase):
    def test_collect_ignores_comment_tasks_without_disrupting_fences(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Repo(tmp)
            repo.commit("TODO.md", (
                "- [x] Visible completed\n"
                "<!-- hidden single line: [x] example -->\n"
                "  <!-- private draft tasks\n"
                "- [x] Hidden completed\n"
                "- [ ] Hidden remaining\n"
                "~~~markdown\n"  # fence marker inside a comment must not consume the visible tasks
                "  -->\n"
                "- [ ] Visible remaining\n"
                "```markdown\n"
                "<!-- literal comment example without end marker\n"
                "- [ ] Fenced example\n"
                "```\n"
                "- [ ] Visible after fence\n"
            ), "synthetic plan")
            repo.pmap("collect", "--no-gh")
            plans = repo.facts()["plans"]
            self.assertEqual(len(plans), 1)
            plan = plans[0]
            self.assertEqual((plan["done"], plan["total"], plan["open"]),
                             (1, 3, ["Visible remaining", "Visible after fence"]))

    def test_collect_ignores_hidden_task_headings_and_unclosed_comments(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Repo(tmp)
            repo.commit("PLAN.md", (
                "<!--\n"
                "## Task 1 Hidden draft\n"
                "-->\n"
                "## Task 2 Visible heading\n"
                "<!-- unclosed draft\n"
                "## Task 3 Hidden draft\n"
                "- [ ] Hidden checkbox\n"
            ), "synthetic heading plan")
            repo.pmap("collect", "--no-gh")
            plans = repo.facts()["plans"]
            self.assertEqual(len(plans), 1)
            plan = plans[0]
            self.assertEqual((plan["done"], plan["total"], plan["open"]),
                             (None, 1, ["Task 2 Visible heading"]))

    def test_collect_counts_ordered_task_lists(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Repo(tmp)
            repo.commit("TODO.md", (
                "1. [x] Finished first step\n"
                "2. [ ] Next step\n"
                "   1) [X] Finished nested step\n"
                "   2) [ ] Next nested step\n"
                "3. Ordinary numbered list item\n"
                "<!--\n"
                "4. [ ] Hidden task\n"
                "-->\n"
                "```markdown\n"
                "5. [ ] Fenced task example\n"
                "```\n"
            ), "synthetic ordered plan")
            repo.commit("PLAN.md", (
                "- [x] Finished unordered task\n"
                "1. [ ] Remaining ordered task\n"
                "+ [ ] Remaining unordered task\n"
                "1234567890. [ ] Not a Markdown list marker\n"
            ), "synthetic mixed plan")
            repo.pmap("collect", "--no-gh")
            plans = {plan["path"]: plan for plan in repo.facts()["plans"]}
            self.assertIn("TODO.md", plans)
            ordered = plans["TODO.md"]
            self.assertEqual((ordered["done"], ordered["total"], ordered["open"]),
                             (2, 4, ["Next step", "Next nested step"]))
            mixed = plans["PLAN.md"]
            self.assertEqual((mixed["done"], mixed["total"], mixed["open"]),
                             (1, 3, ["Remaining ordered task", "Remaining unordered task"]))
