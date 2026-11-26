from __future__ import annotations
import json
from pathlib import Path
from app.db import 夹具目录


def 列表() -> dict:
    files = []
    if 夹具目录.is_dir():
        for p in sorted(夹具目录.glob("*.json")):
            files.append(p.stem)
    return {"夹具": files}


def 读取(name: str) -> dict:
    p = 夹具目录 / f"{name}.json"
    if not p.is_file():
        # try Chinese names
        for q in 夹具目录.glob("*.json"):
            if q.stem == name or name in q.stem:
                p = q
                break
    if not p.is_file():
        raise FileNotFoundError(name)
    return json.loads(p.read_text(encoding="utf-8"))


def 应用(体: dict) -> dict:
    """把夹具落地：先登记端点，再入队（入队即绑），最后才改权重。

    顺序是刻意的——改权发生在在途绑定之后，用来验证绑定不被重新抽签。
    """
    from app.services import 端点, 入队

    端点结果 = []
    for ep in 体.get("端点", []) or []:
        try:
            sql = dict(ep)
            sql.setdefault("通道", 体.get("通道", ""))
            端点结果.append(端点.登记(sql))
        except ValueError:
            # 已存在则只校准权重/通道，不重登。
            try:
                端点.改启用(ep["端点键"], True)
            except ValueError:
                pass
    在途 = []
    for item in 体.get("在途事件", []) or []:
        try:
            在途.append(入队.建事件(dict(item)))
        except ValueError:
            pass
    改权 = 体.get("改权") or {}
    if 改权:
        端点.改权重一批(改权.get("通道", ""), 改权.get("权重", {}) or {})
    return {"端点": 端点结果, "在途": 在途, "改权": 改权}
