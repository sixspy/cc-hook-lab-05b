from __future__ import annotations

"""在途绑权凭证。

绑定发生在入队那一下：入队时抽签（或显式指定）写入一条“有效”绑定凭证。
投递只消费这条凭证，绝不按当前权重重抽；改权重只动端点表的权重列。
每事件至多一条“有效”绑定（部分唯一索引兜底）；归档后不得回刷成有效。
"""

from app.db import 连接
from app.services.时间 import 此刻


def _展开权重(rows) -> list[str]:
    """把启用端点按权重展开成确定序列，供轮转抽签。"""
    序列: list[str] = []
    for r in rows:
        try:
            权 = int(r["权重"])
        except (KeyError, TypeError, ValueError):
            权 = 1
        if 权 <= 0:
            continue
        序列.extend([str(r["端点键"])] * min(权, 1000))
    return 序列


def 抽签(conn, 通道: str) -> str:
    """在通道内按权重确定轮转抽签（可复现，便于对账）。"""
    rows = conn.execute(
        "SELECT 端点键,权重 FROM 投递端点 WHERE 通道=? AND 启用=1 ORDER BY 端点键",
        (通道,),
    ).fetchall()
    序列 = _展开权重(rows)
    if not 序列:
        raise ValueError(f"通道 {通道} 没有可投递的启用端点")
    row = conn.execute("SELECT 序号 FROM 通道轮转 WHERE 通道=?", (通道,)).fetchone()
    序号 = int(row["序号"]) if row else 0
    键 = 序列[序号 % len(序列)]
    conn.execute(
        "INSERT INTO 通道轮转(通道,序号) VALUES (?,?) "
        "ON CONFLICT(通道) DO UPDATE SET 序号=excluded.序号",
        (通道, 序号 + 1),
    )
    return 键


def 写入(conn, 事件号: str, 端点键: str, 通道: str, 时刻: str | None = None) -> dict:
    """入队即绑：写一条有效绑定凭证。已有有效绑定则拒回刷。"""
    已有 = conn.execute(
        "SELECT * FROM 绑定凭证 WHERE 事件号=? AND 状态='有效'", (事件号,)
    ).fetchone()
    if 已有:
        raise ValueError("在途绑定已存在，拒绝回刷重绑")
    t = 时刻 or 此刻()
    conn.execute(
        "INSERT INTO 绑定凭证(事件号,端点键,通道,状态,抽签时) VALUES (?,?,?,?,?)",
        (事件号, 端点键, 通道 or "", "有效", t),
    )
    return dict(
        conn.execute(
            "SELECT * FROM 绑定凭证 WHERE 事件号=? AND 状态='有效'", (事件号,)
        ).fetchone()
    )


def 取有效(事件号: str, conn=None) -> dict | None:
    own = conn is None
    conn = conn or 连接()
    try:
        row = conn.execute(
            "SELECT * FROM 绑定凭证 WHERE 事件号=? AND 状态='有效'", (事件号,)
        ).fetchone()
        return dict(row) if row else None
    finally:
        if own:
            conn.close()


def 归档(事件号: str, 原因: str = "改权冲掉旧绑定") -> dict:
    """把有效绑定收归只读归档；不删历史，不回刷成有效。"""
    return _收口(事件号, "已归档", 原因)


def 收口(conn, 事件号: str, 状态: str = "已兑现") -> None:
    """事件终结（已投递/已作废）时，有效绑定随之收口，不再算在途。

    用调用方的事务连接，和投递/作废同一次提交。
    """
    conn.execute(
        "UPDATE 绑定凭证 SET 状态=?, 归档时=?, 归档原因=? WHERE 事件号=? AND 状态='有效'",
        (状态, 此刻(), "事件终结", 事件号),
    )


def _收口(事件号: str, 状态: str, 原因: str) -> dict:
    t = 此刻()
    conn = 连接()
    try:
        row = conn.execute(
            "SELECT * FROM 绑定凭证 WHERE 事件号=? AND 状态='有效'", (事件号,)
        ).fetchone()
        if not row:
            raise ValueError("无有效绑定可归档")
        conn.execute(
            "UPDATE 绑定凭证 SET 状态=?, 归档时=?, 归档原因=? "
            "WHERE 绑定号=? AND 状态='有效'",
            (状态, t, 原因, row["绑定号"]),
        )
        conn.execute(
            "INSERT INTO 操作留痕(时刻,操作,事件号,详情) VALUES (?,?,?,?)",
            (t, "绑定归档", 事件号, 原因),
        )
        conn.commit()
        return dict(conn.execute("SELECT * FROM 绑定凭证 WHERE 绑定号=?", (row["绑定号"],)).fetchone())
    finally:
        conn.close()
