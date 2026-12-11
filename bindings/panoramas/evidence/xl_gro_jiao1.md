# 教1：门前玉兰与行政楼旁樱花不是同一组树

实景平台在目录 `7725ecf` 分别把 `xl_gro_jiao1` 命名为「1号教学楼前玉兰花」、
`xl_gro_jiao1a` 命名为「1号教学楼门口玉兰花」。物种组采用平台给出的**玉兰**，
不是从粉色推断为樱花。现场画面可交叉核证：`xl_gro_jiao1/f` 可见草地上的一排开花小乔木、
粉白花冠与白刷树干；`l` 面同时看得到楼墙的「求是楼」竖字。另一个场景
`xl_gro_flower` 的原题是「行政楼旁樱花」，不应用来给教1换树种。

复查：`uv run python -m src.acquire.panorama xl_gro_jiao1 xl_gro_jiao1a xl_gro_flower`；
图在 `observations/panoramas/<scene>/`，不随 Git 提交。

**边界：**目前只确认地点与物种组，不细分园艺品种，不从两张全景累计株数，
不将树冠方向或场景名写成单株坐标。照片仅记录拍摄季节的花期；全年不应默认盛开。
