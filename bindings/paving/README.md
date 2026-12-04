# 中轴广场与铺装分区

这份作者策略把已有三段硬质地面分成相邻、互不叠盖的材质面，而不是在草/路网上方叠加一整块石板。所有铺装、石缝和深色饰边均在同一套投影地形上；没有从 30 m 高程数据推断台阶或路缘高度。

| 分区 | 平面依据 | 不能从依据确定的部分 |
|---|---|---|
| 南门前场 | 既有南门点位和作者的轴向范围，再扣除真实水、植被、建筑、运动场和车道边界 | 轴向范围、4.8 m 分缝和饰面宽是表现近似，不是放样或铺砖数量 |
| 中段步行大道 | 现有 `仙林/way/004` 环状步道坐标闭合，并限于已登记的沿轴范围 | 图案是规则生成，未量测每一道横带 |
| 图书馆前场 | `forecourts.json` 的两条连续步道链、真实两端与车行交叉；与大道共享拼缝 | 铺装纹理、缝宽与石质仅据私有视频识别，不作厘米精度主张 |
| 北端窄深色带 | 既有绿地 088/089 同铺装边界的实际接触段 | 是平面材质变化，不是路缘实体或通行障碍 |

权属为：已绘建筑、水体、运动场与实地绿地等保留范围及车行带优先，窄饰边/门前场/大道/北广场按作者序取差，余下区域才由普通步道与底地接手。道路集成用道路模块算出的真实车行面裁切，而非再计算一份道路宽度。34 个原有 `surfaces` 中包含邻近校园、住宅等用地范围，**未**当作新增广场、商场铺地或真实材质。地形以现有 EPSG:32650 本地米、共享接地函数为准。替换后镶嵌线与石材主体在同标高不重叠；不修改走廊、建筑、门槛数据或实体通行权限。

**复现。** 配合 twinview 铺装内核 `30cca7a` 或包含它的集成分支，在安装项目 Python 依赖的环境运行：

```sh
PYTHONPATH=../twinview/compile/src python bindings/paving/audit.py
python -m pytest -q tests/test_paving_policy.py ../twinview/compile/tests/test_paving.py
```

`measurements.json` 是针对原地图道路等级宽度的作者几何审计，不是实测标高或渲染端精度：旧硬质底面彼此重复 734.84 m²、重复覆盖已有车道 21.82 m²、重复覆盖普通步行带 5,817.56 m²；新区内两种石材与饰边分片的误差低于 10⁻⁶ m²。这并不意味着所有重叠道路都已验收。独立验收须按组合提交编译后量实际放行、打包三角形和固定机位；不得把图层单位精度当作现场测量。

矢量来源为本项目发布的 OSM 派生数据库，© OpenStreetMap contributors，ODbL 1.0；原有模型及作者决策署名 hicancan / njupt-map，详见 [LICENSES.md](../../LICENSES.md)。形态依据索引见 [ground-detail.md](../campus-exterior/ground-detail.md) 及 forecourts.json；不拷贝照片、视频帧或影像纹理，不将私有参考加入模型打包。

## 单变量实包复算（非整线签收）

在 `8b75058` 的地图与 `c86ca37d` 的同一 native twinview 上对照，只打开本路分区；道路宽度、DEM、植被与相机不变。编译器候选 `018f01a`（`b4d8986` 的几何完全相同）加 [隔离接线差异](evidence/isolated-wiring.patch)。生产组合应接道路编译器返回的真实车行面，**不要**把隔离接线当成发布路径。基线 `5731ae17` 与用 `c86ca37d` 编译的基线包逐字节相同。

