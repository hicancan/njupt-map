# 仙林方块世界

`src/world/` 把同一份地图和 twin 创作数据编成 Luanti 可直接加载的游戏包。游戏使用 Minetest Game 基础节点与 campus 模组；校园贴图在构建时生成，不从第三方游戏或照片取材。上游 Minetest Game 的许可证随包保留。

## 构建与启动

```sh
git clone https://github.com/luanti-org/minetest_game.git ../minetest_game
git -C ../minetest_game checkout --detach "$(cat world/minetest-game.rev)"
uv sync --locked
uv run --locked python -m src.world --mtg ../minetest_game
```

也可以设置 `MTG` 为包含固定提交的本地 Git 克隆；生成器不联网，用 `git archive` 从固定提交读文件，不读工作区改动。只看生成数据时运行 `uv run --locked python -m src.world --columns-only`，无需 Minetest Game。

默认输出 `build/world/`（不进 Git）。`world.pack` 是规范化的 tar.zst；目录顺序、权限、属主、时间戳固定。包只有一个顶层目录：

```text
luanti/
  games/njupt/game.conf
  games/njupt/minetest-game.rev
  games/njupt/mods/{default,...}/
  games/njupt/mods/campus/{init.lua,materials.lua,interiors.lua,mod.conf,campus.json,campus.bin,materials.json,interiors.json,interiors.bin,textures/...}
  worlds/njupt/{world.mt,map_meta.txt}
```

游戏 ID 为 `njupt`；基础数据不含已玩存档。地图生成器是 singlenode，seed=1；首次进入或重生在南门外水池西侧的已验证铺路节点。从那里向北直走可通过门廊，起始视野包含右前方暗石金字；地图中的「南门」地点不移动。浏览器 luanti-wasm 将包放到当前版本的 `packs/world.pack`，用 `?go&packs=world&world=/luanti/worlds/njupt&name=Visitor` 加载。原生 Luanti 可解包后将 games 和 worlds 装入独立的 user directory。不要在已有玩家存档中覆盖节点。

## 列数据契约 v1

`campus.json` 的 `format="njupt-campus-columns", version=1` 对应同目录的 `campus.bin`。后者是**单个 Zstandard 帧**，解压得连续的七个平面；不是每格交错的结构体。未知版本或布局须拒绝读取。兼容的可选元数据可增补；任何改变现有平面或枚举含义的变更必须升版，并同时更新 Lua 与检查器。

- 坐标：复用 `src.map.authored.load_layers/origin_of/project_local`。GeoJSON 经 WGS84 → UTM 50N（EPSG:32650），再减 `origin_easting_northing`。Luanti 的 +x 朝东、+z 朝北、+y 向上。一节点等于一米。`x0,z0` 为西南角整米坐标，`w,h` 是东西、南北格数；栅格是校界包围盒外扩 40 米。
- 数据按南至北、每行从西至东。整数节点 `(x,z)` 对应 `i=(z-z0)*w+(x-x0)`，源几何用中心 `(x+0.5,z+0.5)` 采样，**不**做四角相交扩张。北朝上的图像需颠倒行。竖向高度是相对 `datum_height_m` 的整米；地形在控制点凸包内线性插值，外侧用最近点。游戏超出栅格后延续最近边缘高度，仅绘普通草地。
- 设 `N=w*h`。所有多字节值为**小端**；解压长度必须恰好 `12*N` 字节。

| 顺序／数组 | 类型 | 字节偏移 | 含义 |
|---|---|---:|---|
| ground | i16 | 0 | 包含地表的 y，楼体所属范围整平，水域为底面 |
| water | i16 | 2N | 包含水面的 y；−32768 表示无水 |
| surf | u8 | 4N | 对应 surfaces 中的零基索引 |
| building | u16 | 5N | 对应 building_ids、names 的零基索引；0 表示无楼 |
| base | i16 | 7N | 获胜体块所在的同楼连续体段起始 y，包含；无楼时忽略 |
| top | i16 | 9N | 获胜体块的终止 y，不含；无楼为 −32768 |
| colour | u8 | 11N | 旧版量化外墙预览色（palette 的零基索引），用于兼容；游戏实际外观以 materials.json 为准 |

