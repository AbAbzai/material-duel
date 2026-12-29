# 材料斗蛐蛐 · 交接说明（新会话先读这一份）

> 最后更新：2026-12-29。版本号以 `python build/build_all.py` 的输出为准（当前 v0.17 / 网页 ?v=164，会自动 bump）。

## 这是什么
把材料当选手、场景当裁判的选材演示：62 种材料 × 九维档位 + 失效标签 + 优点标签，按场景权重加权、门槛/失效否决、近差修正后排名。网页里可让 AI 把一句话编译成规则卡，也能手动改权重/否决/禁项，另有课堂（题库，页面暂屏蔽）和擂台（下注对战）。

## 目录与职责
| 路径 | 职责 |
|---|---|
| `build/catalog.py` | **唯一数据源**：材料行（含硬度和 2–3 条优点）、两级标签、`VERSION`、`OUT_*`、`ALIASES`/`canon`/`to_short` |
| `build/score.py` | **唯一算分实现**：分档、方向、门槛、禁项展开、优点加分、排序 |
| `web/engine.js` | 同一规范的 JS 版，被随机卡比对锁住 |
| `build/build_all.py` | 一键：雷达→四份 docx→网页数据→网站文档→校验；`--check` 只校验 |
| `build/gates.py` | 工程门槛阶梯（功能维按权重要求最低档） |
| `build/new_scene_auto.py` | 一句话→AI 规则卡→归一→补门槛→排名→回灌重试 |
| `build/audit_third_party.py` | 第三方独立模型盲测（bench/开放题），产出对照表 |
| `web/server.py` / `prompt.py` / `research.py` | AI 后端：/api/scene、/api/analyze、/api/research（官方 deepseek_web_search → 只留词表短名） |
| `web/app.js` + `ui.js`/`bracket.js`/`learn.js`/`bet.js` | 前端；测试在 `web/tests/` |
| `文档/` | 产物：属性卡、判定规则、场景试跑、敏感性、bench/audit 报告、核对表 |
| `build/web_docs.py` / `web/docs/` | 站内文档页：四份 docx + 两份玩法说明 → 6 个 HTML（含 62 张 WebP 雷达图） |

## 常用命令（在 `斗蛐蛐/` 下）
```
python build/build_all.py            # 全量重建 + 校验
python build/build_all.py --check    # 只校验
python build/build_all.py --only web # 只重生成网页数据并 bump ?v
python web/server.py --port 8123     # 本地服务（静态 + AI 接口）
python build/bench.py                # 21 例工程基准
python build/bench.py --ai-k 8       # 用本机 8123 真跑 AI 卡
```
启动/关闭网页也可用根目录 `启动网站.bat` / `关闭网站.bat`（GBK）。

## 密钥纪律（2026-12 起）
- **存放地**：本地项目根 `斗蛐蛐/config.json`；Render / Railway 用环境变量 `DEEPSEEK_API_KEY`（Railway Variables 里也不要写进仓库）。`web/`、`文档/`、代码、日志、截图里都不许出现明文 key。
- 脚本读 key 后要打印只能打掩码（前 6 位 + 长度）；调试时别 `print(config)`，也别把 key 贴进问答/文档。
- `python build/check_secrets.py` 扫全仓（只放过项目根 `config.json`），`build_all.py --check` 已自动跑；报红就说明明文 key 落进了文件。
- key 一旦进过聊天记录、截图或文件：去 DeepSeek 后台**作废重发**，删文件不算修好。
- 以后网页静态根改白名单时，`config.json` 永不进静态目录。

## 当前状态
- 材料 62（金属 14、无机 12、有机 16、复合 13、功能 7）；失效标签 52 种模式、133 处挂载、24 小类、8 大类；优点 17 个、三档 0.30/0.20/0.10。
- 九维 + 成本拆单价/制造性；材料单价 **10 档**（按参考料价 元/kg 定档，判定时 /2 折回 5 分制）、制造性 5 档；价格定位 5 档约束**成本合计**；反向维有上限否决。
- 判定：总分降序 → 主维 → 成本（末位 tie-breaker，同分时才用）→ 序号；修正只认「相邻名次差 ≤0.25」且有类别与依据；优点加分按档、单材料 ≤0.80，材料个数不限。
- bench 21 例（全部可判、缺口 0）：top1 17/21、top3 20/21、品类 21/21、mrr 0.88（biasable 3）。
- 擂台：牌堆 102 轮（覆盖 34 场景，68 强 + 34 出局），赔率按连胜阶梯（2.0→8.8），连胜纪录本地存。
- 课堂：18 个多选小课（原 20，热弹簧/气瓶两组随 bench 删除）；每课的「期望答案」来自 bench 并做过一致性校验（≥1 合理）。
- AI 卡实测：bench 上 top1 约 35%、top3 50–60%（远低于手写卡）。
- 手机适配：2026-12-28 完成（见第 35 条）；同日擂台卡片改为并排紧凑（见第 36 条）。
- 站内文档：2026-12-29 完成（见第 37 条）。

