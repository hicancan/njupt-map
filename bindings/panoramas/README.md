# 全景方向与相机位置

在南门全景里点一下路口箭头，会跳转到另一个场景。箭头摆放的位置由漫游页面决定，不能用它推断两处相机之间的方位。仙林的 3 处地面跳转都已排除。核对位置时，用画面里的固定建筑和地物做参照，另留一组没有参与拟合的对象检验结果。

## 哪些数据能用

- `observations/panoramas/scenes.json` 留存 117 个场景的观测，含 190 处楼名标注。原始漫游文件和影像留在私有仓库。来源版本、原始 XML 摘要和坐标系的依据记在 `observations/catalog.json`，核对结果见 `source-index.json`。
- `aerial.json` 覆盖仙林 7 个空拍点。原始经纬度采用 BD-09，指南针刻度只给出初始方向。用建筑、地形和图上控制点拟合后，位置以校园原点的东向、北向米数表达。留出建筑的角度误差见 `control_loo_error_deg`。独立侧面校验见 `oblique-holdout.json`。
- `ground.json` 列出仙林 56 个地面场景。八组图像控制点在 `visual/`。其中两组通过完整姿态检查，六组只可用来对照，其余 48 个场景尚无可用姿态。渲染参考只取 `pose_status` 为 `supported_pose` 的结果。位置和朝向不能证明门的位置、步道连通性或实际净高。

## 复算

在地图仓库根目录运行。复算只读取已经入库的观测、控制点和地图，无需照片或联网下载全景。

```powershell
uv run --locked --extra cameras python -m src.bindings.panoramas.air
uv run --locked --extra cameras python -m src.bindings.panoramas.visual
uv run --locked --extra cameras python -m src.bindings.panoramas.ground
uv run --locked --extra cameras python -m src.bindings.panoramas.air_holdout
```

持有私有全景库时可另行核对上游来源。它按登记的 Git 版本核对漫游定义、解析代码、场景方向和媒体数。上游文档修订不影响未变动的素材。若图层有改动，先核对受影响的控制点，再更新输入摘要和解算结果。

```powershell
uv run --locked python -m src.bindings.panoramas.source --source ../njupt-panorama --check
```
