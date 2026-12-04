# 仙林图书馆：中轴线外观

`仙林/图书馆` 的 34 段体量、3 个入口和楼层高度在 `map/layers`；
`twin/buildings/图书馆.json` 从这些体量生成粗模和近景。西面依次是前广场、36 级台阶、
上平台、架空雨篷及深蓝色入口幕墙，幕墙两旁是白色退台侧翼。楼顶中央天井、侧翼
深院、挑出的屋顶和百叶区分开建模，不以方盒填平院落。

| 部位 | 依据与精度 |
|---|---|
| 层数、层高 | [校方招标公告 NYCG2024-F010，一·8](https://zbb.njupt.edu.cn/zbggfwl/7946.chtml) 确认五层。4.1、4.1、3.9、3.9、3.9 m 是地图层高分配，总和 19.9 m；楼栋摘要高度 20.2 m、冠顶 27.9 m 为不同对象的高度，不是五层层高的实测值。 |
| 西入口 | [校方转载的当年报道](https://www.njupt.edu.cn/2016/0411/c215a100642/page.htm) 确认为 36 级，彩绘在踢面。灰石踏面、金属扶手、悬空雨篷、玻璃门与两处字牌分开生成；踏高 0.145 m、踏深 0.39 m、平台 2.1 m 是模型尺度。踢面只表现色带，不复制原画。 |
| 窗及屋顶 | 西面近景和航拍支持中央玻璃、侧翼窄竖窗、暗色百叶、天井和屋面设备的区分；14×9 是幕墙分格模型，不作逐格测量。外推小窗的数量、天井墙厚、屋顶阵列的用途和东背面窗距均未逐项证实。南北完整侧立面及东背面仍缺可校准的平视参考，不宣称四面验收通过。 |
| 室内与外观的边界 | 同一招标公告说明四楼报告厅没有外窗。旧包把 18 个玻璃位置绑定到这间房；不能因为它们投影落在房间附近就随其亮灯。该证据不决定墙外是否有装饰玻璃，不支持直接删除玻璃或窗框。 |

## 西面字牌：文字、安装位置与字形分开

公开字件来自 [Noto Serif CJK 2.003](https://github.com/notofonts/noto-cjk/tree/Serif2.003/Serif/OTC)
的简体中文面（集合索引 2），与照片轮廓无关。冠顶「图书馆」用 Bold，宽 16.2 m、高 2.75 m；
雨篷「LIBRARY」用 Regular，宽 5.1 m、高 0.82 m。保留安装面、银白材质和两处不同的厚度。
这是同文替代字形，不是对原书法形状的认证。程序只取十个字位，在各字之间调整间距，
不变形单字；普通构建和 Blender 入口读相同的矢量，无需字体或影像。

| 构建输入（上游 tag `Serif2.003`） | SHA-256 | Git blob |
|---|---|---|
| `Serif/OTC/NotoSerifCJK-Bold.ttc` | `1505ee3b9c0890fae6302ee0e9c6fd74d690f4a55a6ace1d9944f3f6352d622d` | `1a313a7e4f8dbb97c5bbb8b0f949dc48d55ec233` |
| `Serif/OTC/NotoSerifCJK-Regular.ttc` | `5d9c31a059600193c9d7968a998bde886ccdc77e934006ad243b41794c496a7d` | `e72653a3a41fc9a8930e0cb40af310c4472a753b` |

两个本地构建输入的 Git blob 与上游逐一相符。本库不分发字体二进制。单独保存的字形轮廓
随附 [版权声明与 SIL OFL 1.1](OFL.txt)，供再分发一并保留。
[上游许可](https://github.com/notofonts/noto-cjk/blob/Serif2.003/Serif/LICENSE)。

```sh
uv run --frozen --with fonttools==4.61.1 python bindings/campus-exterior/library/build_signs.py /path/to/OTC --check
uv run --frozen python -m src.twin --out /tmp/library-pack
uv run --frozen --with scipy python bindings/campus-exterior/library/check_view.py /tmp/library-pack /tmp/library-check
```

## 一台相机能验证什么

校准沿用原 52 s 机位的像素标记、镜头和轮廓标注（1920×1080，9 个控制点、12 个留出点）。
旧版使用平地；现版以校园中心 33.5 m EGM2008 为零，馆基在本地坐标 -15.0503 m。
不能只升降模型却不处理旧相机。以下均由已发布的标注与打包后的几何算出，无需私有源影像。

| 检查方法 | IoU | 双向轮廓边距均值 / P95 | 解释 |
|---|---:|---:|---|
| 旧相机直接照新高程 | 0.63957 | 103.79 / 288.09 px | 坐标不一致，不能据此改楼。 |
| 旧相机与馆体同移 | 0.85302 | 28.38 / 98.24 px | 同一机位下恢复单馆近似；前后两个包逐像素结果一致。 |
| 各楼控制点用其各自基高，固定镜头重新解相机 | 0.85314 | 28.14 / 97.46 px | 控制点 RMS 20.11 px，独立留出点 RMS 41.16 px；同样的外轮廓可由新高程解释。 |

第三行没有以被测剪影作为相机优化目标。移除图书馆控制点后，只用其他楼重估相机：
固定旧镜头时，9 个馆体留出点 RMS 93.76 px。原[整栋留出且重估镜头的检验](../../cameras/campus/README.md)
曾得 204.95 px。两者不是同一试验。单张斜俯照足够查大体量、台阶投影或南翼偏差；
不足以证明每扇窗、每道门或某种当下材质。

固定同机位、960×540、Cycles 两次采样的粗/细模型预览：

```sh
blender -b -t 3 -P src/twin/blender_preview.py -- --dir /tmp/library-pack --building 仙林/图书馆 --camera /tmp/library-check/library-relative.json --radius 125 --size 960 540 --samples 2 --out /tmp/library-fine.png
# 同一命令加 --eager-only，输出另一个文件，可看粗模替换细模的效果。
```

馆体独占的 Range 块 `0_-2` 从 139,319 B 减到 118,438 B（解包 530,524 → 464,028 B）；全校
pack 从 4,109,054 B 到 4,088,173 B。首屏 eager 均为 377,199 B。实际范围由
`check_view.py` 从清单读取，不需要下载整包来加载该馆。渲染耗时与内存依设备而异；
`bench_web.py PACK SDK CHROME OUT` 可在 Linux 用已发布 SDK 和专用 Chrome 作软件后端实测，
图书馆与当前机位选择的细块到齐后，舍弃两段热身帧间隔，再记连续 15 段和浏览器进程树 RSS。
全校 417 块不需要同时加载。该软件后端测试不替代三端真机验收。
