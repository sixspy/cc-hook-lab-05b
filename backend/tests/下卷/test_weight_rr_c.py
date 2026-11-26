"""争用失败测（西侧）：甲乙两票同时改权重并派发同一在途。

旧实现若在派发时按当前权重重算端点，两票会各写各的归属。
本测要求：无论权重怎么被并发改，投递尝试/事件/死信端点都等于入队时的绑定端点。
"""
import os
import tempfile
import threading
from pathlib import Path


def _夹具目录() -> str:
    for p in Path(__file__).resolve().parents:
        if (p / "fixtures").is_dir():
            return str(p / "fixtures")
    return str(Path(__file__).resolve().parents[3] / "fixtures")


_tmp = tempfile.mkdtemp()
os.environ["数据目录"] = _tmp
os.environ["夹具目录"] = _夹具目录()

from app import seed
from app.services import 入队, 投递, 端点, 绑权, 签名目录, 互证


def setup_module():
    seed.初始化库()


def _建通道(通道, 端点们):
    for 键, 权 in 端点们:
        try:
            端点.登记(
                {
                    "端点键": 键,
                    "名称": 键,
                    "回调URL": "https://example.local/" + 键,
                    "通道": 通道,
                    "权重": 权,
                }
            )
        except ValueError:
            pass
        try:
            端点.改启用(键, True)
        except ValueError:
            pass


def test_并发改权重与派发不抢在途归属():
    _建通道("rr-c", [("ep-rr-c1", 3), ("ep-rr-c2", 1)])
    ev = 入队.建事件(
        {"事件类型": "rr.c", "端点键": "自动", "通道": "rr-c", "载荷摘要": "race"}
    )
    eid = ev["事件号"]
    绑定端点 = 绑权.取有效(eid)["端点键"]

    # 拉开重试上限，保证两路并发都停留在在途。
    签名目录.改签名规({"最大重试": "99"})

    错 = []

    def 甲():
        try:
            for _ in range(3):
                端点.改权重("ep-rr-c1", 9)
                端点.改权重("ep-rr-c2", 1)
                r = 投递.投递一次(eid, 强制失败=True)
                assert r["端点键"] == 绑定端点, f"甲把归属写歪：{r}"
        except Exception as e:  # noqa: BLE001
            错.append(e)

    def 乙():
        try:
            for _ in range(3):
                端点.改权重("ep-rr-c1", 1)
                端点.改权重("ep-rr-c2", 9)
                r = 投递.投递一次(eid, 强制失败=True)
                assert r["端点键"] == 绑定端点, f"乙把归属写歪：{r}"
        except Exception as e:  # noqa: BLE001
            错.append(e)

    t1, t2 = threading.Thread(target=甲), threading.Thread(target=乙)
    t1.start(); t2.start(); t1.join(); t2.join()
    assert not 错, f"并发改权/派发出错：{错}"

    尝试 = [x for x in 签名目录.投递列表() if x["事件号"] == eid]
    assert len(尝试) == 6, f"两票应各投三次，实际 {len(尝试)}"
    assert all(x["端点键"] == 绑定端点 for x in 尝试), "投递流水出现换端点"
    assert all(x["绑定端点"] == 绑定端点 for x in 尝试)
    assert all(x["绑定一致"] == 1 for x in 尝试)

    # 失败计数是读-改-写：并发下不得互相吃掉，否则永远进不了死信。
    assert 投递.失败次数(eid) == 6
    留痕 = 签名目录.操作留痕(eid)
    for n in range(1, 7):
        assert any(f"失败{n}/" in x["详情"] for x in 留痕), f"缺第{n}次失败计数"

    assert 绑权.取有效(eid)["端点键"] == 绑定端点
    assert 签名目录.事件一条(eid)["端点键"] == 绑定端点

    # 权重只该落在权重表；在途绑定一条未动。
    assert 投递.投递一次(eid, 强制失败=True)["端点键"] == 绑定端点
    rep = 互证.跑一次()
    assert rep["绑定"]["端点不符"] == 0
    assert rep["绑定"]["影子"] == 0
