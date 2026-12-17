# -*- coding: utf-8 -*-
"""HTTP 契约测试：真起服务，打 /api/scene 与 /api/analyze。

只验证「接口形状与错误码」，不调真实模型（用 MATERIAL_LLM_MOCK / MATERIAL_LLM_ANALYZE_MOCK）。
跑法：python web/test_http.py
"""
import io
import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

VERDICTS = {"合理", "可疑", "不合理"}


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def post(port, path, body):
    req = urllib.request.Request(
        "http://127.0.0.1:%d%s" % (port, path),
        json.dumps(body, ensure_ascii=False).encode("utf-8"),
        {"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "ignore")
        try:
            return e.code, json.loads(raw or "{}")
        except Exception:
            return e.code, {"raw": raw[:80]}


def get(port, path):
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d%s" % (port, path), timeout=10) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def main():
    port = free_port()
    env = dict(os.environ, MATERIAL_LLM_MOCK="1", MATERIAL_LLM_ANALYZE_MOCK="1",
               PYTHONIOENCODING="utf-8")
    proc = subprocess.Popen(
        [sys.executable, os.path.join(HERE, "server.py"), "--port", str(port)],
        env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )
    try:
        for _ in range(100):
            try:
                urllib.request.urlopen("http://127.0.0.1:%d/web/" % port, timeout=1)
                break
            except Exception:
                time.sleep(0.15)
        else:
            raise AssertionError("服务没起来")

        # 静态与安全边界
        assert get(port, "/web/")[0] == 200
        assert get(port, "/web/data/materials.json")[0] == 200
        assert get(port, "/web/config.json")[0] == 404, "config.json 不应可下载"
        assert get(port, "/config.json")[0] == 404

        # /api/scene
        st, body = post(port, "/api/scene", {"text": "汽车刹车踏板，不能踩断，要轻"})
        assert st == 200 and body.get("ok"), body
        card = body["card"]
        w = card.get("weights") or {}
        assert w and abs(sum(w.values()) - 1) < 0.02, ("权重和不为 1", w)
        assert len(w) <= 10, ("权重键过多", list(w))
        assert card.get("cost_split"), "缺 cost_split"
        cs = card["cost_split"]
        assert abs(sum(cs.values()) - 1) < 0.02, ("拆分和不为 1", cs)
        assert isinstance(card.get("veto"), list) and isinstance(card.get("forbid"), list)
        print("scene OK:", card.get("name"), "| keys", len(w))

        # 缓存路径：同文本第二次应命中 cached
        st2, body2 = post(port, "/api/scene", {"text": "汽车刹车踏板，不能踩断，要轻"})
        assert st2 == 200 and body2.get("ok")
        print("cache flag:", body2.get("cached"))

        # /api/analyze
        st, rep = post(port, "/api/analyze", {"card": card})
        assert st == 200 and rep.get("ok"), rep
        report = rep["report"]
        assert report.get("summary") is not None
        items = report.get("items") or []
        assert 1 <= len(items) <= 5, ("分析条目数异常", len(items))
        for it in items:
            assert it.get("short"), it
            assert it.get("verdict") in VERDICTS, it
            assert isinstance(it.get("why"), str) and it["why"], it
        print("analyze OK:", len(items), "条 |", report.get("source"))

        # 错误码
        st, body = post(port, "/api/scene", {"text": ""})
        assert st == 400, ("空文本应 400", st, body)
        st, body = post(port, "/api/nope", {})
        assert st == 404
        print("errors OK")

    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()

    print("ALL HTTP CHECKS PASSED")


if __name__ == "__main__":
    main()
