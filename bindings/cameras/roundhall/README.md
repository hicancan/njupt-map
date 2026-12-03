# 圆楼近场复标与楼体掩膜

这是与 [原 13 帧报告](../README.md) 并列的三个时刻的局部测量。原相机、原标注、主窗口和 2cc537f 历史分数原样保留。新相机由可识别的局部固定物标先行解出，楼体评分描线未参与求解。

## 锚点与位姿

匹配明细在 [controls.json](controls.json)，像素直接从 1920×1080 的原帧辨认。每帧用于拟合的 10 次观测跨 6 组物标：

- 西向架空南门（楼体评价的外部对象）：三根近列柱的柱脚和梁底，两根背列柱的柱脚。采用冻结的 `f40de44` 南门工程坐标、1.2 m 方柱和 z=0/13.10 m。柱身端面是照片中可重复辨识的位置，模型中的柱距和标高来自独立先验工程估计，未作实地测绘。
- 原地图 `form/仙林/圆楼/87` 外环的两个红顶盒外角（顶面 z=23.5 m）；外环、高程及角点在新几何中仍冻结，顶角勾在红色顶缘而非墙脚。第三个同盒顶角永久留出，不参与焦距或外参估计。
- 教1屋角为范围外诊断。疑似西岸转折虽可在照片中跟踪，却与旧水面折线顶点差约 148–162 px；缺少独立的地物位置核对，既不参与拟合，也不充当留出精度结论。没有把窗格、模糊树影或重复柱号硬凑成标定点。

10 个拟合点的东/北/高跨度 **80.71 / 15.96 / 23.50 m**，三维中心化奇异值为 83.52、23.49、10.25 m。三帧共享一个焦距，像素方形、主点在编码帧中心、不拟合畸变。视频没有可验证的镜头内参。使用 SQPnP 多初值，再对三组外参和共同焦距作有尺度的稳健最小二乘，得 **911.69 px / 61.277° 垂直视场角**。这组相机适用于同镜头楼体比较，看不到的岸线或整校测量不从此解外推。

| 时间 | 世界视深范围（m） | 画面内点组跨度（px） | 拟合 RMS（px） | 永久留出的屋盒角（px） | 按物标组留出 RMS（px） |
|---|---:|---:|---:|---:|---:|
| 197.5 s | 82.1–119.8 | 653×208 | 14.37 | 14.90 | 52.22 |
| 198 s | 79.0–126.9 | 588×196 | 15.54 | 19.83 | 57.02 |
| 199 s | 87.2–149.3 | 430×152 | 16.69 | 29.90 | 69.75 |

同一根柱的上、下端联合留一；同一固定屋盒的两个角也联合拿掉。每折重新求共同焦距和三帧外参，无训练点泄漏。移除整个屋盒后轮廓外推更敏感，共同焦距变化大（各折 904–2376 px）；因此保留原始逐点误差、控制范围、以及近岸诊断值，不把十余像素的训练误差解读为独立定位精度。[精确数值与各折](registration-metrics.json)。

## 评分约定

[人工描线](roundhall-footage-masks.json) SHA-256 `5df7f9b3bfc7cebb8d769fcae8d7770f9b27f0d395cbc6614393a48df2c3fd69`。三帧共用原始画幅的大窗，保留鼓楼主体、顶部构筑及楼体归属敞廊的可见区域；实拍柱间能透见的空隙仍为负。实拍可确认的前景遮挡在 `ignore_polygons`（或另外给定的二值遮挡 mask）中，从双方一并剔除；倒影、水、外围石台与独立高门廊为正常负样本。禁用以参考轮廓裁渲染结果的做法。

建筑与平台共享底层建筑索引时，以输入包中确有、专属于非目标件的材质 ID 启用 `exclude_materials`，仅用于语义出图，彩色出图不受影响。原包如果缺少不可混淆的标签，则它的严格新评分不能冒称同语义基线。需保留原包历史成绩，或单独重导几何不变且增加确定标签的对照包。

## 复跑

```sh
folder=bindings/cameras/roundhall
uv run --with scipy --with opencv-python-headless python "$folder/solve.py" "$folder/controls.json" --out /tmp/roundhall-registration

camera="$folder/BV1S3411H7VX-198.json"
# score-profile 以原样人工描线作 frames；另外声明 native_size 和 pack 专用 exclude_materials。
blender -b -t 4 --python-exit-code 1 -P src/twin/blender_preview.py -- \
  --dir build/twin --camera "$camera" --silhouette --score-set "$score_profile" --samples 1 --out /tmp/roundhall-id.png
uv run python -m src.twin.compare "$camera" --score-set "$score_profile" --render /tmp/roundhall-id.png
uv run python -m src.twin.compare "$camera" --score-set "$score_profile" --pack-dir build/twin
```

用带相同相机、画幅尺寸和语义分组的图做跨轮比较，记录实际 `twin.pack` 的 SHA。仓库只保存数值坐标、来源哈希和程序。原帧、任何私有可视化和掩膜位图均不进入仓库与场景包。

## Independent waterfront check

See [independent-shore-review.json](independent-shore-review.json) for the separate 2025 bridge-and-pool registration, observations from the 2026 reverse view, withheld controls, and limits. These diagnostic fits were not used in the frozen three-frame scoring. The shore and road are unchanged; the stone plinth and shallow overhanging deck are distinct authored volumes.
