"""
一个智能体
"""

from __future__ import annotations

import asyncio
import os
import textwrap
from time import monotonic
import logging
import uuid
import argparse
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Dict, List, Optional, Tuple

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.agents.middleware import (
    ModelRequest,
    SummarizationMiddleware,
    TodoListMiddleware,
    dynamic_prompt,
)

# `langchain.mcp` ships in the stable package but remains a Beta namespace.
from langchain.mcp import MCPAdapter
from langchain.messages import ToolMessage
from langchain.tools import ToolRuntime, tool
from langchain_deepseek import ChatDeepSeek

from config.mcp_config import get_mcp_dict
from prompts import middleware_todolist, prompt_enhance, subagent_search
from tools.tool_role import role_play
from tools.tool_runtime import ToolSchema
from tools.tool_sci import calculator
from tools.tool_search import dashscope_search
from utils.remove_html import get_cleaned_text
from utils.think_view import format_think_result
from utils.tool_view import close_pending_tool_panels, format_tool_payload
from utils.web_ui import create_ui, custom_css, theme

load_dotenv()
logger = logging.getLogger(__name__)

TYPING_INDICATOR_HTML = (
    '<span class="typing-indicator" aria-label="AI 正在回复">'
    '<span class="dot"></span><span class="dot"></span><span class="dot"></span>'
    '<span class="thinking-label">正在思考…</span>'
    "</span>"
)


# ─────────────────────────────────────────────────────────────────────────────
# 配置层
# ─────────────────────────────────────────────────────────────────────────────

# 兜底 base_url：与 .env.example 保持一致。
# 若只配了 API_KEY 而漏配 base_url，ChatDeepSeek 会静默指向 api.deepseek.com，产生迷惑性 401。
DEFAULT_BASE_URLS = {
    "dashscope": "https://dashscope.aliyuncs.com/compatible-mode/v1",
    "ark": "https://ark.cn-beijing.volces.com/api/v3",
}


@dataclass
class LLMConfig:
    """LLM 模型配置"""

    provider: str = "dashscope"
    model: str = "qwen3.8-flash"
    base_url: Optional[str] = None
    api_key: Optional[str] = None
    # 对齐 pi-ai / openai SDK 的默认口径（600s）：流式请求下这是相邻数据块之间的
    # 空闲上限而非总时长，正常生成不会触发；卡死时用户可随时点"中止"。
    timeout: int = 600
    # 依赖 openai SDK 内建的重试（指数退避，遵循 Retry-After），不在应用层手搓重试循环
    max_retries: int = 2
    enable_thinking: bool = True
    thinking_budget: Optional[int] = None
    temperature: Optional[float] = None
    top_p: Optional[float] = None

    # ── 支持的 LLM 提供商 ────────────────────────────────────────────────────
    # 性能、速度与成本均衡：qwen3.8-flash
    # 需要更强能力时可切换到 qwen4-max。
    # ─────────────────────────────────────────────────────────────────────────

    @classmethod
    def from_env(cls, provider: str = "dashscope") -> LLMConfig:
        """从环境变量创建 LLM 配置"""
        if provider == "dashscope":
            budget = os.getenv("DASHSCOPE_THINKING_BUDGET")
            return cls(
                provider=provider,
                model="qwen3.8-flash",
                base_url=os.getenv("DASHSCOPE_BASE_URL") or DEFAULT_BASE_URLS["dashscope"],
                api_key=os.getenv("DASHSCOPE_API_KEY"),
                enable_thinking=os.getenv("DASHSCOPE_THINKING", "true").lower()
                in {"1", "true", "yes", "on"},
                thinking_budget=int(budget) if budget else None,
            )
        if provider == "ark":
            # 字节火山方舟，支持：deepseek-v3-2-251201 / kimi-k2-thinking-251104
            return cls(
                provider=provider,
                model="deepseek-v3-2-251201",
                base_url=os.getenv("ARK_BASE_URL") or DEFAULT_BASE_URLS["ark"],
                api_key=os.getenv("ARK_API_KEY"),
                enable_thinking=False,
            )
        if provider == "ollama":
            # 使用前需要：
            #   ollama pull qwen3:4b
            #   OLLAMA_HOST=0.0.0.0:11435 ollama serve
            return cls(
                provider=provider,
                model="qwen3:4b",
                base_url="http://127.0.0.1:11435/v1",
                api_key="-",
                enable_thinking=True,
                temperature=0.7,
                top_p=0.9,
            )
        raise ValueError(f"未知的 LLM 提供商：{provider!r}")

    def to_kwargs(self) -> dict:
        """转换为 ChatDeepSeek 的构造参数"""
        kwargs: dict = {
            "model": self.model,
            "base_url": self.base_url,
            "api_key": self.api_key,
            "timeout": self.timeout,
            "max_retries": self.max_retries,
        }
        if self.provider == "ollama":
            if self.enable_thinking:
                kwargs["extra_body"] = {"chat_template_kwargs": {"enable_thinking": True}}
        else:
            # DashScope 形状：qwen3.8 系列默认开启思考，显式传入以可控
            extra_body: dict = {"enable_thinking": self.enable_thinking}
            if self.enable_thinking and self.thinking_budget:
                extra_body["thinking_budget"] = self.thinking_budget
            kwargs["extra_body"] = extra_body
        if self.temperature is not None:
            kwargs["temperature"] = self.temperature
        if self.top_p is not None:
            kwargs["top_p"] = self.top_p
        return kwargs


