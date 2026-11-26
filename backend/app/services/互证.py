from __future__ import annotations
from app.db import 连接
from app.services.时间 import 此刻


def 绑定对账(conn) -> dict:
    """在途事件 vs 有效绑定。影子/归档绑定不得被误标成有效。"""
    在途 = conn.execute(
        "SELECT 事件号,端点键,状态 FROM 事件 WHERE 状态 IN ('待投','投递中','死信')"
    ).fetchall()
    总 = len(在途)
    有效数 = conn.execute(
        "SELECT COUNT(*) AS c FROM 绑定凭证 WHERE 状态='有效'"
    ).fetchone()["c"]
    归档数 = conn.execute(
        "SELECT COUNT(*) AS c FROM 绑定凭证 WHERE 状态<>'有效'"
    ).fetchone()["c"]

    在途号 = {r["事件号"] for r in 在途}
    有效全部 = conn.execute(
        "SELECT 事件号,端点键 FROM 绑定凭证 WHERE 状态='有效'"
    ).fetchall()
    有效端点 = {r["事件号"]: r["端点键"] for r in 有效全部}
    有效在途 = {e: p for e, p in 有效端点.items() if e in 在途号}
    有归档 = {
        r["事件号"]
        for r in conn.execute(
            "SELECT DISTINCT 事件号 FROM 绑定凭证 WHERE 状态<>'有效'"
        ).fetchall()
    }

    缺绑定 = [e for e in 在途号 if e not in 有效端点]
    端点不符 = [
        e for e in 在途号
        if e in 有效端点 and 有效端点[e] != next(
            (r["端点键"] for r in 在途 if r["事件号"] == e), None
        )
    ]
    # 影子：在途却没有有效绑定，只剩被冲掉的归档绑定。
    影子 = [e for e in 缺绑定 if e in 有归档]
    # 孤儿：有效绑定指向已终结事件：凭证没随事件收口。
    孤儿 = [e for e in 有效端点 if e not in 在途号]

    对齐 = (
        not 缺绑定 and not 端点不符 and not 孤儿 and len(有效在途) == 总
    )
    return {
        "在途": 总,
        "有效": len(有效在途),
        "有效总数": 有效数,
        "归档": 归档数,
        "缺绑定": len(缺绑定),
        "端点不符": len(端点不符),
        "影子": len(影子),
        "孤儿": len(孤儿),
        "对齐": bool(对齐),
        "缺绑定事件": sorted(缺绑定)[:20],
        "端点不符事件": sorted(端点不符)[:20],
    }


def 跑一次() -> dict:
    t = 此刻()
    conn = 连接()
    try:
        总 = conn.execute("SELECT COUNT(*) AS c FROM 事件").fetchone()["c"]
        已 = conn.execute("SELECT COUNT(*) AS c FROM 事件 WHERE 状态='已投递'").fetchone()["c"]
        死 = conn.execute("SELECT COUNT(*) AS c FROM 事件 WHERE 状态='死信'").fetchone()["c"]
        待 = conn.execute("SELECT COUNT(*) AS c FROM 事件 WHERE 状态 IN ('待投','投递中')").fetchone()["c"]
        匣 = conn.execute("SELECT COUNT(*) AS c FROM 死信 WHERE 状态='待处置'").fetchone()["c"]
        绑定 = 绑定对账(conn)
        对齐 = 1 if (死 == 匣 and 已 + 死 + 待 <= 总 and 绑定["对齐"]) else 0
        if 死 != 匣 or 已 + 死 + 待 > 总:
            说明 = "死信匣与事件死信数不一致或水位异常"
        elif not 绑定["对齐"]:
            说明 = (
                f"绑定对账不齐：缺绑定{绑定['缺绑定']} 端点不符{绑定['端点不符']} "
                f"影子{绑定['影子']} 孤儿{绑定['孤儿']}"
            )
        else:
            说明 = "事件/投递/死信/绑定口径对齐"
        conn.execute(
            "INSERT INTO 互证批次(时刻,事件总数,已投递数,死信数,待投数,是否对齐,说明) VALUES (?,?,?,?,?,?,?)",
            (t, 总, 已, 死, 待, 对齐, 说明),
        )
        conn.commit()
        return {
            "时刻": t,
            "事件总数": 总,
            "已投递数": 已,
            "死信数": 死,
            "待投数": 待,
            "死信匣待处置": 匣,
            "是否对齐": bool(对齐),
            "是否全部对齐": bool(对齐),
            "说明": 说明,
            "绑定": 绑定,
            "明细": {"总": 总, "已": 已, "死": 死, "待": 待, "匣": 匣},
        }
    finally:
        conn.close()
