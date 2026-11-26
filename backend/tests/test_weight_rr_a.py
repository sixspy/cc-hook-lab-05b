"""失败测甲（北侧）：在途事件不得被新权重重新抽签。

戊号夹具：端点 ep-wu-b 先入队绑定（权重 1:1），随后权重改成 3:1。
若派发口按新权重重抽，事件会从 ep-wu-b 换到 ep-wu-a —— 本测即红。
"""
import os
import tempfile
from pathlib import Path


def _夹具目录() -> str:
    for p in Path(__file__).resolve().parents:
        if (p / "fixtures").is_dir():
            return str(p / "fixtures")
    return str(Path(__file__).resolve().parents[2] / "fixtures")


_tmp = tempfile.mkdtemp()
os.environ["数据目录"] = _tmp
os.environ["夹具目录"] = _夹具目录()

from app import seed
from app.services import 夹具, 入队, 投递, 端点, 绑权, 签名目录


def setup_module():
    seed.初始化库()


def test_戊号夹具三比一不冲在途绑定():
    体 = 夹具.读取("权重冲在途样例")
    夹具.应用(体)

    eid = "EVT-wu-01"
    绑定 = 绑权.取有效(eid)
    assert 绑定 is not None, "在途事件必须有绑定凭证"
    assert 绑定["端点键"] == "ep-wu-b", "绑定发生在入队那一下"

    # 夹具已把权重改成 a:b = 3:1。在途绑定不得跟着变。
    assert 绑权.取有效(eid)["端点键"] == "ep-wu-b"
    assert 签名目录.事件一条(eid)["端点键"] == "ep-wu-b"

    # 新入队才按 3:1 抽签；在途那条不参与重抽。
    计数 = {}
    for _ in range(4):
        ev = 入队.建事件(
            {"事件类型": "wu.probe", "端点键": "自动", "通道": "戊号", "载荷摘要": "draw"}
        )
        计数[ev["端点键"]] = 计数.get(ev["端点键"], 0) + 1
    assert 计数 == {"ep-wu-a": 3, "ep-wu-b": 1}, f"新抽签应为三比一，实际 {计数}"

    # 队列顺序不随权重重排。
    队列前 = [e["事件号"] for e in 签名目录.事件列表()]
    端点.改权重("ep-wu-a", 9)
    端点.改权重("ep-wu-b", 1)
    队列后 = [e["事件号"] for e in 签名目录.事件列表()]
    assert 队列前 == 队列后, "在途队列不得跟着权重重排"

    assert 绑权.取有效(eid)["端点键"] == "ep-wu-b"
    assert 签名目录.事件一条(eid)["端点键"] == "ep-wu-b"

    # 投递只消费绑定结果，不按当前权重再抽。
    r = 投递.投递一次(eid)
    assert r["状态"] == "成功"
    assert r.get("端点键") == "ep-wu-b", f"派发换端点了：{r}"
    尝试 = 签名目录.事件一条(eid)["尝试"]
    assert 尝试 and 尝试[0]["端点键"] == "ep-wu-b", "投递流水端点跟权重走了"
    # 已投递即出在途：凭证收口，但历史端点仍只此一个，从未被重抽。
    历史 = 签名目录.事件一条(eid)["绑定历史"]
    assert [x["端点键"] for x in 历史] == ["ep-wu-b"], f"绑定历史出现换端点：{历史}"