## 已知问题（按优先级）
1. ~~**P0 安全（未修）**~~（已完成，2026-12-12，见第 30 条）：静态服务已改扩展名白名单；响应头、可选口令、每日额度与并发上限、`/api/health` 已加；HTTPS 与访问控制在 `文档/部署与公网.md` 走 Cloudflare。
2. ~~AI 场景 0/10 通过~~（已修）：`build/gates.py` 加 `anchor_gates(card, expect, mats)`——第一名不是期望材料时，找「期望最弱的一个都比第一名强 ≥1 档」的维补否决线，只在「换人后第一名∈期望且所有期望仍进榜」时接受，否则撤销换下一维；`build/new_scene_auto.py` 接入，并把模型这一轮把门槛加死（alive 为空）的情况退回上一版可用卡。实测 10 条 AI 工况：期望进前五 **10/10**（原 0/10），第一名就是期望材料 6/10；锚定只在「真有该维」时生效——微波炉托盘（石墨 vs 硼硅玻璃）、光伏边框这类第一名在关键维本来就不弱，锚定拒绝补门槛，属模型权重问题，不是门控缺陷。
3. ~~成本权重偏高~~（已修）：两件事。① **比例**——排名里成本降到末位 tie-breaker（`score.py`/`engine.js`：总分 → 主维 → 成本 → 序号）；实测把成本提到主维之前（哪怕只在 0.25 近分窗口内重排）bench top1 会从 17/20 掉到 13/20，已否决该写法。② **上限与分档（2026-12 重做）**——五档区间改为全部落在 [0, 0.30]：入门 0.24–0.30 / 大众 0.18–0.24 / 中端 0.12–0.18 / 高端 0.06–0.12 / 奢侈 0–0.06（`web/prompt.py` 的 `TIERS`，`COST_CAP = 0.30` 兜底）。上限 0.30 是 bench 24 例量出来的：把超过 0.30 的成本权重压回 0.30、其余维按比例放大，top1/top3/mrr 与完全不压相同（14/21、17/21、0.747），压到 0.25 掉到 0.715、0.20 掉到 0.709。原来 `COST_CAP = 0.20` 的写法会让入门/大众/中端三档都被压成 0.20（等于三档合一），所以改成「先定上限、再按五档分区间」；**手写卡的豁免也取消**（同一档不能两种含义），模型漏写档位或档位认不出时仍走 `_cap_cost` 压到上限。同步改了 `build/validate_web.py`、`web/test_prompt.py`（断言五档上限都 ≤ COST_CAP、手写卡同区间）、`写卡纪律.md` 档位表、`build/rules.py` 导出的说明文字。
4. ~~一句话出卡会给出空榜~~（已修）：模型写的否决自相矛盾（同一维 「min 3」与「max 3」并存）或几条门槛叠加，会把 62 种材料全毙，页面显示「暂无候选」。两处修：① `score.normalize_card`（`engine.js` 镜像）丢掉同一维上与 `min` 矛盾的 `max` 门槛，矛盾项记在 `veto_conflicts`；② 新增 `score.soften_to_alive(card, mats, sub_tags)`——只在**存活为 0** 时生效，每次把「放宽后存活最多」的那条门槛降/升一档，最多 8 次、目标 ≥6 种，记录写进 `audit.softened` 与 `note`（「自动放宽门槛：比强度/比刚度 4→3…」）。接线：`web/server.py` 在 `relax_over_veto` 之后调 `preview.soften`，`build/new_scene_auto.py` 的 `evaluate()` 空榜时也调。实测 8 条自测工况（临时探针 `build/.tmp_quality.py`，两次采样）：电饭锅内胆 0→3 种、自行车车架 0→4~15 种，空榜不再出现；第一名对不对是另一件事（模型权重押错维）。`web/test_preview.py` 新增两张回归卡（同一维 min/max 矛盾、门槛叠加全毙）+ 断言「非空榜不该被 soften 动」。
5. 官方 web search 已接成 `/api/research`（`research.py` + `server.py`，`test_server.py` 覆盖 mock/400/502）；`build/research_check.py` 对 10 条 AI 工况出报告 `文档/research_check.md`：与引擎前五重叠 3–5/10，丢词多是 62 种词表表示不了的牌号（17-4PH、VG-10、5052、Q345、PPSU…）。`new_scene_auto` 现在 ok/bad 都落盘 `expect`，`文档/new_scenes.md` 的「丢弃」行也填期望列。检索早已也接进「一句话出卡」主流程，见第 12 条。
6. 缺维 4 个：磁性能、电性能、透明性、耐蚀等级（bench 里有 known_gap）。
7. 双实现：`score.py` 与 `engine.js`（有随机卡锁）；`app.js` 仍偏大。否决文案的档位取整已统一成 half-up（成本原值常带 .5，Python 的 `round` 是银行家舍入，会和 JS 的 `Math.round` 对不上）。
8. 一句话出卡准确度（2026-12 实测 8 条人工期望）：第一名命中 2–4/8、前五有正确答案 6/8（两次采样不同的原因是模型有随机性）。错的多数是模型权重押错维（高频基板把「绝缘好」当硬性需求却给石墨最高分、台面把 C/C 复合材料推第一），下一步是回灌重试或人工改卡，不是代码 bug。
9. AI 现写卡实测（2026-12，剔除 4 个缺维工况）：`build/ai_cards_check.py` 给模型 20 句工况、不给期望，让它自己写卡，再由引擎排名，对照人工期望清单（含同大类的可接受替代算「合理」）。结果：**第 1 名 9/20（45%）、前 3 名 14/20（70%）、前 5 名 15/20（75%）**，前五合理材料平均 2.0 个（满分 5），空榜 0 条。**口径：这是含回灌的数字**（deep 档），同样 20 条在干净档（不回灌）第 1 名为 8/20。分场景：交通能源与海洋 3/5·5/5·5/5（最好）、机械传动 1/3·3/3·3/3、高温热工 1/3·2/3·2/3、家电厨具 2/3·2/3·2/3、工业模具 1/3·1/3·2/3、消费电子与玩具 1/3·1/3·1/3（最差）。典型错法：外壳类被「硬度/耐磨」权重带偏（钛合金、NiTi 进前五）、耐磨衬板反过来选了不锈钢、高温弹簧选到树脂——都是模型权重押错维，不是排序 bug。报告：`文档/ai_cards20.md`，原始卡：`文档/ai_cards20.json`。
10. 模型回复容错：JSON 后面再贴一段解释（解释里带花括号）或连着两个对象时，`json.loads` 报 `Extra data`、修复重试也救不回来（页面显示「模型返回的卡不合法」）。`web/prompt.py` 的 `extract_json` 改成先用 `JSONDecoder().raw_decode` 取「第一个完整对象」，再退回「截到最后一个括号」+ 宽松修复；`web/test_prompt.py` 加了三个回归（尾随解释带花括号、两个对象粘连、代码块+尾随解释）。
11. ~~引擎两处与 Python 不同步~~（已修，2026-12）：① `engine.js` 的 `rawScore` 对认不出的维度名返回 `undefined`，整张卡算成 `NaN`，排序退化成数据原序；`score.py` 那边是 `SCORE.get(..., 0)`（记 0 分）。改成认不出记 0 分。② `normalizeCard` 原用 `WeakMap` 按对象身份缓存，而编辑器/预览是**原地改卡**（`draft.weights[dim] = …`），改完重排会拿到旧卡；缓存已删除（300 次 rank 共 92ms，不值得缓存）。验证：随机 300 张卡对拍 Python/JS 的存活名单 300/300 一致；回归进 `web/tests/test_engine_cache.js`（改卡生效、别名维不出 NaN、连排两次一致），`web/test_preview.py` 加了一张「认不出的维度名」对拍卡。
12. 联网检索已进「一句话出卡」流程（2026-12）：`server.generate` 先 `research_hint()` 查一次常用材料（`config.json` 里 `research: false` 可关；mock、没 key、检索失败都降级为空，不影响出卡），把词表短名塞进 `prompt.build_messages(..., hint=...)` 的用户消息（措辞写明「参考，不是结论；物理约束优先」）。出卡后 `research_fix()` 比对 expect 与检索：**只有完全不相交才回灌一轮**，且必须「新 expect 与检索有交集 + 自洽数不降」才采用，否则记 `rejected` 保留原卡。卡里新增 `card.research = {names, expect_hit, ok, rounds?, rejected?}`，页面 AI 预览多一行「联网核对：检索到 …；预期与检索重合 N 个」。A/B 实测 6 条工况（research 开/关各跑一遍）：第 1 名命中 1/6 → 2/6，前五仍 3/6，单卡多 3–5 秒；模型常直接照抄检索名（6 条里 5 条的 expect 与检索重合），所以这一步主要改「expect 从哪来」，不改权重判断；检索也会给错品类（矿浆耐磨衬板检索到 CFRP/PP，回灌轮被自洽门挡回）。回归：`web/test_server.py` 11g（短名进提示、不相交回灌、research=false 不调检索、检索异常降级）。`generate` 的缓存键已带上 research 开关。
13. 模型把维度名当禁项（2026-12 修）：真实报错「未知禁项标签或小类：疲劳」——模型在 `forbid` 里写了维度名，`validate_card` 判整卡非法，JSON 修复重试也救不回来。修法：`web/prompt.py` 新增 `_drop_unknown_forbid(obj, tags)`，只在**模型输出路径**（`parse_reply`）里把「既不是标签也不是小类」的词丢掉并记进 `audit.dropped_forbid`；大类仍照旧报错（明确意图错误，文案更清楚），手写卡/bench 卡不走这里、仍严格。回归：`web/test_prompt.py::test_drop_unknown_forbid`（`forbid: ["疲劳", "腐蚀"]` → 只留「腐蚀」且 audit 记录；大类仍报错）。
14. 用户选的档位被回灌轮顶掉（2026-12 修）：`consistency_fix` / `research_fix` 里回灌的卡原样调 `P.apply_tier(card2)`，用的是**模型自己写的 tier**；用户在下拉框选了「中端」也可能拿到模型写的「高端」成本（实测同一句出现 `tier=高端, 成本=0.10`，而档位审计写的是中端 0.12）。修法：两个函数都加 `tier=None` 参数并 `P.apply_tier(card2, tier, source="manual" if tier else "model")`，`generate` 把用户档位传进去。回归：`web/test_server.py` 11e2（假模型每轮都写「高端/成本 0.35」，经 `consistency_fix(..., "中端")` 后必须落回 0.12–0.18 且 `tier == "中端"`）。
15. 工程门槛阶梯加严（2026-12，用户提「否决可以激进一些」）：`build/gates.py` 的 `_line_for` 由「0.30 档 → 4（硬度/高温）/ 3（其他）、0.20 档 → 3」改成「0.30 档 → 5（硬度/高温）/ 4（其他）、0.20 档 → 3」；同时 `web/server.py` 的 `generate` 在 `apply_tier` 之后接上 `gates.apply_gates(card)`——原来只有 `build/new_scene_auto.py` 用阶梯，网页「一句话出卡」根本没用过，模型写多松就多松，于是出现「关键维刚合格、靠密度/成本翻盘」。实测（`文档/ai_cards20.json` 的 20 张 AI 卡离线重排）：top1 10/20 → 12/20、top3 15 → 16、前五仍 16/20；真实翻转是 tool_die 中碳钢 45 → 冷作模具钢 Cr12MoV（对），shell/chem_pipe 只是两个都不在期望里的材料互换。已有更严的门槛保留（3 元组 `[维, 档, 理由]` 也按 `min` 认）。手写卡与 `web/data/scenes.json` 的预设场景不经过阶梯（否决是人写的）。回归：`web/test_preview.py` 末尾断言阶梯映射与「已有 5 档不被放宽」；`web/test_server.py` 11e3（假模型写 疲劳寿命 0.30 + veto min 2，出卡必须被提到 min 4 且 `audit.gates` 有记录）。

