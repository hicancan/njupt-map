# 贯穿仙林实走

南门自然出生 → 门廊 → 行政楼 → 教1 → 图书馆 → 一食堂 → 梅苑 → 鼎山入口。首段沿南门门廊已知方向走入校园，其余从同一份地图路网选地面步行边。相邻路段使用同一个图节点交接。鼎山目标是已登记地块进入点；未验山路和可站点前不把它冒充登顶。

按正演版本保存截图和观察：脚下铺面、台阶、路缘变化、跨片树与灯的尺度、道路视线是否被阻断。每个实际停点写明游戏位置、输入和所见，能复现才开改。候选的已验收路线不能退步；未完成的其余全校路段继续实走，不阻止无关的已验证小步改进。

~~~bash
uv run --locked python -m src.world.review.campus_walk \
  --network build/space/仙林/network.json --pack build/world/world.pack \
  --out build/campus-walk/plan.json
uv run --locked --with playwright==1.62.0 python -m src.world.review.play_campus_walk \
  --route build/campus-walk/plan.json --pack build/world/world.pack \
  --www /path/to/luanti-wasm/www --chrome /path/to/chromium \
  --out build/campus-walk/actual --seconds 120
~~~

计划报告的水、屋盖包络和网格高差是排查线索；它无法区分跨桥、真正的台阶、有效开口、实际短柱或组合的地面节点。实际回放使用本地云浏览器和正常 W 键，从自然出生启动，测试脚本只转视角，不设置位置或改碰撞；遇阻停止。另行人工走、跑、飞和转身来排查不在中心线上的视感。云软件浏览器数据不代表真实设备性能。