- `surfaces` 固定顺序：grass, green, paving, concrete, asphalt, path, steps, water。覆盖顺序从低至高为背景草地、绿地、铺装、场地、按道路类排序的道路、水域。河湖以 water 平面判定水位，不以水底材质猜测；绿地与背景草地即使同色，在游戏中的节点 ID 也不同。
- `building_ids[0] = names[0] = ""`（此处为零基数组记法）；稳定身份取来自原图层的 building ID，不取可重复的显示名。编号是本包局部的，不跨版本缓存。最高的体块决定楼号、top 和预览色，同高仍保留先读记录。base 沿同一列同一栋楼相接或相叠的体块落到这一连续体段的最低点，不让薄屋面替换其下的墙，不连接其他建筑，也不跨越可由体素表示的真实挑空。一列仍只记录最上方的连续体段：同落在一个整数界面上的亚米空缝不能保真，例如圆楼源高度 19.70–20.34 m 的 0.64 m 缝。正厚度体块取整后至少保留一格，保证真实薄板不消失。
- `spawn=[x,z]` 是采样中心；Lua 向下取整后将玩家放在地表上方。西侧入场点源米制中心为 (48.5, -828.5)，与地图原来的「南门」地点独立。建包检查铺路、无水、无建筑及完整的桥接返回净空；不在不安全时偷偷改选别的点。 `places=[[x,z,name],...]` 用于就近提示，`doors=[[x,z],...]` 是地图出入口所在整数格。底面、屋顶、室内及光照由 Lua 生成，不把运行后世界数据库当真相源。

`build/world/mods/campus/` 保留与包内一致的生成模组供逐格检查。俯视数据比对衡量列的地表类和建筑编号；它不能替代在 Luanti 中实际生成节点和进入游戏的验证。

打包前，独立扫描原层多边形及覆盖体形，从低到高并合每列的整数区间，与生成的 base、top 逐格比对。有不一致则停止构建；对于已经下载的包可加 `--require-massing` 运行相同的验证：

```bash
uv run --locked python -m src.world.audit --require-massing --pack build/world/world.pack
```

## 材质与节点核验

`materials.json`（version 1）按稳定楼号将建筑关联到墙和屋顶，而不是按旧调色板上色。优先读取 `twin/buildings/*.json` 的 `wall` 和 `roof.material`；宿舍继承 `_profiles/residences.json` 的 `wall` 和 `roof_material`。地面按 `twin/landscape/ground.json` 绑定。地表类的节点 ID 来自 `surface_nodes`：例如普通草和绿地、广场铺装和步道可以同材质，仍可从地图节点分辨。顶层按屋面材质生成，中间楼板不涂成屋面。

所有校园饰面的 64×64 PNG 均由 `twin/vocabulary/materials.json` 的基色、图案和稳定种子绘制；砖／瓷砖／铺地按给定尺寸取整到每米整数个重复，用抗锯齿计算缝宽及缝色。未使用照片、视频或第三方贴图。输出是方块世界的视觉近似，不是测绘材质采样。

```bash
# 从已生成的模组读取真实纹理，生成 2× 最近邻样张（不是客户端截图）。
uv run --locked python -m src.world.materials build/world/mods/campus build/world/qa/materials.png
# 若需核验实际引擎节点：将 world.pack 解至临时目录，下例 work 是其 luanti 根目录。
# 安装只读采样的测试模组到临时世界；启动服务端会写临时存档，勿用于玩家存档。
uv run --locked python -m src.world.tools.material_probe work/games/njupt/mods/campus work/worlds/njupt
MINETEST_GAME_PATH="$PWD/work/games" luantiserver --world "$PWD/work/worlds/njupt" --gameid njupt
```

探针等候地图实际生成，核对每种在用地表类、墙面及屋面的节点名和引擎登记纹理；全部通过时打印 `MATERIALS_VERIFIED <数量>` 并退出。


## 室内数据 v1

楼内只在有作者楼板的地上楼层生成，不自动补全缺失楼层、地库或电梯交通。读取同一套 buildings、building_forms、floor_plates、rooms、cores、room_doors；按建筑 storey_heights_m 折算整米层高，楼板残余公共空间作走廊，房间内侧边界作隔墙。房门的左右取向、位置、房间及来源保存在清单中。作者给出可通行门点时只在其 1.5 米容差内定位；声明关闭、只有导航标签或两侧没有落脚点，不硬打洞。没有作者门点时，按“同一房间内部、隔墙、公共空间”连续三格推断游戏通行门，优选相邻最大公共连通区，再以房间中心与整格坐标打破并列。这不是对现实房门位置或开放权限的声明。跳过的房间和原因见 skipped。

interiors.bin 是独立的 Zstandard 帧，解压后是连续的单字节楼层切片。interiors.json 的 levels 给出坐标原点 x,z、尺寸 w,h、楼面 y、层高 height、按字节 offset；索引 offset+(z-z0)*w+(x-x0)，同列数组朝向。低七位依次为：0 不覆盖、1 公共空间、2 房内、3 隔墙、4/5 沿 x/z 通行的门、6 楼梯核心、7 卫生间、8 电梯核心；高位保护碰到楼顶的最后一格。不同楼层的楼梯只在两层楼梯核心重叠且两端有完整落脚与净空时生成，坡度为每水平一格两级半米踏步。卫生间、电梯核心有地面标记但不产生垂直通道。新包直接按列数据中的连续体段生成墙；旧包的 bases 补丁仍能按闭区间 [z,x起,x止,base] 读取。此版本不证明从校门至每一间房都有无障碍路线。

