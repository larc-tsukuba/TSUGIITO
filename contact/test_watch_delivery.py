import unittest
from unittest.mock import patch
import watch_delivery as watch


class WatchTests(unittest.TestCase):
    def run_check(self, waiting=True, private=True, active=True, busy=False, dry=False):
        info = '{"private":true,"full_name":"akikuno/TSUGIITO-contact"}' if private else '{"private":false}'
        state = '{"state":"active"}' if active else '{"state":"disabled_manually"}'
        runs = '{"workflow_runs":[{"status":"queued"}]}' if busy else '{"workflow_runs":[]}'
        with patch.object(watch, "ready", return_value=waiting), patch.object(
            watch, "gh", side_effect=[info, state, runs, ""]
        ) as cli:
            self.cli = cli
            return watch.check(None, dry_run=dry)

    def test_idle(self):
        self.assertEqual(self.run_check(waiting=False), "idle")
        self.cli.assert_not_called()

    def test_only_the_expected_private_repository(self):
        for settings in (dict(private=False), dict(active=False)):
            with self.assertRaises(RuntimeError):
                self.run_check(**settings)
            self.assertTrue(all(call.args[0] == "api" for call in self.cli.call_args_list))

    def test_busy_and_dry_run_never_dispatch(self):
        self.assertEqual(self.run_check(busy=True), "busy")
        self.assertEqual(self.cli.call_count, 3)
        self.assertEqual(self.run_check(dry=True), "ready")
        self.assertEqual(self.cli.call_count, 3)

    def test_dispatch_once_without_synthetic_message(self):
        self.assertEqual(self.run_check(), "dispatched")
        self.assertEqual(self.cli.call_count, 4)
        self.cli.assert_called_with("workflow", "run", "deliver.yml", "--repo",
                                    watch.REPO, "--ref", "main", "-f", "check=false")


if __name__ == "__main__":
    unittest.main()
