import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/harness"))

from agent import AgentFailure, CLI_VERSION, build_cli_image, prepare_cli


class CopilotRuntimeTests(unittest.TestCase):
    def test_prebuilt_local_image_requires_no_runtime_setup(self):
        with patch("agent.os", SimpleNamespace(environ={})), patch("agent.build_cli_image") as build:
            self.assertEqual(prepare_cli("planner"), f"echo-copilot:{CLI_VERSION}")
        build.assert_not_called()

    def test_missing_credential_stops_before_a_container_build(self):
        with patch("agent.os", SimpleNamespace(environ={"ECHO_BUILD_COPILOT_IMAGE": "true"})), \
                patch("agent.build_cli_image") as build:
            with self.assertRaises(AgentFailure) as failure:
                prepare_cli("planner")
        self.assertEqual(failure.exception.category, "authentication")
        build.assert_not_called()

    def test_runtime_build_uses_only_the_trusted_recipe_and_is_cached(self):
        recipe = "FROM fixture\n"
        image = "sha256:" + "a" * 64

        def fake_build(command, **_):
            context = Path(command[-1])
            self.assertEqual(sorted(member.name for member in context.iterdir()), ["Dockerfile"])
            self.assertEqual((context / "Dockerfile").read_text(encoding="utf-8"), recipe)
            Path(command[command.index("--iidfile") + 1]).write_text(image, encoding="ascii")

        with tempfile.TemporaryDirectory() as temporary, patch("agent.subprocess.run", side_effect=fake_build) as run:
            repo = Path(temporary)
            dockerfile = repo / "tools/harness/copilot.Dockerfile"
            dockerfile.parent.mkdir(parents=True)
            dockerfile.write_text(recipe, encoding="utf-8")
            self.addCleanup(build_cli_image.cache_clear)
            self.assertEqual(build_cli_image(repo), image)
            self.assertEqual(build_cli_image(repo), image)
            run.assert_called_once()

    def test_runtime_build_timeout_is_distinct_from_a_model_reply_failure(self):
        environment = {"ECHO_BUILD_COPILOT_IMAGE": "true", "ECHO_COPILOT_REQUEST_TOKEN": "fixture-only"}
        with patch("agent.os", SimpleNamespace(environ=environment)), \
                patch("agent.build_cli_image", side_effect=subprocess.TimeoutExpired("docker", 300)):
            with self.assertRaises(AgentFailure) as failure:
                prepare_cli("planner")
        self.assertEqual(failure.exception.category, "runtime")
        self.assertTrue(failure.exception.retryable)


if __name__ == "__main__":
    unittest.main()