16. 优点加分解封材料个数（2026-12，用户要求「只要对应到的都加」）：原来一卡最多给 3 个材料加优点分，四道闸分别拦在 `web/card.js`（`biasEntries.length > 3` 直接判非法）、`web/app.js`（编辑器第 4 个点不上）、`web/server.py` 的 `bias_gate`（「超过 3 个材料上限」）、`web/prompt.py` 的 `apply_patch`（自审补的 bias 第 4 个被 `continue` 掉）。现在**个数不限**：只要理由里的优点标签真实在该材料上就给加分；单材料上限仍是 0.80（2–3 个优点的档位之和），加分仍按档位硬纠正、无据/超额仍丢弃。同步改了系统提示第 5 条与候选材料说明（「一卡最多 3 个材料」→「材料个数不限」）、自审 patch 说明（「最多 2 条、总分 ≤0.30」→「条数不限（只给真实拥有该优点的材料）」）、`build/rules.py` 导出的说明、`写卡纪律.md`、`对战说明.md`。bench 不受影响（24 例手写卡 bias 全空）：top1 17/20、top3 20/20、mrr 0.917 不变。回归：`web/tests/test_card.js` 的 `biasFour`（4 个材料能过校验）、`web/test_server.py` 11d 末尾（4 个合法材料全保留）。

17. 页面显示「回灌改了什么」（2026-12，用户要把「模型忽略了什么、回灌补了什么」展示给用户）：`web/server.py` 的 `generate` 在 `parse_reply` 之后、任何后处理之前把第一版卡原样 deepcopy 成 `raw_card` 放进 payload；`web/app.js` 新增 `diffBlock(raw, card)`，在 AI 预览里渲染一个可展开块——标题「回灌改了什么：权重 3 处 · 补门槛 2 条」，正文列「成本 0.22 → 0.24」「主维：成本 → 韧性」「补门槛：导热 不高于 3（外壳需绝缘…）」「加禁项：脆断无预警」「加优点分：PC +0.30」；一处没改时显示「这一版没改（模型第一遍就写对了）」。回归：`web/test_server.py` 11e3 断言 `raw_card` 里是模型原始权重 0.30、原始松门槛 2 档。实测（真实 API，厨房小家电外壳）：模型原始 成本 0.22 / 韧性 0.22、主维「成本」→ 终版 成本 0.24 / 韧性 0.25、主维「韧性」，回灌补了 成本≥3 与 导热≤3 两条门槛，6 条优点分被按档位纠正。同一句也写进「排名分析」区（`index.html` 的 `#analyzeDiff`，`app.js` 的 `renderAnalyzeDiff`）：出卡后显示「回灌改了什么：权重 2 处 · 补门槛 1 条。排名按回灌后的卡计算…」，没改动则显示「排名就是模型的原始判断」；换场景时清空。统计逻辑抽成 `diffStats(raw, card)` 供 `diffBlock` 与这句共用。
18. 课堂暂时屏蔽（2026-12，用户「课程先暂时屏蔽掉，我们不用」）：`web/index.html` 顶部导航去掉「课堂」，路由白名单由 `["select","learn","duel"]` 改为 `["select","duel"]`，`#/learn` 现在跳回选材页，`Learn.mount()` 那行也删了。`lessons.js` / `learn.js` / `data/lessons.json` 与 `build/gen_lessons.py`、`validate_web.py` 的题库断言都保留（随时可恢复）；恢复时把导航那行和路由两处数组加回 `learn`。

19. 擂台题目工程正确性契约（2026-12，用户「所有放进擂台里的题都要保证在工程上的正确性」）：新增 `build/deck_spec.py`（标准唯一来源）与 `build/check_deck.py`（校验器，已接进 `build_all.py --check`，最后一环）。契约 C1–C6：verified 必须 true 且来源已登记；赢家 ∈ 该场景人工合格清单 `expect_names`；**输家 ∉ 清单（两个选项都算对＝歧义题，禁进）**；赢家不触发否决，强题输家存活且分差 0.45–0.90、出局题输家被否决且分差 ≥0.30；scores / winner_rank / top5 必须能被当前规则重算（防 deck 与 score 漂移）；每场景正好 3 题、id 全局唯一、同一材料最多当 8 次答案、weights 合计为 1。生成侧 `build/gen_deck.py` 改为引用 spec 常量并在写盘前调 `DS.verify`，同时修掉这次查出的三个真问题：① id 撞车（`"%s-%s"` 同场景同题型重复，实测 `hinge-strong` 出现两次）→ 改成 `场景-题型-序号`；② 歧义题（`thermos-strong` 的 316L 与硼硅玻璃都在合格清单）→ 配对时跳过「对手也在清单」的组合；③ 牌堆过期（`winner_rank` 记 3、按现规则重算是 1，前五也不同）→ 重生成；另修 `scene_of` 漏存 `primary`（重排主维并列退化）与出局题兜底会违反 0.30 分差。重生成后 39 题 / 13 场景（26 强 + 13 出局）全过。food_hose 场景因 2026-12 把手写卡成本压到 0.30 后只剩 4 种材料存活、凑不出 2 道 0.45–0.90 的强题，已加进 `gen_deck.py` 的 `DECK_SKIP`（界面/测试的 51 轮 17 场景同步改成 39 轮 13 场景）。校验器自带负向自检（赢家不在清单 / 歧义 / id 重复 / 分数不符四种假卡必须被拦），防止有人把规则改松。以后接 AI 出题：先在生成侧核对并登记 `deck_spec.SOURCES`，合格清单必须人写。

