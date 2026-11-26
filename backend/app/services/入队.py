from __future__ import annotations
import threading
import uuid
from app.db import 连接
from app.services import 校验, 绑权
from app.services.时间 import 此刻

# 通道轮转是读-改-写；同进程内串行化，避免并发入队抽到同一次序号。
_入队锁 = threading.RLock()


def 建事件(body: dict) -> dict:
    with _入队锁:
        return _建事件(body)


def _建事件(body: dict) -> dict:
    类型 = 校验.非空("事件类型", body.get("事件类型"))
    端点键 = 校验.非空("端点键", body.get("端点键"))
    通道 = str(body.get("通道") or "").strip()
    摘要 = str(body.get("载荷摘要") or "")
    优先级 = str(body.get("优先级") or "普通")
    事件号 = str(body.get("事件号") or f"EVT-{uuid.uuid4().hex[:10]}")
    t = 此刻()
    conn = 连接()
    try:
        if conn.execute("SELECT 1 FROM 事件 WHERE 事件号=?", (事件号,)).fetchone():
            raise ValueError("事件号已存在")

        if 端点键 == "自动":
            if not 通道:
                raise ValueError("按权重抽签需要给通道")
            # 绑定发生在入队这一下：抽一次签，落凭证。
            绑定端点 = 绑权.抽签(conn, 通道)
        else:
            ep = conn.execute("SELECT * FROM 投递端点 WHERE 端点键=?", (端点键,)).fetchone()
            if not ep:
                raise ValueError("端点不存在")
            if int(ep["启用"]) != 1:
                raise ValueError("端点已停用，拒绝入队")
            绑定端点 = 端点键
            通道 = 通道 or str(ep["通道"] or "")

        conn.execute(
            "INSERT INTO 事件(事件号,事件类型,端点键,载荷摘要,优先级,状态,入队时,更新时) VALUES (?,?,?,?,?,?,?,?)",
            (事件号, 类型, 绑定端点, 摘要, 优先级, "待投", t, t),
        )
        # 在途绑定凭证：此后投递只消费它，改权重不回刷。
        绑权.写入(conn, 事件号, 绑定端点, 通道, t)
        conn.execute("INSERT INTO 操作留痕(时刻,操作,事件号,详情) VALUES (?,?,?,?)",
                     (t, "入队", 事件号, 类型))
        conn.commit()
        return dict(conn.execute("SELECT * FROM 事件 WHERE 事件号=?", (事件号,)).fetchone())
    finally:
        conn.close()
