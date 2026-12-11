# 圆楼临湖立面：先复用已有窗带，再谈上版

`njupt-panorama` 的圆楼湖景日景 `xl_gro_ylhj_day/f` 可辨出弧形主体上
多条窄而连续的深色窗带、桥侧高敞柱廊、石台与薄红顶缘。临湖玻璃带是
比统一暖灰更醒目的特征；相片不能证明每扇窗的精确宽度、深色是玻璃颜色
还是反光，也不能用于绘制贴图。现有 `twin/buildings/圆楼.json` 按地图
圆弧轮廓、楼层与共享 `window-ribbon` 构件描述窗带。此次不重绘楼体，
也不引入另一份开窗表或改变默认包的窗墙做法。

可选 `--shared-facade 仙林/圆楼` 让 Luanti 读取相同的已定位窗构件；
窗框及玻璃的轮廓直接来自 Twinview 编译器的原三角片。只投影到高度上
实际裸露的体素侧面，避免穿透相接体量；地面层（门、挑空与走行面）不
加装任何侧片。侧片沿用 Pack 既有地标外观通道，不增加撞体、材质语法
或运行时格式。侧面支撑判定沿用半体素斜对角的有限误差，不能替代
实地测量。没有可对接的墙体时试验会报错，不生成立在空气中的窗带。

复跑（必须使用已恢复连续楼体的代码基线）：

```sh
uv run --locked python -m src.world --mtg "$MTG" --finished-grade experiments/finished-grade/gate-v2.json \
  --output build/round-hall-facade --shared-facade 仙林/圆楼
uv run --locked python -m pytest -q tests/test_world_shared_facades.py tests/test_world_landmarks.py
```

未合并的全景定位分支 `a25b317` 明确判定昼景与夜景不是同一机位，且
目前没有独立支持的临湖地面位姿；不能拿任意湖岸截图冒称实景同机位。
[三帧已校准视频](../../bindings/cameras/roundhall/README.md) 可比较该航拍
范围的轮廓，但不能替代没有原帧时的照片外观检查。后续同机位应分别看
弧面横窗带、柱间通透、台基与水的交界，并独立留出不参与调窗的机位。
