"""A remaining-task edit must survive a subsequent project-map refresh."""
import copy
import json
import os
import tempfile
import unittest

from test_regressions import MAP, Repo, read


class RemainingHistory(unittest.TestCase):
    def test_replay_preserves_task_only_updates_without_repeating_them(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Repo(tmp)
            os.makedirs(repo.out)
            m = copy.deepcopy(MAP)
            m["style"] = {"lang": "en"}

            def render():
                repo.write_map(m)
                repo.pmap("render")
                page = read(os.path.join(repo.out, "index.html"))
                data = page.split('id="yah">', 1)[1].split("</script>", 1)[0]
                return json.loads(data)["frames"]

            self.assertEqual(len(render()), 1)
            m["remaining"][0]["status"] = "done"
            render()
            m["remaining"][1]["label"] = "guide"
            render()
            m["remaining"].pop(0)
            render()
            m["remaining"].append({"id": "qa", "label": "checks", "status": "not_started"})
            render()
            m["style"]["theme"] = "light"
            frames = render()
            self.assertEqual([f["changes"] for f in frames], [
                [],
                ["Remaining: parser: In progress → Done"],
                ["Remaining: docs → guide"],
                ["Remaining: parser: Removed"],
                ["Remaining: + checks"],
            ])
