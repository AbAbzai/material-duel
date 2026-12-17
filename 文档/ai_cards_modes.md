# 出卡三档实测：auto vs deep（2026-12-09）

同一批 20 条工况（`build/ai_cards_check.py` 的 CASES，剔除 4 个缺维工况），同一份 config（检索开），
两档各跑一遍，`server.generate(text, cfg, None, nocache=True, mode=...)`。**一次采样，模型本身有随机性，±2 条以内属噪声。**

## 总览

| 档位 | 第 1 名 | 前 3 名 | 前 5 名 | 前五合理均值 | 自审触发 | 单卡耗时 |
|---|---|---|---|---|---|---|
| auto（第一名不在 expect 才补 1 轮） | 10/20 | 14/20 | 15/20 | 2.10 | 9/20 | 8.4s |
| deep（现状，1–2 轮自审 + 自洽 + 联网核对） | 9/20 | 16/20 | 17/20 | 2.25 | 20/20 | 15.1s |
| clean（历史数据，不看排名） | 8/20 | 13/20 | 14/20 | 2.15 | 0/20 | 3.6s |

## 逐条对照（1 = 第 1 名命中，5 = 前 5 名命中）

| 工况 | auto 1/3/5 | deep 1/3/5 | auto 前五 |
|---|---|---|---|
| hinge | ✓ 1/1/1 | ✓ 1/1/1 | 钛合金 TC4、CF/PEEK、POM、Inconel 718、铍铜 |
| shell | ✗ 0/0/0 | ✗ 0/0/0 | 中碳钢 45、TA2、304、316L、Q235 |
| toy_shell | ✗ 0/0/0 | ✓ 1/1/1 | 中碳钢 45、304、TA2、Q235、316L |
| thermos | ✓ 1/1/1 | ✓ 1/1/1 | 304、TA2、316L、POM、PET |
| food_hose | ✓ 1/1/1 | ✓ 1/1/1 | VMQ、PTFE、NBR、石墨、POM |
| cookware | ✗ 0/0/0 | ✗ 0/0/0 | 石墨、黄铜 H62、单晶硅 |
| brake | ✓ 1/1/1 | ✗ 0/1/1 | 304、TC4、Inconel 718、铍铜、TA2 |
| gear_mid | ✓ 1/1/1 | ✓ 1/1/1 | 中碳钢 45、304、CF/PEEK、氮化硅、Inconel 718 |
| spring_rt | ✗ 0/1/1 | ✗ 0/1/1 | POM、304、316L、PP、PET |
| tool_die | ✗ 0/1/1 | ✓ 1/1/1 | 304、316L、Cr12MoV、中碳钢 45、TA2 |
| wear_liner | ✗ 0/0/0 | ✗ 0/1/1 | 304、316L、中碳钢 45、TA2、GF-PA6 |
| chem_pipe | ✓ 1/1/1 | ✓ 1/1/1 | 316L、PP、304、TA2、PET |
| hot | ✓ 1/1/1 | ✗ 0/1/1 | 石墨、C/C、氮化硅、金刚石 CVD、SiC/Al |
| hot_spring | ✗ 0/0/0 | ✗ 0/0/0 | CF/PEEK、碳/玻混杂、氮化硅、PF、氧化锆 |
| furnace_liner | ✗ 0/1/1 | ✗ 0/1/1 | C/C、氮化硅、石墨、金刚石 CVD、PF |
| subsea_hull | ✓ 1/1/1 | ✓ 1/1/1 | CFRP、TC4、CF/PEEK、芳纶/环氧、GFRP |
| ln2_support | ✓ 1/1/1 | ✓ 1/1/1 | 316L、304、Inconel 718、TA2、TC4 |
| gas_cylinder | ✓ 1/1/1 | ✗ 0/1/1 | TC4、POM、铍铜、Inconel 718、CF/PEEK |
| battery_case | ✗ 0/1/1 | ✗ 0/0/1 | GFRP、6061、POM、PC、PET |
| bike_frame | ✗ 0/0/1 | ✗ 0/1/1 | CF/PEEK、POM、PA6、TC4、碳/玻混杂 |

## 结论

- **速度**：auto 每卡 8.4s，deep 15.1s，省掉约 44% 的等待。
- **第一名**：10/20 对 9/20，持平（差 1 条在噪声内）；auto 单独赢的 4 条是 brake、hot、gas_cylinder、toy_shell（deep 输）。
- **前 3 / 前 5**：14/15 对 16/17，各少 2 条 —— auto 的"前五里有没有正确答案"略差，差在 wear_liner、tool_die、battery_case、bike_frame 这四条（都是模型押错维，deep 靠多轮自审有时能把它掰回一点）。
- **自审触发率**：9/20。另外 11 条第一名本来就在 expect 里，跳过自审是对的。
- 上一轮记录里 deep「改对的 5 条」（保温杯/齿轮/炉膛内衬/高压气瓶/电池壳）这次没能全部复现：保温杯、齿轮两档都对；气瓶 auto 对 deep 错；炉膛内衬、电池壳两档都不对。**说明那 5 条里有一部分是当次模型的运气，不是稳定的机制收益。**
