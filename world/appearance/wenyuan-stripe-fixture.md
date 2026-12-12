# 文苑路口白条：实体支撑试件，不发版

输入固定为 `world-v1.0.21` / `6ad60ed32ff44fafad6cd5b41e15e7b72e3f05f3` / `9e17b26a9852f8c59f0ebb3f1028ba5b7dd99843c7a36981187f9629b0a14654`。采用[独立可行性审计](wenyuan-stripe-hold.md)的 0.32 m 保守裁短，85 条各自有连续同高的实顶，合计保留原设计面积 88.27%；不涂草、不动未经确认的车肩，不声称恢复所有原白条长度。正常生成命令不会编入试件；输出专名 `fixture.pack`，归档内也有诊断标记。

```sh
PYTHONPATH=. uv run --locked python experiments/gate-scene/audit_wenyuan_stripe_support.py \
  "$WORLD_V121_PACK" --cad build/caps/wenyuan-cad.json
PYTHONPATH=. uv run --locked python experiments/gate-scene/export_wenyuan_stripe_fixture.py \
  "$WORLD_V121_PACK" build/caps/wenyuan-cad.json build/caps/native-fixture
PYTHONPATH=. uv run --locked pytest experiments/gate-scene/test_wenyuan_stripe_fixture.py tests/test_marked_grade.py
```

实体节点沿原底座合填，每个高度子格全覆盖且互不叠合；渲染和碰撞读取同一组节点盒。只在节点的水平顶面使用共用原创 `road-marking-white`，铺在已裁沥青多边形的世界坐标采样，垂直面仍是原沥青。数据与正常发行包逐档对照，原归档仅替换诊断载入所需的 `finished.lua`，未改原地表、路网、植被和七条漫游的内容。实际修改的高程只在 123 个纯干沥青列，其余有漆的平顶仍为原高。进正式生成器时，这份**新实体支撑侧表**必须纳入漫游地面摘要和全路线实测；不能因旧 `campus.bin` 与 `finished.json` 没变就沿用旧签收。

原生 Linux Luanti 5.10 从试件地图读回 392 个节点、1,515 个盒：盒坐标、绘制盒、碰撞盒逐项一致，原有实底在、侧面无白色。签认 122° 的近处是连续细长条形，而非原来被台坎遮断的碎白或白色台阶鼻。另一个反向诊断机位同样读得出标线；画前原有未修高差在两图都保留。固定视点重复的白漆窗口零掩膜像素差；横移 0.20 m 时近处条形仍连续，远处白段的垂直中位宽约两像素（近处五像素），远窗口白色连通分量 30→34。更符合低视线缩短、采样和原高差遮挡，不是发现了第二张重合白面；尚不等于任意移动、光照、视角都稳定。

试件归档 SHA-256 `0de408aeefc5f87eabeb58f9cdc9e0e6e52cf10d03923c12ea7260e67fb62d3a`。新增 169,023 B（归档后），392 种诊断节点，381 张 64² alpha 掩膜合计 177,927 B，盒数不剔内面约 18,180 三角面。无损试分六张 ≤512 px 图集，掩膜 PNG 体积为 113,821 B，像素逐个相同；`[sheet` 仍可能生成 381 种运行纹理，**不当成显存、帧时或注册数量优化**。更少运行材质的备选是把同高整条白纹的顶面作为该实体支撑的共面表层，和支撑一起导出、共面去重，不增加脚面、不架空，不另涂边；不是本试件的实现。

**尚未达到放行**：远处仍有薄纹/小断口和裁短；未测白纹场景的真正移动端帧率、动态抗闪烁与多光照，未手机/Windows 实机，原生固定机位不代表正常玩法与启动性能。正式化之前，仍需要真实多角度游戏视觉、原玩法走/跑及直接观测、保留原性能门、将新实体支撑纳入正式运动校验。不能拿近景的好转替代完整原设计。
