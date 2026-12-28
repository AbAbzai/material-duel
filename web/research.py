# -*- coding: utf-8 -*-
"""用 DeepSeek 官方 web search 核查「工况 → 常用材料」。
不依赖第三方搜索，走 /chat/completions + tools:[deepseek_web_search]。
"""
import io
import json
import os
import sys
import urllib.request
import urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

SYSTEM = ("你是材料工程检索助手。用户给一个工况，你要找到该工况下实际常用的材料类别或牌号。"
          "只输出一个 JSON：{\"names\":[\"材料名\", ...]}，最多 10 个；不确定就少写；不得解释。")

_cache = {}


def cached(text):
    """返回已缓存的检索结果（不联网、不扣额度）；没有则 None。"""
    return _cache.get((text or "").strip())


def _cfg():
    p = os.path.join(ROOT, "config.json")
    cfg = {}
    if os.path.exists(p):
        cfg = json.load(io.open(p, encoding="utf-8"))
    for key, env in (("api_key", "DEEPSEEK_API_KEY"),
                     ("base_url", "DEEPSEEK_BASE_URL"),
                     ("model", "DEEPSEEK_MODEL")):
        v = os.environ.get(env, "").strip()
        if v:
            cfg[key] = v
    return cfg


def _post(url, body, timeout=60, api_key=None):
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    if api_key is None:
        api_key = _cfg().get("api_key", "")
    req.add_header("Authorization", "Bearer " + str(api_key))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8")), r.status, None
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read().decode("utf-8")), e.code, str(e)
        except Exception:
            return None, e.code, str(e)
    except Exception as e:
        return None, 0, str(e)


_INDEX = None
_GRADES = None

# 搜索结果常给「品类+牌号」，词表只有 62 个；这里把品类名折到词表里的代表牌号
FAMILY = {
    "高硼硅": "硼硅玻璃 3.3",
    "硼硅": "硼硅玻璃 3.3",
    "微晶玻璃": "硼硅玻璃 3.3",
    "PMMA": "亚克力 PMMA",
    "聚甲基丙烯酸甲酯": "亚克力 PMMA",
    "有机玻璃": "亚克力 PMMA",
    "聚酰胺": "尼龙 PA6",
    "尼龙": "尼龙 PA6",
    "PA66": "尼龙 PA6",
    "冷轧": "低碳钢 Q235",
    "镀锌": "低碳钢 Q235",
    "碳钢": "低碳钢 Q235",
    "SPCC": "低碳钢 Q235",
    "石英": "石英玻璃",
    "纯钛": "工业纯钛 TA2",
    "钛合金": "钛合金 TC4",
    "硅橡胶": "硅橡胶 VMQ",
    "聚四氟乙烯": "聚四氟乙烯 PTFE",
    "碳化硅": "SiC 陶瓷（烧结）",
    "氧化铝": "氧化铝陶瓷 99%",
    "丙烯腈": "ABS",
    "聚丙烯": "聚丙烯 PP",
    "聚乙烯": "聚乙烯 HDPE",
    "聚碳酸酯": "聚碳酸酯 PC",
    "聚甲醛": "聚甲醛 POM",
    "不锈钢": "不锈钢 304",
    "铝合金": "铝合金 6061",
    "ABS": "ABS",
    "PP": "聚丙烯 PP",
    "PC": "聚碳酸酯 PC",
    "PE": "聚乙烯 HDPE",
    "POM": "聚甲醛 POM",
    "PVC": "PVC-U 硬质",
}


def _index():
    """写法 -> 短名。收录短名本身、中文核心名（去掉牌号）、牌号（PC/304/SiC）。"""
    global _INDEX
    if _INDEX is not None:
        return _INDEX
    import re
    import preview
    idx = {}
    for m in preview.materials():
        s = m["short"]
        forms = {s}
        hit = re.match(r"^(.*?)\s*([A-Za-z0-9][A-Za-z0-9/._\- ]*)$", s)
        if hit:
            if hit.group(1).strip():
                forms.add(hit.group(1).strip())
            if hit.group(2).strip():
                forms.add(hit.group(2).strip())
        for part in re.split(r"[\s/、,，（）()]+", s):
            part = part.strip()
            if part and re.search(r"[A-Za-z0-9]", part):
                forms.add(part)
        for f in forms:
            idx.setdefault(f, s)
    _INDEX = idx
    return idx


