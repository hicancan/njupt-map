# 校园颜色参照：固定机位的画面颜色，不是反照率

[取样范围](world-color-regions.json) 只列 1920×1080 的画面坐标、已发表机位与视频 SHA-256，不分发像素。用固定渲染机位、场景几何和 2026-06-21 10:00 北京时间作前后对照；不是视频实际拍摄时刻。三个视频流均标记 limited BT.709 YCbCr／传递／原色，先用 FFmpeg 解码，再按 sRGB 工作空间比较显示 RGB。未知曝光、白平衡和拍摄天气未估计，也没有色卡。

保守排除饱和、暗部、亮部和色彩突变的像素：各图非极值亮度 17–88 分位及低邻域梯度取交集，裁窗留 2 像素。固定取样掩膜只看原帧和旧渲染；候选结果没有参与选点。在线性 RGB 中把中位比率对数按 0.27 衰减，并限制变化，再跑固定机位作独立检查。以下差值是中位显示 RGB 折到 Lab 后的 ΔE76，不是物理材质估计或几何配准误差。

| 参照 | 旧值 | 新值 | 固定机位前 → 后（ΔE76） | 限制 |
| --- | --- | --- | --- | --- |
| 草地 | `#5E7F3E` | `#546B35` | 教学区拟合 31.90 → 20.76；图书馆草地留出 20.17 → 11.87 | 草地季节和草土比例不由视频复原 |
| 湖水 | `#3E5A5E` | `#4B6B6D` | 198 s 两处 13.54 → 9.80、32.55 → 27.53；197.5 s 留出 27.29 → 22.90 | 留出为同段相邻时刻，不是独立水面；倒影仍占光度 |
| 日间天空系数 | `(.22,.47,.94)` | `(.228,.473,.926)` | 教学区 4.61 → 4.45 | 其他镜头天空高光使有效留出面积不足 |
| 地平线雾光系数 | `(.65,.78,.94)` | `(.655,.772,.914)` | 教学区 3.65 → 3.08 | 同一镜头内的另一亮度带，不能推断天气 |

试过石材铺地和屋面，但留出各轻微变差（3.73 → 4.20 与 14.18 → 14.40），保留原值。夜间天色、天空时刻曲线、表面粗糙度、砖缝色、玻璃和圆楼材料分区不作调整。

重跑：先分别准备旧场景和只更新颜色的场景（校验几何 pack 完全相同），用旧渲染器与新渲染器出图。参考帧、捕获清单和报告输出到仓库以外的本机私有目录。脚本不参与场景编译：

```sh
python bindings/look/capture_palette.py --pack "$BASE_PACK" --render "$BASE_RENDER" --out "$BASE_RENDERS" --frames "$LOCAL_FRAMES"
python bindings/look/capture_palette.py --pack "$COLOUR_PACK" --render "$NEW_RENDER" --out "$NEW_RENDERS" --frames "$LOCAL_FRAMES"
python bindings/look/calibrate_palette.py --regions bindings/look/world-color-regions.json --frames "$LOCAL_FRAMES" --before "$BASE_RENDERS" --after "$NEW_RENDERS" --materials "$BASE_MATERIALS" --report "$LOCAL_REPORT"
```
