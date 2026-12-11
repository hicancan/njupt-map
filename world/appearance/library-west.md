# 图书馆西阶与大草坪

西入口的蓝色阶梯位于灰白两翼、蓝玻璃中厅与悬挑雨篷之间。往西是中央开敞的草坪；不往中间随机补树。

- 南邮官方漫游 `xl_gro_tusuguan` 的 f / b 面分别支持彩绘楼梯与开敞草坪。南邮站载的[彩绘报道](https://www.njupt.edu.cn/_t44/2016/0411/c215a100642/pagem.htm)明确为 36 级、涂色在踢面；[2024 年馆方通知](https://lib.njupt.edu.cn/2024/0927/c1429a270488/page.htm)仍称彩虹阶梯。参考不裁入纹理，现有蓝底及暖色曲线不是学生画作的像素复刻。
- [2026 年校方养护招标](https://zbb.njupt.edu.cn/zbggfwl/9668.chtml)记载西草坪约 3 万平方米，由黑麦草与矮生百慕大混播。它不提供单株坐标，本次保留全部草坪图斑和原有植栽位置。
- 共享绘色规则在 `twin/buildings/图书馆.json` 的 `terraced_atrium`，踏步由 `map/terrain-grade.json` 中的 `entry_transitions` 提供。两视图同用灰色石质踏面和竖向踢面颜色，不增加第二份台阶尺寸或材质设置。

```sh
uv run --locked python -m src.world --mtg ../minetest_game \
  --finished-grade experiments/finished-grade/gate-v2.json --exterior-steps
uv run --locked python -m pytest -q tests/test_world_exterior_steps.py
```

试验消费既有 0.145 m 高 × 0.39 m 深的踏步、5.22 m 总升高及 2.10 m 顶台，保持 `campus.bin` 与地图/相机接口不变。原体素仅在既有阶梯的净空域内替换。如与现有树、设施、室内节点或地标宿主冲突，停止构建。测到门外顶台不表示门内开放。

草坪横断 (x=27..28,z=-194) 的两个 DEM 样点只升 6.9 mm，旧整米地面却形成 1 m 挡墙；浏览器从草坪正对楼梯持 W 时在两份包均于 x≈27.20 停下。应由统一地面层修接缝，而不是在楼梯分支偷换高度。图书馆地面全景的原相机还没过留出点/眼高校验；同一冻结游戏机位能提供局部前后诊断，不替代全景同位姿签收。