| 实测 | 原包 | 仅切换铺装 |
|---|---:|---:|
| 3,940 个实包竖直切柱：顶部绝对离地高差 中位 / P95 / 最大 | 159.3 / 180.7 / 240.0 mm | 1.2 / 2.9 / 6.5 mm |
| 具有一层顶面的切柱／重叠切柱 | 72 / 3,868 | 3,936 / 4（最后四处是原有自行车场标漆） |
| 冻结影像中大道 10 个点：RMS / P95 | 4.598 / 8.340 px | 4.221 / 7.385 px |
| eager / palette / manifest（字节） | 377,199 / 120,100 / 145,591 | 404,040 / 120,100 / 145,603 |
| 全包压缩字节 | 4,109,054 | 4,135,296（+26,242；+0.64%） |
| 30 秒轨道平均 / P95 / 首帧 | 582.27 / 814.25 / 427.77 ms | 566.99 / **948.65** / **637.48** ms |
| 进程峰值 RSS | 976,672 KiB | 921,168 KiB |

以上地形差相对同源高程面，不代表外业精度；10 个像素残差逐点列在 [frame-comparison.json](frame-comparison.json)，不是每个点都变好。四个机位均为 960×540、2026-06-21 12:00 UTC+08，场景除铺装不动。见 [PNG、相机 SHA-256 和轨道预算](evidence/render.json)。单次云端 Mesa llvmpipe 软件 Vulkan、2 线程，对照中 P95 和首帧**变差**，不代替手机、Windows、Web 性能。4 个冻结机位绘制调用数不变，每机位分别增加 2,129 个三角形；该信息不能解释为 200 ms 首帧差的已证原因。[旧包](evidence/baseline-pack.json)、[新包](evidence/isolated-pack.json) 含压缩段与整体 SHA-256。

南门石材镶缝的真实控制器局部回放从 `blocked` 变为 `arrived`；普通行走没有改碰撞、路径点或阈值。**完整公共路线 617.16 m / 36 节点仍未签收**：基线在 2.185 m 处被约 30.2 mm 窄石条挡住；纯铺装包走到 9.307 m 被尚未替换的旧普通步道面挡住。`walk-baseline.json` / `walk-isolated.json` 是这些失败的原始记录，不用三个短线代替整线验收，最终以含道路、真实高程、入口等全部分支的独立回放为准。

复现步骤（只有诊断隔离时才需补丁；worktree 自行选择，不污染正式 clone）：

```sh
# 在 twinview@018f01a 的单独 worktree 尝试 patch；相机和 native runner 来自 njupt-map 的独立 QA 提交 91afa8d。
cd "$TEMP_VIEW" && git apply --unidiff-zero "$MAP/bindings/paving/evidence/isolated-wiring.patch"
cd "$MAP" && PYTHONPATH="$TEMP_VIEW/compile/src" python -m src.twin --out "$OUT"
PYTHONPATH="$TEMP_VIEW/compile/src" python bindings/paving/probe_pack.py "$OUT"
PYTHONPATH="$TEMP_VIEW/compile/src" python bindings/paving/check_frame.py
# runner 必须是使用原生 WalkController 的 axis_walk_check；SITE 与 ROUTE 与候选包同一套源图。
python bindings/paving/replay_surfaces.py "$NATIVE_WALK" "$OUT" "$SITE" "$ROUTE"
```

最后一条总有真实整线回放，任何诊断段未到或整线未到都会退出非零；在本表两份隔离包上返回非零是预期的实测结果，不是放宽验收。固定截图原图可从记录的相机/时刻重渲染。工程证据不塞进发布 pack，亦不提交私人素材。

### 组合包的实物接缝

`survey_contacts.py` 在地图源边界约每 2 m 冻结一个法向截线（左右各 8 cm）；将每条线与传输的 int16 打包三角精确求交，沿截线量无干支持区间和最高可见干面的突变。不从“线段端点都有高度”推断中间连续。固定 693 条普通步道—广场、3,329 条石材边及另 192 条车道—广场。五条源边附近截线本身含有非所测面的区域，单独列数。两栋楼之间的直路、真正的水边或台阶不能按此量尺泛化为可行走。此处 10 µm / 0.1 mm 是诊断报告的分辨率，不是引擎阈值或现实测量精度。