20. 题库调题 + 踢掉 3 个硬伤场景（2026-12，用户「先把后三个不对或只对一个的给踢掉，然后把剩下的卡调题放回题库」）：删掉 `build/bench_cases.py` 里的 hot_spring（600 °C 弹簧）/ gas_cylinder（35 MPa 气瓶）/ propeller（船用螺旋桨，带维度缺口），`build/validate_bench.py` 断言改 21。又用 AI deep 档重出 5 张卡（thermos/brake/furnace_liner/hinge/hot），只采纳两张：**thermos** 换成 AI 版（primary 由导热改韧性、导热 -1、veto 高温≥3 + 韧性≥3 + 导热≤3），**furnace_liner** 换 AI 版（高温 0.30 主维、高温≥4 + 尺寸≥3）并把 expected 补上「C/C 复合材料」；**brake 回退原卡**（AI 版让纯钛 TA2 抢第一，判为非工程答案），**hinge/hot 不采纳**（AI 版分别推出 Inconel、氮化硅当第一，不合理）。AI 卡自带的 bias 入题库时全部丢弃（模型会写 0.8 这类越界档位）。连带：bench 21 例 → top1 15/18、top3 18/18、mrr 0.917；牌堆 48/16 → **39 轮 / 13 场景（26 强 + 13 出局）**（`gen_deck.py` 断言、`validate_web.py`、`test_bets.js`、`test_arena.js` 同步；brake 因「赢家是钛合金、不是工程主流的钢」被踢出擂台，见下）；课堂 20 → **18 课**（`test_lessons.js`、`validate_web.py` 下限改 18）。临时探针 `build/.tmp_cards5.py`/`.json` 已删。**接着把 brake 也踢出擂台**（用户看到牌堆里「不锈钢 316L vs 钛合金 TC4，TC4 胜」的刹车踏板题，问「这种不符合工程现实的题还在库里吗」）：根因是成本只有 5 档、钢 5 档 vs 钛 2 档只差 3 格，而比强度 0.30 让钛稳赢 0.9 分；实测四种改法（成本升到 0.30 主维 / 加「成本≥4」否决 / 比强降到 0.22 / 两者并用）全部让 **聚甲醛 POM 或 PP 窜到第一**（塑料靠密度 5 + 成本 4–5 拿分），说明这个场景在现有维度下做不出工程正确的题。处理：`gen_deck.py` 的 `DECK_SKIP` 加 `brake`，牌堆 39 轮 / 13 场景（26 强 + 13 出局），`validate_web.py`、`test_bets.js`、`test_arena.js` 同步；bench 仍保留 brake（expected 里本来就有 TC4，只做压测），并在 `bench_cases.py` 的 brake 上加注释说明为什么不进擂台。顺带全牌堆审计：赢家成本 1–2 档的强题只剩 hinge×2（TC4，手机钛铰链合理）与 spring_rt×2（Inconel，高温弹簧合理）。另两件文档事：① 档位锚点表（真实数据 → 低/中/高）从 `文档/材料数据核对.md` 第一节移进基础属性 docx（`build/build_attrs.py` 的 `ANCHORS` + 新增 H2「档位锚点（真实数据口径）」，7 列表；`validate_attrs.py` 的表数断言 +5 → +6）；核对 md 只留指针。② `文档/材料数据表（实测值版）.md` 的档位列与 `catalog.py` 有 22 处不一致（多在导热，普遍偏高一档），已按唯一数据源逐格校正，现在 62 行 0 差异。
21. 单价扩到 10 档 + 成本当预算门槛（2026-12，用户「试着将成本单价拓展到10档，相应的2档的分对照原本的1档…怎么解决成本权重太高影响工程性能与成本权重太低影响现实可行性」）：**① 10 档**：`build/catalog.py` 新增 `PRICE_SCALE = 2` / `PRICE_MAX = 10` / `PRICE_FIX`（旧 1–5 行数据 ×2 展开，新 2 档＝旧 1 档；奇数档留给旧档内价差大的：金刚石 CVD、SiC/SiC = 1，C/C、CF/PEEK = 2，Inconel 718、铍铜 QBe2、钛合金 TC4 = 3）；`build/score.py` 加 `PRICE_MAX` 与 `price_score(mat) = price * 5/10`，`raw_score` 的 COST/材料单价/MERGED 三处折回 5 分制（否决阈值语义不变）；`web/engine.js` 同步 `priceScore`；导出与属性卡（`build/build_attrs.py` 表头「单价 1 贵–10 便宜」）、`validate_attrs.py` 表头断言、`materials_extra.py` 注释同步。纯 ×2 展开后 bench 一字未变（15/18、mrr 0.917），证明改造无副作用（**后按第 22 条改成按元/kg 直接定档**）。**② 成本权重悖论的解**：不是靠调权重，而是「先用预算门槛把买不起的踢出局，权重留在 0.15–0.20」——预算否决写 `["成本", "min", 4, "单价不高于 40 元/kg"]`，并配 `cost_split {"材料单价":1.0,"制造性":0.0}`（否则预算被制造性稀释）。这条写进 `写卡纪律.md` §2。**③ brake 复活**：用户指出踏板现实材料是玻纤尼龙（PA66-GF30 确实是量产踏板臂材料，POM 才会蠕变）。新卡：`weights {比强度/比刚度 0.26, 疲劳寿命 0.19, 韧性 0.157, 硬度 0.105, 尺寸稳定性 0.088, 成本 0.20}`、`cost_split 1.0/0.0`、veto 韧性≥3 + 疲劳≥3 + **成本≥4（预算）**、forbid `["脆断无预警","蠕变"]`、expected `["中碳钢 45","GF-PA6","不锈钢 304","低碳钢 Q235"]`；排名 **中碳钢 45 → GF-PA6 → 304**（成本权 0.15 时 GF-PA6 第一）。brake 从 `DECK_SKIP` 移除，牌堆回到 **42 轮 / 14 场景（28 强 + 14 出局）**（`gen_deck.py` 断言 42/14、`validate_web.py`、`test_bets.js`、`test_arena.js` 同步）。bench 仍 15/18、top3 18/18、mrr 0.917（brake top1 由 TC4 变中碳钢 45）。

22. 单价按元/kg 重定价（2026-12，用户「拍，加工我们不是有制造性吗」——确认料价与加工分开算）：`build/catalog.py` 删掉 `PRICE_SCALE`/`PRICE_FIX`，改成 `PRICE_BANDS = [(8,10),(16,9),(30,8),(55,7),(95,6),(160,5),(300,4),(600,3),(1200,2),(10**9,1)]` + `def price_tier(kg)`（10＝最便宜 ≤8 元/kg，1＝最贵 >1200）；`ROWS` 第 5 字段从旧的 1–5 档**改写成参考料价 元/kg**（62 行全部来自 `文档/材料数据表（实测值版）.md` 的区间中值：金刚石 3000、SiC/SiC 1000、GaAs 2000、CF/PEEK 900、NiTi 750、C/C 500、PZT 500、TC4 450、QBe2 400、Inconel 325、Ti 450…水泥 1），循环改 `PRICE[short] = price_tier(price)`；加工贵不贵仍走「制造性」那一栏，料价只回答「多少钱一公斤」。**49 种材料档位变动 ≥2 档**（Q235/45→10，304/316L/2205/6061/PA6/POM/PC/PMMA/PF→8，H62→6，TA2→5，QBe2/Inconel/C/C→3，金刚石/GaAs→1，SiC/SiC、CF/PEEK、NiTi→2）。重跑 bench：**top1 15/18、top3 18/18、cat 18/18、mrr 0.907（原 0.917）、biasable 2（原 3）**，无空榜、无 rank_gap、3 个 known_gap 不变——重定价基本中性，只挪了个别分。顺手修真 bug：`web/prompt.py` 的 `merit_tags_in` 原来按 `[、,，/]` 拆词，把标签「可粘/复合」拆成两个不存在的词，导致这类优点修正被 `bias_gate` 整条丢弃（`web/test_server.py:194` 断言 4 条只留 3 条才暴露）；改成先认整词、认不出再按 / 拆。

23. 优点个数解封的残留 + 「/」拆词 bug（2026-12，用户「之前我说的解除优点个数限制好像没加上或是bug」）：代码里的四道闸确实已拆，残留的是**文案**和**解析**：① `web/index.html:57` 编辑器标题还写「最多 3 个材料」（已改「材料个数不限」）；② `build/build_attrs.py:357` 属性卡里还写「最多 2 条、合计 ≤0.30」（已改「材料个数不限，单个材料 ≤0.80」）；③ 真 bug：`merit_tags_in`（python）与 `meritTagsIn`（app.js）按 `[、,，/]` 拆词，把整体标签「可粘/复合」拆成两个不存在的词，导致这类优点修正被 `bias_gate` 整条丢弃——表现就是「明明加了第 4 个材料的优点，结果只剩 3 个」。两边都改成先认整词、认不出再按 / 拆；新增回归 `web/test_prompt.py::test_merit_tags_slash`。全量重跑 `build_all.py` 与 `--check` 全绿（属性卡 docx 随之更新，网页缓存版本 bump）。

