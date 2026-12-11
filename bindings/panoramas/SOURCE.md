# 全景观测数据的来源

与 B 站视频一样，校方实景只作为观测来源。登记见
`observations/catalog.json` 的 `njupt-panorama`；原始定义、最高一级瓦片和视频
均在**私有** `hicancan/njupt-panorama` 的固定 Git 版本中。不再以
`njupt-map` 中已删除的 `panorama` 分支作入口。不把源 XML、媒体、网站脚本
或直接贴图副本纳入 `njupt-map`，也不在正式地图构建时联网读取私库。

在有该私库读取权限的环境中，将它单独置于仓库外，检出目录所登记的完整提交。
在 `njupt-map` 根目录验证派生索引：

```sh
uv run --locked python -m src.acquire.panorama_source --source ../njupt-panorama --check
```

此命令按固定提交核验 `tour.xml` 和上游解析器，验证 117 个原始场景、
190 个楼名标注和原有空拍关联方向；核对 27,810 张瓦片、7 段视频的
Git 树条目。内容只写小型 `source-index.json` 派生绑定：
来源提交、XML SHA-256、空拍正北角、场景/文件计数与名称大小写别名。
`observations/panoramas/scenes.json` 是前一轮公开观测的冻结兼容投影，
不是第二个素材库。若后续私库修订改变观测，要先记录差异、重新定位，
不要把未验的新版悄悄代入旧控制点。

优先通过私库 `tools/faces.py <scene …>` 生成无损 PNG。前一轮合成 JPG
的位姿和截图继续保留自己的哈希；首次比较 PNG 时先复核立方面方位、
像素中心/尺寸与边缝，再更新控制面哈希和留出验证。同一原始瓦片在 JPG
重编码后不会与 PNG 逐字节相同；不可混用旧版渲染签收。

若要重跑已经签了 JPEG 哈希的旧用例而不是建立新的 PNG 基线，先用私库
的 `tools/faces.py` 生成对应整面，再从本仓库运行：

```sh
uv run --locked python -m src.acquire.panorama_source --source ../njupt-panorama --check \
  --legacy-review-out build/world/panorama-qa/pinned-source --scene xl_gro_nm
```

生成的 JPG 必须与历史审核的 **六面**文件完全同字节，否则拒绝写出。
将这一路径传给同机位脚本的 `--sources` 即可重跑，无需请求线上瓦片。
全新的 PNG 用例仍应另建原始面哈希与审核基线。

`north` 是全景 yaw 中朝向地理真北的刻度，不是全景正向的地理方位。
把地理真北投影到校园 UTM 网格后，减去该数值作为空拍后方交会的初始航向；
它是人工指南针标定，不是要强制拟合的观测。原始 `lat/lng` 的坐标系为
**BD-09**，由上游作者确认（漫游用百度地图插件），已在私库 README 修订
`336849c` 更正。原始观测仍锁定 `8576849`，早期 README 的 WGS84 写法不再
作为事实；拟合后的本地 UTM 或派生 WGS84 不应再做一次 BD-09 转换。

## 机位生产与只读接口

PANO-001 是机位解算的唯一生产方，从 `world` 切出 `panorama-poses`，
由 WORLD-001 复核后合回 `world`。WORLD-001 与 P17 / MAP-001 从同一个固定
`njupt-map` 提交读取 `bindings/panoramas/aerial.json`、
`bindings/panoramas/ground.json` 和 `bindings/panoramas/ground-visual.json`；
不自行重解，不回读私库原始图层以推断机位。地面先看 `ground.json` 的
`pose_status`，只有 `supported_pose` 才读取对应 `ground-visual.json` 的
`xy_m`、`z_m` 与 `cube_rdf_to_enu`；孤立射线、未定位和诊断结果不算通过。
坐标系、原点、角度约定分别见 `AERIAL.md`、`GROUND.md`。本交接沿用
`164bef7` 的格式；字段、单位或通过状态的语义变更需先协调。
