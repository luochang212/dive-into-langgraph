import runpy
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from fastmcp import Client
from langchain.messages import AIMessage

import app
from utils.think_view import format_think_result

ROOT = Path(__file__).resolve().parents[1]
execution = runpy.run_path(str(ROOT / "mcp/code_execution.py"))


class RuntimeBoundaries(unittest.IsolatedAsyncioTestCase):
    async def test_execution_status_reaches_mcp_client(self):
        async with Client(execution["mcp"]) as client:

            async def run(code):
                return await client.call_tool(
                    "execute_python", {"code": code}, raise_on_error=False
                )

            failed = await run("raise SystemExit(1)")
            self.assertTrue(failed.is_error)
            warning = await run("import sys; print('note', file=sys.stderr); print('ok')")
            self.assertFalse(warning.is_error)
            self.assertIn("note", warning.content[0].text)
            self.assertIn("ok", warning.content[0].text)
            self.assertNotIn("Error:", warning.content[0].text)
            with patch("subprocess.run", side_effect=subprocess.TimeoutExpired("python", 20)):
                self.assertTrue((await run("pass")).is_error)

    def test_mcp_path_outside_app(self):
        with patch("os.getcwd", return_value=str(ROOT.parent)):
            config = app.MCPConfig(enabled=frozenset({"code-execution:stdio"}))
            path = config.get_active_dict()["code-execution:stdio"]["args"][0]
            self.assertEqual(Path(path), ROOT / "mcp/code_execution.py")

    def test_preserve_code_after_reasoning(self):
        code = '    print("\\n")\n\n\nprint(2)'
        content = format_think_result("hidden") + code
        messages = app.build_llm_messages([{"role": "assistant", "content": content}])
        self.assertEqual(messages[0]["content"], code)

    async def test_close_during_startup_or_pending_tool(self):
        class Service:
            async def get_agent(self):
                return self

            async def astream(self, *args, **kwargs):
                call = AIMessage(content="", tool_calls=[dict(name="calculator", args={}, id="a")])
                yield {"type": "values", "data": {"messages": [call]}}

        for pending in (False, True):
            history = []
            stream = app.make_generate_response(Service(), app.AppConfig())("hello", history)
            await anext(stream)
            if pending:
                await anext(stream)
            await stream.aclose()
            self.assertEqual(history[-1]["content"], "")
            if pending:
                self.assertEqual(history[1]["metadata"]["log"], "已中止")
            self.assertEqual(app.build_llm_messages(history), [history[0]])