核验真实引擎节点：先解包至临时目录（下例 work 为 luanti/），不可在玩家存档运行。校验全部输出门和梯段的双侧落脚/两格净空，并采样指定楼层的北向俯视剖面，不是第一人称 GPU 截图：

```sh
uv run --locked python -m src.world.tools.interior_probe work/worlds/njupt
printf 'interior_slice_floor = 仙林/教2/1\n' > work/probe.conf
MINETEST_GAME_PATH="$PWD/work/games" luantiserver --world "$PWD/work/worlds/njupt" --gameid njupt --config "$PWD/work/probe.conf"
uv run --locked python -m src.world.tools.interior_probe work/worlds/njupt --render build/world/qa/teach2-floor1.png
```

### 校门、题字与地标

校门按 `twin/landscape/gates.json` 的地点和道路切线定位；东、西门仅有推定素柱，不添加无资料的门房。南门门廊及屋顶题字沿用圆楼的支撑、梁板和锚点。图书馆西草坪立体字读取 `site-furniture.json` 和 `site-signs.json`；建筑题字只读 `twin/vocabulary/glyphs/*.json` 的原创轮廓（包括字孔），不依赖系统字体或照片。编译器输出 `models/campus_landmark_*.obj`、材质色图集和 `landmarks.json`。模型为米制，源坐标采样中心与 Luanti 节点中心相差半格。几何锚点和离散碰撞另存，不修改列数组；方案在面向读者的法线方向尝试最小位移（步长 0.125 m，最多 3 m），避免题字被一米栅格的墙遮住，实际偏移记在 `face_offset_m`。东西北门碰撞只占柱/亭主体，不封闭中间道路。

用 `python -m src.world.tools.landmark_sheet` 从已生成的 OBJ 输出 `build/world/review/landmarks.png`；这是几何复核图，不是客户端截图。

原生节点复核：将 `tests/luanti/landmark_probe/` 复制到已解包游戏的 `mods/`（不要加入发布包），在新建的临时世界运行 `luantiserver --world <world> --gameid njupt`。探针请求生成全部模型/碰撞坐标，逐个核对节点名，打印 `LANDMARK_AUDIT tested=… wrong=…` 后自动退出；只有 `wrong=0` 通过。

锚点在室内生成后选择：不占室内楼板、隔墙、门、楼梯或楼梯净空，也不占连到屋面的原体块。更换锚点只改变 OBJ 相对原点，不移动已放样的几何。Luanti 仍会拒绝用网格节点覆盖非空气。

植栽的数据来源、树位区分和原生 Luanti 读回流程见 [植被契约](vegetation.md)。

### 可选外立面饰面

楼语法中的 `world_facade` 按顺序在现有外壳节点上选择饰面。可用既有体量 ID
限定平面范围，`range_m: [low,high]` 按相对首层地坪标高限定垂直范围。用
`bay_m`/ `pier_m` 控制整米的开间和竖墩，`glass`、`pier`、`band`、
`rim` 只引用已有材质；也可用一个 `solid` 饰面代替开间。优先保留屋顶和
地图门。未匹配处仍用旧版外墙规则。饰面不会新建墙或路线；`facades.json`
只记录已经占有的列段，包的格网几何仍源自 map 的建筑体量。

## 发布清单核对

发包以最后公开签发的 world 版本为底座；候选必须在其源码提交之上构建。
从该 Release 下载 `world.pack`，用已核对的发布 SHA 固定底包，然后在候选提交的干净工作树运行：

```sh
uv run --locked python -m src.world.release_diff \
  --base-ref "$PUBLISHED_COMMIT" --base "$PUBLISHED_PACK" --base-sha256 "$PUBLISHED_SHA256" \
  --candidate build/world/world.pack --receipt build/world/release-diff.json
```

发布人核对回执中的源码与包内文件新增、修改、删除清单。确需删除时，用
`--deletion-reasons` 传入 `{"source":{"旧路径":"原因"},"archive":{"旧路径":"原因"}}`，
并在 Release 说明里交代。重命名也要说明旧路径为何消失。包内既有
`campus.bin`、`facades.json`、`landmarks.json`、`curtain.json` 必须保留为非空普通文件。
清单核对不替代实际画面、行走或性能复验。

