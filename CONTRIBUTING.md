# 改代码的规矩（给自己看的，减少回归）

这些条目不是通用最佳实践，是从本项目真实踩过的 bug 里抽出来的。每条后面是它防的那个坑。

## 1. 改完先跑校验，再回话
```
python build/build_all.py --check     # 8 秒，九套校验
```
任何一次改动，回话前必须绿。**不要**「先给你看效果，有问题再说」——本项目一半 bug 是这么漏的。

## 2. 一个常量只能有一个家
档位、价格区间、优点加分、否决维、成本拆分默认值都在 `web/prompt.py`，导出成 `materials.json.rules`。
- 前端要读，就读 `DATA.rules`；不要在前端再写一份。
- 加常量时同步 `build/export_data.py` 与 `validate_web.check_rules_block()`。
> 防的坑：JS 与 Python 各写一份白名单，前端拒了后端放行的值（「否决维度不对：成本」）。

## 3. 跨层契约改一处 = 改四处
服务端返回的字段，必须同时改：`prompt.py` 校验 → `server.py` 组装 → `card.js` 校验 → `app.js` 渲染，并在 `test_prompt/test_server/validate_web` 里各留一条断言。
> 防的坑：`call_llm` 返回 `(content, usage)`，`analyze()` 当字符串用 → 静默兜底。

## 4. 禁止静默兜底
`except Exception:` 里必须把原因写进返回体（`note` / `error`）或日志；前端兜底必须标注「本地/未调用模型」。
> 防的坑：分析一直走本地兜底，界面看不出原因。

## 5. 删除元素后全局搜引用
删 `#aiAnalyze` 这类节点，必须搜一遍 `$("#aiAnalyze")`；`validate_web` 会反查 JS 里所有 `$("#id")` 是否存在于 HTML（动态注入的 id 要登记进 `dynamic` 白名单）。
> 防的坑：按钮绑到已删除的节点，点击直接抛异常。

## 6. 显示层不许直接索引档位
档位显示一律用 `gradeName()`；成本等维度是小数，`GRADE_OF[3.2]` 会输出 `undefined`。`validate_web` 已禁止 `GRADE_OF[` 出现。
> 防的坑：「成本 undefined」。

## 7. 改 server.py 必须重启；改静态文件必须 bump 版本
- 后端：`关闭网站.bat` → `启动网站.bat`。
- 前端：`build_all.py --only web` 自动把 `?v` 加一；HTML 没版本号，提醒用户 Ctrl+F5。
> 防的坑：改了没生效、旧进程占端口、浏览器缓存。

## 8. 先写验收断言，再写实现
新功能先在 `validate_*` 或 `test_*` 里写一条会失败的断言，再让它变绿。
> 防的坑：功能「做完了」但没人验证过，比如 `/api/analyze` 只测了 mock 没测 HTTP。

## 8.5 接口改动必须过 HTTP 契约
`web/test_http.py` 会真起服务（mock 模型），断言 `/api/scene`、`/api/analyze` 的形状、权重/拆分的和为 1、错误码 400/404、以及 `config.json` 不可下载。`validate_web` 会自动跑它（约 3 秒）。改接口字段时，先改这个测试。

## 9. 数据/规则改动必须跑全量并看 bench
改了 `catalog.py`（档位、标签、优点）或 `prompt.py` 的规则后：
```
python build/build_all.py            # 全量，15 秒级
```
确认 bench 仍是 top1 15/20、top3 20/20；掉了就说明改动有副作用。

## 10. 一次只改一类东西
一次提交只做一件事（数据 / 规则 / 前端 / 后端之一）。混着改时，出问题无法二分定位。