[全部版本分组对照及摘要](evidence/seam-checkpoints.json)，[初次重三角化出现的 29 处缝：两端坐标、两侧 mesh/triangle/tile](evidence/v3-gap-edges.json)。只改了统一格/三角排序，不保证原来薄片的**拓扑**还对：V3 的人行边有 29 处 XY 缺条，V4 仍有 13 处、镶条又有 19 处。V5/V6 将有依据的普通地面明确同组，在同一上传网格实现了 4,022 条内边无漏条、无大于 0.1 mm 的跳面。额外 192 条车行边仍有一条端部约 4.55 mm 没有干面；已解码确认该处有南门池 `仙林/waters/003` 的**水面**，量化后边线相对源轮廓偏约 2.6 mm。不把水面当成干路来“修”。

V6 组合样品的[完整原生回放](evidence/native-walk-v6.json) 走过 617.405 m，三条短见证线亦全部 `arrived`；终点是建筑门口，足中心与路网点相差 0.25356 m，而本脚本原定额外的精确点距条件为 <0.20 m，所以仍记录 `pass: false`。不改量尺、不冒称最终验收；物理上是否在正确门槛前由独立复核结合门洞和身体半径判定。

```sh
# MAP 指向上述两个作者提交的组合；VIEW 指向道路与广场共用的内核。
export PYTHONPATH="$MAP:$VIEW/compile/src"
python bindings/paving/survey_contacts.py freeze "$MAP" stations.json.gz
python bindings/paving/survey_contacts.py check "$CANDIDATE_PACK" stations.json.gz
# 楼梯侧的独立附加圆样本，不加入先冻结的 4,022 条；三角求交而非单点，“点有面”不等于“圆连续”。
python bindings/paving/survey_contacts.py circle "$CANDIDATE_PACK" 53.84066481943268 -207.69248555714265 .03
```

本站点锁的原始 JSON SHA-256 `fb7c74c5315ca7968ab40a1ebd3280a1ee6382b33573a3d85854ff20f53afdd8`（Python 3.12 的 gzip 文件 `b324d6fc30f83f381faf16cd75b7da9a46c206495d9bda5c139df6f9866ab4d1`）。跨环境若 gzip 不同，先核对解压后的内容；不因某个候选失败调整站位。完整发布验收另验区域 DEM、大门到主路及图书馆的原生整线、视野与性能。

### 饰面与物理通道单独量，不互相代验

V7 隔离包 `4997a238` 的 4,022 条干—干线保持连续，但不能照抄 V5 对南门池边缘的结论。用同一坐标沿法线解析：V7 湿面在 −2.3787 mm 处结束，干面从 +2.2754 mm 开始，中间 **4.6541 mm 既无水亦无铺装几何**；V5 同位置实际有水，甚至有 0.4706 mm 水/干 XY 覆盖。两者均单独记录，不通过向水里添干地掩盖。原控制器整线能到不等于池岸没有显示裂缝。

对显式物理新契约，`--surface visual` 不看仅供碰撞的面；`--surface physical` **只**读 `manifest.ground_support.format: heightfield-walk/1` 且 eager 匿名实例置 `0x0004` 的几何。缺通道、虚报有通道但无实体，均退错，不从草/石纹/渲染网格补算。“看不见缝”和“脚能走过去”是两件事。

```sh
python bindings/paving/survey_contacts.py check "$PACK" stations.json.gz --surface visual
python bindings/paving/survey_contacts.py check "$PACK" stations.json.gz --surface physical
python bindings/paving/check_physical_identity.py "$PACK" "$SAME_MAP_DIFFERENT_DISPLAY"
```

最后一条要求**实际可画的地面实例发生变化**，同时全部解码后的物理三角网、绕序、支撑分组、坐标/垂直参考与物理契约都相同。只比较同包两遍不是有效消融；两包三角相同也不能替代独立的真实控制器、门前、水边及楼梯检查。在旧包上该检查应返回不具备新协议，不能用于把 V5/V7 老包签成新物理面。合成夹具验证过：饰面抬高 3 cm 或删除不改物理数字；实际支撑改变 1.5 cm 会失败。

