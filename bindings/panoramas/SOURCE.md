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
它是人工指南针标定，不是要强制拟合的观测。私库 README 把空拍
`lat/lng` 称为 WGS84；本提交中七组数值与旧公开观测相同，仍应以三种
候选坐标系的独立留出比较判断坐标框架，不能因改了来源位置就强行改投影。
