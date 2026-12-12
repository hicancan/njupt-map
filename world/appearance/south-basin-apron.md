# 南门池外的石坪

授权全景 `xl_gro_nmwai/b` 的池前不是草毯。暖灰板在水池南岸排成
整片，近水的一道淡赤褐横带与石缝可见；独立的 `xl_air_nanmen/d`
给出这块石地在旗杆草坪和水池之间的关系。照片里的低深灰压边
在现有游戏中还没有完全做出来，本改动不据此新增墙、挡水碰撞或
假造精确高度。

以地图的 `仙林/waters/003` 和 `仙林/greens/020` 定位同一份
`twin/landscape/basin-aprons.json`，两侧车人通路、现有横向学典路
人行条、旗杆草坪、水面和原墙体都留出。赤褐横带只取照片中相对
池缘的约略距离和宽度，不复制原图像颜色、不猜缝宽。
签收的机位只用于粗对照，池角约束仍有误差。

Luanti 从叠层下面读取实际的干草格与地表高程。最后一排仍干燥的格子
可以铺到池缘，湿格、已铺路、草坪以及已有实体不被覆盖；不加石阶。
共用暖灰石与暖红石纹理各按原比例铺在原支撑面上方 8 mm，把重面
分开但不给任何脚高或路网变化，也不添加碰撞。Twinview 并未在本次
单独发一个视图版本，后续可读同一作者面和材料键。

池前二次校色：大面改为共用材质 `paving-weathered-warm-grey` 的暗哑
米灰，保留原有石坪的分缝密度、UV、横向赤褐条和全部边界。只用同一
原创石板生成器生成一张 64×64 色版，不将全校铺地统一改色。照片里
紧靠池缘的阴影、压边立面和斑驳不作为贴图或假路坎；它们不是本轮增量。

```sh
python -m src.world --mtg "$MINETEST_GAME" --output build/basin-apron
python -m pytest -q tests/test_basin_aprons.py tests/test_paving_inlays.py tests/test_gateway_scene.py
PYTHONPATH=. python experiments/gate-scene/audit_basin_apron.py \
  "$PUBLIC_V111_PACK" build/basin-apron/world.pack
```

定镜头照片用于分辨原草带与石地。实际 W 测试用常规出生与键盘，
沿干坪向北走，不拿定机位或落进池子来冒充通行。
