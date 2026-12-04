# twin：仙林校区的三维作者源

`twin/` 和 `map/layers/` 一起构成数字孪生的全部作者源。三维校园从这两个目录编译出来，就好像只从它们一点一点搭起来的一样：

- 删掉 `observations/` 和 `bindings/`，`map/` 加 `twin/` 仍然编译出完整孪生。
- 编译产物 `build/twin/` 拿走就能独立运行，不再引用仓库里的任何东西。
- 观测（B 站视频与帧、照片、平面图、高德资料）只通过作者决定进入 `twin/`，像素永远不进产物。

## 一、模型

校园像方块世界一样只用一套词汇描述，画面从描述推出来：

```
构件词汇 vocabulary/   共享的“方块种类”：材质与参数化构件（窗、柱、檐口、栏杆、树……）
楼的语法 buildings/    每栋楼一份：体量、层高、立面节奏、用哪些构件，锚定 map 里的实体 id
景观     landscape/    树的点位与树种、地面分类到材质的映射
```

一栋楼由下面几样东西推出来，凡是能从 `map/layers` 读到的，`twin/` 里不重复写：

| 来自 `map/layers` | 来自 `twin/buildings/<id>.json` |
|---|---|
| 轮廓、高度、楼层数、体量分段（`building_forms`）、入口 | 层高分配、基座、墙面材质、立面规则、屋顶、檐口与线脚、特殊部件 |

编译器把每个“构件 + 量化后的参数”去重成调色板里的一个网格，楼本身只剩一张实例表。体积主要由构件种类数决定，与楼的数量和窗户的数量基本无关。

## 二、目录与所有权

```
twin/
├── README.md                契约（本文件）
├── vocabulary/
│   ├── materials.json       材质表（只有维护者改）
│   ├── components.json      构件表：id → 生成器与默认参数（只有维护者改）
│   └── glyphs/<id>.json     每块已辨识门头一份独立轮廓，共用同一校名矢量
├── buildings/<slug>.json    一栋楼一份，slug 为 id 去掉“仙林/”
└── landscape/
    ├── ground.json          map 图层类别 → 材质
    ├── planting.json       批量植栽规则
    ├── forecourts.json     广场铺地和沿边绿化
    ├── site-furniture.json 字标、非机动车停车带、机动车车位线
    ├── woodlands.json      锚定地图绿地的局部混交林
    └── trees.geojson        固定树木例外：Point，属性 species、height_m、crown_m
src/twin/                    校园作者数据适配层（Python 3.12，uv）：uv run python -m src.twin；预览 uv run python -m src.twin.preview
```

**并行规则：** 楼与楼互不依赖，各自一份文件，可以同时改；词汇表是共享的，只有维护者改，需要新构件或新材质时先提需求，不要自己往词汇表里加。

## 三、坐标

平面与 `src/map/authored.py` 的 `load_authored()` 一致：EPSG:32650 米制，减去校园质心原点 `origin_easting_northing`。X 向东，Y 向北；**Z 为局部高程，0 为校园质心处地面**，并不代表每栋楼的首层。旋转用四元数。

`map/layers/terrain.geojson` 只存 WGS84 七位小数的编制点，属性 `height_m` 为 EGM2008 正高。唯一的 `datum` 点定义质心零高；`grade`、`relief`提供地面控制；每个地图水面 ID 有且只有一个 `water-level` 点，属性 `water_level_m` 单独定义正高水平面，`bank_height_m` 给出岸顶相对水面高差。`manifest.vertical_datum` 给出参考系及零点的正高；30 米采样和 0.5 米控制值取整不等于当地精度。输入出处、滤波、量测限制见 [高程依据](../bindings/terrain/README.md)。

地表按 256 米几何瓦片裁切，一个连续的分段线性地面支撑道路、广场、树和室外构件；低地控制点稀、山坡较密。中博湖使用独立水平面；砌岸顶部严格为水面加岸高，邻地在同一地面网格中接岸，再过渡到远处地形，不覆盖第二层地面，也不改水面平面边界。建筑以轮廓下最低地面高程整体摆放，坡地贴地以同一参考面出勒脚；已建架空门廊和临水台不加堵墙。楼层、开间、体量原来的标高都以本栋楼底为相对参考，楼层地点同步抬降。128 米详细块和二维制图、寻路规则不变。旧片的相机含旧平板 Z=0，严格比较需明确同一高差基准；不要把旧 `position.z` 直接当作新基准。

