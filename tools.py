# tools.py —— Agent 的工具箱：模型可调的本地函数都住这里
import requests

def get_policy_count() -> dict:
    # 返回政策库当前收录的政策条数（静态假数据，先跑通闭环）
    return {"count": 298}

def policy_qa(query: str) -> str:
    resp = requests.post("http://127.0.0.1:8000/ask", json={"query": query}, timeout=60)
    data = resp.json()
    out = [data["answer"], "--- citations ---"]
    for c in data.get("citations", []):
        out.append(f"{c['doc_no']} | {c['clause']} | {c.get('date') or '-'} | {c['score']}")
    return "\n".join(out)