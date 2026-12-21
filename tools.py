# tools.py —— Agent 的工具箱：模型可调的本地函数都住这里

def get_policy_count() -> dict:
    # 返回政策库当前收录的政策条数（静态假数据，先跑通闭环）
    return {"count": 298}