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


if __name__ == "__main__":
    print("问1:", ask("你好"))
    print("问2:", ask("库里现在有多少条政策？"))