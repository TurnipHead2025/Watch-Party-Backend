import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

with (
    patch("dotenv.load_dotenv"),
    patch("openai.OpenAI"),
    patch("tiktoken.get_encoding"),
    patch.dict(os.environ, {"GHOST_FILE_TOOL": "1"}),
):
    import WPAserver

from ghost_filesystem import GhostFilesystem


class ModelToolLoopTest(unittest.TestCase):
    def test_limit_allows_final_reply_without_more_filesystem_calls(self):
        tool_rounds = [
            SimpleNamespace(
                output=[SimpleNamespace(
                    type="function_call", name="ghost_filesystem",
                    call_id=f"call_{index}", arguments='{"operation":"read"}',
                )],
                usage=SimpleNamespace(total_tokens=2),
            )
            for index in range(6)
        ]
        final = SimpleNamespace(
            output_text="Here is what I found.",
            usage=SimpleNamespace(total_tokens=3),
        )
        with (
            patch.object(WPAserver.client.responses, "create", side_effect=[*tool_rounds, final]) as create,
            patch.object(WPAserver.ghost_filesystem, "tool_result", return_value={"ok": True}) as execute,
        ):
            reply, tokens = WPAserver._run_model_tool_loop([], instructions="Original instructions.")

        self.assertEqual((reply, tokens), ("Here is what I found.", 15))
        self.assertEqual(create.call_count, 7)
        self.assertEqual(execute.call_count, 6)
        tool_requests = [call.kwargs for call in create.call_args_list[:-1]]
        for request in tool_requests:
            self.assertEqual(request["tool_choice"], "auto")
            self.assertFalse(request["parallel_tool_calls"])
            self.assertIn("Original instructions.", request["instructions"])
        self.assertEqual(
            [i for i, request in enumerate(tool_requests) if "halfway" in request["instructions"]],
            [3],
        )
        self.assertEqual(
            [i for i, request in enumerate(tool_requests) if "Only one" in request["instructions"]],
            [5],
        )
        self.assertIn("send the user a chat reply", tool_requests[5]["instructions"])
        final_request = create.call_args.kwargs
        self.assertEqual(final_request["tool_choice"], "none")
        self.assertIn("Original instructions.", final_request["instructions"])
        self.assertIn("remains unfinished", final_request["instructions"])
        results = [item for item in final_request["input"] if isinstance(item, dict)]
        self.assertEqual([item["call_id"] for item in results], [f"call_{i}" for i in range(6)])
        self.assertEqual([json.loads(item["output"]) for item in results], [{"ok": True}] * 6)

    def test_reply_before_limit_does_not_make_an_extra_request(self):
        response = SimpleNamespace(output=[], output_text="Hi!", usage=None)
        with patch.object(WPAserver.client.responses, "create", return_value=response) as create:
            self.assertEqual(WPAserver._run_model_tool_loop([]), ("Hi!", 0))
        create.assert_called_once()


class GhostFileToolSettingTest(unittest.TestCase):
    def test_file_tool_is_off_unless_set_to_1(self):
        for value in (None, "", "0", "yes"):
            env = {k: v for k, v in os.environ.items() if k != "GHOST_FILE_TOOL"}
            if value is not None:
                env["GHOST_FILE_TOOL"] = value
            with patch.dict(os.environ, env, clear=True), \
                    patch.object(WPAserver, "GhostFilesystem") as filesystem:
                self.assertIsNone(WPAserver.build_ghost_filesystem(), value)
            filesystem.assert_not_called()

    def test_file_tool_on_uses_ghost_home_and_project(self):
        with patch.dict(os.environ, {"GHOST_FILE_TOOL": "1"}), \
                patch.object(WPAserver, "GhostFilesystem") as filesystem:
            WPAserver.build_ghost_filesystem()
        roots = filesystem.call_args.args[0]
        self.assertEqual(set(roots), {"Ghost_home", "Project"})

    def test_chat_with_tool_off_offers_no_tools_or_file_instructions(self):
        reply = SimpleNamespace(output_text="Hello!", usage=SimpleNamespace(total_tokens=4))
        with (
            patch.object(WPAserver, "ghost_filesystem", None),
            patch.object(WPAserver, "build_rolling_context", return_value=[]),
            patch.object(WPAserver, "_run_model_tool_loop") as tool_loop,
            patch.object(WPAserver.client.responses, "create", return_value=reply) as create,
            patch.object(WPAserver, "save_to_json_vault"),
        ):
            self.assertEqual(WPAserver.ghost_chat("sheri", "hi"), ("Hello!", 4))
        tool_loop.assert_not_called()
        request = create.call_args.kwargs
        self.assertNotIn("tools", request)
        self.assertNotIn("ghost_filesystem", request["instructions"])


