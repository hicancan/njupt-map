# 世界原型：仙林校区方块世界

studev「世界」栏目「游戏」模式的第一版原型，2026-12-11 在本机跑通。它只是起点，后续工单会把它拆进
`src/world/`（生成器）和 `world/`（游戏内容），原型目录随之删除。

## 它做了什么

`convert.py` 读 `map/layers` 的作者图层，按 1 米一格把整个仙林校区（1133×1953 格）栅格化成七张列数组：
地面高程、水面高度、地表类别、楼编号、楼底、楼顶、墙色，zstd 压缩后只有约 0.15 MB。
`mods/campus/init.lua` 是 Luanti 模组：地图生成器设为 `singlenode`，在 `on_generated` 里按列数组铺方块：

- 地形：terrain 控制点线性插值，零点是校园质心基准点；栅格外沿用最近边缘的高程。
- 地表：绿地、铺地、运动场、按道路等级加宽的道路、台阶；水面按 `water-level` 点定水位。
- 楼：building_forms 的每个体量分段，楼底压平到轮廓内最低地面；每 4 米一层楼板，外墙带窗，entrances 处开门洞。
- 树：绿地里稀疏随机种 Minetest Game 的苹果树。
- 头顶提示：所在楼名，否则显示 40 米内最近的地点名（中文用引擎自带的 Droid Sans Fallback）。
- 出生点：离「南门」最近的干地。

`pack.sh` 把 Minetest Game、校园模组和预设世界打成浏览器版 Luanti 的数据包 `campus.pack`（约 2.4 MB）。

## 怎么跑

引擎：`hicancan/luanti-wasm`（`./build_all.sh`，约 20 分钟，产物在 `www/`）。

```bash
uv venv .venv && uv pip install -p .venv shapely pyproj numpy scipy zstandard pillow playwright
.venv/bin/python -I convert.py <njupt-map 根目录> mods/campus
MTG=<minetest_game 检出> ./pack.sh campus.pack && cp campus.pack <luanti-wasm>/www/*/packs/
.venv/bin/python -I serve.py <luanti-wasm>/www 8765   # 带 COOP/COEP 头
# 打开 http://127.0.0.1:8765/index.html?go&packs=campus&world=/luanti/worlds/njupt&name=<名字>
```

`play.py <url> <输出目录>` 用无头 Chromium（SwiftShader）进游戏、走路、授权飞行、传送并截图；
`topview.py` 把生成结果的俯视图上色（见 `top.png`，与地图逐格对齐）。

## 实测（2026-12-11）

- 浏览器版 Luanti 5.18 正常进入世界；生存模式的扣血、死亡和重生都正常；中文提示显示正确。
- 首次下载约 12 MB：luanti.wasm 14 MB（gzip 后 5 MB）、base.pack 4.6 MB、campus.pack 2.4 MB；每个文件都低于 EdgeOne 25 MB 的单文件上限。
- 本机原生服务端生成整个校园约 30 秒。

## 已知差距

墙色只分 6 档；楼内只有空楼层，没有房间、楼梯和门；没有地标；树种单一；
手机触控和真机帧率未测；`convert.py` 自己读图层，没有复用 `src/map/authored.py`。