@dataclass
class MCPConfig:
    """MCP 服务配置"""

    enabled: frozenset[str] = field(default_factory=frozenset)
    base_path: str = os.path.dirname(os.path.abspath(__file__))

    def get_active_dict(self) -> dict:
        """获取已启用的 MCP 配置字典"""
        return {k: v for k, v in get_mcp_dict(self.base_path).items() if k in self.enabled}


@dataclass
class AppConfig:
    """应用总配置"""

    llm: LLMConfig = field(default_factory=LLMConfig)
    mcp: MCPConfig = field(default_factory=MCPConfig)


# ─────────────────────────────────────────────────────────────────────────────
# 动态提示词
# ─────────────────────────────────────────────────────────────────────────────


@dynamic_prompt
def _main_agent_prompt(_: ModelRequest) -> str:
    """主 Agent 的动态系统提示词"""
    return prompt_enhance.get_system_prompt()


@dynamic_prompt
def _search_subagent_prompt(_: ModelRequest) -> str:
    """搜索子 Agent 的动态系统提示词"""
    return subagent_search.get_system_prompt()


# ─────────────────────────────────────────────────────────────────────────────
# 服务层
# ─────────────────────────────────────────────────────────────────────────────


class AgentService:
    """
    Agent 服务

    负责：
    - LLM 实例的懒加载
    - 搜索子 Agent 的懒加载
    - 主 Agent 的创建与并发安全缓存
    """

    def __init__(self, config: AppConfig) -> None:
        self._config = config
        self._llm: Optional[ChatDeepSeek] = None
        self._search_subagent: Optional[Any] = None
        self._agent: Optional[Any] = None
        self._lock = asyncio.Lock()

    # ── LLM ──────────────────────────────────────────────────────────────────

    @property
    def llm(self) -> ChatDeepSeek:
        """获取 LLM 实例（懒加载）"""
        if self._llm is None:
            self._llm = ChatDeepSeek(**self._config.llm.to_kwargs())
        return self._llm

    # ── 搜索子 Agent ──────────────────────────────────────────────────────────

    @property
    def search_subagent(self) -> Any:
        """获取搜索子 Agent（懒加载）"""
        if self._search_subagent is None:
            self._search_subagent = create_agent(
                model=self.llm,
                tools=[dashscope_search],
                middleware=[_search_subagent_prompt],
            )
        return self._search_subagent

    def _make_search_brief_tool(self) -> Any:
        """创建 subagent_search_brief 工具"""
        subagent = self.search_subagent  # 提前绑定，避免闭包延迟求值

        @tool("subagent_search_brief", description=subagent_search.get_tool_description())
        async def search_brief(query: str, runtime: ToolRuntime[ToolSchema]) -> str:
            """调用搜索子 Agent，返回摘要后的搜索结果"""
            result = await subagent.ainvoke(
                {"messages": [{"role": "user", "content": query}]},
                config={"configurable": {"thread_id": str(uuid.uuid4())}},
                context=runtime.context,
                version="v2",
            )
            return result.value["messages"][-1].content

        return search_brief

    def _get_local_tools(self) -> List[Any]:
        """获取与当前 provider 匹配的本地工具"""
        local_tools: List[Any] = [
            calculator,
            role_play,
        ]
        if self._config.llm.provider == "dashscope":
            local_tools.extend(
                [
                    dashscope_search,
                    self._make_search_brief_tool(),
                ]
            )
        return local_tools

    # ── 主 Agent ──────────────────────────────────────────────────────────────

    async def get_agent(self) -> Any:
        """获取主 Agent（懒加载 + 双重检查，并发安全）"""
        if self._agent is not None:
            return self._agent

        async with self._lock:
            if self._agent is not None:  # 双重检查
                return self._agent

            # 获取 MCP 工具
            mcp_dict = self._config.mcp.get_active_dict()
            mcp_tools: List[Any] = []
            if mcp_dict:
                adapter = MCPAdapter({"mcpServers": mcp_dict})
                mcp_tools = await adapter.list_tools()

            self._agent = create_agent(
                model=self.llm,
                tools=mcp_tools + self._get_local_tools(),
                middleware=[
                    _main_agent_prompt,
                    SummarizationMiddleware(
                        model=self.llm,
                        trigger=("tokens", 2000),
                        keep=("messages", 7),
                    ),
                    TodoListMiddleware(system_prompt=middleware_todolist.get_system_prompt()),
                ],
            )

        return self._agent


