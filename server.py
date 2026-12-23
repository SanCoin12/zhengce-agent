# server.py —— SSE 流式端点：把 ask_stream 包成 text/event-stream
import json

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from agent import ask_stream

app = FastAPI(title="zhengce-agent")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/ask/stream")
def ask_stream_endpoint(q: str):
    def sse():
        for piece in ask_stream(q):
            yield f"data: {json.dumps({'delta': piece}, ensure_ascii=False)}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(sse(), media_type="text/event-stream")


@app.get("/health")
def health():
    return {"ok": True}