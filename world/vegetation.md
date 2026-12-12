# 植栽：位置、外观、运行时验证

`twin/landscape/trees.geojson` 的稳定 ID 是作者树位，不是测绘树木普查。其余位置来自固定版本 twin 编译器的种植规则：教学楼内庭、路侧、岸边、有林覆盖的绿地、图书馆前庭、鼎山混交林和宿舍庭院。上游若提供带来源和许可证的 vegetation.geojson，也会保留其来源和署名。没有观察支持的草地不随机补树。推断的树种和秋色不是实地逐株鉴定。

## 运行时契约

`vegetation.json` v1 随 campus 模组打包，不改七张列数组。每个 anchor 为 `[x,ground_y,z,template,rule,source_id]`；template 是**从 1 起**的本包局部编号。以源点所在整米格（向下取整）放树；水、楼和非草地格拒绝树根，在 held 记具体规则和原因，不偷偷迁移。candidates/kept 是按来源计数，rule=authored 的 source_id 对应 trees.geojson。非点位规则的实例不能反推实地树号。

原创建模复用词表的树形、树高、冠幅、树皮和叶材质。template.spans = `[dx,dz,dy_start,dy_end,slot]`，高度两端包含，slot=1 树皮、2 树冠。Luanti 从相邻空间桶取与当前生成块相交的整树，只写本块空气；楼、水、车道、铺装广场、台阶整列保留。窄路 `path` 仅允许大冠（水平半径 `reach ≥ 5`）的叶片跨越，上方保留至少五格净空，树干不可占道。详见[中博湖北小径](appearance/north-lakepath.md)。没有放置默认苹果树的第二条路径。建筑、草地和道路的列语义不被树冠替换。

## 原生引擎回读（独立、新建的测试存档）

1. 解包 world.pack，使用其 games/njupt 与尚未生成地图的 worlds/njupt。把本仓库 tests/world_probes/vegetation 复制为此**临时**存档下的 worldmods/vegetation_probe。此测试模组不进发布包。
2. 以 Luanti 服务端 `--world <临时存档> --gameid njupt` 启动。探针在作者教学东园选区生成地图，读取实际节点并自动退出。在服务端测试配置设 `north_lakepath_probe = true`，可改测中博湖北小径：X 69…212、Z −624…−548、Y −20…4。若只装 base game 未装打包的 campus 模组，测试不成立。
3. 运行：

   ```sh
   uv run --locked python -m src.world.tools.audit_trees build/world/mods/campus <临时存档> build/world/audit/vegetation
   ```

   输出 vegetation-native.json 和 vegetation-native.png；树冠/树皮来自引擎回读，图中地表背景来自包内列，不是客户端屏幕截图。非零差异、没有读出任何树节点、小径有树干或树冠净空不足 5 m 即验收失败；同时记录小径上方叶节点数、覆盖列数和最小净空。
4. 验证块缝：再建新存档，在 map_meta.txt 的 [end_of_params] 之前设 `chunksize = 1`（每块 16 节点，原始为 5 即 80 节点），重复上两步，两次 vegetation-nodes.raw 应逐字节相同。勿复用旧 map.sqlite。
