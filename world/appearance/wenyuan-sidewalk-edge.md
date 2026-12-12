# 文苑路口近侧步道石坪收边

这次只补一项：保留现场近侧步道灰红石板的连续性，修正球墩列校园侧的五个旧草地格。路侧照片里是深色车肩，不当成石板；保留两处车行出入口，不新建球墩、栽树、画线，也不改变高程、坡度、出生点或水面。这些是独立后续项。

## 取样和共用数据

已登记的 `xl_gro_nm`（122°、5°）见复核取样；近处浅灰暖色铺装和黑路面用球墩排成一条连续斜边。`xl_air_nanmen/d` 对这条边提供平面见证；同一张原图的九个球心取样与既有文苑定位矩阵建立有限边界（不是球墩工程坐标，也不修改全景定位）。只取该边内侧最多 2.6 m 的窄带，先扣除原铺地、林地、水、建筑、球场和道路的既有宽度，再补石。矩阵的独立留出误差约 1.53 m，因此没有用图把车肩或整片草地改成步道。共享数据是 `仙林/surfaces/041`；共用现有铺地节点和色板，不新增资产或视图特例。

```sh
PYTHONPATH=. uv run --locked python bindings/campus-exterior/wenyuan/finish_sidewalk_edge.py
uv run --locked pytest tests/test_wenyuan_sidewalk_edge.py tests/test_wenyuan_nearside_stone.py tests/test_wenyuan_forecourt.py
uv run --locked python -m src.world --mtg ../minetest_game --output build/world
```

版本对照：公开 `world-v1.0.17`（`6a982b7ffc51ee3164b72d14aeb2869c5fc56379`，包 SHA-256 `1740b25877a7a15bd9ac6f9ded2c4a0de7002fc1c3d95a39cc1979c94acb6e98`）。候选 `4764f5c19659239763398330fe79a86322bb7aa9b6fd514276f9a6b8607d4e29`，2,935,199 B；6.755 m² 作者铺面只把 5 格的 grass 改为 paving，所有 5 格地面索引仍是 −17。其余栅格平面不变。重新从成品导出并检查七条漫游路线，坐标、速度、类型不变，仅更新依赖该栅格的节点摘要。

用同一个 `xl_gro_nm` 已登记相机对照，玩家眼点不变；左下原来伸进路沿的一小截绿缺口被石板接上，车行口、右侧大段未做的车肩没有伪装成石板。图像仅用于观察，不进版本库、也不进世界包。
