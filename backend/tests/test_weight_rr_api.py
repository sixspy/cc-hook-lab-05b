"""端到端：两路并发改权重 + 派发，经 API 走一遍；末尾点开名册/队列/流水/详情/死信。"""
import os
import tempfile
import threading
from pathlib import Path


def _夹具目录() -> str:
    for p in Path(__file__).resolve().parents:
        if (p / "fixtures").is_dir():
            return str(p / "fixtures")
    return str(Path(__file__).resolve().parents[2] / "fixtures")


os.environ["数据目录"] = tempfile.mkdtemp()
os.environ["夹具目录"] = _夹具目录()

from app.factory import create_app
from app import seed


def setup_module():
    seed.初始化库()


def _登() -> "object":
    app = create_app()
    c = app.test_client()
    assert c.post("/api/登录", json={"账号": "admin", "密码": "123456"}).status_code == 200
    return c


def test_api_在途绑定不随权重重抽():
    c = _登()

    # 端点：同通道 3:1。
    a = c.post("/api/端点", json={"端点键": "ep-api-a", "名称": "A", "回调URL": "https://x/a",
                                  "通道": "api-rr", "权重": 3}).get_json()
    b = c.post("/api/端点", json={"端点键": "ep-api-b", "名称": "B", "回调URL": "https://x/b",
                                  "通道": "api-rr", "权重": 1}).get_json()
    assert a["权重"] == 3 and b["权重"] == 1

    # 入队即绑：显式端点，绑定与事件同端点。
    ev = c.post("/api/事件/入队", json={"事件类型": "api.race", "端点键": "ep-api-b",
                                       "通道": "api-rr", "载荷摘要": "api"}).get_json()
    eid = ev["事件号"]

    端点表 = {x["端点键"]: x for x in c.get("/api/端点").get_json()}
    assert 端点表["ep-api-b"]["在途绑定"] == 1, "名册在途绑定未显示"

    绑定 = [x for x in c.get("/api/绑定").get_json() if x["事件号"] == eid][0]
    assert 绑定["端点键"] == "ep-api-b" and 绑定["是否有效"] == 1

    # 两路并发：改权重 + 派发同一在途。
    错 = []

    def 票(键, 权):
        try:
            for _ in range(3):
                c.post("/api/端点/权重", json={"端点键": 键, "权重": 权})
                r = c.post("/api/投递", json={"事件号": eid, "强制失败": True}).get_json()
                assert r.get("端点键") == "ep-api-b", r
        except Exception as e:  # noqa: BLE001
            错.append(e)

    c.post("/api/签名规", json={"最大重试": "99"})
    t1 = threading.Thread(target=票, args=("ep-api-a", 9))
    t2 = threading.Thread(target=票, args=("ep-api-b", 1))
    t1.start(); t2.start(); t1.join(); t2.join()
    assert not 错, 错

    # 流水：每条尝试都仍落在绑定端点。
    流水 = [x for x in c.get("/api/投递").get_json() if x["事件号"] == eid]
    assert 流水 and all(x["端点键"] == "ep-api-b" and x["绑定一致"] == 1 for x in 流水)

    # 详情：绑定还在，且与事件端点一致。
    详情 = c.get("/api/事件/" + eid).get_json()
    assert 详情["绑定端点"] == "ep-api-b" and 详情["绑定一致"] == 1

    # 互证：端点不符/影子/缺绑定均为 0。
    rep = c.post("/api/互证/跑", json={}).get_json()
    assert rep["绑定"]["端点不符"] == 0
    assert rep["绑定"]["缺绑定"] == 0
    assert rep["绑定"]["影子"] == 0

    # 死信匣：让最大重试回 3，再砸两下入匣；入匣端点仍是绑定端点。
    c.post("/api/签名规", json={"最大重试": "3"})
    入匣 = None
    for _ in range(10):
        r = c.post("/api/投递", json={"事件号": eid, "强制失败": True}).get_json()
        if r.get("事件状态") == "死信":
            入匣 = c.get("/api/死信").get_json()
            break
    assert 入匣 is not None
    行 = [x for x in 入匣 if x["事件号"] == eid][0]
    assert 行["端点键"] == "ep-api-b", "死信换了端点"
