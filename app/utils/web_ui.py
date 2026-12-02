# -*- coding: utf-8 -*-

"""
Gradio 聊天界面

定义聊天界面样式，通过 `generate_response` 函数模拟大语言模型的回复。
"""

from contextlib import aclosing

import gradio as gr
import random
import asyncio
import os

from utils.tool_view import close_pending_tool_panels


# 模拟大语言模型生成回复
async def generate_response(message, history):
    if not message.strip():
        yield message, history
        return

    # 模拟大语言模型处理延迟
    processing_time = random.uniform(0.5, 1.5)
    await asyncio.sleep(processing_time)

    # 模拟生成智能回复
    responses = ["这是一个基于大语言模型的回复示例。", "我理解你的查询了。", "感谢你的提问！"]

    # 使用新的消息格式
    history.append({"role": "user", "content": message})
    history.append({"role": "assistant", "content": random.choice(responses)})
    yield "", history


# 自定义 CSS 样式
custom_css = """
html, body {
    height: 100%;
    margin: 0;
    overflow: hidden;
}

/* 全局样式覆盖 */
.gradio-container {
    background: #181818 !important;
}

.dark .gradio-container {
    padding: 0;
    margin: 0;
    height: 100vh;
    display: flex;
    flex-direction: column;
    overflow: hidden;
}

/* 标题栏固定高度 */
#header {
    flex: 0 0 auto;
    height: 60px !important;
    overflow: hidden;
    margin: 0 !important;
    padding: 10px 0 !important;
    background: #181818;
    z-index: 10;
}

#header h1 {
    margin: 0 !important;
    padding: 0 !important;
    font-size: 24px !important;
    line-height: 40px !important;
}

#chat-layout {
    height: calc(100dvh - 32px);
    min-height: 0;
    gap: 0;
}

/* 聊天区域样式 */
#chatbot {
    flex: 1 1 auto;
    height: auto !important;
    min-height: 0 !important;
    overflow: hidden !important;
    box-sizing: border-box !important;
    background-color: #181818 !important;
    margin-top: 0 !important;
    display: flex !important;
    flex-direction: column !important;

    /* Firefox 滚动条样式 */
    scrollbar-width: thin !important;
    scrollbar-color: rgba(255, 255, 255, 0.1) transparent !important;
}

/* Webkit 浏览器(Chrome/Safari)滚动条样式 */
#chatbot::-webkit-scrollbar {
    width: 6px !important;
    height: 6px !important;
}

#chatbot::-webkit-scrollbar-track {
    background: transparent !important;
}

#chatbot::-webkit-scrollbar-thumb {
    background-color: rgba(255, 255, 255, 0.1) !important;
    border-radius: 3px !important;
}

#chatbot > .wrapper {
    display: flex !important;
    flex-direction: column !important;
    flex-grow: 1 !important;
    min-height: 0;
}

/* 强制覆盖 Chatbot 内部容器背景 */
#chatbot > .wrapper, 
#chatbot .bubble-wrap {
    background-color: #181818 !important;
}

/* 确保消息列表背景透明或匹配 */
#chatbot .message-wrap {
    background-color: #181818 !important;
}

/* 确保消息行占满宽度并处理边距 */
/* AI 回复头像及文字气泡 */
#chatbot .bot-row,
#chatbot .message-wrap > div:has(> .avatar-container):not(.user-row) {
    margin-left: 15% !important; /* AI 消息向右移动 */
    width: 75% !important;
}

/* 用户回复头像及文字气泡 */
#chatbot .user-row {
    margin-right: 15% !important; /* 用户消息向左移动 */
    max-width: 40% !important;
    /* width: 80% !important; */
}

/* AI 回复气泡透明无边框 - 多版本兼容选择器 */
.bot.message {
    width: 83% !important;
    background: transparent !important;
    border: none !important;
    box-shadow: none !important;
    padding-left: 0 !important;
}

/* Give the scroll area and composer separate space in the page layout. */
#chatbot .bubble-wrap {
    min-height: 0;
    padding-bottom: 20px;
}

/* 输入区域样式 */
#composer {
    box-sizing: border-box;
    flex: 0 0 auto;
    align-self: center;
    width: min(800px, calc(100% - 24px));
    display: flex;
    flex-direction: row !important; /* 强制水平排列 */
    flex-wrap: nowrap !important;   /* 强制不换行 */
    justify-content: center !important;
    align-items: center !important; /* 恢复居中对齐，保持原有位置关系 */
    margin: 12px auto 8px !important;
    gap: 10px;
    padding: 10px 12px;
    background: #1e1e1e !important; /* 稍微提亮背景色 */
    border-radius: 30px; /* 增加圆角，使其更像悬浮岛 */
    box-shadow: 
        0 20px 50px rgba(0,0,0,0.5),       /* 深色投影增加悬浮感 */
        0 0 0 1px rgba(255,255,255,0.1),   /* 细微的亮边框 */
        0 0 20px rgba(255,255,255,0.05);   /* 柔和的外发光 */
    border: 1px solid rgba(255,255,255,0.1);
    backdrop-filter: blur(20px); /* 毛玻璃效果 */
}

/* 文本框样式 */
#composer .textbox {
    flex: 1 1 auto;
    border-radius: 24px;
    padding: 0 !important; /* Gradio 内部 padding */
    background: var(--dark);
    font-size: 16px;
    box-shadow: none !important; /* 移除输入框自身的阴影，统一由容器管理 */
    transition: all 0.3s ease !important;
    border: 1px solid rgba(255,255,255,0.1);
}

#composer textarea {
    min-height: 46px;
    overflow-y: auto;
    resize: none;
    width: 100%;
    display: block;
    line-height: 1.5;
    scrollbar-width: none;  /* Firefox */
}

/* 隐藏滚动条但保留滚动功能 */
#composer textarea::-webkit-scrollbar {
    display: none;
}

/* 焦点效果 */
#composer .textbox:focus-within {
    border-color: var(--primary) !important;
    box-shadow: 0 0 0 3px rgba(0, 122, 255, 0.2) !important;
}

/* 按钮样式 */
#composer .button {
    flex: 0 0 auto;
    height: 40px;
    min-height: 40px;
    min-width: 70px;
    padding: 0 16px;
    border-radius: 24px !important;
    background: var(--primary) !important;
    color: white !important;
    border: none !important;
    /* 按压反馈用短过渡（press-scale），颜色类仍用 .3s */
    transition: transform 0.14s cubic-bezier(0.23, 1, 0.32, 1), background 0.3s ease,
        box-shadow 0.3s ease !important;
    box-shadow: 0 4px 12px rgba(0, 122, 255, 0.2) !important;
}

/* 悬停效果 */
#composer .button:hover {
    background: var(--secondary) !important;
    box-shadow: 0 6px 16px rgba(0, 122, 255, 0.3) !important;
}

/* 按压缩放微反馈（genesis: press-scale） */
#composer .button:active {
    transform: scale(0.96);
}

#composer .stop-button {
    background: #dc2626 !important;
    box-shadow: 0 4px 12px rgba(220, 38, 38, 0.2) !important;
}

#composer .stop-button:hover {
    background: #b91c1c !important;
    box-shadow: 0 6px 16px rgba(220, 38, 38, 0.3) !important;
}

.typing-indicator {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    min-height: 18px;
}

.typing-indicator .dot {
    width: 6px;
    height: 6px;
    border-radius: 999px;
    background: rgba(255, 255, 255, 0.78);
    /* 不对称周期（genesis: pixel-grid-loader）：保持全亮再回落，更像"在工作" */
    animation: typing-dot 1.1s infinite ease-in-out;
}

.typing-indicator .dot:nth-child(2) {
    animation-delay: 0.16s;
}

.typing-indicator .dot:nth-child(3) {
    animation-delay: 0.32s;
}

/* 思考提示文字：高光带扫过（genesis: shimmer-text） */
.thinking-label {
    font-size: 0.85em;
    color: #98a2b8;
    margin-left: 4px;
    background: linear-gradient(90deg, transparent, #dfe6f3 40%, transparent);
    background-size: 200% 100%;
    background-clip: text;
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    animation: shimmer 2s linear infinite;
}

@keyframes shimmer {
    from { background-position: 200% 0; }
    to { background-position: -200% 0; }
}

@keyframes typing-dot {
    0%, 100% {
        opacity: 0.35;
        transform: translateY(0);
    }
    18%, 42% {
        opacity: 1;
        transform: translateY(-3px);
    }
    62% {
        opacity: 0.35;
        transform: translateY(0);
    }
}

.dark, .textbox, .user, .assistant {
    font-family: "Microsoft YaHei", "PingFang SC", "阿里普惠体", sans-serif;
}

/* 移动端适配 */
@media screen and (max-width: 768px) {
    /* 移动端恢复默认边距 */
    #chatbot .bot-row {
        margin-left: 50px !important;
        width: calc(100% - 50px) !important;
    }

    #chatbot .user-row {
        margin-right: 50px !important;
        width: calc(100% - 50px) !important;
        margin-left: auto !important;
    }

    #composer {
        width: calc(100% - 16px);
    }
}

/* Think Result 样式 */
.think-result-details { border: 1px solid #555; border-radius: 8px; padding: 10px; margin: 10px 0; background-color: #2a2a3a; }
.think-result-summary::-webkit-details-marker { display: none; }
.think-result-summary { list-style: none; display: flex; justify-content: space-between; align-items: center; cursor: pointer; font-weight: bold; color: #aaa; outline: none; }
.think-result-title { display: flex; align-items: center; }
/* 左侧竖线串联思考内容（genesis: thinking-traces / rikyu 变体） */
.think-result-pre { margin-top: 10px; padding: 10px; background-color: #1e1e2e; border-radius: 4px; color: #bbb; font-family: monospace; white-space: pre-wrap; max-height: 400px; overflow-y: auto; border: 1px solid #333; border-left: 3px solid #5b6b8c; font-size: 0.9em; }
.think-result-details[open] .think-result-icon { transform: rotate(180deg); }
.think-result-icon { transition: transform 0.2s ease; fill: none; stroke: #aaa; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }

/* details 块平滑展开（genesis: grid-accordion 的现代等价 ::details-content；
   不支持的浏览器自动退化为瞬开，无需回退代码） */
:root { interpolate-size: allow-keywords; }
.think-result-details::details-content {
    block-size: 0;
    overflow: hidden;
    transition: block-size 0.3s cubic-bezier(0.23, 1, 0.32, 1), content-visibility 0.3s allow-discrete;
}
.think-result-details[open]::details-content {
    block-size: auto;
}

/* 动效降级：系统开启"减弱动态效果"时全部关闭 */
@media (prefers-reduced-motion: reduce) {
    .typing-indicator .dot { animation: none; opacity: 0.78; }
    .thinking-label { animation: none; }
    .button { transition: none !important; }
    .think-result-details::details-content { transition: none; }
}

/* 隐藏 Chatbot 右上角的清空/删除按钮 */
#chatbot button[aria-label="Clear"] {
    display: none !important;
}
"""


