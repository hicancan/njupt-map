# 中轴南门开口：独立 RC 复核

此处签收的是**带固定哈希的候选场景中，现有南门门廊公开通行区绕开两根真实柱体，连走至图书馆室外门前**。不是新的门洞测绘，不是园区开放许可、进入室内、三端设备测试或发布验收。照片、共享证据原件、模型包及逐帧二进制不进入此目录。

## 对照结论

* 保留原始公开测试剧本：`twinview@190d713` 的 `benchmarks/axis/route.py` 从冻结地图 ways/places/entrances 重新生成 [原 30 点路线](frozen-original-route.json)。它的 UTM 中线长 608.541 m，在 104.433–105.639 m 和 114.599–115.797 m 段穿过八根真实柱里的两根。原 RC 共享记录 104.4681 m 阻挡。此处用新正式眼高内核和经验证的阶段场景再走原脚本，104.466929 m、4,244 帧确实阻挡，差约 1.2 mm；没有假装取到了旧 RC 两端的未公开 Git 对象。
* 发布语义：Graph/2 保留外部锚点、两条修复边 #85/#86 的原端点 90/92 及同一室外结点 91，将屋盖内原会擦柱的共同节点导向共享证据登记的实际敞开中跨。原 1.2058/1.1977 m 线在柱内，修后分别 **0 m**；由源体形量到路线身体边净距 **6.976/6.557 m**。与之前的发布图按坐标、边语义、几何比较，只替换了 3 条边，都在本门廊。另一个原进不可证东跨的分支只保留已证路径上的接近点；不声称开第二处通道或进入圆楼。
* 真正的 Wayfind 按冻结起终坐标给出了 608.63 m 的路线，通过已存在的西侧接近路进入同一登记开口。正反向均达原定地点，24,390 帧、约 608.98 m 实走；图书馆反向出生点离目标约 0.235 m，是同一墙外实体给人预留的位置。沿修复后的 #85/#86 逐点原生双向单独复算，各 2,042 帧、约 50.820 m，同样真正进出登记南北口，不因全路线选西侧而漏验修改。4 个正例的 8 次门口穿越均由有限口两侧实际脚轨判断，最低口处身体横向净距 1.9566 m，最小柱体身体净距 1.9838 m（修复双边局部 6.5574 m），全程未到柱内。
* 两柱各两个方向的直撞反例全部 88 帧 `Blocked`，停下时中心距源柱 0.2135–0.2153 m，脚中心没有越过柱边。此处现有引擎对这种物理地面洞按 `radius * 0.9` 采样，若独立用完整 0.24 m 圆检查极限碰壁，边缘还有约 25–27 mm 重合；不是“每个碰壁点完整 24 cm 圆都无重合”的证明。旧原脚本、四个直撞、四个正例在只读 eager 与全量视觉细节载入后的脚 XYZ、事件、路径索引逐帧字节一致。未调整人体、相机口径、柱子位置或高度来过关。
* 实际相机位置 `camera.position.z − foot.z` 全第一人称 1.599999046–1.600000952 m；不是读渲染地面高度或 API 字面设置。普通最大单帧平移 0.025 m，没跳点。四组路由通过/阻挡结果之外，还用 40 条独立的旋转、偏轴、无开口、0.46 m 窄口、盲巷、异层、真缺地和相邻墙图样，及 10 个原生双向真墙小样。

## 拿到原件后重跑

共享门证据由项目保管，需 `south-gate-opening-evidence.json` SHA‑256 `f11a1d86673389ded6b52144bc86917fefcc7ae30d8d1486bb6ff308c4e4ee97`。这里只记录公开作者模型八柱与模型化开口及其 SHA，不把它称为实地测量。用 README 上级的 `pair_walk_world.py`，从相同 map 构建结果和 StuDev 规范化函数生成 `entities.json` / `model.json` / `network.json`。不要拿现网同名文件混配。

用临时 checkout 的同一锁文件把 `tools/axis_rc_probe.rs` 放入 `twinview/examples/axis_rc_probe.rs`，运行 `cargo build --locked --release --example axis_rc_probe`。从单独的已锁 `wayfind@5f8c5319` checkout 把 `tools/wayfind_request.rs` 放入 `core/examples/axis_rc_route.rs`，运行 `cargo build --locked --release -p wayfind-core --example axis_rc_route`。不需改源仓库分支或提交。

```sh
QA=/path/njupt-map/bindings/terrain/axis-qa
RC="$QA/results/axis-rc-openings"
# Run with the candidate's frozen map Python environment, including its
# locked twinview compiler package and dependencies. Use a fresh output dir.
python "$RC/tools/replay.py" \
  --old-graph "$OLD_GRAPH2" --paired "$MATCHED_NORMALIZED_WORLD" \
  --pack "$MATCHED_SCENE" --map "$CANDIDATE_MAP" --qa-map "$QA/../../.." \
  --ledger "$SHARED_EVIDENCE" --frozen "$RC/frozen-original-route.json" \
  --native "$NATIVE_PROBE" --router "$WAYFIND_PROBE" \
  --map-revision "$CANDIDATE_MAP_REVISION" --engine-revision "$TWINVIEW_REVISION" \
  --out "$OUT"
PYTHONPATH="$CANDIDATE_MAP" python "$RC/tools/check_router_controls.py"
python -m unittest discover -s "$RC/tools" -p 'test_opening_witness.py'
python "$QA/physical_variants.py" synthetic "$TMP_SYNTHETIC"
python "$RC/tools/native_portal_controls.py" "$NATIVE_PROBE" "$TMP_SYNTHETIC/continuous" "$TMP_TOY_NATIVE"
```

[receipt.json](receipt.json) 是实际阶段配对的独立量测和二进制轨迹哈希；脚本不会写入地图或场景。未提交含私有原件的目录。场景范围限室外中轴本测例，不因这份报告宣称其他楼入口、设备、客户端或发布情况。

地图 © OpenStreetMap contributors，ODbL；高程所用数据和许可沿用[地图仓库声明](../../../../../LICENSES.md)。
