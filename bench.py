# bench.py —— 并发压测：N 个请求同时打 /ask/stream，看每个耗时
import asyncio
import sys
import time

import httpx

URL = "http://127.0.0.1:8001/ask/stream"

QUESTIONS = [
    "90学时怎么算？",
    "专家库的入库条件有哪些？",
    "研发项目的申报流程是什么？",
    "补贴标准是怎么规定的？",
]

async def one(client, i):
    q = QUESTIONS[i % len(QUESTIONS)]
    t0 = time.perf_counter()
    r = await client.get(URL, params={"q": q, "sid": f"bench-{i}-{int(time.time())}"})
    ms = (time.perf_counter() - t0) * 1000
    ok = r.status_code == 200 and "[DONE]" in r.text
    return i, q, ms, ok, r.text

async def main(n):
    t0 = time.perf_counter()
    async with httpx.AsyncClient(timeout=120) as client:
        results = await asyncio.gather(*[one(client, i) for i in range(n)])
    total = time.perf_counter() - t0
    for i, q, ms, ok, text in results:
        flag = "OK  " if ok else "FAIL"
        print(f"{flag} #{i} {ms:8.0f} ms  {len(text):6d} B  {q}")
        if not ok:
            print(f"    响应开头：{text[:300]}")
    print(f"total {total:.1f}s / {n} 并发")

if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 5
    asyncio.run(main(n))