# ─────────────────────────────────────────────────────────────────────────────
# 应用层辅助函数
# ─────────────────────────────────────────────────────────────────────────────


def _get_tools_info(agent: Any) -> str:
    """获取 Agent 工具列表的可读描述"""
    node = agent.get_graph().nodes["tools"]
    tools = list(node.data.tools_by_name.values())

    if len(tools) < 13:
        lines = [f"- `{t.name}`: {(t.description or '').split(chr(10))[0]}" for t in tools]
        return "\n".join(lines)

    # 工具较多时只展示名称
    wrapped = textwrap.fill(" / ".join(t.name for t in tools), width=100)
    return f"\n```text\n{wrapped}\n```\n"


def _get_greeting(service: AgentService) -> str:
    """获取初始欢迎消息"""
    try:
        agent = asyncio.run(service.get_agent())
        tools_info = _get_tools_info(agent)
        return "\n".join(
            [
                "你好！我是你的智能助手，可以使用的工具包括：",
                tools_info,
                "\n请问有什么可以帮你的吗？",
            ]
        )
    except Exception as exc:
        print(f"获取工具列表时出错: {exc}")
        return "你好！我是你的智能助手。\n请问有什么可以帮你的吗？"


async def _stream_events(
    agent: Any,
    messages: List[Dict],
    history: List[Dict[str, Any]],
    tool_context: ToolSchema,
) -> AsyncIterator[Tuple[str, List[Dict[str, Any]]]]:
    """处理 Agent 事件流，更新 history 并逐步 yield"""
    tool_panels: dict[str, tuple[dict[str, Any], float, str]] = {}

    # 流式思考块状态：start 为 None 表示当前没有打开的思考块。
    # 思考内容在 history 中渲染为 <details> 折叠块（默认折叠、点击展开），
    # 与正文分离——发送给 LLM 前会由 remove_html 剥离。
    think_state = {"start": None, "buffer": ""}

    def invalidate_think_block() -> None:
        # 其他内容（工具块等）追加后，旧的块前缀位置作废；后续思考将开新块
        think_state["start"] = None

    def clear_typing_indicator() -> None:
        if history[-1]["content"] == TYPING_INDICATOR_HTML:
            history[-1]["content"] = ""

    def complete_tool_panel(result: ToolMessage) -> bool:
        entry = tool_panels.get(result.tool_call_id)
        if entry is None:
            return False
        panel, started, name = entry
        metadata = panel["metadata"]
        if metadata["status"] != "pending":
            return False
        panel["content"] += "\n\n" + format_tool_payload("tool_return", name, result.content)
        metadata.update(
            status="done",
            log="执行失败" if result.status == "error" else "已完成",
            duration=monotonic() - started,
        )
        return True

    async for part in agent.astream(
        {"messages": messages},
        stream_mode=["messages", "values"],
        context=tool_context,
        version="v2",
    ):
        mode = part["type"]
        payload = part["data"]
        if mode == "messages":
            token, metadata = payload
            node = metadata.get("langgraph_node", "")

            if node == "model":
                # qwen 混合思考模型的思考增量在 additional_kwargs["reasoning_content"]
                reasoning = (getattr(token, "additional_kwargs", None) or {}).get(
                    "reasoning_content"
                )
                if reasoning:
                    clear_typing_indicator()
                    if think_state["start"] is None:
                        think_state["start"] = len(history[-1]["content"])
                        think_state["buffer"] = ""
                    think_state["buffer"] += reasoning
                    # 每次重建完整折叠块，保证 HTML 任意时刻都是良构的
                    history[-1]["content"] = history[-1]["content"][
                        : think_state["start"]
                    ] + format_think_result(think_state["buffer"])
                    yield "", history
                if token.content:
                    think_state["start"] = None
                    clear_typing_indicator()
                    history[-1]["content"] += token.content
                    yield "", history

            elif isinstance(token, ToolMessage):
                if complete_tool_panel(token):
                    yield "", history

        elif mode == "values":
            invalidate_think_block()
            state_msgs = payload.get("messages") if isinstance(payload, dict) else None
            if not state_msgs:
                continue

            changed = False
            for call in getattr(state_msgs[-1], "tool_calls", ()):
                call_id = call.get("id")
                if not call_id or call_id in tool_panels:
                    continue
                name = call.get("name") or "unknown"
                panel = {
                    "role": "assistant",
                    "content": format_tool_payload("tool_call", name, call.get("args") or {}),
                    "metadata": {"id": call_id, "title": f"调用工具 · {name}", "status": "pending"},
                }
                clear_typing_indicator()
                if history[-1]["content"]:
                    history.append({"role": "assistant", "content": ""})
                history.insert(len(history) - 1, panel)
                tool_panels[call_id] = panel, monotonic(), name
                changed = True

            # Some tools update state via Command. Their ToolMessage may only be
            # visible here, and a snapshot can repeat messages already streamed.
            for state_message in reversed(state_msgs):
                if not isinstance(state_message, ToolMessage):
                    break
                if complete_tool_panel(state_message):
                    changed = True
            if changed:
                yield "", history


