"""本地 OpenAI 兼容模拟模型服务（仅用于验收流程，非生产代码）。

用途：在未配置华为云 MaaS 密钥时，验证后端适配器、页内引文核验、前端模式标识
与“刷新不重复调用模型”。它返回的是预设的结构化候选，**不是真实模型输出**。

启动：python -m uvicorn scripts.mock_maas_server:app --host 127.0.0.1 --port 8010
"""

import json

from fastapi import FastAPI, Request

app = FastAPI(title="本地模拟 MaaS（非真实模型）")

CALLS = {"count": 0}

BIOLOGY_RESPONSE = {
    "nodes": [
        {
            "title": "蒸腾作用的定义",
            "ability_goal": "能说明蒸腾作用是水分以水蒸气形式从植物体散失到大气中的过程",
            "page_no": 1,
            "evidence_quote": "蒸腾作用是指水分以水蒸气形式从植物体散失到大气中的过程",
        },
        {
            "title": "蒸腾作用的主要器官与气孔",
            "ability_goal": "能指出叶是蒸腾作用的主要器官，气孔是水分散失的门户",
            "page_no": 1,
            "evidence_quote": "叶片上的气孔是水分散失的门户",
        },
        {
            "title": "气孔的开闭",
            "ability_goal": "能说明气孔由保卫细胞围成并控制水分散失",
            "page_no": 1,
            "evidence_quote": "气孔由两个保卫细胞围成，其开闭控制水分散失",
        },
        {
            "title": "蒸腾作用的影响因素",
            "ability_goal": "能说明光照、温度和空气湿度对蒸腾作用的影响",
            "page_no": 2,
            "evidence_quote": "蒸腾作用受光照、温度和空气湿度等环境因素影响",
        },
        {
            "title": "蒸腾作用的意义",
            "ability_goal": "能说出蒸腾作用降低叶片温度并参与水循环",
            "page_no": 2,
            "evidence_quote": "蒸腾作用的意义：降低叶片温度，参与生物圈的水循环",
        },
        {
            "title": "光合作用",
            "ability_goal": "能说明光合作用的场所",
            "page_no": 2,
            "evidence_quote": "光合作用在叶绿体中进行",
        },
    ],
    "edges": [
        {"from_title": "蒸腾作用的定义", "to_title": "蒸腾作用的主要器官与气孔"},
        {"from_title": "蒸腾作用的主要器官与气孔", "to_title": "气孔的开闭"},
        {"from_title": "蒸腾作用的影响因素", "to_title": "蒸腾作用的意义"},
        {"from_title": "蒸腾作用的影响因素", "to_title": "光合作用"},
    ],
}


@app.get("/__calls")
def calls():
    return CALLS


@app.post("/v1/chat/completions")
async def chat(request: Request):
    CALLS["count"] += 1
    body = await request.json()
    text = "\n".join(str(m.get("content", "")) for m in body.get("messages", []))
    if "蒸腾作用" in text:
        content = json.dumps(BIOLOGY_RESPONSE, ensure_ascii=False)
    else:
        content = json.dumps({"nodes": [], "edges": []}, ensure_ascii=False)
    return {
        "id": "mock-local",
        "object": "chat.completion",
        "model": body.get("model", "local-mock"),
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": content},
                "finish_reason": "stop",
            }
        ],
    }