## 四、楼的语法

宿舍只描写公共可见的建筑外观。单栋 `residence_profile` 指向
`buildings/_profiles/residences.json` 的一组固定参数。楼体、屋面退台及层数读取地图；
构件按长立面、背面、端墙分配；兰苑的内凹阳台在外墙开孔，背窗和横栏有实际进深。阳台、晾杆与空调按组团类型推定，不代表某个房间。
`landscape/residence-yards.json` 列出有组团观测的宿舍，仅在指定楼附近的制图绿地中补树；
沿用已绘步道、车道与铺地，不另造通行路线。

```json
{
  "id": "仙林/教3",
  "storeys": { "ground_m": 4.2 },
  "plinth": { "height_m": 0.6, "material": "granite-grey" },
  "wall": "tile-white",
  "facades": [
    {
      "where": { "ring": "outer", "facing": ["S", "N"], "min_length_m": 8 },
      "bay_m": 3.9,
      "margin_m": 1.5,
      "rhythm": "A",
      "floors": {
        "1":   { "A": [{ "c": "window-casement", "w_m": 2.4, "h_m": 2.4, "sill_m": 0.6 }] },
        "2-":  { "A": [{ "c": "window-casement", "w_m": 2.4, "h_m": 1.8, "sill_m": 0.9 }] }
      },
      "piers": { "c": "pier", "depth_m": 0.15 }
    }
  ],
  "bands": [
    { "c": "floor-band", "floors": "2-", "material": "paint-grey" },
    { "c": "cornice", "at": "top" }
  ],
  "roof": { "kind": "flat", "parapet_m": 1.1, "material": "roof-membrane",
            "equipment": [{ "c": "ac-condenser", "count": 6 }] },
  "features": [
    { "c": "entrance-canopy", "entrance": "仙林/教3/entrance/01", "w_m": 6, "d_m": 3 }
  ],
  "basis": { "observations": ["bilibili-BV1S3411H7VX@02:11"], "note": "南立面开间按航拍帧数出 14 间" }
}
```

规则的含义：

- **体量：** 默认用 `building_forms` 里这栋楼的分段（底标高、顶标高）。`masses` 字段可以覆盖，写局部米制多边形和 `base_m`/`top_m`。
- **层高：** 楼层数来自 map。`ground_m` 给首层，其余楼层均分剩下的高度（扣掉女儿墙）；也可以用 `levels_m` 逐层写。
- **立面选择：** 轮廓的每条边按外环/内院环（`ring`）、朝向（`facing`，按外法线归到 N/E/S/W）和长度筛选，靠前的规则先匹配，没匹配上的边只铺墙面。
- **开间：** 边长减去两端 `margin_m` 后，均分成 `round(长度 / bay_m)` 个开间。`rhythm` 是循环使用的开间字母序列；`floors` 用 `"1"`、`"2-5"`、`"2-"`、`"top"` 选楼层，给出每种字母开间放什么构件。
- **构件引用：** `c` 是 `components.json` 里的 id，其余字段是参数，单位一律米。参数按 5 厘米量化后参与调色板去重。
- **按开间适配：** 立面构件可写 `"w_m": "bay"`、`"h_m": "storey"`，分别取均分后的实际开间宽、当前层高；写数值仍表示固定米数。院廊板与支柱可借此随边长、楼层变化接续。
- **庭院绿化：** 楼的 `courtyard_planting` 指定 `inset_m`、`min_area_m2`、`coverage` 和 `species`。地面和植栽使用同一院洞及内缩区域：内侧为绿地、外围为步行铺地；树种、间距和确定性散布由景观规则统一负责。
- **墙面色阶：** `wall_tone` 对同一面砖材质共享五档色阶（整数 −2 至 2，默认 0），同时调整砖面与砖缝。编译复用已用到的档位；墙体、柱和使用墙材质槽的构件一致。
- **女儿墙压顶：** `roof.parapet_cap` 可给出 `height_m`、`lip_m` 及材质，沿外缘和内院两侧包住女儿墙，不覆盖内院或屋面。
- **屋面定点：** `roof.equipment` 中的单个构件可写 `"offset_m": [dx, dy]`（相对有效体量平面并集的质心，东、北为正），可选 `yaw_deg` 绕 +Z 逆时针旋转。编译器根据旋转后的完整矩形底面选择最高可见承载屋面，悬空、跨洞或局部被更高体量遮挡会报错。不写该字段沿用确定性散布。
- **`basis`：** 写这栋楼的依据（观测 id 加时间点、推定说明）。它是给人看的说明，编译器不读。

