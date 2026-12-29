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
            "description": "查询浙江科技政策知识库并回答政策类问题。判定规则：只要问题涉及补贴、奖励、学时、职称、认定、申报、评审、专家、人才、待遇、流程、条件、政策、条例、办法等任一关键词，或问题中提到浙江，就必须调用本工具——即使你认为已经知道答案。本工具返回是政策问题唯一合法的作答依据，禁止凭模型记忆回答政策问题。",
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


def ask_stream(question: str, history: list = None):
    """流式版 ask：工具照调，最终答复逐字 yield"""
    messages = [
        {"role": "system", "content": "你是浙江科技政策问答助手。判定规则：除以下两种情况外，一律必须先调用 policy_qa 查询知识库后再作答——①纯寒暄或与浙江科技政策完全无关的问题（如问好、数学计算）；②用户指代当前会话上文已有的回答或引用（如「刚才那条」「第2条」「刚才你说的那个数字」）时，直接用上文已有信息作答，禁止为此重复调用任何工具。政策类问题即使你认为自己知道答案、记得相关数字或条文，也必须先调用 policy_qa 核实后才可作答，禁止凭模型记忆直接回答。答案必须有据可依；答案中出现的文件名、文号、条例名称必须逐字来自 policy_qa 返回的引用内容，禁止凭记忆生成或补全，工具返回中没有的文件不得提及。询问政策库收录规模时用 get_policy_count。若用户指代的内容在当前会话上下文中不存在，必须明确说明并调用 policy_qa 查询，严禁编造不存在的引用原文。"},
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
            temperature=0,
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