此外，必须核验同一个最终包的模组启用状态。启动实际 Luanti 会话，记录
包 SHA-256、已加载模组清单（`loaded_mods`）和有指纹守卫的实际启用清单
（`active_mods`），保留原生和网页运行日志，然后运行：

```sh
uv run --locked python -m src.world.release_runtime \
  --pack build/world/world.pack --runtime build/qa/runtime.json \
  --log build/qa/native.log --log build/qa/browser.log --receipt build/qa/release-runtime.json
```

凡修改 `campus.bin`、`campus.json` 或 `finished.json`，先在最终地面逐条复验
活动路线（连续脚底支撑、横向与前进高差、通行空间），再用 `derive_mobility.build`
重新生成路线及指纹，最后对重新打包的实际内容重跑上述验证。不能靠手改散列或
关闭检查恢复活动。新增依赖散列的模组须在发布守卫声明依赖及启用证据。

### 世界包发布：五线实走与三个附件

对即将发布的同一份归档，用实际网页引擎从原南门出生点新开世界，分别走到图书馆南口、右转后经实景确认的最远门店外场、南一食堂西侧 `仙林/一食堂/entrance/01`、圆楼湖边西桥头和湖北林荫小径。门店外场不等于尚未核定的整排末店。只允许方向键产生位移，不跳、不飞、不传送、不涉水。每线保留连续的碰撞/支撑记录、按键和起终截图；地理预查、直线距离、其他版本的截图和飞行轨迹不能替代。修桥需实走两个桥头及桥面，不能只靠绕路证明修好。

在发布前冻结 `SOURCE`（候选的完整 Git SHA）、`PACK_SHA256`（已实走的包）和
`TAG`（例如 `world-v1.0.25`）。不要从最近一次标签、工具所在分支或旧版
`places.json` 猜版本。`--root` 指向干净的**场景源码**工作树，工具可在另一棵树运行。
即便包字节相同，变更场景提交也会使走查与发布清单回执失效，须重验。
只修地名附件可对同一提交和同一包另发四段标签（如 `world-v1.0.24.1`），
重新生成和验证 `places.json`，不能替换已发布附件。

使用已审定的独立五线验收工作树 `WALK_TOOLS` 和其中的路线策略。仅有三线记录不能发布。
`QA` 为本次候选的校验目录，`WALK_RUN` 含合格的完整路线记录。以下命令使用 Bash，
三个发布文件均应位于新建的暂存目录 `OUT`，其中先放入 **原样** 的 `world.pack`。

```bash
set -euo pipefail
uv run --locked python "$WALK_TOOLS/src/world/release_walk.py" \
  --policy "$WALK_TOOLS/world/five-route-policy.json" --source "$SOURCE" \
  --pack "$OUT/world.pack" --walk "$WALK_RUN/gate.json" \
  --output "$OUT/walk-evidence.zip" > "$QA/walk-seal.json"
```

地名从 `SOURCE:map/layers/places.geojson` 取，网格从最终包读取。`places.json.version`
须与完整标签**逐字相同**，裸版本 `1.0.25` 会使 StuDev 拒绝部署。
需要本机命令行 `zstd`，并指定目标 StuDev 提交中经审核的
`scripts/world/arrivals.py` 原件及其独立固定的 SHA-256。工具在哈希通过后会执行该文件，
不要从待发布的压缩包或不可信目录取脚本。`generate` 调真实的
`compile_index(..., with_spawn=True)`，检查出生点、地点覆盖与来源绑定后才创建文件，不覆盖已有文件。

```bash
places() {
  local action="$1"; shift
  uv run --locked python -m src.world.release_places "$action" \
    --release-tag "$TAG" --source "$SOURCE" --root "$ASSET_ROOT" \
    --diff "$QA/release-diff.json" --pack "$OUT/world.pack" --pack-sha256 "$PACK_SHA256" \
    --arrivals "$STUDEV/scripts/world/arrivals.py" --arrivals-sha256 "$ARRIVALS_SHA256" \
    --places "$OUT/places.json" "$@"
}
places generate > "$QA/places-generated.json"
places verify --places-sha256 "$(jq -er .places_sha256 "$QA/places-generated.json")" \
  --walk "$OUT/walk-evidence.zip" --walk-sha256 "$(jq -er .attachment_sha256 "$QA/walk-seal.json")" \
  > "$QA/release-preflight.json"
```

`generated` 不等于放行。仅当 `verify` 返回 `passed` 且其他硬门通过，才对
`SOURCE` 打对应标签、上传 `world.pack`、`places.json`、`walk-evidence.zip`。
核对公开下载的三个 SHA-256 与回执一致。此核验重查三件文件、五条路线、目的地及各项证据
的散列绑定，不替代独立的逐帧实走验收、模组启用、性能和防回退检查。截图只含游戏画面，
私库参考图不随包。
