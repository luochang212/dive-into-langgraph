import ast
import json
import os
import sys
import unittest
from pathlib import Path
from typing import Any

from langchain.agents.middleware import AgentState, before_model
from langchain.messages import AIMessage, HumanMessage, RemoveMessage, ToolMessage
from langchain.mcp import MCPAdapter
from langgraph.graph.message import REMOVE_ALL_MESSAGES, add_messages
from langgraph.runtime import Runtime


ROOT = Path(__file__).resolve().parents[1]


def notebook_nodes(notebook: Path, marker: str) -> list[ast.stmt]:
    cells = json.loads(notebook.read_text(encoding="utf-8"))["cells"]
    source = next(
        "".join(cell["source"])
        for cell in cells
        if cell["cell_type"] == "code" and marker in "".join(cell["source"])
    )
    return ast.parse(source).body


class NotebookExampleTests(unittest.TestCase):
    def test_trim_messages_keeps_parallel_tool_calls_with_their_results(self):
        notebook = ROOT / "3.middleware.ipynb"
        definition = next(
            node
            for node in notebook_nodes(notebook, "def trim_messages(")
            if isinstance(node, ast.FunctionDef) and node.name == "trim_messages"
        )
        scope = dict(
            AgentState=AgentState,
            Any=Any,
            RemoveMessage=RemoveMessage,
            REMOVE_ALL_MESSAGES=REMOVE_ALL_MESSAGES,
            Runtime=Runtime,
            before_model=before_model,
        )
        exec(compile(ast.Module(body=[definition], type_ignores=[]), str(notebook), "exec"), scope)
        tool_ids = ["a", "b", "c"]
        messages = [
            HumanMessage(content="Remember my name"),
            AIMessage(content="Got it"),
            HumanMessage(content="Run three calculations"),
            AIMessage(
                content="",
                tool_calls=[{"name": "calculator", "args": {}, "id": key} for key in tool_ids],
            ),
            *[ToolMessage(content="result", tool_call_id=key) for key in tool_ids],
            AIMessage(content="Here are the results"),
            HumanMessage(content="Continue"),
        ]

        patch = scope["trim_messages"].before_model({"messages": messages}, None)
        self.assertEqual(add_messages(messages, patch["messages"]), [messages[0], *messages[2:]])


class MCPNotebookExampleTests(unittest.IsolatedAsyncioTestCase):
    async def test_math_example_uses_only_stdio_and_returns_the_result(self):
        notebook = ROOT / "7.mcp_server.ipynb"
        nodes = [
            node
            for node in notebook_nodes(notebook, "async def use_mcp(")
            if isinstance(node, ast.AsyncFunctionDef)
            and node.name == "use_mcp"
            or isinstance(node, ast.Assign)
            and getattr(node.targets[0], "id", "") == "MCP_SERVERS"
        ]

        class ToolCallingAgent:
            def __init__(self, model, tools):
                self.tools = tools

            async def ainvoke(self, messages):
                (calculator,) = self.tools
                return await calculator.ainvoke({"question": "(3 + 5) * 12"})

        scope = dict(MCPAdapter=MCPAdapter, create_agent=ToolCallingAgent, llm=None, os=os, sys=sys)
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(notebook), "exec"), scope)
        result = await scope["use_mcp"]({}, "math")
        self.assertEqual([block["text"] for block in result], ["96"])


class RerankTests(unittest.TestCase):
    def test_limit_is_enforced_after_filtering_and_deduplication(self):
        import random
        from types import SimpleNamespace
        from unittest.mock import Mock

        notebook = ROOT / "10.rag.ipynb"
        definition = next(
            node
            for node in notebook_nodes(notebook, "def get_relevant_texts(")
            if isinstance(node, ast.FunctionDef) and node.name == "get_relevant_texts"
        )
        agent = Mock()
        agent.invoke.return_value = {
            "structured_response": SimpleNamespace(indices=[-1, 0, 0, 1, 2, 3])
        }
        scope = dict(
            random=random, create_agent=Mock(return_value=agent), llm=None, ReRankOutput=None
        )
        exec(compile(ast.Module(body=[definition], type_ignores=[]), str(notebook), "exec"), scope)
        for limit in (-1, 0, 1, 2, 6):
            result = scope["get_relevant_texts"]("q", ["a", "b"], ["c", "d"], limit)
            self.assertEqual(len(set(result)), min(max(limit, 0), 4))
            self.assertEqual(len(result), len(set(result)))
