# tools.py —— Agent 的工具箱：模型可调的本地函数都住这里
import requests

def get_policy_count() -> dict:
    # 返回政策库当前收录的政策条数（静态假数据，先跑通闭环）
    return {"count": 298}

def policy_qa(query: str) -> str:
    try:
        resp = requests.post("http://127.0.0.1:8000/ask", json={"query": query}, timeout=(10, 120))
    except requests.RequestException as e:
        return f"工具调用失败：知识库服务无响应（{type(e).__name__}）。请如实告知用户：知识库暂时没响应，建议稍后重试；不要编造任何政策内容。"
    data = resp.json()
    out = [data["answer"], "--- citations ---"]
    for c in data.get("citations", []):
        out.append(f"{c['doc_no']} | {c['clause']} | {c.get('date') or '-'} | {c['score']}")
    return "\n".join(out)