from __future__ import annotations
from app.db import 连接
from app.services import 校验


def 签名规() -> dict:
    conn = 连接()
    try:
        rows = conn.execute("SELECT 键,值 FROM 签名规").fetchall()
        return {r["键"]: r["值"] for r in rows}
    finally:
        conn.close()


def 改签名规(body: dict) -> dict:
    conn = 连接()
    try:
        for k, v in body.items():
            键 = 校验.非空("键", k)
            值 = 校验.非空("值", v)
            conn.execute(
                "INSERT INTO 签名规(键,值) VALUES (?,?) ON CONFLICT(键) DO UPDATE SET 值=excluded.值",
                (键, 值),
            )
        conn.commit()
        return 签名规()
    finally:
        conn.close()


def 概览() -> dict:
    conn = 连接()
    try:
        def c(sql):
            return conn.execute(sql).fetchone()[0]
        return {
            "端点数": c("SELECT COUNT(*) FROM 投递端点"),
            "启用端点": c("SELECT COUNT(*) FROM 投递端点 WHERE 启用=1"),
            "事件总数": c("SELECT COUNT(*) FROM 事件"),
            "待投": c("SELECT COUNT(*) FROM 事件 WHERE 状态='待投'"),
            "投递中": c("SELECT COUNT(*) FROM 事件 WHERE 状态='投递中'"),
            "已投递": c("SELECT COUNT(*) FROM 事件 WHERE 状态='已投递'"),
            "死信": c("SELECT COUNT(*) FROM 事件 WHERE 状态='死信'"),
            "尝试数": c("SELECT COUNT(*) FROM 投递尝试"),
            "死信匣": c("SELECT COUNT(*) FROM 死信 WHERE 状态='待处置'"),
            "在途绑定": c("SELECT COUNT(*) FROM 绑定凭证 WHERE 状态='有效'"),
            "签名规": 签名规(),
        }
    finally:
        conn.close()


def 事件列表() -> list:
    conn = 连接()
    try:
        rows = conn.execute(
            "SELECT e.*, b.端点键 AS 绑定端点, b.状态 AS 绑定状态 "
            "FROM 事件 e LEFT JOIN 绑定凭证 b ON b.事件号=e.事件号 AND b.状态='有效' "
            "ORDER BY e.入队时 DESC"
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["是否绑定"] = 1 if d.get("绑定端点") else 0
            out.append(d)
        return out
    finally:
        conn.close()


def 事件一条(事件号: str) -> dict | None:
    conn = 连接()
    try:
        row = conn.execute("SELECT * FROM 事件 WHERE 事件号=?", (事件号,)).fetchone()
        if not row:
            return None
        d = dict(row)
        绑定 = conn.execute(
            "SELECT * FROM 绑定凭证 WHERE 事件号=? AND 状态='有效'", (事件号,)
        ).fetchone()
        if 绑定:
            d["绑定端点"] = 绑定["端点键"]
            d["绑定状态"] = 绑定["状态"]
            d["绑定一致"] = 1 if 绑定["端点键"] == d["端点键"] else 0
        else:
            d["绑定端点"] = ""
            d["绑定状态"] = "缺绑定"
            d["绑定一致"] = 0
        d["绑定历史"] = [dict(x) for x in conn.execute(
            "SELECT * FROM 绑定凭证 WHERE 事件号=? ORDER BY 绑定号 DESC", (事件号,)
        ).fetchall()]
        d["尝试"] = [dict(x) for x in conn.execute(
            "SELECT *, CASE WHEN 绑定端点<>'' AND 绑定端点=端点键 THEN 1 ELSE 0 END AS 绑定一致 "
            "FROM 投递尝试 WHERE 事件号=? ORDER BY 投递时 DESC", (事件号,)
        ).fetchall()]
        dl = conn.execute("SELECT * FROM 死信 WHERE 事件号=?", (事件号,)).fetchone()
        d["死信"] = dict(dl) if dl else None
        return d
    finally:
        conn.close()


def 投递列表() -> list:
    conn = 连接()
    try:
        rows = conn.execute(
            "SELECT *, CASE WHEN 绑定端点<>'' AND 绑定端点=端点键 THEN 1 ELSE 0 END AS 绑定一致 "
            "FROM 投递尝试 ORDER BY 投递时 DESC LIMIT 200"
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def 绑定列表() -> list:
    conn = 连接()
    try:
        rows = conn.execute(
            "SELECT b.*, e.状态 AS 事件状态, e.端点键 AS 事件端点, "
            "CASE WHEN b.状态='有效' THEN 1 ELSE 0 END AS 是否有效, "
            "CASE WHEN b.状态='有效' AND b.端点键=e.端点键 THEN 1 ELSE 0 END AS 端点一致 "
            "FROM 绑定凭证 b LEFT JOIN 事件 e ON e.事件号=b.事件号 "
            "ORDER BY b.绑定号 DESC"
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def 死信列表() -> list:
    conn = 连接()
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM 死信 ORDER BY 入匣时 DESC").fetchall()]
    finally:
        conn.close()


def 端点列表() -> list:
    conn = 连接()
    try:
        rows = conn.execute(
            "SELECT p.*, "
            "(SELECT COUNT(*) FROM 绑定凭证 b WHERE b.端点键=p.端点键 AND b.状态='有效') AS 在途绑定 "
            "FROM 投递端点 p ORDER BY p.端点键"
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def 操作留痕(事件号: str) -> list:
    conn = 连接()
    try:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM 操作留痕 WHERE 事件号=? ORDER BY 编号", (事件号,)
        ).fetchall()]
    finally:
        conn.close()


def 互证列表() -> list:
    conn = 连接()
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM 互证批次 ORDER BY 批次号 DESC LIMIT 50").fetchall()]
    finally:
        conn.close()