24. 中性属性标签（2026-12，用户「做一些中性标签怎么样，就是客观的表述导电/透明/绝缘/有磁性/或剩下功能材料的功能」）：给 62 种材料加了**只做硬筛、不参与打分**的中性事实标签。**四族**：电性（导电/半导体/绝缘）、光学（透明/半透明/不透明）、磁性（铁磁/弱磁/非磁）三族互斥、每种材料恰好一个；功能族（压电/软磁/永磁/热电/形状记忆/光电）0..n。**写法**：材料数据是裸值 `props: ["导电","不透明"]`，卡里的禁项必须带前缀 `"属性:导电"`（避免与优点标签「绝缘」「透明」撞名，也让 `expand_forbid` 一眼分流）。**语义**：属性禁项＝这类材料不能用，命中即出局（文案「属性不符：导电」），不走 `mitigated` 放行、不被 `relax_forbid` 自动放宽（属性是物理硬要求）；要求绝缘就写 `属性:导电` + `属性:半导体`，不引入正向 require 字段（会动卡结构、引擎、擂台、编辑器四处）。**实现**：`build/catalog.py` 的 `PROP_PREFIX/PROP_FAMILIES/PROP_TAGS/PROPS`（62 条，放在 ROWS 解析后、分组重排前，重排后按 SHORT_NAMES 再建一次）；`build/export_data.py` 材料行加 `props`、顶层加 `prop_prefix/prop_families/prop_tags`；`build/score.py` 的 `expand_forbid` 改返回 `{"fails":set,"props":set}`，`evaluate` 在失效判完之后查 props 交集；`web/engine.js` 的 `forbidSet/evaluate` 同步（文案一字不差）；`web/card.js`、`web/prompt.py`（系统提示加属性词表与用法、`validate_card` 认前缀、`_drop_unknown_forbid` 丢非法属性）、`web/server.py` 的 `relax_forbid` 跳过 `属性:` 条目。**界面**：编辑器禁项多一组「属性（中性事实）」checkbox、`forbidLabel()` 统一显示「属性·导电」、材料详情多一行属性 chip（`.tag.prop` 中性色）。**文档**：基础属性 docx 的判定表由 5 列扩到 6 列加「属性（中性事实）」，`validate_attrs.py` 同步；`写卡纪律.md` 新增 §7（原 7/8 顺延）。**校验**：新建 `build/validate_props.py`（三族各恰好一个、卡里的 `属性:` 必须登记、导出与 catalog 逐名一致），接进 `build_all.py` 的 checks（现共 9 个 + bench = 10）。**效果**：bench 的分母从 18 变 21（磁芯/绝缘子/镜片三个缺维工况现在可判），**known_gap 3 → 0**，top1 17/21、top3 20/21、品类 21/21、mrr 0.88（rank_gap 1）；顺带修了 `validate_bench.py` 只认失效标签的断言。回归位置：`web/tests/test_engine.js`（属性禁项 → 金属全出局、玻璃/塑料仍在、分数不变）、`web/tests/test_card.js`（属性:绝缘 过 / 属性:易燃 报错 / 裸写绝缘 报错）、`web/test_preview.py`（PROP 卡进 parity）、`web/test_prompt.py::test_prop_forbid`、`web/test_server.py` 11e4（兜底不放宽属性）、`build/validate_web.py` 的断言组。

## 关键决策（别轻易推翻）
- 场景当裁判：权重 + 否决 + 标签，冷门要有物理依据；不做纯比大小。
- 标签两级：大类只导航，禁项写小类或具体标签。
- 成本视为一栏（单价/制造性按比例分），档位约束合计；成本只做末位 tie-breaker，不做主排序键。
- 修正只认近差（≤0.25），必须给依据，服务端可丢弃无据条。
- 属性标签只做硬筛，不加分、不进权重；卡里必须带「属性:」前缀，兜底不放宽。
- 加材料 = `catalog.py` 加一行 + `build_all.py`。
- 擂台题只收「工程上唯一说得通」的：赢家必须在人工合格清单里、输家不许在清单里、分数能被现规则重算；生成与校验共用 `build/deck_spec.py`，`--check` 的最后一道是 `check_deck.py`。
- 出卡链一份：一句话出卡的后处理步骤只住 `web/server.py` 的 `generate`，顺序登记在 `build/pipeline_spec.py`；衍生程序（`build/new_scene_auto.py` 走 `/api/scene`、`build/ai_cards_check.py` 直接 import server）不许自己实现链上步骤。`build/check_pipeline.py` 用 AST 比对，`--check` 会拦单边改动。

## 新会话怎么接
第一句直接说：
> 读 `C:\Users\czz20\Desktop\材料\斗蛐蛐\HANDOFF.md` 和 `ARCHITECTURE.md`，继续做 <任务>；改完跑 `python build/build_all.py --check`。

若涉及公网发布，先做 P0 安全项；涉及数据/规则，改完必须全量 `build_all.py`。

## 总体顺序（2026-12-10，用户定的主线，别打乱）
1. **先完善擂台的设计**（玩法/揭晓/难度/分享都算，见 `对战说明.md` 的局限清单）。
2. **再增加题库**（材料库、场景、擂台轮数一起扩）。
3. **最后安排公网事项**（P0 安全白名单 + 鉴权/额度，HTTPS 走 Cloudflare）。

## 待办（2026-12-09，与用户沟通中，未开工）
1. **出卡三档模式**（页面可切换，`config.json` 默认 `auto`）：`clean` 干净＝出卡 + 全部确定性安全网（档位夹区间 / `gates.apply_gates` / `structural_guard` / `relax_over_veto`+`soften`+`relax_forbid` / `bias_gate`），**不看任何排名结果**；`auto` 智能＝干净 + 只在「第一名不在 expect」时补 1 轮自审；`deep` 全开＝现状（每卡 1–2 轮自审 + `consistency_fix` + 联网）。实测三档（同 20 条工况，`文档/ai_cards_ab.md`）：干净 8/20 · 3.6s、只开检索 8/20 · 7.0s、全开 11/20 · 14.7s。**2026-12-09 已实现并实测 auto vs deep（`文档/ai_cards_modes.md`）**：auto 10/20 · 14/20 · 15/20 · 合理 2.10 · 8.4s（自审触发 9/20）；deep 9/20 · 16/20 · 17/20 · 2.25 · 15.1s。第一名持平、前 3/前 5 各少 2 条、耗时减半。实现：`server.generate(mode=...)`，`build/pipeline_spec.py` 新增 `COMMON`/`MODES`/`KNOWN_STEPS`，`build/check_pipeline.py` 逐档比对分支（deep/auto/clean 三步都过）。**2026-12-09 已落地到页面**：`config.json` 加 `"feedback": "auto"`；AI 面板「价格定位」下面新增「出卡强度」下拉（`#aiMode`，默认智能），选项旁写使用场景；`app.js` 随请求发 `mode`，`server.py` 对非法档位返回 400 `BAD_INPUT`。顺手修了 auto/clean 分支的真 bug：`bias_gate`/`structural_guard` 会按比例挪权重，档位夹在前面会被挤出区间（高端档实测 0.1368），现在改成 `bias_gate` 之后再夹一次再 `_nets`；同步改了 `pipeline_spec.MODES`（clean 4 步 / auto 5 步 / deep 5 步）。实现要点：模式→链的声明必须进 `build/pipeline_spec.py`，`build/check_pipeline.py` 逐模式校验（否则「出卡链一份」的约束会被模式绕开）；`config.json` 加 `feedback` 键；页面所选档位随请求发（像「价格定位」那样）。
2. **auto 档验证**（**已完成，2026-12-09**）：`self_check` 触发改为「`top1 ∉ expect` 才跑 1 轮」已在 `server.generate` 的 auto 分支落地。20 条实测见 `文档/ai_cards_modes.md`：上一轮记录的「5 条改对」这次只复现 2 条（保温杯、齿轮），气瓶是 auto 对 deep 错，炉膛内衬/电池壳两档都不对 —— 说明那批数字里有一部分是当次运气。结论：auto 可作默认（快一半、第一名持平），代价是前 3/前 5 各少约 2 条。
3. **回灌过程展示**（**raw_card 与页面「回灌改了什么」块已完成，见第 17 条；只剩 trace 汇总**）：把散落字段汇总成 `card.audit.trace = [{step, what, why, source:"engine"|"model"}]`——来源分别是 `audit.applied`（自审每轮理由）、`audit.gates`（补的工程门槛）、`audit.tier`（档位夹成本）、`audit.softened`、`audit.dropped_forbid`、`consistency`（前五/轮次）、`research`（检索名与重合数）；页面 AI 预览加一行状态（如「智能模式 · 2 处修正」）可展开成改动流水；payload 保留 `raw_card`（未修正的原始卡）供「原始 vs 修正」并排对比；导出/分享时标「含 N 轮排名修正」，避免把修过的卡当成模型的独立判断。
4. **P0 安全（已完成，2026-12-12，见第 30 条）**：静态服务改成扩展名白名单（HTTP 源码/配置/测试/开发页全 404），另加响应头、可选口令、每日额度与并发上限、`/api/health`；HTTPS 与访问控制在 `文档/部署与公网.md` 里走 Cloudflare。
5. **文档与清理（已完成，2026-12-09）**：`文档/ai_cards20.md` 与 HANDOFF 已知问题里都加了口径提醒（9/20 含回灌，干净档 8/20）；`build/.tmp_*` 全部删除（19 个临时探针/日志）。