**首个显式物理真包早验**（`858f501806ff…`，并非最终三端 release）。[精确输入、控制器/脚迹 SHA 与分组结果](evidence/early-physical-replay.json)：同一完整包分别删去实际饰面、换材质、放入 3 cm 视觉镶缝。三种操作都实际改变了可见地物，均未改变 107,336 个物理三角形的坐标与绕序、4,352 个物理分组。四份包的真控制器都得到同一串字节：南门→主路 2,633 帧、南门→图书馆 24,723 帧，无跳点。实际图书馆注册门口到达不消除前述 0.20 m 点距诊断的差异。

在同一 4,022 条旧干面锁尺上，物理层 0 条漏面；13 个明显高差全位于地图后来明确建出的图书馆西梯及侧缘，不能因此牺牲真台阶。特别是西梯侧 3 cm 圆域：可见网格仍缺 **0.717%**，显式物理面缺 **0%**。另验水面 003 的池内点（距原边 7.93 m），半径 0.24 m 整个身体圆都没有物理地板；不把湖水当路。所有指标来自真实包，不以自建夹具代替；无源坐标/原包的外部案例未宣称复现。

该包 eager 从 1,366,717 到 2,064,926 B；全包从 5,156,401 到 5,854,610 B。416 个数据块及 palette 内容逐一未变，原 774 个可见 eager 实例及粗楼体几何散列亦未变。清单还纳入分块误差/边界等元数据，增长不能全算在物理标志头上。`python bindings/paving/measure_support_cost.py PACK` 可复核字节；这不是帧率、浏览器下载跟踪或真机内存测量。独立签收和最终远端版本另报。

**保留原始水域和真台阶的组合**（包 `dbb9f5dc0cb1…`，不替代各端性能验收）。[复算收据](evidence/shore-physical-replay.json)分别列出原清单/包、原生二进制、3 份实际改画面的包、物理几何散列及两段原始逐帧散列。删除 17,774 条绘制、改色 3,603 条、插入 4 条 3 cm 装饰后，三份变体与原包分别跑完固定 617.16 m/24,723 帧路线和 65.423 m/2,633 帧前段，所有脚迹逐字节一致。原包 105,402 个物理三角、4,352 个物理实例；全包 5,836,809 B、eager 2,047,125 B。旧包 5,156,401 B，即增加 680,408 B，不是免费。整条路确实到登记的图书馆门外，不是从室外穿进门内；原先另设的“到点时脚心距目标 ≤0.20 m”诊断仍是 **false**（实测 0.2536 m）。

4,022 条全属干区的步行/铺装接触断面中，物理层仍无大于 0.010 mm 的平面缺口；13 条高差都定位在图书馆既有实梯及其高侧，不把楼梯当平路。院阶侧 3 cm 圆内，显示几何缺 0.717247%，物理缺 0%。实梯的三个断面各向上、向下都能通行，而侧向、外墙、水中六个负例没有变通。

额外 192 条车道/铺装截线中有一条，在 `仙林/waters/003` 岸边测到 2.5540 mm 物理缺口；不是那 4,022 条，也不能说它全落在水里。两个端点都在原始岸线**干侧**（距水边 0.352 和 2.906 mm）。与编译前已上格的预期干域相比，2.0130 mm 在域外、0.5410 mm 在域内却没有支撑。这是量化边界残差，不拿填进池子的面消除它；池内 0.24 m 脚盘仍整圆没有支撑。复算：

```sh
python bindings/paving/survey_contacts.py check "$PACK" stations.json.gz --surface physical > physical.json
python -m bindings.paving.locate_shore_gap . "$PACK" physical.json 仙林/waters/003 --expected-dry "$COMPILER_EXPECTED_DRY_WKB"
```

手头没有编译器导出的 WKB 时省略最后一个参数，仍能据原始 `map/layers/waters.geojson` 独立区分干岸与真水。以上不使用展示图层推断行走支撑。