# 主题配置
theme = gr.themes.Soft(primary_hue="blue", secondary_hue="blue")


def _show_stop_button():
    return gr.update(visible=False), gr.update(visible=True)


def _show_send_button():
    return gr.update(visible=True), gr.update(visible=False)


def _lock_input():
    # 生成期间锁定输入框，防止同一会话内通过回车/按钮二次提交
    return gr.update(interactive=False)


def _unlock_input():
    return gr.update(interactive=True)


def _clear_active_typing_indicator(history):
    updated_history = list(history or [])
    if not updated_history:
        return updated_history

    last_message = updated_history[-1]
    content = last_message.get("content")
    if isinstance(content, list) and len(content) == 1 and isinstance(content[0], dict):
        content = content[0].get("text")
    if (
        last_message.get("role") == "assistant"
        and isinstance(content, str)
        and content.startswith('<span class="typing-indicator"')
    ):
        updated_history[-1] = {**last_message, "content": ""}
    return updated_history


def _stop_generation(history):
    send_update, stop_update = _show_send_button()
    updated_history = _clear_active_typing_indicator(history)
    close_pending_tool_panels(updated_history, "已中止")
    return send_update, stop_update, updated_history, _unlock_input()


def create_ui(llm_func, tab_name, main_title, initial_message=None):
    """创建聊天界面"""
    with gr.Blocks(title=tab_name, fill_width=True) as ui, gr.Column(elem_id="chat-layout"):
        # 标题区域
        gr.Markdown(
            f"""
            # <center>{main_title}</center>
            """,
            elem_id="header",  # 添加 ID 以便 CSS 精确定位
            elem_classes=["dark"],
        )

        # 头像路径
        root_dir = os.path.dirname(os.path.dirname(__file__))
        user_avatar_path = os.path.join(root_dir, "images", "user.png")
        ai_avatar_path = os.path.join(root_dir, "images", "ai.png")

        # 聊天区域
        chatbot = gr.Chatbot(
            value=initial_message,
            elem_id="chatbot",
            avatar_images=(
                user_avatar_path,  # 用户头像
                ai_avatar_path,  # AI头像
            ),
            height=600,
            show_label=False,
            elem_classes=["dark"],
            buttons=[],  # 禁用右上角的所有按钮（分享、复制、清空等）
        )

        # 输入区域
        with gr.Row(elem_id="composer", elem_classes=["dark"]):
            msg = gr.Textbox(
                placeholder="输入消息…",
                lines=1,
                max_lines=5,
                show_label=False,
                container=False,
                elem_classes=["textbox", "dark"],
            )
            submit_btn = gr.Button("发送", elem_classes=["button"])
            stop_btn = gr.Button(
                "中止",
                visible=False,
                variant="stop",
                elem_classes=["button", "stop-button"],
            )

        async def stream_response(message, history):
            send, stop = _show_stop_button()
            yield _lock_input(), gr.skip(), send, stop

            async with aclosing(llm_func(message, history)) as responses:
                async for text, history in responses:
                    yield gr.update(value=text), history, gr.skip(), gr.skip()

        generation = gr.on(
            [msg.submit, submit_btn.click],
            stream_response,
            [msg, chatbot],
            [msg, chatbot, submit_btn, stop_btn],
            trigger_mode="once",
            concurrency_limit=None,
            show_progress="hidden",
        )

        # Restore controls after Gradio settles the generation or cancellation.
        generation.then(
            _stop_generation,
            [chatbot],
            [submit_btn, stop_btn, chatbot, msg],
            queue=False,
            show_progress="hidden",
        )
        stop_btn.click(None, cancels=[generation], queue=False, show_progress="hidden")

    return ui


if __name__ == "__main__":
    app = create_ui(
        llm_func=generate_response,
        tab_name="Gradio APP - WebUI",
        main_title="Gradio WebUI Demo",
    )

    app.launch(
        server_name="localhost",
        server_port=7860,
        share=False,  # 内部使用时，必须为 False
        footer_links=[],
        theme=theme,
        css=custom_css,
    )
