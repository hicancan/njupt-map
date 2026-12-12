# 文苑路口到南门：把水边和旗杆前的板面找回来

授权全景 `xl_gro_nm` 的面前不是草坪走到白线：最靠近脚下是灰暖石板，细的红褐板带过圆石墩，在临车面转成深沥青；旗杆背后的草坪两侧都沿连续石板到水池。另一站 `xl_gro_nmwai/b` 拍到浅色的绕池板面和深而方正的水边。不能把池水、草坪或照片未露出的车人边界铺平。2026 年公开的 [视频 BV1PqDQB2Epk](https://www.bilibili.com/video/BV1PqDQB2Epk/) 04–16 秒能辨南门多层前场与中轴通路；不能从该机位给圆石墩或路缘定位。这一步先做浅板的铺地布局，不把未知高度的路缘、墩位或线漆编成物理障碍。

## 把照片证据写进一份作者地图

- `surfaces/035` 取水池东、西两块可辨板面，`surfaces/036` 取较靠文苑路的灰板两翼和草坪路向端一小块。依 `xl_air_nanmen/d` 的原始局部正射近似（原面 SHA-256 `4827ce2782fd91a90099c5bbea503054e3e41259171695055704a2c4ba22db17`）标点；池和旗杆草坪拟合 0.29 m RMS，独立边绿地 1.53 m RMS、最大 2.37 m。照片日期未知，这些是确认能看见铺地的内区，不是新道路红线或测绘路缘。
- 现有沥青、绿地、水、体育、建筑足迹及已画铺地留出缓冲；试点只恢复被误读为草的浅铺地。池周深边、旗杆、红褐缝带、石墩和树位不在这个构建里，路面宽度、已验门廊和天气也不改。保守夹取产生五块、合并为四个连续区域；较小的水池东场仅约 12 m²，不冒充两边都已完整复原。
- 经同一实体、同一已有 `paving-grey` 规则，World 和 Twinview 都能读取。不新增贴图、视图覆盖或 RGB。Twinview 的通用表层叠绘本来就有防重合偏移，材质输入通过不等于曲面或胶囊碰撞在真浏览器中已签；World 的实际支撑顶部用包内完成面核对。

## 可复核的边界

    uv run --locked python experiments/appearance/wenyuan-apron.py
    uv run --locked python -m unittest discover -s tests -p test_wenyuan_apron.py
    uv run --locked python -m src.world.build --mtg /path/to/minetest_game --output build/wenyuan-paving
    uv run --locked python -m src.world.audit --pack build/wenyuan-paving/world.pack --output build/wenyuan-paving/audit

从公版 1.0.3 `e1d30f1e…` 可逐字节重建基准；这个候选 `2cf36caa30af1d9326c1634a2543d6c3fd1e6c8a34416ccb026c277842a5dd27`，2,854,400 B。全校 2,212,749 格，地表与楼号审计 0/0 不符。只变一份 `campus.bin` 的 515 个草格为铺地，地高、水位、楼体/色和 `finished.json` 都没变。水池中心三格仍是水；在真路线池西 x49、池东 x68 从 z−832 到−785 各 48 格的静态抽查，均是干沥青，毗邻步差 0 m、前后高度差 0 m。静态抽查不是实际按 W。读取现有 7 条活动路线的生成器重跑候选，路线、节点集合、规格均未动，只有 `campus.bin` SHA-1 从 `73952007d0b8298ae6cdbb109ba6f700f145e4d0` 到 `65b6dbfb0408f0edb89aa71c03d799570d08ab0a`；本候选不写回指纹、不宣称行人仍启用，整合需由独立复核线重新签收。

诊断截图在 `build/wenyuan-source/{nadir-mapped.jpg,published-classes.png}`，原图不进库；静态包回执 `build/wenyuan-source/pack-audit.json`。下一步同包冷启从文苑路冻结的 122°/180° 和南门外已登记机位看灰板是否出现在原有场地，依次实际走绕池两侧、看草坪和水界；不中途换相机取代对照。当前未签明信片、连续实走或图端性能。
