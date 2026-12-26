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

    def test_replay_caps_distinct_updates_after_duplicate_snapshots(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Repo(tmp)
            history = os.path.join(repo.out, "history")
            os.makedirs(history)
            m = copy.deepcopy(MAP)
            m["style"] = {"lang": "en"}

            # A long run has many repeated renders plus unreadable and empty
            # historical imports. Preserve the last eight *distinct* updates.
            for n in range(16):
                m["remaining"][0]["label"] = "task {}".format(n)
                for duplicate in range(3):
                    m["generated_at"] = "2026-10-{:02d}T12:00:0{}+00:00".format(n + 1, duplicate)
                    with open(os.path.join(history, "{:03d}-{}.json".format(n, duplicate)), "w", encoding="utf-8") as f:
                        json.dump(m, f)
                with open(os.path.join(history, "{:03d}-3.json".format(n)), "w", encoding="utf-8") as f:
                    f.write("not JSON")
                with open(os.path.join(history, "{:03d}-4.json".format(n)), "w", encoding="utf-8") as f:
                    json.dump({"parts": []}, f)
            m["generated_at"] = "2026-10-16T12:00:09+00:00"
            repo.write_map(m)
            repo.pmap("render")
            page = read(os.path.join(repo.out, "index.html"))
            data = json.loads(page.split('id="yah">', 1)[1].split("</script>", 1)[0])
            frames = data["frames"]
            self.assertEqual(len(frames), 8)
            self.assertEqual([f["changes"] for f in frames], [
                ["Remaining: task {} → task {}".format(n - 1, n)] for n in range(8, 16)
            ])
            self.assertEqual(frames[0]["t"], "2026-10-09T12:00:02+00:00")
            self.assertEqual(frames[-1]["t"], m["generated_at"])
