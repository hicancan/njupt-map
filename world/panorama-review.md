# 实景同机位验收

下文的六机位是已冻结的工程诊断。对外发布的视觉判定以 [20 张明信片](postcards.md) 为准，仍须使用下述相机验证，不沿用旧六机位的放行条件。

照片、位姿与游戏渲染分开验收。看见了同一栋楼不等于相机已定位；远景草地、无窗白墙或像素平均颜色相近也不能代替地标。首轮六个机位按 `bindings/panoramas/views.json` 锁定固定裁切角度、画幅、竖直视场和需要独立检查的可见物。特别地，文苑路入口选了侧向的斑马线/路缘，而不是只看正前的校门。所有照片取自获准的校方实景；下载及派生的截图默认留在 build 或未提交目录中。

## 三种证据

1. **只有原图**：没有位姿也可以复用取景。不是游戏截图，不产生通过结论。原始 cubemap 的 `ath` 向右、`atv` 向下；(0,0) 对应前面正中央，不等于正北。按左上角边界为 (0,0)、像素中心为 (i+0.5,j+0.5) 对六个面进行双线性采样。纯参考联系表假设画面自身竖直。正式对照改为世界竖直，两者有滚转时会略有差别。
2. **同机位帧**：仅接受有独立位置、方位和眼高约束的全位姿；单根射线、互相矛盾的定位、未测航向均拒绝。约束支持的相机仍是估计，不是测绘点。`cube_rdf_to_enu` 为从立方体右/下/前到地图东/北/上的列矩阵；参考照片和游戏采用相同的世界水平线，**不会**把有滚转的照片与不滚转的游戏硬拼。
3. **可辨识度回归**：需要冻结的旧版、候选版和针对确切帧的独立评审。只有图片不会通过；像素匹配或模型相似度不是验收结论。

## 可复现步骤

先按 `src.acquire.panorama` 拉相应场景，再构建正常 world.pack。纯参考预览：

```sh
uv run --locked python -m src.world.review.references
```

在本地云测试环境准备已构建的 luanti-wasm `www/` 和支持 JSPI/WebGL2 的 Chromium。每个命令自动启动仅绑定环回口的 HTTP 服务，在隔离的临时 Web 目录中加载**未经修改**的候选包和独立 camera.pack。不需要远程游戏服务，不读取玩家存档，不改生产文件。比较时固定 engine WASM、启动器和 Chromium。开发验证使用 Luanti 5.18.0/WebAssembly、Chromium headless shell + SwiftShader，不能当作真机 GPU 性能数据。

```sh
uv run --locked --with playwright==1.62.0 python -m src.world.review.capture xl_gro_nm \
  --www ../luanti-wasm/www --pack build/world/world.pack --chrome /path/to/chrome \
  --out build/world/panorama-qa/candidate/xl_gro_nm
```

把 `--pack` 和 `--out` 换成基准版另跑一次。输出目录必须是新的，避免覆盖旧证据。保留控制光照、相机位置/朝向和对照投影的独立 mod。Luanti 的 +x/+z 向东/北，正经度顺时针而引擎 yaw 逆时针；x/z 的采样中心换算减 0.5m，竖直把地表最上实心格的中心换到它的上表面加 0.5m。从测得的眼高反算 player 足点，不使用默认模型身高估计原相机。渲染实际读回眼高/方位/窗口和 FOV。默认 960×540、垂直视场 65°；窄画布补偿引擎的 16:10 视场修正。为了避免拿到错误视口/轴向，在 3 个不同深度做世界锚定 HUD 光学校准，每点误差须 ≤3px，移除标记/HUD 后从游戏画布另拍干净帧。这个校准测的是渲染光学，不是地图定位精度。

每机位的 `reference.png`（原图同视角）、`game.png`、`comparison.png`（左照片右游戏）、`calibration.png`、`capture.json`、引擎日志应一起归档。指纹在打开浏览器前核对：六个完整源面须与登记值全部相同，连没有控制点的面也不例外；地面控制文件本身须与位姿求解的 input_sha256 相同，并逐个核对取点用面的 SHA-256。源面重新拼接导致编码差异时显式复核后再建基准，不会因尺寸一样而放行。测试环境禁用云，随机天空不参与地标评定。JSON 指纹覆盖游戏包、六张源面、浏览器版本、引擎、测试 mod 和输出。未经核准的临时机位只作诊断，不能作为评审基准。

## 独立复核

评审查看两代同机位帧，在各自输出目录填 `review.json`。按 views.json 逐个标注同一个固定特征点，单位是**完整该侧单图**的像素，不是拼图总宽；基准版的照片像素固定，候选不得移动。看不到的对象须记录 `state:"missing"`，不能编坐标；看不清或未评审不能填可辨识。示意（省略其他特征的文件不能通过）：

```json
{
  "game_sha256": "<game.png 的摘要>",
  "reference_sha256": "<reference.png 的摘要>",
  "reviewer": "<实际独立复核者>",
  "verdict": "recognizable",
  "relative": "better",
  "features": {"街口斑马线外端": {"reference_px": [480.0, 350.0], "game_px": [483.0, 353.0]}}
}
```

参考旧版可记 `verdict=unrecognizable` 以及 `{"reference_px":[...],"state":"missing"}`；这不是零误差。候选评审若辨认不出、登记物体缺失或标记 `relative=worse`，拒绝。按特征分别比较误差，采用预登记的 2px 手工重复标注容差；不能用一处改进抵消另一处退化。人必须检查窗格、铺装、颜色、比例等其余辨识线索，即使误差数值好看也能否决。首版仍须人工建立基线，并保留散列和批注，变更画幅/机位/源照片/引擎必须显式重建基准。

```sh
uv run --locked python -m src.world.review.gate build/world/panorama-qa/baseline build/world/panorama-qa/candidate --candidate-pack build/world/world.pack
```

逐机位输出 `unlocated`、`reference_missing`、`measurements_missing`、`regression` 或 `passes`；六处全通过才允许输出整体 `unchanged` 或 `improved`。如果只交付某个小改进，逐项报告哪些实测恢复、哪些缺失，不宣称整校达标。云 CI 跑投影、跨面、竖直视角、readback 和拒绝回归的纯小夹具，不会每次重抓 1 GB 素材。

六处基准帧必须来自同一基准包，候选帧必须来自同一候选包；用 `--candidate-pack` 将待发布文件也按字节纳入核验。

## 冻结旧快照，不把 JPG 验收冒充 PNG 验收

此版清单和回执只锁定原拼接模块生成的六面 JPG。新指定的 `njupt-panorama@8576849` 私有无损 PNG 是待重绑的权威源；这里没有把私库媒体提交或发布，也没有对它做字节等同声明。即使同个校方场景、尺寸和像素坐标都相同，JPG 与 PNG 也不能共享 `faces_sha256` 或在旧联系表上换标签。

迁移时先在授权环境核对共同原始瓦片（URL/级别/行列/裁边、文件 SHA-256 及解码器）；按像素中心验证尺寸、六面顺序/朝向、接缝、取点与四角。保留 PNG 文件摘要及解码 RGB 摘要；旧 JPG 的二次有损编码另报逐面绝对通道差/分位数与边界差，差异不等于相机一定移动。只有可复现地证明几何对应、控制点和全部独立留出仍成立后，才登记新的源面/测量文件摘要，用**同一权威 PNG**重拍旧包和候选包建立新基线。没有共同瓦片或取点对照的一律待复核，不按照片相似自动放行。