def _grade_index():
    """牌号（304 / 316L / 6061 / 3.3）-> 短名。"""
    global _GRADES
    if _GRADES is not None:
        return _GRADES
    import re
    import preview
    gidx = {}
    for m in preview.materials():
        for g in re.findall(r"[0-9]+(?:\.[0-9]+)?[A-Za-z]*", m["short"]):
            gidx.setdefault(g.upper(), m["short"])
    _GRADES = gidx
    return gidx


def _match_one(c, shorts, idx, low, gidx):
    """一条搜索结果 -> 词表短名列表（0 条或多条）。"""
    import re
    import preview
    c = str(c).strip()
    if not c:
        return []
    if c in shorts:
        return [c]
    hit = preview.to_short(c)
    if hit in shorts:
        return [hit]
    key = c.replace(" ", "")
    if key in idx:
        return [idx[key]]
    if key.lower() in low:
        return [low[key.lower()]]
    out = []
    # 复合写法：PC/ABS、TA2/TA1
    for part in re.split(r"[/、,，+]+", c):
        part = part.strip()
        if part and part != c:
            for s in _match_one(part, shorts, idx, low, gidx):
                if s not in out:
                    out.append(s)
    if out:
        return out
    # 牌号：SUS304不锈钢 / 6061-T6铝合金 / 316L（单字符牌号噪声太多，不要）
    for g in re.findall(r"[0-9]+(?:\.[0-9]+)?[A-Za-z]*", c):
        if len(g) < 2:
            continue
        s = gidx.get(g.upper())
        if s and s not in out:
            out.append(s)
    if out:
        return out
    # 前缀：ABS合金 / PP双色包覆（拉丁缩写后不能紧跟字母，否则 PPSU 会被当成 PP）
    pre = [k for k in idx if len(k) >= 2 and c.startswith(k) and (
        not k.isascii() or not c[len(k):len(k) + 1].isascii()
        or not c[len(k):len(k) + 1].isalpha())]
    if pre:
        k = max(pre, key=len)
        return [idx[k]]
    # 品类词：拉丁缩写按词边界，"PP" 不能命中 "PPSU"
    up = c.upper()
    for k, s in FAMILY.items():
        if k.isascii():
            hit = re.search(r"(?<![A-Za-z])%s(?![A-Za-z])" % re.escape(k.upper()), up) is not None
        else:
            hit = k.upper() in up
        if hit and s in shorts and s not in out:
            out.append(s)
    return out


def match_names(cand):
    """只保留词表短名；返回 (names, unknown)。"""
    import preview
    shorts = {m["short"] for m in preview.materials()}
    idx = _index()
    low = {k.replace(" ", "").lower(): v for k, v in idx.items()}
    gidx = _grade_index()
    names, unknown = [], []
    for c in cand:
        got = _match_one(c, shorts, idx, low, gidx)
        if not got and str(c).strip() not in unknown:
            unknown.append(str(c).strip())
        for s in got:
            if s not in names:
                names.append(s)
    return names, unknown


def run(text, cfg=None):
    text = (text or "").strip()
    if not text:
        raise ValueError("工况不能为空")
    cfg = cfg or _cfg()
    if not cfg.get("api_key"):
        raise RuntimeError("没有 api_key（config.json 或 DEEPSEEK_API_KEY）")
    if text in _cache:
        return _cache[text]
    body = {
        "model": cfg.get("model", "deepseek-flash"),
        "messages": [{"role": "system", "content": SYSTEM},
                     {"role": "user", "content": text}],
        "tools": [{"type": "deepseek_web_search", "name": "deepseek_web_search"}],
        "safety_check": {"level": "high"},
        "max_tokens": 800,
        "stream": False,
    }
    url = str(cfg.get("base_url", "https://api.deepseek.com/v1")).rstrip("/") + "/chat/completions"
    data, status, err = _post(url, body, int(cfg.get("timeout", 30)) + 30, cfg.get("api_key", ""))
    if data is None:
        raise RuntimeError("网络错误：%s" % err)
    if status != 200:
        raise RuntimeError("模型返回 %s：%s" % (status, err or ""))
    msg = (data.get("choices") or [{}])[0].get("message") or {}
    raw = msg.get("content") or ""
    names = []
    try:
        js = json.loads(raw[raw.index("{"):raw.rindex("}") + 1])
        cand = js.get("names") or []
    except Exception:
        cand = [x.strip(" \n\"'") for x in raw.replace("，", ",").split(",")]
    names, unknown = match_names(cand)
    out = {"names": names, "unknown": unknown, "raw": raw[:1500], "tool_used": True}
    _cache[text] = out
    return out


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    t = " ".join(sys.argv[1:]) or "汽车刹车踏板"
    print(json.dumps(run(t), ensure_ascii=False, indent=1))
