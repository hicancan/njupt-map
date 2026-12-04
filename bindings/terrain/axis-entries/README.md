# 图书馆西阶：哪一段是真的地面

**覆盖范围。** 校园中轴公共室外，完成了图书馆西侧 36 级石阶由广场至玻璃前平台的真实几何和行走；没有把模型门旁的登记门移过来，也没有建立新的入馆通路。全校其它 13 个标作 steps 的路网要素、未知路缘高度、坡道净宽/坡度均不因一张 30 m 地形栅格而变成实测。本次登记实体台阶 1 处；新增有证据的凸起路缘 0 处，无障碍坡道 0 处。没有轮椅可达声明。

## 来源与单一剖面

- [南邮官网转载的报道](https://www.njupt.edu.cn/2016/0411/c215a100642/page.htm)明确给出馆前 **36 级**。仅提取此事实，不使用网页图像。既有私有观察的时间和可辨内容见 [地面近景绑定](../../campus-exterior/ground-detail.md)；用于识别灰石踏面、蓝色立面、扶手、门扇，不入资产包。
- 宽度由同址 `map/layers/building_forms.geojson` 的图书馆 form/44 决定；纵向终止于 form/59 的玻璃入口平面。沿用既有形体近似：单级踏深 **0.39 m**、高 **0.145 m**、前缘进深 0.025 m、上平台进深 2.10 m；这些都**不是现场测量**。36 级总高 **5.22 m**，局部投影宽 **28.383 m**。没有独立标尺可报绝对精度。原有源和地产的版权、归属不变。
- `map/terrain-grade.json:entry_transitions` 唯一定义各站和构件尺寸。`twin/buildings/图书馆.json:terraced_atrium.entry_transition` 引用同一记录，只附加立面漆、扶手及门扇。四米的邻接渐变从编制基座过渡到既有干地，仅局部作用，不是新坡道。共同坐标 EPSG:32650，采用 manifest 校园原点；Z 仍以 33.5 m EGM2008 为零。
- 0.18 m 迈步、0.78 坡度和默认身体半径全程原样。台阶既是可见面，也是 eager 中真正的室外干表面。普通路/场地不得伸入梯底；只有首唇内 5 cm 有地基背衬。末级与顶平台共面。玻璃平面中心与最近的地图登记门相距 **4.964 m**；不据此开洞、穿墙或宣称室内可达。
- 地图快照有 4,337 条发布道路线，其中 13 条标为 steps；存档 OSM 元素中无 step_count / kerb / ramp 尺寸，不能由坡度近似补楼前台阶。前场绿地 088、089 的深色细带只支持饰边外观，不证明有凸缘。

## 实包验收

复现时 njupt-map 使用带本记录的分支、编译器使用配对 twinview `cca0254` 或包含它的组合提交。不要用未更新的系统级编译器。

```sh
# 在 njupt-map，解释器含相邻 twinview/compile 及本项目依赖
PYTHONPATH=../twinview/compile/src:. python -m src.twin --out build/twin
PYTHONPATH=../twinview/compile/src:. python bindings/terrain/axis-entries/check_packed.py build/twin --require-joins
# 相机、时间、画幅不因方案而改变
../twinview/target/release/render --data build/twin --camera bindings/terrain/axis-entries/library-west.json \
  --time 2026-06-21T12:00:00+08:00 --grade normal --out library-west.png
```

- 样点是**已传输、量化的实际 eager 三角面**。三条横线各取每级踏面中心、首唇之前和顶平台，共 108 个踏面站；计算 Z 与作者剖面之差，并查是否有另一层可站干地。2 cm 量化容差不等于地理测量准确度。
- 官方默认 WalkController、匹配 graph/2/network、entities、model，60 Hz；从局部 x=49.959 至 66.859 m、y=−193.471397 及 ±6 m，双向各走一次。旧包 4 次 blocked、2 次 arrived 在下层：真实平台 **0/6**；新包 **6/6** 在真实外部平台/外部起点，最大逐帧高差 **0.144533 m**，终点 XY 误差 **0.025 m**。数值是脚的校验，不是路由到馆室内的验收。
- ③原始隔离包虽能走，旧前场浮层吃掉了第一级露高（0.0065 m）；**该配置不算地表接合完成**。`--require-joins` 对齐后才通过：②③④组合包 SHA-256 `4481eb0f122213bbb663fbfe295a19f978576f3e3f86d97a991f3c07e803a537`，首级净露 0.142482 m，末级与平台同高，108/108 个踏面最大偏差 0.000251 m，108 个截面中额外干支撑 0。未把其它平地纹样当可攀高差。全校南门→图书馆的连续行走另测，此处不是该总门槛的签收。
- 对比见 [旧模型渲染](library-west-before.png)、[新模型同机位](library-west-after.png)；均为本项目生成的图，非照片。

## 文件和性能账

[原始数值、哈希、走行终点与图](receipts.json)。干地隔离实验中，完整包 4,109,054 → 4,111,561 B（+2,507 B），压缩 eager 377,199 → 384,446 B（+7,247 B）；palette 120,100 B、417 块不变。云机 llvmpipe/Vulkan、960×540、固定 30 s 轨迹单次描述：平均 582.3 → 546.3 ms，P95 **814.3 → 856.2 ms（较慢）**，进程峰值 RSS 976,672 → 977,860 KiB。不能把共享机器的单次软件渲染当真机帧率、宣称速度改善，或把压缩文件长度称作网络抓包。截图的“后”是已经接好②与④的实包，不是上述隔离性能包。

## 粗模与台阶外侧的二次独立复核

原旧盒 form/44 的 0–3.4 m 主体和同一平面轮廓的 form/61（3.4–3.8 m 顶盖）必须成组由实际台阶替换。只替换底盒会制造约 3.507 m 的悬空盖；真正雨棚 form/45、62 不属于这组。

去孤帽后，完整图书馆粗模其余 529 个墙样都有支持；最大壁脚空隙从错误包的 3.507 m 恢复至 **0.0611 m**，原基线是 0.0989 m。另一个问题是实梯侧壁停在固定基座而没有和外侧土面接紧。只把原有两侧竖直面往下建筑至地形；**不增加可走面、不向外扩张、不触及真实开口或作任何可到门的推断**。真实打包轮廓 XY 四界逐位未变，向上的三角面仍 146 个，只有 6 个竖面、完整包 +112 B。每边取 300 个剖面：旧最大悬距 156.073 mm，新最大 0.249 mm（本件量化格 0.504 mm；不是测绘精度）。[修前侧视](library-south-cheek-cap.png)与[修后同机位](library-south-cheek-side.png)在固定 960×540 图上有 18797 个像素不同。复算：

```sh
PYTHONPATH=../twinview/compile/src:. python bindings/terrain/axis-entries/check_cheeks.py . build/twin --require
```

## 独立高度场：把“画得连续”和“走得连续”分开

以上截图、旧包行走与显示面的逐点结果是各自版本的记录，不能代替新的
`heightfield-walk/1` 实物理场验收。铺装接缝是外观，不是身体的碰撞边。
在组合显示包 `466b6d99` 里，两侧各 400 个固定点均有干面；但在
局部 (53.840665, −207.692486) 的 30 mm 半径圆内仍有 0.000020283 m²
的**显示**缝，即使圆心命中石材。它位于两个独立显示量化网格的边线间，
宽约 1.58 mm。没有用假地板、横向加宽、挪门或放松 0.18 m 的人体步高来掩盖。

新物理包由单一地形和显式标高构件形成。对于真实外阶，物理编译器用
`Transition.support_profile(base_z)` 将普通高度场的完整梯段区域替换为真实结构踏面；
显示用的 5 cm 首唇背衬、侧裙、材料与漆线均不参与。验证分三层：

1. `check_packed.py` 和 `check_cheeks.py` 只验显示，明确跳过隐藏物理面；
   真实雨棚仍在，旧梯帽不应回来。
2. `check_walk_field.py` 只读 eager 内声明的物理实例，并拒绝旧包。检验
   108 个真实踏面、3 个上平台站，以及每侧固定 400 个外地面站；任一站
   出现额外旧地板、丢失或相对作者站偏差超过 2 cm 均失败。2 cm 是
   数字模型验收公差，不是照片或现场测量精度。只用外侧真实地形，
   不因显示分缝把可站点删掉。
3. 同一包、同一默认原生 WalkController、同一组 network/entities/model：
   3 线双向共 6 遍必须到达真实外平台或外广场；另从原固定横线 x=61.5 m
   在梯段两侧由里向外、由外向里各试一次，4 遍都必须被真正的米级
   高差挡住。此检查不等价于通过玻璃门，未授权的门洞不在检验路线内。

```sh
# 在 njupt-map 根目录。NATIVE_CHECK 为 axis-qa/walk-replay.rs
# 用与 pack 配套的 twinview 构建的可执行文件。
python bindings/terrain/axis-entries/check_walk_field.py \
  build/twin build/axis-stage "$NATIVE_CHECK" > build/library-entry-walk-field.json
```