25. **必须有（require）与空榜兜底（2026-12-09）**：用户看到「超声波换能器」卡里只有 forbid 不能表达「必须有压电」，先在 plan 模式定方案再实现。卡结构加可选 `require: ["属性:压电"]`：**只认中性属性、AND 语义、最多 2 条**，缺属性出局（文案「缺少属性：压电」）；与禁项同值时以必须有为准、删禁项并记 `audit.require_conflicts`，服务端 `_drop_unknown_forbid` 把非法项丢进 `audit.dropped_require`。落地：`build/score.py`（`require_props`/`evaluate`）、`web/engine.js`、`web/card.js`、`web/prompt.py`（系统提示 + schema + validate_card）、`web/app.js`（属性组双勾选：禁项 / 必须有；`renderMeta` 多一行）、`web/style.css`、四处卡数据（bench_cases/scenario/scenes.json/deck.json）扫描在 `build/validate_props.py`。
    同时修了三个「必须有材料被自己门槛/禁项全毙」的真 bug（都在 `build/score.py` 的 `soften_to_alive` 与 `web/server.py`）：① 目标存活数按 require 池封顶（`target = max(1, min(target, len(need_pool)))`），否则把所有门槛摊平；② 允许「存活仍 0 但违反门槛条数变少」的中间态（评价键 `(len(a2), -_viol(trial))`），有 require 时从最接近原门槛的档位逐档往下扫；③ require 池全灭时逐条删非属性禁项（最多 3 轮，记 `audit.softened_forbid`，note「自动放宽禁项：…（必须有材料全被它毙掉）」）。
    还补了 deep 档的兜底缺口：`self_check` 三个早退分支与 `generate` 的 deep 链末尾都改成 `_nets`（`relax_over_veto`+`soften`+`relax_forbid`），`build/pipeline_spec.py` 的 MODES deep 追加 `nets`，`check_pipeline.py` 现在输出「deep 6 步 / auto 5 / clean 4」。
    冒烟（真服务，「超声波换能器…PZT 压电陶瓷是核心功能相」）：模型自己写出 `require ["属性:压电"]`，终版 `veto [['疲劳寿命',2],['尺寸稳定性',2]]`、`softened` 两条（3→2、4→2）、`softened_forbid ['退极化']`、**alive 1 = PZT 压电陶瓷**。回归：`test_preview.py` 的 REQ/REQ2/REQ3 三张卡、`test_engine.js` 的 `requireProp`、`test_card.js` 四种校验、`test_prompt.py::test_require_prop`、`validate_web.py` 两条引擎断言。bench 未变：top1 17/21、top3 20/21、cat 21/21、mrr 0.880（require 对无 require 的卡零影响）。
26. **材料标本（像素块，2026-12-10）**：用户要「一眼认出材料」（像看到白色金属锭就知道是铁），先试做 10 张、再扩到 62 种，接进选材详情页与擂台卡。实现在 `web/swatch.js`（UMD，19KB，无依赖）：32×32 网格的 `<rect>` 列表，`shape-rendering="crispEdges"`，不加载位图；一条数据 = [短名, 形态, 底色, 纹理, 印记, 一句话]，形态 plate/tile/sheet/weave/wafer/magnet/honeycomb/foam，纹理按形态分（轧制/拉丝/斜纹/斑点/锈斑/气泡/多孔…）。API：`svg(short,size)`/`draw(short,size)`/`list()`/`spec(short)`；未知材料返回空串（页面照常显示文字）。接入：`index.html` 在 engine.js 后加载 swatch.js；详情页 `app.js openDetail` 头部换成 `.detail-head`（64px + 名称/类别）；擂台 `bet.js cardHTML` 换成 `.bet-name`（48px）；样式在 `style.css` 的「材料标本」块。印记（压电闪电/半导体三角/磁体 U）只在 64px 以上画，44px 只剩底色与纹理。校验：`web/tests/test_swatch.js`（62 种与 materials.json 一一对应、SVG 结构、未知材料空值）已接进 `build/validate_web.py`；`build_all.py --only web` → v135，`--check` 九项全绿。预览页 `web/dev/swatch.html`（120/72/44 三档）仅开发用。
    擂台视觉（2026-12-10 追加）：卡面标本放大到 128px 居中，左蓝右橙的对垒底色，中间 VS 圆章脉动（揭晓时换成「胜」并弹一下）；揭晓后赢家卡弹跳、输家去色下沉，战报块从下方滑入；顶部加一行「二选一」提示（揭晓后变绿字「已揭晓」）。实现只在 `web/bet.js` 的 `cardHTML`/`render` 与 `web/style.css` 的 `.bet-fig`/`@keyframes winPop|vsPulse|revealUp`。注意：绘制是字符串拼 SVG（浏览器矢量渲染），不是 AI 生图；检查图用 PIL 复用同一份绘制指令离屏拼（Chrome 无头在沙箱内起不来，见之前的权限说明）。

    手写卡编辑器补了**最简空榜提示**（`web/app.js` 的 `vetoLiftHint`，只在存活 0 时触发）：逐条门槛各让一档、算能救回几种材料，写进 `#summary`；只提示不改卡，所以 `engine.js` 仍然只有判定、没有 soften（整档软化不移植，避免两边逻辑漂移）。
