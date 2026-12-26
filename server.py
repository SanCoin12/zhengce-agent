# server.py —— SSE 流式端点：把 ask_stream 包成 text/event-stream，并按 sid 记会话账
import json

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles

from agent import ask_stream

app = FastAPI(title="zhengce-agent")

# 会话账本：sid -> 对话历史（只记 user/assistant 两条腿；纯内存，重启即忘，MVP 口径）
SESSIONS = {}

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
        yield "data: [DONE]\n\n"

    return StreamingResponse(sse(), media_type="text/event-stream")


@app.get("/health")
def health():
    return {"ok": True}


app.mount("/", StaticFiles(directory="web", html=True), name="web")
