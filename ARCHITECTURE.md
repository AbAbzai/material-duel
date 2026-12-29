# 材料斗蛐蛐 · 结构说明

给「需要快速接手」的人（或子代理）看：每个文件负责什么，改哪里会牵动哪里。

## 目录

```
斗蛐蛐/
├─ build/          所有 Python：数据、算分、文档生成、校验、bench
├─ web/            前端 + AI 后端（静态根只有这一层）
│  ├─ data/        由 export_data.py 生成，别手改
│  ├─ docs/        站内文档（build/web_docs.py 生成：6 页 + 雷达 WebP）
│  └─ *.py         server / prompt / preview（AI 相关）
├─ radar/          62 张九维雷达 PNG（文档与页面共用）
├─ 文档/           四份 docx + bench_report.json + tag_audit.md
├─ config.json     API key 等配置（在静态根之外，不会被下载）
├─ ARCHITECTURE.md / HANDOFF.md
└─ build/build_all.py   一键重建
```

## 数据

| 文件 | 职责 |
|---|---|
| `build/catalog.py` | **唯一数据源**。62 种材料的九维档位、硬度、单价、制造性、失效标签、两级分类、分组；`VERSION`、`OUT_*`、旧名映射 `ALIASES`/`canon()`。加材料＝在这里加一行。 |
| `web/data/materials.json` | 由 `build/export_data.py` 生成，网页用；不要手改。 |
| `web/data/scenes.json` | 三张内置场景卡，手写。 |

## 算分（一份规范，两份实现）

| 文件 | 用途 |
|---|---|
| `build/score.py` | **唯一实现（Python）**：分档、方向、否决、禁项展开、排序、并列、`explain`。 |
| `build/scenario.py` | 只做适配：把场景卡喂给 `score.rank`，再排版成 docx。 |
| `web/preview.py` | 只做适配：加载 JSON、调 `score`（`sys.path` 指到 `build/`），外加 `diagnose` 体检。 |
| `web/engine.js` | 浏览器里的 JS 实现（无法共用 Python），由一致性测试锁住。 |

`build/validate_web.py` 每次跑 12 张随机卡（权重/方向/否决/禁项/修正全随机）交给 node 与 Python，逐名逐分比对；改规则只改 `score.py` + `engine.js` 两处，跑 `--check` 就会暴露漂移。

## 文档生成

| 文件 | 产物 |
|---|---|
| `build/build_attrs.py` | `文档/斗蛐蛐 材料基础属性 v*.docx`（62 张卡 + 四张附录） |
| `build/rules.py` | `文档/斗蛐蛐 判定规则.docx` |
| `build/scenario.py` | `文档/斗蛐蛐 场景试跑.docx` |
| `build/sensitivity.py` | `文档/斗蛐蛐 敏感性检验.docx` |
| `build/web_docs.py` | `web/docs/*.html`（四份 docx + 两份玩法说明上站，62 张雷达 WebP） |

## 校验与流水线

| 文件 | 检查什么 |
|---|---|
| `build/build_all.py` | 一条命令：雷达 → 四份 docx → 网页/网站文档 → bench → 校验；`--check` 只跑校验（约 8 秒）。 |
| `build/validate_attrs.py` | 卡数、表结构、逐格数据、字体、页脚、九维措辞。 |
| `build/validate_rules.py` | 规则文档的六节结构与逐格数值。 |
| `build/validate_scenario.py` | 场景表行数、分数复算、排序单调。 |
| `build/validate_sensitivity.py` | 稳定率区间与逐名次表。 |
| `build/validate_web.py` | 跑 `web/test_*.js`、`test_*.py`，比对 Python/JS 排名、DOM id、数据键；并断言 `config.json` 不在 `web/` 里，检查 `web/docs` 站内文档页与图片。 |
| `build/validate_bench.py` | 21 个基准场景的 schema + 两次运行一致 + 阈值。 |
| `build/bench.py` / `bench_cases.py` | 场景基准；`--ai` 会用本机 8123 真实生成卡做抽检。 |

## 网页

| 文件 | 职责 |
|---|---|
| `web/index.html` | 页面骨架；资源 `?v=` 由 `build_all.bump_web_version` 自动加一；顶部有「文档」入口。 |
| `web/docs/index.html` | 站内文档索引 + 6 个文档页（四份 docx、对战说明、擂台说明），由 `build/web_docs.py` 生成。 |
| `web/app.js` | 前端全部逻辑（约 1000 行，未拆分：表格 / 搜索 / 编辑器 / 自审预览 / 对战 / AI 面板）。 |
| `web/card.js` | 规则卡校验与编解码（canonical JSON → base64url 链接）。 |
| `web/server.py` | 静态（根＝`web/`）+ `POST /api/scene`；持 key，调模型，跑自审与闸门；配置读项目根 `config.json`，热加载。 |
| `web/prompt.py` | 提示词、JSON schema、`validate_card`、补丁应用、结构规则、价格档位。 |

静态根只到 `web/`：`/web/...` 与 `/...` 等价（`translate_path` 兼容旧链接），`config.json`、`build/*.py`、`文档/*.docx` 都不可下载。

## 改动的三种典型路径

1. **加/改一种材料**：只改 `build/catalog.py` 一行 → `python build/build_all.py`（雷达、文档、网页、校验全自动）。
2. **改判定规则**（比如否决语义）：改 `build/score.py` + `web/engine.js`，`scenario.py`/`preview.py` 只做适配 → `python build/build_all.py --check` 先看校验，再全量。
3. **改网页交互**：改 `web/app.js` / `index.html` / `style.css` → `python build/build_all.py --only web`（顺带 bump `?v=` 并重生成站内文档），再 `--check`。

## 已知技术债

- 算分两份实现（Python + JS），靠 `validate_web` 的随机卡对照兜底。
- `app.js` 单文件约 1000 行，未拆模块。
- 无类型标注，函数间靠约定；改签名要顺手改调用方和测试。

## 规则常量的单一来源（v0.16 起）
- 档位/分数、价格档位区间与别名、优点加分、修正类别、默认成本拆分、九个权重键——全部定义在 web/prompt.py。uild/export_data.py 把它们导出成 web/data/materials.json 的 
ules 块，前端启动时 CARD.configure(DATA.rules) 覆盖脚本里的默认值，价格下拉也由它生成。uild/validate_web.py 的 check_rules_block() 逐项比对两边，防止再出现「HTML 一份、Python 一份」的漂移。


## 展示层拆分（v0.16 起）
- web/ui.js：雷达图（单材料 / 双材料）、escapeHtml、hexA、gradeOf、
adarValue，全部是纯函数，入参只收 dims/labels/颜色，不碰页面状态。pp.js 通过 UI.* 调用，自己只管取数与渲染编排。改画图只动 ui.js，改交互只动 pp.js。

## 代码分类
文件按「数据 / 生成 / 排版 / 校验 / 后端 / 前端 / 测试 / 产物」八类，见 `代码地图.md`。
- `build/audit_third_party.py`：第三方准度审计（不接入 CI，需第二家 key 或人工盲审）。
