# agent.py —— Agent 主循环：模型决策 → 调工具 → 结果回喂 → 最终答复
import json
import os

from dotenv import load_dotenv
from openai import OpenAI

from tools import get_policy_count, policy_qa

load_dotenv()

client = OpenAI(
    api_key=os.environ["ZHIPUAI_API_KEY"],
    base_url="https://open.bigmodel.cn/api/paas/v4/",
)

TOOLS_SCHEMA = [
    {
        "type": "function",
        "function": {
            "name": "get_policy_count",
            "description": "返回政策库当前收录的政策条数",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "policy_qa",
            "description": "查询浙江科技政策知识库并回答政策类问题，如申请条件、补贴标准、学时要求、申报流程、专家库管理等。凡涉及政策内容的问题一律调用此工具。",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "要查询的政策问题原文"
                    }
                },
                "required": ["query"]
            }
        }
    }
]

# 模型会调的函数，都登记在这张表上（name -> 真函数）
TOOL_FUNCS = {
    "get_policy_count": get_policy_count,
    "policy_qa": policy_qa,
}


def ask(question: str) -> str:
    messages = [
        {"role": "system", "content": "你是政策问答助手。需要数据时必须调用工具，不许编造数字。"},
        {"role": "user", "content": question},
    ]
    while True:
        resp = client.chat.completions.create(
            model="glm-4-flash",
            messages=messages,
            tools=TOOLS_SCHEMA,
        )
        msg = resp.choices[0].message
        if not msg.tool_calls:
            return msg.content  # 模型不再要工具，直接出答案
        # 模型要调工具：把这条带 tool_calls 的消息先记回对话历史
        messages.append(msg)
        for call in msg.tool_calls:
            func = TOOL_FUNCS[call.function.name]
            result = func(**json.loads(call.function.arguments or "{}"))
            print(f"[执行工具] {call.function.name} -> {result}")
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.id,
                    "content": json.dumps(result, ensure_ascii=False),
                }
            )

def ask_stream(question: str, history: list = None):
    """流式版 ask：工具照调，最终答复逐字 yield"""
    messages = [
        {"role": "system", "content": "你是浙江科技政策问答助手。凡是政策内容类问题（申请条件、补贴标准、学时要求、申报流程、专家库等）必须调用 policy_qa 查询知识库，答案必须有据可依，不许编造；只有问政策库收录规模时才用 get_policy_count。唯一例外：用户的问题在指代上文已有的回答或引用（如「刚才那条」「第2条」）时，直接用上文信息作答，不要重复调工具。如果用户指代的内容在当前会话上下文中不存在，必须明确说明并调用 policy_qa 查询，严禁编造不存在的引用原文。"},
    ] + (history or []) + [
        {"role": "user", "content": question},
    ]
    tools_used = False
    while True:
        stream = client.chat.completions.create(
            model="glm-4-flash",
            messages=messages,
            tools=TOOLS_SCHEMA,
            stream=True,
        )
        content_parts = []      # 这一轮的正文（直答轮才有）
        tool_calls_parts = {}   # index -> 分片拼装中的工具调用
        for chunk in stream:
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            if not delta:
                continue
            if delta.content:
                content_parts.append(delta.content)
                if tools_used:
                    yield {"type": "token", "text": delta.content}
            if delta.tool_calls:
                for piece in delta.tool_calls:
                    slot = tool_calls_parts.setdefault(
                        piece.index,
                        {"id": "", "name": "", "arguments": ""},
                    )
                    if piece.id:
                        slot["id"] += piece.id
                    if piece.function:
                        if piece.function.name:
                            slot["name"] += piece.function.name
                        if piece.function.arguments:
                            slot["arguments"] += piece.function.arguments
        # 这轮收完：拼出了工具调用就执行并回喂，没有就说明正文吐完了
        if not tool_calls_parts:
            if not tools_used:
                for t in content_parts:
                    yield {"type": "token", "text": t}
            return
        tools_used = True
        assistant_msg = {
            "role": "assistant",
            "content": "".join(content_parts) or None,
            "tool_calls": [
                {
                    "id": slot["id"],
                    "type": "function",
                    "function": {"name": slot["name"], "arguments": slot["arguments"]},
                }
                for slot in tool_calls_parts.values()
            ],
        }
        messages.append(assistant_msg)
        for call in assistant_msg["tool_calls"]:
            func = TOOL_FUNCS[call["function"]["name"]]
            yield {"type": "tool", "name": call["function"]["name"], "args": call["function"]["arguments"]}
            result = func(**json.loads(call["function"]["arguments"] or "{}"))
            yield {"type": "tool_result", "name": call["function"]["name"], "result": result}
            print(f"[执行工具] {call['function']['name']} -> {result}")
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call["id"],
                    "content": json.dumps(result, ensure_ascii=False),
                }
            )
        # 回到 while 顶部：带着工具结果再问一轮，下一轮正文继续逐字 yield

if __name__ == "__main__":
    def run(q, hist=None):
        out = []
        for piece in ask_stream(q, hist):
            if piece["type"] == "token":
                out.append(piece["text"])
                print(piece["text"], end="", flush=True)
            else:
                print(f"[{piece['type']}] {piece['name']}", flush=True)
        print()
        return "".join(out)

    print("问1(直答):")
    run("你好")
    print("问2(走工具):")
    hist = []
    ans = run("库里现在有多少条政策？", hist)
    hist.append({"role": "assistant", "content": ans})
    print("问3(记忆·不应再调工具):")
    run("刚才你说的那个数字是多少？再报一次", hist)