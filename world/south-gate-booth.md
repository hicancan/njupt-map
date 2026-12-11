# 南门西门房

南门前景有两间低门房，和远处跨鼎新大道的高门廊是不同构筑物。西门房
的三个特征是：一片平直的暖浅灰外墙，压着较暗的低平屋面，朝水池的一侧
伸出较低的蓝灰玻璃值班间。两道窄亮屋脊条已经出现在 `xl_air_nanmen/d`，
独立的校方地面画面 `xl_gro_nmwai/b`、`xl_gro_qizi/b` 和 2026 年
[校园视频前 4–16 秒](https://www.bilibili.com/video/BV1PqDQB2Epk/) 给出同样的层次。
没有照搬横幅、伸缩栏、临时设施或照片像素。下部窗也不表示访客能进入门房。

`twin/landscape/gatehouses.json` 挂在既有的 `仙林/waters/003` 上，标准
平面服从水池的局部横纵轴；共用几何和材质来自
`src/map/gatehouses.py::gatehouses`。读取已登记的空拍作为近正射参考，
西屋主顶估计约 7.6 × 8.8 m，中心在本地约 [34.8, −810.6]；
按不超过可见包络的尺寸取整。空拍地面目标留一特征复核约 1.33 m RMS，
不是门房精密测绘。4.62 m 的主屋最高边与不到 3.2 m 的低玻璃屋顶是
多视角支持的估计，室内未观测也未制作。东屋在图上离东侧路段过近，
约 1.9 m 的余量不能覆盖参考误差及步行宽度，暂不放置。另一独立观察是
高门廊内侧柱各有四个纵深站位，近远各成对；目前可证的属地柱位只有两排，
新增东内柱会压到现有人行中心线，未纳入此项。

Luanti 使用同一几何的干地实体，保留暗屋面和浅色屋脊条的高差；
仅有均匀干燥且没有既有建筑的地块能承托门房。非边缘地面、出生点、水幕、
远处门廊/校名均沿用发布包。余量按旧 x49 和另测的 x48 两条向北线
分别验证；原有动态人物轨迹也没改。三维地图可读同一守卫屋定义，本次
未改 Twinview 渲染和发版。

```sh
python -m src.world --mtg "$MINETEST_GAME" --output build/west-booth
python -m pytest -q tests/test_gatehouses.py tests/test_gateway_scene.py tests/test_world_landmarks.py
PYTHONPATH=. python experiments/gate-scene/audit_booth.py \
  "$PUBLIC_V107_PACK" build/west-booth/world.pack
```

包对照只允许增加一个门房附件及其局部实体。真实的向北 W 与机内
固定视角图另验；静态测距不能替代玩家试走。

## 统一方块材质

`xl_gro_nmwai/b` 的近景可见屋角的硬转折和浅色细砖缝。这一轮不量新
平面或改屋高：保留原面数、锚点和碰撞，用与其他体素相同的原生材质
图块（64 像素/米）取代没有纹理的局部色块。大墙、压边、暗屋面和蓝灰
窗按原材料分别绑定；用硬法线保留旧几何的直角，窗不透视未知室内。
墙砖尺度按共用游戏画风处理，不把老照片的单块砖缝当精确测量。
实现使用 [Luanti OBJ 材质组](https://docs.luanti.org/for-creators/models/obj-spec/)；
没有额外下载的材质图片。

`PYTHONPATH=. python experiments/gate-scene/audit_booth_finish.py BEFORE AFTER`
核对确切发布包，逐面比对原位置、绕序、碰撞和纹理映射密度。