class GhostFilesystemConfigurationTest(unittest.TestCase):
    def test_configured_roots_match_tool_schema(self):
        project = Path(WPAserver.REPOSITORY_ROOT).resolve()
        self.assertEqual(WPAserver.ghost_filesystem.roots["Project"], project)
        self.assertEqual(WPAserver.ghost_filesystem.roots["Ghost_home"], project / "Ghost_home")
        roots = WPAserver.FILESYSTEM_TOOL["parameters"]["properties"]["root"]["enum"]
        self.assertEqual(set(roots), set(WPAserver.ghost_filesystem.roots))

    def test_project_read_write_append_and_root_boundary(self):
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            home = project / "Ghost_home"
            home.mkdir()
            filesystem = GhostFilesystem({"Project": project, "Ghost_home": home})

            for operation, content in [("write", "first"), ("append", " second")]:
                result = filesystem.tool_result({
                    "root": "Project",
                    "operation": operation,
                    "path": "backend/notes.txt",
                    "content": content,
                })
                self.assertTrue(result["ok"], result)

            result = filesystem.tool_result({
                "root": "Project", "operation": "read", "path": "backend/notes.txt"
            })
            self.assertEqual(result["content"], "first second")
            home_result = filesystem.tool_result({
                "root": "Ghost_home", "operation": "write",
                "path": "notes.txt", "content": "home",
            })
            self.assertTrue(home_result["ok"], home_result)
            self.assertFalse(filesystem.tool_result({
                "root": "Project", "operation": "read", "path": "../outside.txt"
            })["ok"])
            self.assertFalse(filesystem.tool_result({
                "root": "Project", "operation": "delete", "path": "backend/notes.txt"
            })["ok"])

    def test_list_folders_then_read_a_file_inside(self):
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            act = project / "MarkdownProductions" / "Show" / "02_Act_One"
            act.mkdir(parents=True)
            (act / "S01_Opening.md").write_text("Opening 👻", encoding="utf-8")
            (project / "image.png").write_bytes(b"\x89PNG\r\n\x1a\n\xff\xfe")
            filesystem = GhostFilesystem({"Project": project})

            root = filesystem.tool_result({"root": "Project", "operation": "list", "path": "."})
            self.assertEqual(root["entries"], [
                {"name": "MarkdownProductions", "type": "folder"},
                {"name": "image.png", "type": "file"},
            ])
            show = filesystem.tool_result({
                "root": "Project", "operation": "list", "path": "MarkdownProductions\\Show",
            })
            self.assertEqual(show["entries"], [{"name": "02_Act_One", "type": "folder"}])

            folder_read = filesystem.tool_result({
                "root": "Project", "operation": "read", "path": "MarkdownProductions/Show",
            })
            self.assertFalse(folder_read["ok"])
            self.assertIn("use list", folder_read["error"])

            beat = filesystem.tool_result({
                "root": "Project", "operation": "read",
                "path": "MarkdownProductions/Show/02_Act_One/S01_Opening.md",
            })
            self.assertEqual(beat["content"], "Opening 👻")

            binary = filesystem.tool_result({"root": "Project", "operation": "read", "path": "image.png"})
            self.assertFalse(binary["ok"])
            self.assertIn("not a UTF-8 text file", binary["error"])
            self.assertFalse(filesystem.tool_result({
                "root": "Project", "operation": "list", "path": "../",
            })["ok"])
            self.assertFalse(filesystem.tool_result({
                "root": "Project", "operation": "write", "path": "MarkdownProductions", "content": "x",
            })["ok"])
            self.assertTrue(act.is_dir())

    def test_tool_schema_offers_list(self):
        operations = WPAserver.FILESYSTEM_TOOL["parameters"]["properties"]["operation"]["enum"]
        self.assertIn("list", operations)

    def test_chat_instructions_include_both_roots(self):
        with (
            patch.object(WPAserver, "build_rolling_context", return_value=[]),
            patch.object(WPAserver, "_run_model_tool_loop", return_value=("reply", 0)) as run_model,
            patch.object(WPAserver, "save_to_json_vault"),
        ):
            WPAserver.ghost_chat("sheri", "hello")
        instructions = run_model.call_args.kwargs["instructions"]
        self.assertIn("'Ghost_home' and 'Project'", instructions)


