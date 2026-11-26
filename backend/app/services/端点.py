from __future__ import annotations
from app.db import 连接
from app.services import 校验
from app.services.时间 import 此刻


def 登记(body: dict) -> dict:
    端点键 = 校验.非空("端点键", body.get("端点键"))
    名称 = 校验.非空("名称", body.get("名称"))
    url = 校验.非空("回调URL", body.get("回调URL"))
    版本 = str(body.get("密钥版本") or "v1")
    说明 = str(body.get("说明") or "")
    通道 = str(body.get("通道") or "").strip()
    权重 = _权重(body.get("权重", 1))
    conn = 连接()
    try:
        if conn.execute("SELECT 1 FROM 投递端点 WHERE 端点键=?", (端点键,)).fetchone():
            raise ValueError("端点键已存在")
        conn.execute(
            "INSERT INTO 投递端点(端点键,名称,回调URL,密钥版本,启用,说明,通道,权重) "
            "VALUES (?,?,?,?,1,?,?,?)",
            (端点键, 名称, url, 版本, 说明, 通道, 权重),
        )
        conn.execute("INSERT INTO 操作留痕(时刻,操作,事件号,详情) VALUES (?,?,?,?)",
                     (此刻(), "登记端点", "", 端点键))
        conn.commit()
        return dict(conn.execute("SELECT * FROM 投递端点 WHERE 端点键=?", (端点键,)).fetchone())
    finally:
        conn.close()


def 改启用(端点键: str, 启用: bool) -> dict:
    conn = 连接()
    try:
        if not conn.execute("SELECT 1 FROM 投递端点 WHERE 端点键=?", (端点键,)).fetchone():
            raise ValueError("无此端点")
        conn.execute("UPDATE 投递端点 SET 启用=? WHERE 端点键=?", (1 if 启用 else 0, 端点键))
        conn.commit()
        return dict(conn.execute("SELECT * FROM 投递端点 WHERE 端点键=?", (端点键,)).fetchone())
    finally:
        conn.close()


def _权重(v) -> int:
    try:
        n = int(v)
    except (TypeError, ValueError):
        raise ValueError("权重必须是正整数")
    if n <= 0:
        raise ValueError("权重必须是正整数")
    return n


def 改权重(端点键: str, 权重) -> dict:
    """只改权重表。在途绑定在别的表里，一条不动。"""
    n = _权重(权重)
    conn = 连接()
    try:
        if not conn.execute("SELECT 1 FROM 投递端点 WHERE 端点键=?", (端点键,)).fetchone():
            raise ValueError("无此端点")
        conn.execute("UPDATE 投递端点 SET 权重=? WHERE 端点键=?", (n, 端点键))
        conn.execute("INSERT INTO 操作留痕(时刻,操作,事件号,详情) VALUES (?,?,?,?)",
                     (此刻(), "改权重", "", f"{端点键}={n}"))
        conn.commit()
        return dict(conn.execute("SELECT * FROM 投递端点 WHERE 端点键=?", (端点键,)).fetchone())
    finally:
        conn.close()


def 改权重一批(通道: str, 权重表: dict) -> list:
    结果 = []
    for 键, 权 in 权重表.items():
        结果.append(改权重(键, 权))
    return 结果
