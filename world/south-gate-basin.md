# 南门水幕墙

从外朝北，旧包只见灰色池沿。校方实景漫游 `xl_gro_nmwai/b`
在近景给出一整段暗石、六个疏排金字；反面的字样不同，不能把正面
复制过去。独立空拍 `xl_air_nanmen/d` 显示这段横墙位于池内，不是
池外围栏。2026 年发布的校园视频另辨别出两座低门房和远处高门廊，
不是同一个建筑。

横墙通过共享 `twin/landscape/basin-walls.json` 挂在
`仙林/waters/003`，坐标与横向由该池的现有形状确定，地面和水位
不动。前沿、板深和宽高比为观测支持的估计，不是放样数据。深石为
本地生成的共享材质，浅顶压住石身；金字使用原有矢量，逐字实体
浮雕，没有贴照片。未在水的背面编造字迹，未演示动态喷水或假造新
远景。可见墙体与已有水面相接，不推断水下结构。

构建同一份地图；双视图消费共享 `src/map/gateway_scene.py` 的平面、
相对水位高和向外三角面。Luanti 按当前包水面装配，不触碰地面、楼
和通行的数组。在陆路西侧的自然出生点到校园方向不会出现新挡块。
碰撞只放在水面上方的既有湿格，并裁到可见石体。

```sh
python -m src.world --mtg "$MINETEST_GAME" --output build/gate-basin
python -m pytest -q tests/test_gateway_scene.py
PYTHONPATH=. python experiments/gate-scene/audit_basin.py \
  "$PUBLIC_V103_PACK" build/gate-basin/world.pack
```

这一步必须从已登记的南门外游戏机位对照，并以普通 W 键复走西侧
通路；其中一项不能替代另一项。原实景不进入源码或产物。
