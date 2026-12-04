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
