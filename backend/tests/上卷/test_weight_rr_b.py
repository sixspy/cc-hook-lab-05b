"""失败测乙（南侧）：派发对账不得把被冲掉的影子绑定误标成仍有效。

入队后在途绑定被归档（影子绑定），当前事件仍在途。
对账必须把它算作归档/缺绑定/影子，不能计入有效绑定，也不能报对齐。
"""
import os
import tempfile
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
from app.services import 入队, 端点, 绑权, 互证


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


def test_归档影子绑定不被对账误判有效():
    _建通道("rr-b", [("ep-rr-b1", 3), ("ep-rr-b2", 1)])
    ev = 入队.建事件(
        {"事件类型": "rr.b", "端点键": "自动", "通道": "rr-b", "载荷摘要": "shadow"}
    )
    eid = ev["事件号"]
    assert 绑权.取有效(eid) is not None

    归档 = 绑权.归档(eid, "改权冲掉旧绑定")
    assert 归档["状态"] == "已归档"
    assert 绑权.取有效(eid) is None, "归档后不得再读到有效绑定"

    rep = 互证.跑一次()
    绑 = rep["绑定"]
    assert 绑["归档"] >= 1, "影子绑定没被计入归档"
    assert 绑["影子"] >= 1, "影子绑定没被识别"
    assert 绑["缺绑定"] >= 1, "在途事件缺有效绑定却没报"
    assert 绑["有效"] < 绑["在途"], "归档影子绑定被误计为有效"
    assert rep["是否对齐"] is False, "影子绑定仍被对账判成对齐"

    # 绑定列表也要显示“还在不在”。
    行 = [x for x in __import__("app.services.签名目录", fromlist=["绑定列表"]).绑定列表()
          if x["事件号"] == eid][0]
    assert 行["是否有效"] == 0
    assert 行["状态"] == "已归档"
