# -*- coding: utf-8 -*-
"""判定专用数据：成本拆两栏 + 失效模式标签。

属性卡（八维五档）是「展示」，这里是「判定口径」，二者分离：
- PRICE：材料单价 10 档（10＝最便宜，1＝最贵）；MAKE：制造性 1–5 分。
  判定时 price/2 折回 5 分制（score.py 的 PRICE_MAX）。
- FAIL：每种材料的失效模式；mitigated=True 表示有成熟对策，场景可以放行。
- HARD：硬度/软度，1 = 很软（橡胶、石墨）… 5 = 很硬（陶瓷、硬质合金）。
  只在判定层使用；属性卡与雷达图暂时仍是八维，不展示这一维。
"""

from catalog import (PRICE, MAKE, HARD, FAIL, MERITS, MERIT_TAGS, PROCESSES, SUBGROUPS,  # noqa: F401
                      PROPS, PROP_TAGS, PROP_FAMILIES, PROP_PREFIX)  # noqa: F401  单一定义在 catalog.py