def _message_content_for_llm(role: str, content: Any) -> Any:
    """Return a non-mutating LLM-facing copy of message content."""
    if role != "assistant":
        return content

    if isinstance(content, str):
        if "<details" in content and (
            "tool-call-details" in content
            or "tool-result-details" in content
            or "think-result-details" in content
        ):
            return get_cleaned_text(content)
        return content

    if isinstance(content, list):
        cleaned_items = []
        for item in content:
            if isinstance(item, dict):
                copied = dict(item)
                if isinstance(copied.get("text"), str):
                    copied["text"] = _message_content_for_llm(role, copied["text"])
                cleaned_items.append(copied)
            else:
                cleaned_items.append(item)
        return cleaned_items

    return content


def build_llm_messages(history: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Build a clean, non-mutating message history for the LangChain agent."""
    messages: List[Dict[str, Any]] = []
    for message in history:
        role = message["role"]
        content = message["content"]
        metadata = message.get("metadata") or {}
        # Only complete_tool_panel records a duration, including for failed tools.
        if metadata.get("id") and metadata.get("title") and metadata.get("duration") is None:
            continue
        if not metadata.get("title"):
            content = _message_content_for_llm(role, content)
        if isinstance(content, list) and all(
            isinstance(block, dict) and block.get("type") == "text" for block in content
        ):
            content = "\n\n".join(block["text"] for block in content)
        if not content:
            continue
        if (
            role == "assistant"
            and messages
            and messages[-1]["role"] == role
            and isinstance(messages[-1]["content"], str)
            and isinstance(content, str)
        ):
            messages[-1]["content"] += "\n\n" + content
        else:
            messages.append({"role": role, "content": content})
    return messages


# ─────────────────────────────────────────────────────────────────────────────
# 应用层：响应生成
# ─────────────────────────────────────────────────────────────────────────────


def make_generate_response(service: AgentService, config: AppConfig):
    """
    工厂函数：返回绑定了 service 和 config 的 generate_response 协程生成器。
    Gradio 的 llm_func 签名为 (message, history) -> AsyncIterator。
    """

    async def generate_response(
        message: str,
        history: List[Dict[str, Any]],
    ) -> AsyncIterator[Tuple[str, List[Dict[str, Any]]]]:
        if not message or not message.strip():
            yield "", history
            return

        history.append({"role": "user", "content": message})
        history.append({"role": "assistant", "content": TYPING_INDICATOR_HTML})
        try:
            yield "", history
            messages = build_llm_messages(history[:-1])
            agent = await service.get_agent()
            tool_context = ToolSchema(
                base_url=config.llm.base_url or "",
                api_key=config.llm.api_key or "",
                model=config.llm.model,
            )
            async for update in _stream_events(agent, messages, history, tool_context):
                yield update
        except (asyncio.CancelledError, GeneratorExit):
            close_pending_tool_panels(history, "已中止")
            if history[-1]["content"] == TYPING_INDICATOR_HTML:
                history[-1]["content"] = ""
            raise
        except Exception:
            close_pending_tool_panels(history, "执行中断")
            logger.exception("Agent generation failed")
            if history[-1]["content"] == TYPING_INDICATOR_HTML:
                history[-1]["content"] = ""
            history[-1]["content"] += "\n⚠️ 生成失败。请检查服务配置后重试。"

        close_pending_tool_panels(history, "未返回结果")
        if history[-1]["content"] == TYPING_INDICATOR_HTML:
            history[-1]["content"] = ""

        yield "", history

    return generate_response


# ─────────────────────────────────────────────────────────────────────────────
# 主函数
# ─────────────────────────────────────────────────────────────────────────────


def main() -> None:
    parser = argparse.ArgumentParser(description="Gradio Agent APP")
    parser.add_argument("--host", default="localhost", help="主机地址")
    parser.add_argument("--port", type=int, default=7860, help="端口号")
    parser.add_argument(
        "--provider",
        default="dashscope",
        choices=["dashscope", "ark", "ollama"],
        help="LLM 提供商",
    )
    parser.add_argument(
        "--enable-code-execution",
        action="store_true",
        help="启用无沙箱的本地 Python 执行工具",
    )
    args = parser.parse_args()

    config = AppConfig(
        llm=LLMConfig.from_env(args.provider),
        mcp=MCPConfig(
            enabled=frozenset({"code-execution:stdio"})
            if args.enable_code_execution
            else frozenset()
        ),
    )
    service = AgentService(config)

    app = create_ui(
        llm_func=make_generate_response(service, config),
        tab_name="Gradio APP - WebUI",
        main_title="Gradio Agent APP",
        initial_message=[{"role": "assistant", "content": _get_greeting(service)}],
    )
    app.launch(
        server_name=args.host,
        server_port=args.port,
        share=False,
        footer_links=[],
        theme=theme,
        css=custom_css,
    )


if __name__ == "__main__":
    main()
