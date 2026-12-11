# 仙林的 20 张明信片

[固定清单](postcards.json)给出原场景 ID、地点、顺序和负责地块。只从授权的 `njupt-panorama` 源取对照，不把照片贴进游戏，不替换相近名称的场景。地面由 `bindings` 的通过机位驱动；鼎山是空拍，按已校准的空拍视点输出，不能用体素粗地形的山顶猜一个机位。造景不改位姿。

## 从截图到盲评

1. 以相同视点（眼点而非足点）、方位、俯仰、横竖 FOV 和裁切投影出全景视图和同尺寸 Luanti 截图；记录画面所见与实际引擎相机回读。机位未定、守位失败、遮挡或未出图保持缺证。对地面路线另按正常 W/触屏控制实走，不用自由飞行证明可走。
2. 生成并排图。评审只看匿名图，不给地块名称、构建改动、胜负或前轮答案；先记自己认出的地点、地标及实质性偏差，再由负责收据的人核对答名。视觉只看辨识度，不比像素误差。重要偏差包括屋顶/轮廓、道路和楼/绿化布局、近景比例、关键材质/色块和地标；可接受的方块简化、不同光照或季节不单独作失败理由。评审不能参与同片搭建。
3. 签完再加入地点名称与结果。每版输出 20 张并排图及逐张盲评。首轮诊断即使有缺口仍输出 20 个槽位，缺图保留原因、不补假图。20 张与 16 张通过是追踪目标，不是发版闸。P17 集中准备匿名游戏截图与机位，评审方从私库渲染参考，公开分支不放参考照片。缺评审就登记待补，不延迟已经通过硬护栏的改进。

## 构件和证据交付

先用同一个冷包串行捕获经核准的 20 个机位，避免并行浏览器在云端拿到滞后的画面：

~~~bash
uv run --locked --with playwright==1.62.0 python -m src.world.review.postcard_capture \
  --pack build/world/world.pack --sources /path/to/private/png-cubes \
  --views /path/to/approved-postcard-views.json --bindings /path/to/producer/ground-visual.json \
  --www /path/to/luanti-wasm/www --chrome /path/to/chromium --out build/postcard-captures
~~~

视图表用 `views[场景 ID]`，每条登记 `view_status: "framed"`、`source_format: "png"`、实选 `ath`/`atv`/`frustum`、原六面 `faces_sha256` 及该片搭建人 `builder`。绑定的控制文件仍从同目录 `visual/` 读取，不创建第二套相机。可先加 `--dry-run` 不开浏览器，列出全部槽位的缺证原因；低质量空拍或地面定位绝不补猜。正式脚本把通过镜头核验的游戏帧写入对应包 SHA 的 `intake` 子目录。

组装入口（捕获后一次匿名导图，独立评审收回后用同参数再次组装）：

```bash
uv run --locked python -m src.world.review.postcards \
  --pack build/world/world.pack --intake build/postcard-captures/<pack-sha>/intake \
  --out build/postcards --previous build/last-release/postcard-report.json
```

首个无明信片前版可省略 `--previous`；诊断首轮不加 `--require-complete-review`。每个场景的 intake 有等尺寸 `game.png` 和 `panorama.png`、`capture.json`，后者绑定照片、游戏包、机位和相机回执摘要。第一次运行先得到匿名并排图。评审后给同槽 `review.json`（`pair_sha256`、`blind: true`、`reviewer`、`identified_place`、`identity_correct`、`material_mismatches`，后者是任何上述实质偏差，不局限于材质）。最后输出包 SHA 下的图与 `postcard-report.json`，保持与 `world.pack`/`places.json` 同版。发布附这些授权裁切与结果，不附私库原始瓦片、照片、访问凭据或源视频。软件截图不替代实体手机性能。

认路只看游戏截图和 117 场景名；新旧匿名两选，分别记录“更像”和“更好看”；每位评审挑三个最不像的地方。尽量收来自两个外部 Dot 的独立意见，没收齐不计为已评，也不拦合格发行。版本上限仍是硬线：桌面冷启动可用首帧 ≤5 秒，中端真实手机默认视距持续 ≥30 帧，首次下载 ≤30 MB；建筑不悬空、实走通、无明显回退。一处已确认改善便可发世界包，网页不等三端；②→③→④各大阶段追一次三端同步。
