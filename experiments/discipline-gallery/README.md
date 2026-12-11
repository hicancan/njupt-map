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

## 当前判定：NO-GO

只针对路线上冻结的游戏视角，不是全景机位验收。这个面向园内的基线只能看见窄而锯齿状的步道；没有棚、两排细杆和左侧长凳。白模增加了可以辨认的两排柱、横檩及中间透景，但仍出现**假玻璃墙、粗大的建筑壳突块、长凳被遮，铺地边缘明显挖空**。真实全景是侧面开敞、连续铺地。先把头顶连续体块与低位的独立柱/长凳分开消费，再交给共用成品面核查两侧边缘；不通过静态目检就不做签收图或发版。学科楼和园林远景仍是灰模，不能当作已校验的立面或植栽物证。

| 捕获/测量 | 摘要 |
|---|---|
| 基线画面 `build/baseline-game2/game.png` | SHA-256 `947d7ee46c58e04fbedb55599e17c7728d2d14906e1e0532d212d93990941fa3`；包为 `47c0677` 来源的 `6d4de6c6150550e20797578354ac266dc0e914c86a141515316082f420cde496` |
| 白模画面 `build/neutral-browser/game.png` | SHA-256 `5b14ea7f312d36fbabf011518f0bb57942360041380ddf5189c86277eb943ebb`；验证组合为 `4280e99a070be140b1e876b01b8c58afdcb8e197`（主体 `657ecdb` + 共用通行成品面 `7dbf8b4`）；3,223,118 B，包 SHA-256 `c37946524bb14836f423cb1b167230e367aa7d10cc124fe6caafc98aecc56fc6` |
| 白模成品面读回 | 48 格，−13.875 至 −13.375 m；受检同向相邻最多 0.375 m。未把工程读回当作走通。 |
| 测试状态 | 5 个拆件/地标目标用例通过；云端渲染轮转中主动暂停于首张图，尚无完整实际步行、跑动、飞行、转向日志。 |

PANO 资格：`xl_gro_xklhy` 仅单条空拍射线，不是可签的地面相机绑定。无同机位轮廓误差数值。

## 实体分离后的回执：待串行实逛

旧白模里的玻璃、壳突块和被遮住的长凳不是材质问题：低位支墩、凳座和柱一起挤进了一米楼壳。`0e54734` 把上部屋板与这些已按真实形体生成的部件分开，屋板仍原位；地面由共用成品面负责，不给学科廊开例外。当前只签工程数据：新真实节点没有挡住中道，并不代表侧面观感、坐凳和远端已签。

- 冷构建用 `c20896f214b45ccb36c6bd2cda7290f5f70eafaf`（廊体修正 + 原样共用 `7dbf8b4`），包 3,223,223 B，SHA-256 `b116005510e1e45140706e8a7055961020face6c2ddbee51b564a0911c20304b`；原先阻塞的 `(-159,7)` 已通过构建。廊体本分支不含共用地面改动。
- Luanti 5.10 无图形服务端实读中道 47 格：支撑高度均匹配节点盒，47 格均无玻璃；上方首个碰撞面都是已装屋板，最少净空 2.875 m；相邻格高差最多 0.125 m。只实测申明的中道范围，不声称入口和周边所有步道都顺。
- 下一次打开修正版包：从园侧枝路望入先找两排柱和长凳，再 W 真走越过最后一对柱；回头检查两侧露空，返回时跑动，飞出屋檐看屋盖。每阶段保留截图和输入回执。如果仍有突块/边缘挖空，按实际挡路或遮挡的构件继续分离。全景机位依旧未绑定。

串行浏览器已看见修正版：从入口看，双排柱之间重新能看到远端，假玻璃墙消失，贴园一侧能辨认凳座。旧照片里横檩、柱和长凳下面是连成一整片的宽铺地；新图里中心能延续，但两边还有明显缺口和锯齿台坎，侧景也远不像现状。不要把这些差距简化成待上色。

真按 W 越过廊末；旧探针把廊外的 −14.5 m 脚高和廊内固定范围一起判，错误地归为「漂移或无支撑」。目标 26.8 m 前的 23 条 W 样本都踩实支撑，横偏小于 2 mm；随后的读回从 16.725 m 跨到 32.379 m、最后冲到 39.455 m，廊外脚高与实际支撑仍一致。跨目标的 15.654 m 遥测缺口不能签无断点步行，也未完成跑回、转头、飞看。本轮首图 `build/open-gallery-browser/game.png`，细分原样本 `build/open-gallery-browser/trace-diagnostic.json`。下次用短 W 脉冲并区分廊内／出口／廊外，再看凳脚、铺地边缘和抬升视角。

```sh
PYTHONPATH=. uv run python experiments/discipline-gallery/readback.py \
  --pack build/open-gallery-candidate/world.pack --server "$LUANTISERVER" \
  --out build/open-gallery-native-readback
```