27. **音效与 BGM（2026-12-11）**：擂台加了现场合成的音效与背景音乐，全部在 `web/sfx.js`（UMD，无音频文件、无依赖，Web Audio 现合成）：`pick/chip/tick/win/lose/timeup` 六个音效，BGM 是 A 小调 Am–F–C–G、132 BPM、16 分格 32 步循环（底鼓/军鼓/踩镲/贝斯跳八度/琶音/和弦垫/主旋律 + 回声），总线过 `DynamicsCompressor` 压一下。默认开：`localStorage.dd.bgm !== "0"` 即认为开着；进擂台后第一次点击（`pointerdown` capture）解锁 AudioContext 并起播，离开页面由 `schedule()` 检测 `#betRoot` 不存在自动停。右上角两个开关按钮显示**当前状态**（「音乐 已开 / 已关」「音效 已开 / 已关」），点了切换并存 `dd.bgm`/`dd.sfx`；`title` 写「点击关闭/打开」。踩过的坑：早先一批编辑只有 sfx.js/index.html/style.css 落盘，`bet.js` 的音乐按钮与 `[data-bgm]` 处理器根本没写进去，所以用户「一直循环但没听见」——**批量编辑后必须 grep 验证关键字真的落盘**。按钮文案也踩过一次：「音乐 开」表示「点了会变开」，默认开时容易被读成「现在是关的」，已改成直接显示状态。
28. **深色模式（2026-12-11）**：用户「做一个深色模式的切换」（中英切换另议，未做）。实现：`web/theme.js`（新文件，平时几十行）+ `index.html` 头部的**首屏内联脚本**（在样式表之前定主题，避免先白后黑）：优先级 `?theme=dark|light` → `localStorage.dd.theme` → `prefers-color-scheme`；导航右端加一个胶囊按钮 `#themeBtn`（显示 `☾ 深色` / `☀ 浅色`，带 `aria-pressed` 与 `title`），点击切换并记住选择，监听 `storage` 事件跨标签页同步。样式全部追加在 `web/style.css` 末尾的「深色模式」块（156 条 `html[data-theme="dark"]` 规则），做法是**覆盖而不是换变量**：现有 CSS 里 191 处颜色字面量（114 种），一次性重构成变量风险太大，所以深色块按组件覆盖面写——底色/面板/表格/输入框/按钮/标签/弹层/AI 面板/编辑器，擂台单独一段（对垒区网格与左右双色辉光、卡面渐变、VS 圆章、筹码按钮、战报与对比表）。深色调色板：底 `#11141a`、面板 `#181d25`、次级面板 `#1f2530`、正文 `#e5e9f0`、次要文字 `#98a2b3`、分隔线 `#2b3340`、强调蓝 `#9dbbeb`、绿 `#7fd3a0`、红 `#ff8a7d`。验证：`build_all.py --only web` → v153，`--check` 十项全绿；**没有做浏览器截图验证**（Chrome/Edge 无头在这个沙箱里被拒：`platform_channel.cc:112 Check failed: 拒绝访问`），只做了 CSS 括号平衡与规则计数，视觉效果需要人眼确认。
29. **揭晓战斗动画（2026-12-11）**：用户「做个揭晓动画或者可以说是斗蛐蛐里的战斗动画」。落注后先播约 1.4 秒的对撞：`web/bet.js` 新增 `playBattle(sm, won)`（在 `doBet` 的 `render()` 之后调用），给 `.bet-stage` 加 `battle` 类，插入 `.battle-fx`（闪白 + 两圈冲击波 + 10 颗随机角度火花，位置用 CSS 变量 `--dx/--dy` 由 JS 写入）；胜卡向前冲（左卡 +24px / 右卡 −24px，先有个 −7px 的后撤蓄力），败卡被击退 30px 并轻微旋转，同时整块舞台震屏 0.55 秒、VS 圆章缩一下再弹大、胜负戳与分数延后 0.55–0.6 秒出现。结果面板（`.bet-reveal`）加 `battle-late`，`animation-delay: .78s`，等打完再升起；1.6 秒后清掉 `battle` 类与特效节点，避免下次重渲染重复触发。音效：`sfx.js` 新增 `hit`（110Hz 撞击 + 噪声爆点 + 870→70 的锯齿扫频），在 360ms 打出；原本落注即播的 `win/lose` 挪到 780ms，让「先撞后宣判」。系统开了 `prefers-reduced-motion: reduce` 时 `playBattle` 直接跳过动画、只播三个音效（CSS 侧也有一条 `animation: none` 兜底）。版本 v154，`--check` 十项全绿；同样**没有浏览器截图验证**（无头被沙箱拒），动画时长与力度靠人眼调。
30. **公网准备（2026-12-12）**：目标「挂出去不漏源码、不被刷爆、能一眼看出问题」，不做账号系统。
    - 静态白名单（`web/server.py`）：`STATIC_EXT`（html/js/css/json/svg/png/jpg/webp/ico/woff2/woff/txt）+ `STATIC_DENY`（`dev`/`tests`/`__pycache__`）+ 以 `.` 开头的路径段一律拒；`send_head` 不过就 404、`list_directory` 恒 404，`server_version` 也改了名。实测 `/server.py`、`/prompt.py`、`/dev/…`、`/tests/…`、`/data/`、`/.git/config` 全 404；`/`、`/theme.js?v=1`、`/data/materials.json` 200。
    - 响应头统一在 `end_headers`：nosniff / Referrer-Policy / X-Frame-Options / Permissions-Policy / CSP（`script-src 'self' 'unsafe-inline'`，因为首屏有主题内联脚本）；`X-Forwarded-Proto: https` 时加 HSTS。缓存：`/`、`.html`、`.json` → `no-cache`；带 `?v=` 的 js/css → `immutable` 一年；其余 300 秒。
    - 成本护栏：`_budget(cfg, ip)` 在 `call_llm` 和联网检索 `research_lookup` 里调用（2026-12-24 补，见第 34 条；缓存命中与 mock 不扣），按本地日期滚动；`daily_cards` 300 / `per_ip_cards` 30 / `concurrency` 4（`config.json` 与 `DEFAULTS` 都有）放进信号量，超了给 `QUOTA`/`QUOTA_IP`（429）或 `BUSY`（503）。计数只在进程内存里，重启清零——是护栏不是计费。
    - 口令：`--auth user:pass` 或 `DD_AUTH`，Basic 认证 + `hmac.compare_digest`，除 `/api/health` 外全部要口令，默认关。`/api/health` 返回 `{ok, mock, key_set, model, uptime_s, limits, mode}`，不含 key。
    - 小件：`web/robots.txt`、`web/favicon.svg`（手绘材料块）、`web/404.html`（`send_error` 里 404 且非 `/api/` 时返回它）；`index.html` 头补 description/OG/theme-color/icon。
    - 部署：`文档/部署与公网.md`（拓扑 cloudflared → 127.0.0.1:8123、隧道三步、计划任务自启、Cloudflare Access 或口令、上线 curl 检查表、日志与回滚）+ `部署/启动.bat`。
    - 回归：`web/test_server.py` 新增 11i（404/200、头、health、口令 401→200、额度单测），`build/check_secrets.py` 加 `.key/.pem` 禁入。为什么用扩展名白名单而不是目录白名单：目录会一直长（dev/tests/data/未来脚本），白名单默认拒绝，漏一个不会变漏洞。

31. **擂台扩充 20 场景 / 60 题（2026-12-17）**：用户「把我们的擂台赛扩充 20 个场景，也就是 60 道题，每道题必须经过你的检验（现实工程上正确，而不是靠什么前 5 约束）」。新增 `build/deck_cases.py` 手写 20 个场景：海洋平台支架、海水泵、风电叶片、航空蒙皮、卫星承力板、火箭喷管、母排、连接器弹簧、激光热沉、保险杠、进气歧管、储氢内胆、碳纤维车架、风扇叶片、仪器外壳、燃料电池双极板、电机槽绝缘、电火花电极、电机壳体、低温储罐；每个场景 3 题（2 强 + 1 出局），赢家和合格清单逐条人写。
    - 生成器 `build/gen_deck.py` 现在遍历 `bench_cases.CASES + deck_cases.CASES`，断言 **102 轮 / 34 场景**；bench 原 21 例（42 轮 / 14 场景）不动。牌堆 = 68 强 + 34 出局，全部 `verified`，赢家在 `expect` 内且排名前 10，`check_deck.py` 全过；最大赢家 CFRP 8 次，仍不超 `MAX_AS_WINNER=8`。
    - 工程复核：删掉 4 条会误杀本卡合格材料的禁项（satellite 去「脆断无预警」、thermal 禁项清空、intake 去「蠕变」、motor_housing 去「低温脆性」），复查 0 个 expected 被自己卡判死；`rocket_nozzle` 的 expected 改为 C/C、石墨、SiC/SiC（氮化硅做喷管无装机依据，删掉），场景写成「高温段 1500–2000 °C、抗热震、抗冲刷」；`wind_blade` 去掉「吸湿」让 GF-PA6 可作强题近失对手。
    - 试过「新场景优先挑更强对手」重排（`quality` 排序，cap 12），卫星/热沉题面变好，但海洋出现 TC4 vs PP、火箭 C/C vs 石英玻璃等更差的配对；已撤回该实验，保留原排序（先少用赢家、再分差靠近 0.6、最后对手更强），保证与已审过的 102 题一致。
    - 同步：`build/validate_web.py` 牌堆数量断言 42→102；`web/tests/test_bets.js` 改 34 场景 / 102 题 / 68 强 + 34 出局；`擂台说明.md` 计数与生成器说明改新数（去「AI 题只收 7 轮」的旧描述）；`对战说明.md` 场景来源、`代码地图.md` 行说明与 `HANDOFF.md` 当前状态同步。全量 `build_all.py` 与 `--check` 全绿，`index.html` 缓存版本 bump 到 v160，临时 `.tmp_*` 已清。

32. **Render / GitHub 托管适配（2026-12-23）**：用户问「在 Render 通过我的 GitHub 仓库托管网站需要准备什么」后，批准完成环境变量 / PORT / 代理 IP 三处适配。
    - `web/server.py`：`DEEPSEEK_API_KEY` / `DEEPSEEK_BASE_URL` / `DEEPSEEK_MODEL` 覆盖 `config.json`（有 env key 时缺 config 不写模板，读/写配置失败只打印）；`MATERIAL_DAILY_CARDS` / `MATERIAL_PER_IP_CARDS` / `MATERIAL_CONCURRENCY` 覆盖额度；`_default_port()` 读 `PORT`（非整数回退 8123），`--host` 默认读 `DD_HOST` 否则 `127.0.0.1`；`DEFAULTS` 补 `research: True`、`feedback: "auto"`，让无 config.json 的线上和本地一致。
    - 代理 IP：新增 `_client_ip(headers, fallback, trust_proxy=None)`；`DD_TRUST_PROXY` 未设只认 socket，`cloudflare`/`cf` 认 `CF-Connecting-IP`，`render`/`1`/`true`/`yes`/`on`/`xff` 认 `X-Forwarded-For` 首段；`do_POST` 以及 `/api/research`（1.5s）/`/api/scene`（2s）限速统一用 `_TLS.ip`。**默认不信任任何代理头**，避免伪造 IP 绕过单 IP 额度；本机 `部署\启动.bat` 设 `DD_TRUST_PROXY=cloudflare`，Render 设 `DD_TRUST_PROXY=render`。
    - `web/research.py`：`_post(url, body, timeout=60, api_key=None)` 改用传入 cfg 的 key（以前检索只读 config.json，环境变量 key 不生效）；`_cfg()` 也叠加同名环境变量。
    - 部署材料：根目录 `requirements.txt`（仅注释，无第三方依赖，Render Build Command `pip install -r requirements.txt`）；`文档/部署与公网.md` 新增第 14 节 Render 流程、环境变量和 `DD_TRUST_PROXY` 说明；`web/test_server.py` 11j 覆盖环境变量覆盖配置、缺失 config 不写模板、`_client_ip` 三种模式、research key 透传、`_default_port`。
    - 验证：`web/test_server.py` 输出 ALL SERVER CHECKS PASSED；`build/build_all.py --check` 全绿；用 `PORT=18123` + 假 `DEEPSEEK_API_KEY` + `DEEPSEEK_MODEL=smoke-model` 起真服务，`/api/health` 返回 `key_set: true`、`model: smoke-model`、`mode: auto`。未 bump 前端缓存版本（没改前端静态文件）。