class ProfileSettingsTest(unittest.TestCase):
    def test_every_passcode_profile_has_its_own_history_file(self):
        self.assertEqual(set(WPAserver.PASSCODE_VARS), set(WPAserver.HISTORY_PATHS))
        self.assertEqual(len(set(WPAserver.HISTORY_PATHS.values())), len(WPAserver.HISTORY_PATHS))


class WatchPartyProxyTest(unittest.TestCase):
    KEY = "k" * 40

    def setUp(self):
        environment = patch.dict(os.environ, {
            "AIUI_SHERI_PASSCODE": "sheri-code",
            "AIUI_INSTRUCTOR_1_PASSCODE": "instructor-code",
            "WATCH_PARTY_INTERNAL_KEY": self.KEY,
        })
        environment.start()
        self.addCleanup(environment.stop)
        secret = patch.dict(WPAserver.app.config, {"SECRET_KEY": "s" * 40})
        secret.start()
        self.addCleanup(secret.stop)
        self.client = WPAserver.app.test_client()

    def sign_in(self, profile):
        with self.client.session_transaction() as browser_session:
            browser_session["profile"] = profile

    def upstream(self, status=200, body=b'{"id": 7}'):
        return SimpleNamespace(status_code=status, content=body,
                               headers={"Content-Type": "application/json"})

    def test_requires_sign_in(self):
        with patch.object(WPAserver.requests, "request") as forward:
            response = self.client.get("/watch-party-api/sessions/7")
        self.assertEqual(response.status_code, 401)
        forward.assert_not_called()

    def test_forwards_signed_in_profile_and_ignores_browser_identity_headers(self):
        self.sign_in("instructor_1")
        with patch.object(WPAserver.requests, "request", return_value=self.upstream()) as forward:
            response = self.client.post(
                "/watch-party-api/sessions/7/sent",
                json={"beatId": 3},
                headers={"X-Watch-Party-Profile": "sheri", "X-Watch-Party-Key": "browser-guess"},
            )
        self.assertEqual(response.status_code, 200)
        method, url = forward.call_args.args
        kwargs = forward.call_args.kwargs
        self.assertEqual((method, url), ("POST", f"{WPAserver.WATCH_PARTY_API_URL}/sessions/7/sent"))
        self.assertEqual(kwargs["headers"]["X-Watch-Party-Profile"], "instructor_1")
        self.assertEqual(kwargs["headers"]["X-Watch-Party-Key"], self.KEY)
        self.assertEqual(json.loads(kwargs["data"]), {"beatId": 3})
        self.assertFalse(kwargs["allow_redirects"])

    def test_passes_production_list_query_and_empty_204(self):
        self.sign_in("sheri")
        with patch.object(WPAserver.requests, "request", return_value=self.upstream(204, b"")) as forward:
            response = self.client.get("/watch-party-api/productions?size=100&sort=title,asc")
        self.assertEqual(response.status_code, 204)
        self.assertEqual(forward.call_args.kwargs["params"].to_dict(), {"size": "100", "sort": "title,asc"})

    def test_rejects_routes_that_are_not_playback(self):
        self.sign_in("sheri")
        with patch.object(WPAserver.requests, "request") as forward:
            for method, path in [("POST", "imports/Hamilton"), ("DELETE", "productions/1"),
                                 ("GET", "beats"), ("GET", "sessions/7/../../imports")]:
                response = self.client.open(f"/watch-party-api/{path}", method=method)
                self.assertEqual(response.status_code, 404, path)
        forward.assert_not_called()

    def test_fails_closed_without_internal_key(self):
        self.sign_in("sheri")
        with patch.dict(os.environ, {"WATCH_PARTY_INTERNAL_KEY": ""}), \
                patch.object(WPAserver.requests, "request") as forward:
            response = self.client.get("/watch-party-api/sessions")
        self.assertEqual(response.status_code, 503)
        forward.assert_not_called()


if __name__ == "__main__":
    unittest.main()
