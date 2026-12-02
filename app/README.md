# 实战：基于 LangChain 构建流式对话智能体应用

中文 | [English](./docs/README-en.md)

![gradio-app](./images/gradio_app.webp)

> 超实用的 Agent Web APP。完全本地化部署，自主掌控架构和算力，榨干 LLM 潜力。

## 💻 技术栈

- **前端**：`Gradio`
- **后端**：
    - `LangChain`
    - `LangGraph`
- **MCP**：`fastmcp`

## 🔧 工具集

- **tools**：
    - **联网搜索**：[tool_search](./tools/tool_search.py)
    - **科学计算**：[tool_sci](./tools/tool_sci.py)
    - **角色扮演**：[role-play](./tools/tool_role.py)
- **MCP**：
    - **代码执行**：[code-execution](./mcp/code_execution.py)
    - **图表可视化**：[mcp-server-chart](./mcp/mcp-server-chart/README.md)
    - **高德地图**：[amap-maps](https://lbs.amap.com/api/mcp-server/summary)
    - **文件系统**：[filesystem](https://github.com/modelcontextprotocol/servers/tree/main/src/filesystem)
- **Middleware**：
    - **动态系统提示词**：[dynamic_prompt](https://reference.langchain.com/python/langchain/middleware/#langchain.agents.middleware.dynamic_prompt)
    - **任务列表**：[TodoListMiddleware](https://reference.langchain.com/python/langchain/middleware/#langchain.agents.middleware.TodoListMiddleware)
    - **历史对话压缩**：[SummarizationMiddleware](https://reference.langchain.com/python/langchain/middleware/#langchain.agents.middleware.SummarizationMiddleware)

> \[!NOTE\]
> 
> MCP 默认关闭。图表可视化、高德地图和文件系统可通过 [app.py](./app.py) 创建应用配置时的 `MCPConfig.enabled` 启用。高德地图需要在 [高德开放平台](https://lbs.amap.com/api/mcp-server/create-project-and-key) 申请密钥并配置 `AMAP_API_KEY`。

> \[!WARNING\]
>
> 使用 `uv run app.py --enable-code-execution` 可显式开启 [代码执行 MCP](./mcp/code_execution.py)。该工具没有沙箱，模型生成的 Python 以应用进程权限在本机运行。仅在可信环境中启用。Docker Compose 默认只绑定到 `127.0.0.1`。

<!-- ## 👷 技能 (Skills) -->

## 🚀 快速启动

**前置条件：**`Python ≥ 3.13`

### 1）配置环境变量

创建 `.env` 文件：

```bash
cp .env.example .env
```

然后注册 [阿里云百炼](https://bailian.console.aliyun.com/?tab=model#/model-market) 账号，获取 `API_KEY` 并配置到 `.env` 文件。

### 2）启动 Agent 和 MCP Server

使用 uv 安装依赖，并启动应用：

```bash
# 1. 安装 uv（如尚未安装）
curl -LsSf https://astral.sh/uv/install.sh | sh

# 2. 使用 uv 同步虚拟环境
uv sync

# 3. 使用 uv 运行应用
uv run app.py
```

要升级应用依赖，在 `app/` 下运行 `uv sync --upgrade --prerelease disallow`。

## 🐒 测试问题

- 帮我开发一个计算过去50年哪些是闰年的代码，并实际运行测试
- 今天南京的天气如何
- 搜索上海过去七天的气温，然后可视化
- 从隆福寺到蓝色港湾怎么走
- 6195 - 498 * 3823 =
- 分析沪深300ETF去年的表现，给出一份报告。内容包括当前估值、当前价格相对估值的高低、主力行为、近期隐含波动率表现、热点事件影响等。其他角度你自己想。必须使用 todo list 对任务进行规划
- 深入分析 Ave Mujica 剧情，解析一下泪点在哪里，并生成报告。请使用 todo list 对任务进行规划。每个任务均需要使用 subagent 分析

> 完整测试列表，见 [query.md](./docs/query.md)

## 🔭 架构

```text
.
├── Dockerfile
├── README.md               # 项目说明
├── app.py                  # 主应用入口
├── .env.example            # 环境变量示例
├── config                  # 配置模块
│   ├── __init__.py
│   └── mcp_config.py       # MCP 配置
├── docker-compose.yml
├── docker.conf
├── docs                    # 文档目录
├── images                  # 图片资源
├── logs                    # 日志目录
├── mcp                     # MCP 模块
│   ├── code_execution.py
│   └── mcp-server-chart
│       └── README.md
├── prompts                 # 系统提示词模块
│   ├── __init__.py
│   ├── middleware_todolist.py
│   ├── prompt_base.py
│   ├── prompt_enhance.py
│   └── subagent_search.py
├── pyproject.toml
├── space                   # filesystem 读写空间
│   └── food.md
├── tests                   # 测试目录
├── tools                   # 工具模块
│   ├── __init__.py
│   ├── tool_fs.py
│   ├── tool_math.py
│   ├── tool_role.py
│   ├── tool_runtime.py
│   ├── tool_sci.py
│   └── tool_search.py
├── utils                   # 实用脚本模块
│   ├── __init__.py
│   ├── device_info.py
│   ├── remove_html.py
│   ├── think_view.py
│   ├── tool_view.py
│   └── web_ui.py
└── uv.lock
```

## 📦 容器部署

启动容器前，请确保已经配置好 `.env` 文件。

### 1）启动应用

```bash
docker compose up -d
```

初始化完成后，可在浏览器访问：[http://localhost:7860/](http://localhost:7860/)

### 2）调试命令

```bash
# 查看运行中的容器
docker ps

# 查看 gradio-agent-container 容器日志
docker logs gradio-agent-container -f

# 停止并删除当前项目的所有容器
docker compose down

# 停止并删除当前项目的所有容器、本地镜像
docker compose down --rmi local

# 重新构建镜像并在后台启动容器
docker compose up -d --build

# 进入容器的 bash 终端
docker compose exec -it gradio-agent bash
```

## 🌱 依赖管理

```bash
# 1. 确保已经安装 uv
curl -LsSf https://astral.sh/uv/install.sh | sh

# 2. 初始化项目，这会创建一个包含基础信息的 pyproject.toml 文件
uv init --name gradio-agent-app --description "基于 LangChain 构建流式对话智能体" --python 3.13

# 3. 添加依赖；这会更新 pyproject.toml 和 uv.lock
uv add <package>
```

## 📢 更多介绍

在这里，找到关于本项目的更多介绍：

- [《LangGraph 1.0 完全指南》第 13 章](https://luochang212.github.io/dive-into-langgraph/gradio-app/)
- [《在树莓派上搭建家用 Agent 服务》](https://luochang212.github.io/posts/rpi_agent_server/)

## 📝 更新记录

- [x] **优化前端展示效果**：优化输入框；优化 ChatBot 滑块、边距、工具调用显示、文字气泡框；优化背景颜色
- [x] **增强的 MCP**：加入角色扮演 MCP、代码执行 MCP、高德地图 MCP、图表可视化 MCP、文件系统 MCP
- [x] **增强的 Middleware**：加入任务列表中间件；加入历史对话压缩中间件
- [x] **上下文工程**：通过 runtime 无损传递 API_KEY 等敏感信息
- [x] **多智能体**：为 Agent 提供拥有独立上下文且具备搜索能力的 subagent（子智能体）
- [x] **独立提示词模块**：提供多种系统提示词，可注入当前时间、用户名、操作系统等信息
- [x] **动态系统提示词**：query 级别更新系统提示词，对时间的感知精确到秒
- [x] **错误处理**：增加 LLM 调用超时限制；开启 LLM 调用失败重试；MCP 运行失败免退出并总结失败原因
- [x] **欢迎语**：在用户打开 APP 时，展示所有工具（包括 MCP）的名称与描述。当工具过多时，仅展示工具名称
- [x] **思维链捕获**：针对 DashScope API 开发 [DashScopeChatOpenAI](./utils/fix_dashscope.py) 用于获取思维链内容
- [x] **工具调用展示优化**：开发 [_agent_events_optimize](./app.py) 函数，优化 Tool 和 MCP 调用时的输入、输出展示
- [x] **删除对话记录中的 HTML 标签**：删除为了优化前端展示效果引入的 HTML 标签，减轻上下文负担
- [x] **支持本地模型**：增加了使用 Ollama 部署本地模型的 [说明](./docs/ollama.md)
- [x] **支持容器部署**：支持使用 docker compose 一键部署智能体应用
- [x] **增强错误处理**：使用 traceback 获取详细的错误信息，提升 LLM 摘要的准确度
- [x] **新增配置模块**：新增 [config](./config) 模块，用于存储 MCP 配置