近景语法只在已有包络内细化：图书馆西入口保留既有台阶、平台和幕墙分格；
广场薄收边以已有铺装和绿地图斑相交关系确定，不改走行面。尺寸和可见依据见
[地面近景记录](../bindings/campus-exterior/ground-detail.md)。

### 门头字

`vocabulary/glyphs/<id>.json` 每块招牌一份。按阅读次序写 `text` 和
`glyphs[].character`，每字给一个或多个 `polygons`，含 `outer` 与
`holes`。坐标以整块字标的总高度无量纲化：横向从观者左到右，纵向自
下而上，高度范围为 0 到 1；各环不重复闭合点。`height_m`、
`depth_m`、`material` 控制实体字的高度、笔画进深、材质。调用处只
决定安装位置和朝向，以现有墙、冠顶、门廊或门楣定位。内孔贯穿，
无字体、图片、平面替代或示意字回退；详细分块按原有建筑标高摆放。
校名六字复用 `university-name`；未见或看不清的字不安置。各块来源、
未完成的范围和补拍要求见 [观察依据](../bindings/campus-exterior/lettering.md)。

### 地标与景观规则

- 公共建筑的 `stepped_hall` 在地图给定的最大楼体内切分中央高厅与低翼，不扩展底图外轮廓。`public_hall_details` 把门面/雨篷或弧形屋顶构件绑到单个 `source_form`；`bearing` 从北顺时针，`axis_from_east_deg` 从东逆时针。外观尺度可以是依据影像的近似，不据此生成店铺门、室内路线或开放时间。
- `map_clearance` 同时约束首屏粗模与加载后的实体：跨廊底面抬到建筑记录的 `min_height_m`，保留架空通道。没有可辨认外观的公共设施仅还原地图体量和中性压顶。
- 图书馆的 `terraced_atrium` 用 `building_forms` 的 ID 区分可占用双翼、台阶、门篷、中庭、冠顶和屋面设备。西向主入口局部 +u 向楼内、+v 为观者左侧。把台阶包络解析成真实踏步，彩色涂层只铺踢面；雨篷悬空，玻璃门位于平台标高，女儿墙与屋顶内庭保留空隙。冠顶与雨篷字牌分别引用独立矢量轮廓，仅在详细分块中挤出实体。
- `landscape/sports.json` 按校内运动场地 ID 定位球场、跑道、看台与围网。足球场用地图草坪定轴，划线、训练区和器材以场心米制坐标生成；篮球、网球、排球和手球使用可落入地块的规则尺寸。划线与看台进邻近分块；重型围网/看台构件标记 `delivery: "local"`，仅在所属分块内去重，不进入首屏。球场数量、看台高度与馆体细部属于规则推定，北场地面标定不能证明屋面精度。
- `landscape/forecourts.json` 用地图中成对的连续步行路径围合广场，路径缺失或断链会报错。北段接至现有南段铺装边界，步行铺地避让车道、建筑、水域及运动场；两侧只在选定绿地或近轴窄带内用现有树种、间距规则生成实例，西侧中央大草坪保持开放。
- 图书馆草坪的 `I♥NJUPT` 为一组立体构件：白色字、红心、红底座，随西入口锚定，字孔保留实体开口。两条非机动车停车带沿广场边缘生成共享自行车实例，在横向步道和入口留缺口；南翼车位线依据地图停车点和服务道路生成，避开绿地和出入口。停车占用、字标和车位尺寸由画面比例估计，非车位普查。
- `landscape/woodlands.json` 对指定地图绿地与其局部范围取交集。沿用既有建筑、路面、水体及其他植栽避让，增加高密度最小间距采样，林缘逐渐变疏。逐区控制秋叶比例并成簇混色，复用树种网格。鼎山规则仅覆盖近馆林地，可从 BV1bN41177FV 第 160 秒辨认林冠和季节色块；地形标高沿用地图约定，不由单帧假造。