33. **Railway 托管适配（2026-12-24）**：Render 要求绑卡、Leapcell 无法注册后，改试 Railway Free（官方写明 no credit card required）。
    - `web/server.py`：`_client_ip` 增加 `railway` / `x-real-ip` / `xrealip` 模式，只认 `X-Real-IP`；默认仍不信任任何代理头，缺少该头时回退 socket 地址。
    - 测试：`web/test_server.py` 11j 增加 `DD_TRUST_PROXY=railway` 返回 `3.3.3.3`，以及缺少 `X-Real-IP` 时回退 `9.9.9.9` 的断言。
    - 文档：`文档/部署与公网.md` 开头改三路线、第 13 节补代理头、新增第 15 节 Railway 流程；`代码地图.md` 同步。
    - 验证：`web/test_server.py` 输出 ALL SERVER CHECKS PASSED；`build/build_all.py --check` 十项全绿。未 bump 前端缓存版本（没改前端静态文件）。

34. **联网检索并入成本护栏（2026-12-24）**：用户说“补上”，修复 `/api/research` 和出卡自动检索不计额度/并发的缺口。
    - `web/server.py` 的 `research_lookup`：命中 `research.cached(text)` 直接复用；未命中则 `_budget(cfg, _TLS.ip)` 后调用 `research.run`，`finally` 释放并发槽；额度/并发用尽抛 `QUOTA`/`QUOTA_IP`/`BUSY`。mock 与缓存不扣额度。
    - `web/research.py` 新增 `cached(text)`（按 strip 后的文本读 `_cache`）。
    - 测试：`web/test_server.py` 新增 11k：两次真实检索后第三次 `QUOTA`、缓存命中不扣、并发槽（临时 1 槽）两次调用可连续通过。
    - 文档：第 9 节额度说明改为出卡/分析判定/联网检索共用；`代码地图.md` 同步。
    - 验证：`web/test_server.py` 输出 ALL SERVER CHECKS PASSED；`build/build_all.py --check` 十项全绿。未 bump 前端缓存版本（没改前端静态文件）。

35. **手机网页适配（2026-12-28）**：用户「可以做一下手机网页适配吗」；只改 `web/style.css`，不动 JS/HTML/数据。
    - 文件：`web/style.css` 首行加 `@charset "UTF-8";`，末尾加 `/* ---------- 手机适配 ---------- */` 两个媒体查询（760px / 480px）；沿用暗色变量，桌面样式不变。`build/build_all.py` → v0.17，`index.html` 缓存版本 v161。
    - 760px：`.topnav` 顶部粘住；触控目标 ≥40px（`.ghost`/`.bet-sfx` 32px、`.bet-side-btn` 44px）；表单控件 `font-size:16px` 防 iOS 自动放大；场景 `select` 与搜索框全宽；`main`/`header`/两个 view 的内边距收紧。
    - 排名表：`thead` 视觉隐藏；`tbody tr` 改成 CSS grid 卡片行（rank/mat/score、dims、bias/status 三行），`td::before` 补「名次/得分/关键维度/修正/状态」标签；空结果行 `td[colspan]` 跨列；行点击查看详情逻辑不变。
    - 编辑器：`.wrow` 改 flex 重排（label/wval/dirbtn 一行、range 独占一行、`.splitrow` 再一行），修掉原三列网格放 4–5 个子项会换行的现象；`.vrow` 的 label 独占一行、两个 select 并排；`#tagRows` 从 3 列改 2 列（480px 下 1 列）；`.ed-foot` 在 480px 下按钮两列。
    - 弹层与擂台：`.modal` 顶对齐、`dvh` 限高、关闭按钮 44px、canvas 自适应；`.duel-table` 改 fixed 布局；`.bet-head`/`.bet-chips`/`.bet-actions-line`/`.bet-dock` 可换行；`.cmp-row` 五列改 `minmax(0,…)` 防溢出；`.war-head` 在 480px 下单列。
    - 验证：`web/test_server.py` → ALL SERVER CHECKS PASSED；`build/build_all.py --check` 十项全绿。**没有浏览器截图验证**：Chrome/Edge 无头在本沙箱仍被拒（platform_channel.cc:112），视觉效果待真机或 DevTools 确认。未改 JS，也没有 bump 材料/牌堆数据。

36. **手机擂台卡片改并排（2026-12-28）**：用户反馈手机端单张选项卡过大、且两张卡变成上下堆叠，一屏放不下。
    - `web/style.css` 的 760px 媒体查询：`.bet-stage` 从 `1fr` 改回 `minmax(0,1fr) 26px minmax(0,1fr)` 两卡并排；`.bet-vs` 竖排、只保留 26px 圆形 VS/胜徽，`.bet-vs span` 隐藏（题号已在 `.bet-head`）。
    - 卡片压缩：padding 6px（480px 下 5px）、名称 14px、类目/标签/角标 9.5px、材质标本 `clamp(46px,14vw,56px)`、材料全名两行截断、页脚可换行；桌面 >760px 样式不变。
    - 验证：`build/build_all.py` → v0.17，`index.html` 缓存版本 v162（13 处）；`--check` 十项全绿；`web/test_server.py` → ALL SERVER CHECKS PASSED。仍无浏览器截图（本沙箱 Chrome 仍报 platform_channel.cc:112），需真机确认。

37. **站内文档页（2026-12-29）**：用户要求「把文件夹里有用的文档（如基础属性，算分规则）检查更新以后放上网站」。
    - 范围：四份主文档（材料基础属性 v0.17、判定规则、场景试跑、敏感性检验）+ 两份玩法说明（对战说明、擂台说明）；没有上站的是 bench/audit 等内部报告、写卡纪律、部署与开发文档。
    - 生成器：`build/web_docs.py` 把四份 docx 转成 `web/docs/*.html`（62 张雷达图压成 320px WebP，`web/docs/img/attrs-001..062.webp`），把两份 Markdown 转成 HTML；`build_all.py` 的 web 步骤在 bump 版本后运行它。索引是 `web/docs/index.html`，主站顶部和页脚新增「文档」链接。
    - 样式：`web/style.css` 末尾加站内文档样式（亮/暗色、760/480 响应式；材料卡在窄屏单列、表格横向滚动）；`web/index.html` 缓存版本 v164，文档页引用 `../style.css?v=164`。
    - 雷达图是 WebP：`web/server.py` 的 `guess_type` 显式返回 `image/webp`；`web/test_server.py` 增加 `/docs/index.html` 200 与 `/docs/img/attrs-001.webp` 的 HTTP 断言。
    - 源文档检查修正：失效标签 2–3 个 → 1–4 个（rules.py、scenario.py、对战说明）；场景/敏感性里旧的「20 种材料」、场景的「八维五档」和有效候选分母改为当前 62/九维；对战说明 20→21 道工程题、挂载 135→133 处；擂台说明手机布局、「战绩」重复标题、测试路径修正。
    - 校验：`build/validate_web.py` 末尾新增 `docs_checks`（6 页和图片存在、62 张图、关键正文、无旧文案、主站文档入口）；`build/build_all.py` 全量构建通过，`--check` 九项校验通过；`web/test_server.py` 通过。
    - 没有浏览器截图：Chrome/Edge 无头在平台沙箱仍被拒（platform_channel.cc:112），文档页排版请真机确认。

