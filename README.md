# njupt-map

南京邮电大学仙林校区的二维地图与 Blender 三维校园工程。持续整理现实校园的观测，在统一空间基准上维护地图、建筑与场景。

[![njupt-map 完整35秒宣传片](README.assets/film.gif)](https://github.com/hicancan/njupt-map/releases/download/v0.2.0/njupt-map.mp4)

**[观看 / 下载完整宣传片](https://github.com/hicancan/njupt-map/releases/download/v0.2.0/njupt-map.mp4)** · 35 秒 · 1920 × 1080 · 24 fps · 原创配乐。上方为完整 35 秒动图。

[下载便携 Blender 场景](https://github.com/hicancan/njupt-map/releases/download/v0.2.0/njupt-map.blend) · [打开发布页](https://github.com/hicancan/njupt-map/releases/tag/v0.2.0)

## 两个持续演进的工程

| 工程 | 正式源稿 | 负责什么 |
| --- | --- | --- |
| 地图 | `map/campus.qgs`、`map/layers/*.geojson` | 完整作者空间、上下文、网络规则与地点属性 |
| 三维校园 | `projects/blender/campus.blend`、`buildings/` | 129 个建筑资产、外观与室内、材质、景观、灯光与相机；`presentation/` 维护影片源稿 |

![仙林校园二维地图](README.assets/map.png)

![校园宣传片静帧](README.assets/cover.jpg)

![南门实体校名墙与水景](README.assets/gate.jpg)

![图书馆蓝绿自习区](README.assets/library-inside.jpg)

![图书馆三层布局剖切](README.assets/library-cutaway.jpg)

<details>
<summary>更多建筑与室内细节</summary>

![图书馆外观](README.assets/library.jpg)

![K 组团开放高跨与低入口](README.assets/k-group.jpg)

![食堂内部](README.assets/canteen-inside.jpg)

![宿舍内部](README.assets/dorm-inside.jpg)

</details>

以上为当前 Blender 工程的原生渲染。[下载 13 张 4K 渲染图](https://github.com/hicancan/njupt-map/releases/download/v0.2.0/njupt-map-4k-renders.zip)。

地图使用 WGS84 经纬度。Blender 以校园为原点，向东、向北以米计。位置由同一套投影换算，轮廓发生变化时先对照已精修的模型。

## 实时模型

校园建筑、场地和楼层由 `map/layers` 与 `twin/` 描述。运行 `uv run python -m src.twin`，通过 Twinview 编译器生成三端共用的场景清单与 `twin.pack`。Blender 工程保留为独立的编辑和渲染资产。

本机完整检查使用 Python 3.12、uv 与已安装的 Blender 5.2：

```powershell
./src/check.ps1 -Blender 'C:\Program Files\Blender Foundation\Blender 5.2\blender.exe' -Full -Render
```

## 获取与打开

正式 `.blend`、`.gpkg`、贴图和媒体使用 Git LFS。安装 Git LFS 后获取完整工程：

```powershell
git lfs install
git clone https://github.com/hicancan/njupt-map.git
Set-Location njupt-map
git lfs pull
```

- **QGIS**：打开 `map/campus.qgs`，编辑 `map/layers/*.geojson`。GeoJSON 是唯一地图源；坐标为 WGS84、七位小数。
- **Blender**：用 Blender 5.2 LTS 打开 `projects/blender/campus.blend`。单栋建筑位于 `projects/blender/buildings/`；主场景链接它们。室内按楼层组织，查看方式见 [室内与剖切](docs/blender.md#查看室内与剖切)。
- **影片**：打开 `projects/blender/presentation/film.blend`。已有成片可从上方直接获取。

保持目录关系一起移动；工程使用相对引用。便携场景适合快速查看，长期编辑使用仓库内的分栋工程。

## 文件架构

```text
njupt-map/
├── map/                   唯一作者地图（GeoJSON 图层与 QGIS 工程）
├── observations/          原始观测、精选图像与来源目录
├── bindings/              外部 ID、来源和路线比较关系
├── projects/
│   └── blender/           校园源稿、分栋资产、材质、设计输入与影片源稿
├── src/
│   ├── observations/      采集、视频候选预览、正式选帧与观测检查
│   ├── map/               空间读取、导出与检查
│   ├── runtime/           从 Blender 烘焙地图用的实时模型
│   ├── sync/              共同 ID、坐标与变化检查
│   └── blender/           建模工具、渲染、影片与便携导出
├── tests/                 必要的不变量和同步测试
├── docs/                  架构与工作流程
├── README.assets/         精选文档展示图
└── build/                 可重新生成的输出，不进入 Git
```

**Architecture as ontology. Invariants over ceremony.** 每类成果只有一个正式维护位置；Git/LFS 承担历史，工作目录只保留当前实现。

`projects/blender/design/` 保存当前三维设计输入：已审阅的房间轮廓、特定空间的解释和细节尺寸。校园的建筑位置、基底、楼层与高度由 `map/layers/` 维护。模型素材和校园对象的对应关系见 `bindings/`。代码负责应用与检查这些输入，已保存的网格可以继续在 Blender 中独立精修。

## 检查与继续完善

Python 3.12 与 uv：

```powershell
uv venv --python 3.12
uv sync --locked
uv run python src/map/format_geojson.py --check
uv run python -m src.map.build_authored
uv run --locked python -m src.twin
uv run --locked python -m src.twin.room_link_audit --pack-dir build/twin
uv run python -m src.observations.validate --public
uv run --locked --extra cameras --with pytest==9.2.0 python -m pytest -ra -q
uv run python -m src.blender.sync
```

地图与导航导出到 `build/space/仙林/`，三维场景导出到 `build/twin/`。`src.blender.sync` 调用 Blender，只读检查校园和影片两个原生场景；确认差异后以 `--apply` 同步位置与名称。轮廓或高度变化会阻止自动应用，留给原生模型精修。已有资产、灯光、相机和动画不会被默认重新生成覆盖。

新照片、视频、平面图和已发布地图进入观测目录。精选视频帧是正式观测，保留原视频来源、时间点、筛选原因与对象绑定；候选帧属于临时处理输出。

[架构与不变量](docs/architecture.md) · [编辑、同步与导出](docs/workflow.md) · [观测采集与来源](docs/observations.md) · [Blender 与影片](docs/blender.md)

[全景机位](bindings/panoramas/README.md) 将方向和标注对应到作者地图。[学科楼的公共空间](bindings/6hao/README.md) 记录楼层、楼梯和电梯的图面依据。两类资料都保留未验证的部分。

## 视频观测审查

目前共整理 30 个视频、466 个片段。以下为首批 16 个 Bilibili 视频的全时长审查结果。81 分 46 秒，7,108 个候选帧、118 页时间线，整理为 373 个连续地点片段。短视频采用 1 秒网格，长导览采用 2 秒网格，并复查画面变化邻帧及重要原分辨率细节；这不代表每个原始视频帧都经过人工识别。

| 本批结果 | 数量 |
| --- | ---: |
| 当前仙林候选片段 | 42 |
| 历史、其他校区及无效片段排除 | 302 |
| 地点或现状待核实片段 | 29 |
| 正式原分辨率精选帧 | 91 |
| 有具体片段来源的空间关系 | 57 |

三牌楼、锁金村和历史施工画面已分别标记。2025 素材的当前状态未核实；2026 发表日期也不当作拍摄日期。图书馆和第二食堂新增内部空间标签；没有拍到的上下楼、房间号和精确入口位置保留未知。视频标签关联到 26 个现有建筑对象，其中 16 个有当前候选片段；组团共现不能代表各栋完整外观覆盖。

正式记录在 `observations/annotations/video-review/`，空间关系在 `bindings/topology.json`，模型差异在 `observations/annotations/model-findings.json`。地点节点包含来源特定的待定位空间；父对象对应不等于相机标定、房间坐标或测绘精度。原视频与权限未明的精选帧保持本地，公共仓库提供元数据和引用。

```powershell
uv run python -m src.observations.review_export --validate
uv run python -m src.observations.review_export
```

生成的 `build/review/index.html` 可在本地浏览时间段、原视频、地图父对象和精选帧；该页面引用本地媒体。[审查方法与继续维护](docs/video-review.md)。

## 当前建模范围与精度

三维工程以 129 个建筑资产为主体，维护主要地标、教学楼、宿舍、场地和景观。全校园细节设计包含窗框密封与五金、入口、屋面设施、雨水管，以及道路、停车、植被和校园部件。南门低校名墙与水池是独立实体，校名使用书法轮廓几何；K 组团的高跨连接按可见开放结构设计。

室内采用三个层次的来源：23 张教学楼楼层图的已审阅房间轮廓、[图书馆官方二至五层布局图](https://lib.njupt.edu.cn/_t83/lcbj/list.htm)，以及视频中的图书馆与食堂内部外观。其他未观测空间继续按建筑用途设计。房间轮廓、家具、楼梯、设施和查看相机进入分栋 `.blend`，成为可编辑作者成果；外观渲染默认隐藏室内层，避免增加整校园渲染负担。

本轮已保存全部 129 个资产的细化成果：

| 作者工程内容 | 数量 |
| --- | ---: |
| 室内楼层集合 | 636 |
| 房间轮廓设计记录，包含大量推定 | 8,496 |
| 家具模块，包含大量推定 | 35,546 |
| 教学楼来源楼层 / 已审阅来源房间轮廓 | 23 / 564 |
| 实际用于室内建模的官方图书馆楼层布局 | 4 |

这些是模型内容统计，房间和家具数量不代表校园实测数量。室内原生检查遍历全部 129 个资产，检查查看相机、楼层与开洞记录、脚本保存及源文件未改写。

图书馆视频中的蓝绿自习室、白顶房间、等候区和咖啡空间分别维护。未确认拍摄楼层的空间，其当前模型楼层属于设计安排；官方楼层图提供的房间用途与层号单独记录。

| 外观观测覆盖 | 资产数 |
| --- | ---: |
| 有可明确对应单体的参考 | 14 |
| 有组团照片或局部匹配 | 22 |
| 有校园或同类建筑参考 | 71 |
| 主要依赖地图，尚无匹配立面照片 | 22 |

观测支持房间标签、外观与空间关系；图像到米制坐标的配准、隐藏立面、家具尺寸、服务设施、树种和未拍摄室内仍含推定。K 高跨的构造类型有画面支持，具体楼栋配对与尺度属于当前推定。渲染展示当前作者工程；地图对齐、参考来源和源稿保护分别检查，后续观测继续修正模型。当前未接入设备或实时运营数据。

## 来源与许可

- 代码：**AGPL-3.0-or-later**。
- 原创模型制作、场景、动画、文档与合成配乐：**CC BY 4.0**，第三方内容除外。
- 校园空间数据库：**ODbL 1.0**，© OpenStreetMap contributors。
- Poly Haven 通用贴图与树木资产：**CC0**。
- 第三方照片、地图、楼层图和学校标识保留各自权利。未明确允许再分发的原件保留本地，公共仓库提供来源和绑定；Blender 文件不内嵌受限楼层原图。

独立校园重建项目，无学校官方背书。完整范围见 [许可与署名](LICENSES.md)。
