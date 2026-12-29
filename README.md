# zhengce-agent

GLM 政策问答 Agent：模型自主决策调工具（function calling）、SSE 流式输出、多轮会话记忆、并发网关。知识检索能力来自姊妹仓 zhengce-rag（github.com/SanCoin12/zhengce-rag）——两个仓合起来是一条完整的「LLM 应用 → RAG 知识库」链路。

## 解决什么问题

一个会调工具的 LLM 应用长什么样？本仓把教科书上的 Agent 主循环落成可跑的最小完整版：

- **决策**：模型自己判断「这题要不要查库」——政策问题必须调工具，不许编造
- **工具**：调的不是假函数——policy_qa 通过 HTTP 调用真实运行的 zhengce-rag 服务（双路召回 + 精排 + 引用溯源）
- **交付**：SSE 流式逐字输出 + 工具执行过程可视化（前端蓝条）+ 多轮指代（「刚才那条」「第 2 条」）
- **工程**：并发网关限流保护上游、可复跑压测

## 核心特性

- **Function calling 主循环**（agent.py）：模型决策 → 调工具 → 结果回喂 → 再决策，循环直到产出最终答案；工具调用分片流式拼装
- **真实工具**（tools.py）：policy_qa 走 HTTP 调 zhengce-rag 的 /ask，引用四件套（文号/日期/条款/摘录）原样透传
- **SSE 流式**（server.py）：token / tool / tool_result 三类事件推流，前端打字机逐字渲染 + 工具执行蓝条
- **会话记忆**：sid 会话账本，一问一答入账（assistant 条携带工具返回），多轮指代有据可查
- **并发网关**：GATE = Semaphore(3) 闸门控制同时打上游的请求数，第 4 个起排队；bench.py 压测工具可复跑（8 并发全过）
- **防幻觉提示词**：政策内容必须调工具 / 指代上文例外 / 指代不存在严禁编造——三连规则压制模型编造引用原文

## 系统架构

```
浏览器 web/index.html（EventSource + 打字机渲染 + 新对话）
        │  SSE
        ▼
zhengce-agent :8001（FastAPI）
        │   GATE=Semaphore(3) 并发闸门 · SESSIONS 会话账本
        ▼
GLM glm-4-flash（function calling 决策）
        │  决策调用工具
        ▼
tools.policy_qa ──HTTP──▶  zhengce-rag :8000（双路召回 + bge 精排 + 引用溯源）
```

## 快速启动（双仓，先 RAG 后 Agent）

1. 先起知识库：clone zhengce-rag（github.com/SanCoin12/zhengce-rag），按其 README 起服务（默认 8000 端口）
2. 本仓根目录建 .env：ZHIPUAI_API_KEY=你的智谱Key
3. 安装依赖：uv sync
4. 起服务：uv run uvicorn server:app --port 8001
5. 浏览器打开 http://127.0.0.1:8001，问「专业技术人员的继续教育学时要求是什么」——应看到工具蓝条 → 逐字答案 → 引用
6. 压测（可选）：uv run python bench.py 8

## API

- GET /ask/stream?q=<问题>&sid=<会话id> —— SSE 流：token（正文逐字）/ tool（工具名+参数）/ tool_result（工具返回）/ 结尾 [DONE]
- GET /health —— {"ok": true}


## 已知边界（MVP 口径）

1. **单 worker 口径**：会话账本与并发闸门都在进程内存，多 worker / 多实例部署会各自分裂——生产形态应换 Redis 等共享存储
2. **会话重启即忘**：SESSIONS 纯内存，无持久化
3. **长会话无截断**：对话历史无限累积，超长会话有 token 上限风险
4. **模型路由抖动**：glm-4-flash 偶发跳过工具直答。三重压制（system 判定规则反转 + temperature=0 + 工具 schema 关键词加硬）后 12 题实测直答率 1/10，仍未归零——免费档指令服从上限，直答内容不受引用约束；生产建议换指令服从更强的模型档
5. **get_policy_count 为静态值**：演示工具闭环用，未接真实库计数

## License

MIT
