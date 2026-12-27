# server.py —— SSE 流式端点：把 ask_stream 包成 text/event-stream，并按 sid 记会话账
# 块5：GATE 信号量=网关并发上限，同时干活的请求最多 3 个，其余排队
import json

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from threading import Semaphore

from agent import ask_stream

app = FastAPI(title="zhengce-agent")

# 会话账本：sid -> 对话历史（只记 user/assistant 两条腿；纯内存，重启即忘，MVP 口径）
SESSIONS = {}

# 网关闸门：最多 3 个请求同时干活（打上游 LLM），第 4 个起在 acquire 处排队
GATE = Semaphore(3)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/ask/stream")
def ask_stream_endpoint(q: str, sid: str = "default"):
    history = SESSIONS.setdefault(sid, [])

    def sse():
        answer_parts = []   # 收集逐字 token = 本轮最终答案
        tool_returns = []   # 收集本轮工具返回，追问「第几条」时模型有据可查
        GATE.acquire()      # 进闸：槽位满了就原地排队（线程阻塞，不炸）
        try:
            for piece in ask_stream(q, history):
                if piece["type"] == "token":
                    answer_parts.append(piece["text"])
                elif piece["type"] == "tool_result":
                    result = piece["result"]
                    if not isinstance(result, str):
                        result = json.dumps(result, ensure_ascii=False)
                    tool_returns.append(result)
                yield f"data: {json.dumps(piece, ensure_ascii=False)}\n\n"
            # 本轮收口：一问一答进账本，assistant 那条带答案+工具返回，下一轮模型才有得翻
            history.append({"role": "user", "content": q})
            entry = "".join(answer_parts)
            if tool_returns:
                entry += "（本轮工具返回：" + "；".join(tool_returns) + "）"
            history.append({"role": "assistant", "content": entry})
        finally:
            GATE.release()   # 出闸：槽位还给队首
        yield "data: [DONE]\n\n"

    return StreamingResponse(sse(), media_type="text/event-stream")


@app.get("/health")
def health():
    return {"ok": True}


app.mount("/", StaticFiles(directory="web", html=True), name="web")