- 圆楼沿地图轮廓出墙；`facade_chord_m` 将相邻短边合成一段，开间和节奏沿弧长铺开。南门在地图为地点，架空门廊随圆楼西端定位。参考 BV1bN41177FV 196 秒、BV1934y1g7zT 282 秒，采用约 13 m 深平顶、1.2 m 方柱与高低屋顶关系，尺寸为观察估计。
- 圆楼的入口层、标准层、上环廊、临水石台和高低两块敞廊板由地图分段体量确定。楼语法可用 `mass_finishes[].interval_m` 给分段指定外侧和顶面材质，架空时同时生成底面。在 `colonnade` 中，`anchor_mass_top_m` 用已有屋面定位，`slab_interval_m` 从已建板读取跨度、进深与标高，只生成该板的支柱及屋面细部。石台沿中博湖现有水线收口。
- `map/terrain-region/index.json` 和相邻的 `heights.i16le` 是可由四块公开 Copernicus GLO-30 DSM 重建的区域作者高程。编译仅需要这两份作者资料，不读原始 TIFF、私有影像或 bindings。校内旧的控制范围、楼底和实证岸线优先；校外按校园观察点的视域生成多级网格。[范围、许可、重建命令与误差/性能](../bindings/terrain/REGIONAL-RELIEF.md)。
- `map/terrain-grade.json` 按水面 ID 定义岸顶邻地宽度、混合距离，以及图书馆基座周边的地坪现有路段；渲染与导航采样同一地面。中博湖的水位与 0.50 m 岸高仍只在地形作者层记录；广场水池保持独立。`landscape/ground.json` 只为驳岸与水面选择材质。
- 已有楼层轮廓的教学楼与图书馆以 `map/layers/buildings.geojson` 的 `storey_heights_m` 为共同楼层高程剖面；这些并非实测门槛尺寸。
- `landscape/planting.json` 是成批造景规则：双侧道路树列、绿地簇内最小间距采样、岸边柳树依次填入，避开建筑、车道、水域、运动场和硬质广场。固定 `seed` 得到可复现点位；省略 `bounds_m` 可扩到整个校区。约定人工例外仍写 `trees.geojson`，固定点先占位。
- 单栋楼的 `courtyard_planting` 复用这套生成器。候选取建筑内环，`inset_m`、`min_area_m2` 筛掉贴墙和过小的庭院，`coverage` 控制按典型冠幅估算的上限，`species` 选已有树种。逐株位置、尺寸与树种不是普查结果。

## 五、词汇

`materials.json`：

```json
{ "tile-white": { "base_color": "#E8E6E1", "roughness": 0.55, "metallic": 0,
                  "pattern": { "kind": "tile", "size_m": [0.24, 0.06], "joint_m": 0.006, "joint_color": "#BDB8AE", "variation": 0.04 } } }
```

`pattern.kind` 取值固定：`plain`、`tile`、`brick`、`stone`、`paving`、`asphalt`、`grass`、`glass`、`metal`、`water`、`foliage`、`bark`。花纹全部在着色器里程序化生成，不带贴图文件。`emission: "room"` 表示夜里随所在房间亮灯。

`components.json`：

```json
{ "window-casement": { "generator": "window", "materials": { "frame": "alu-grey", "glass": "glass-blue" },
                       "defaults": { "w_m": 1.8, "h_m": 1.5, "frame_m": 0.06, "mullions": [2, 1], "reveal_m": 0.12 } } }
```

生成器由 `twinview-compile` 的构件注册表提供，签名为 `build(params) -> list[Part]`，每个 Part 是一种材质的一块网格（局部坐标、米制，原点在构件底边中点，+Y 指向墙外）。

## 六、编译产物

```
build/twin/
├── manifest.json
└── twin.pack
```

