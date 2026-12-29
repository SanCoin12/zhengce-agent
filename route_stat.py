# route_stat.py —— 路由统计：实测直答率（验证提示词加硬效果）
# 用法：先确保 RAG 服务(8000)在跑且已烔热，然后 python route_stat.py
import time

from agent import ask_stream

POLICY_QS = [
    "90学时的政策依据是什么",
    "初级职称认定需要什么条件",
    "继续教育学时证明怎么开",
    "高新技术企业认定有什么补贴",
    "专家库入库的条件有哪些",
    "科技特派员有什么待遇政策",
    "研发费用加计扣除的比例是多少",
    "省科技厅项目申报的流程是什么",
    "博士后工作站有补贴吗",
    "人才分类认定E类享受什么待遇",
]

EXEMPT_QS = [
    "你好",
    "1+1等于几",
]


def one(q):
    tools = []
    text = []
    for piece in ask_stream(q):
        if piece["type"] == "tool":
            tools.append(piece["name"])
        elif piece["type"] == "token":
            text.append(piece["text"])
    return tools, "".join(text)


def main():
    print("== 政策题（预期全部走工具）==")
    direct = 0
    for i, q in enumerate(POLICY_QS, 1):
        tools, ans = one(q)
        if not tools:
            direct += 1
            preview = ans[:120].replace("\n", " ")
            print("[%02d] %s -> 直答 ✗ | 开头: %s" % (i, q, preview))
        else:
            print("[%02d] %s -> +%s" % (i, q, ",".join(tools)))
        time.sleep(1)
    print("政策题直答率: %d/%d" % (direct, len(POLICY_QS)))

    print("== 例外题（预期直答）==")
    bad = 0
    for i, q in enumerate(EXEMPT_QS, 1):
        tools, ans = one(q)
        if tools:
            bad += 1
            print("[%02d] %s -> 调工具 ✗ %s" % (i, q, ",".join(tools)))
        else:
            print("[%02d] %s -> 直答 ✓" % (i, q))
        time.sleep(1)
    print("例外题误调率: %d/%d" % (bad, len(EXEMPT_QS)))


if __name__ == "__main__":
    main()