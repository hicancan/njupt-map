# 学科楼长廊：独立候选，不作全景验收签收

- 观察来源：`hicancan/njupt-panorama@85768499bc303656574d180da65413a133bb1f40`，`xl_gro_xklhy`（`panos/xuekechangting.tiles`）。前面拍到了灰色双排柱、横向木檩、两条纵梁、左边有实体支墩的坐凳和廊下连续铺地。右面相邻楼之间路口、背面横向车道和对面学院立面与地生楼南侧相符。空拍第一条射线只是初值；树冠遮住部分场地，不能单靠空拍数柱。
- 选用现有 `仙林/way/2347`，从地生楼南侧路口走向电光楼北侧。候选只做这个区段，选择现有高度为 -14 m 的约 21.5 m，模型宽 4.7 m，两侧纵梁底离构造基准约 3.35 m，主通道横檩底约 3.55 m。7 对柱的位置、木檩间距、座面深厚是照片比例估计，不是测绘；远端未见清处不延伸。照片不用于贴图。当前是白模，只用仓库已有中性灰，不定材质或定色方案。
- 屋盖、木檩、纵梁、柱、座板、支墩各为一个共享 `building_forms` 体块组，地图用相同的 `mass_finishes` 及材质；Luanti 从这些体块生成低于体素分辨率的构件，顶部构件由现有列数组表示。柱和凳座位于通道两侧，通道中心不写障碍。只补铺地分类，不改道路中心线、高程控制、绑定或全景位姿。
- 下面游戏镜头固定在地图路线上的工程检查点，参考照片另放，**不是已定位的全景同机位**。真正发版仍需 PANO-001 独立绑定、同机位检查和独立复核；本候选不进发布包直至签收。计算机学科楼礼堂的通高开口、双梯与中央低厅是另一个实体，不由长廊的构件代替。

## 复现

```sh
uv run pytest -q tests/test_world_discipline_gallery.py tests/test_world_landmarks.py
uv run python -m src.world --mtg "$MTG" --finished-grade experiments/finished-grade/gate-v2.json --output build/candidate
PYTHONPATH=. uv run --with playwright python experiments/discipline-gallery/probe.py \
  --www "$LUANTI_WASM_WWW" --chrome "$CHROME" --pack "$BEFORE" --out build/browser-baseline
PYTHONPATH=. uv run --with playwright python experiments/discipline-gallery/probe.py \
  --www "$LUANTI_WASM_WWW" --chrome "$CHROME" --pack build/candidate/world.pack \
  --out build/browser-gallery --walk
```

浏览器驱动通过临时只测模组放到现场入口一次；之后按键 W 驱动实体引擎，禁用飞行、加速与穿墙。逐步回读位置、脚底节点及通道偏差。如果不动、没有支持或未走到出口，命令失败。探针不入正式世界包。