`src/twin` 读南邮作者图层、场景语法、词汇和地形参数，通过 uv 锁定的
`twinview-compile` 编译。二进制小端布局、逐段 raw DEFLATE、Range
边界、清单字段和渲染器输入以
[twinview 包格式](https://github.com/hicancan/twinview/blob/main/format/README.md)
为准。迁移不改变包头、材质编号、128 米分块、几何或压缩字节。

`labels` 是作者层派生的清单字段，单项为
`{text, kind, at:[经度, 纬度, 局部高度米], tier, bearing?}`。道路同名相接段先合并，
成链不足 60 米不标，沿真实走向约 180 米一处。相邻的不同同名链只在 60 米内
去重；同一链以沿线距离为准，弯道上连续的标注不互相消掉。`bearing` 为从真北
顺时针的局部切线角，面标签无此字段。水面用该水位，其他锚点用同一编译地面，
不引入点位或标高猜测。

面标签落在有名字的水、绿地、体育场、地表面和校外建筑内部。鼎山来自绿地，
校外院校来自带名字的面；不重复校园楼栋和校内 POI。`tier` 从 1 到 3：
主干道路和不少于 10,000 平方米的水面为 1；普通道路、2,500 平方米以上的其他
水面、10,000 平方米以上绿地及 5,000 平方米以上场地、地表面和校外建筑为 2；
其余符合条件的地方道路和小面为 3。字号、显隐和碰撞策略不写入作者层。

`place_anchors` 仅列已具备楼内平面位置的楼层地点：`id` 为地点 ID，`floor` 为地图楼层 ID，`position_m` 为同一校园米制坐标系下的 POI 平面位置和模型层底标高。可选 `floor_sector` 表示楼层内的方位。它们适合作楼层定位、店名标记，不是商铺门槛、门脸朝向或客流入口；缺少店面观测时不生成实体门脸。 校门、站点、停车场及有明确场地关系的地标挂到校区或已有具名室外面，地点坐标和原路网接入保持独立；这些室外父级不生成楼层锚点。若明确的地址有楼有层、旧地点坐标却落在楼外，`position_scope: "address"` 只挂楼层，不移动坐标、不生成三维锚点。只核实到苑区的室内商户可挂具名苑区标记（`position_scope: "precinct"`）；它不是单栋宿舍、分区边界或室内入口。


楼层按地面以上 `1..levels` 建模；有可靠依据的地下层以 `B1` 等保留实体身份。地面投影只描述近似外包络，室内净形、门牌在楼里的位置及地下边界需要各自的空间证据。验收编译包时运行 `python -m src.twin.room_link_audit --pack-dir build/twin`：逐项验算楼、房间、可发光玻璃索引，分别报告房间表条数与有玻璃实例的房间数。此检查不读取课表，不代表实时占用。

对普通立面的房间夜窗，从玻璃向内作中心和两侧三条短射线；先确定首个连续楼板，再在边缘配准容差内查同层房间。中心至少与一侧一致，遇到楼板断缝、竖向核心或跨房窗则留空。外观开间容许近似，按房间发光是模型关联，不是窗位实测。整窗不能唯一归属时，仅沿已有竖梃和教室门的两片独立玻璃分别核验；每片中心及两侧三条射线须一致，否则该片不亮。只改变块内玻璃的房间标记和分片，不新增洞口或改变着色器、首屏、调色板。

### 编译与预览

在 njupt-map 根目录：

```sh
uv sync --locked
uv run python -m src.twin --out build/twin
uv run python -m unittest discover -s tests -p test_twin.py -v
blender -b -t 4 --python-exit-code 1 -P src/twin/blender_preview.py -- \
  --dir build/twin --building 仙林/教3 --out build/twin/jiao3.png
```

预览仅解码编译包，不读取作者层；用 `--eager-only` 检查首屏。

## 七、渲染器

渲染器在 [twinview](https://github.com/hicancan/twinview)，只消费编译后的
产物和运行时相机、太阳时间、房间状态。原生和网页不读取南邮仓库内的参考图像。
无头渲染和基准输出以 [包格式](https://github.com/hicancan/twinview/blob/main/format/README.md#renderer-boundary)
及渲染器自己的文档为准。

## 八、对照实验（英雄片区）

范围：教1–教5、特大教室、行政楼、圆楼、中博湖及其湖岸、南门广场。

| 维度 | 怎么量 |
|---|---|
| 首屏 | 首帧耗时、首帧前下载字节 |
| 流畅 | 网页（桌面 Chrome 与安卓真机 Chrome）及 Windows 原生的平均和 P95 帧时间 |
| 像不像 | 同一相机下渲染图与 B 站帧的轮廓 IoU、边线对齐误差，以及评审意见 |
| 代价 | 渲染器代码行数、网页包大小 |

基线是现在线上的地图。新方案每个维度都不差，才进入全校铺开。
