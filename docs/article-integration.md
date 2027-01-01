# 文章、研究资料与实验

公开源仓约定为 `https://github.com/LoveDaisy/Altiora` 的 main。实验与科学资料保留在本仓；文章正文及配图位于主站。以下列出稳定 URL 与显式章节 ID。

单一机器契约为 [public/article-links.json](../public/article-links.json)。主站应在下列**原文章章节标题处**输出显式 HTML `id`，不依赖中文标题自动 slug。实验首屏页头“文章”保留完整入口；操作区的正文链接随当前模式直达相应小节，链接仍从同一契约读取。梅里整体／局部去 hidden-valley，两翼去 mountain-wall；贡嘎与南迦拖动去 viewpoint-parallax，南迦六眼位去 relative-height。梅里切模式同步保留 ?mode=local/wall，方法区回山景也保留该参数。方法页逐山给出往返入口。

| 正文 URL | 显式章节 ID | 原文标题 | 对应实验 |
| --- | --- | --- | --- |
| /writing/articles/mountains-1/ | relative-height | 2. 相对高差 | namcha.html?mode=eyes |
| 同上 | viewshed-envelope | 3. 从山顶往下看 | namcha.html?mode=eyes |
| 同上 | gongga-window | 4. 看得见多少 | gongga.html |
| /writing/articles/mountains-2/ | angle-reduced-height | 1. 仰角修正高差 | 三山方法条件 |
| 同上 | hidden-valley | 2. 澜沧江大峡谷 | /，另有 /?mode=local |
| 同上 | mountain-wall | 3. 山墙有多宽 | /?mode=wall |
| 同上 | viewpoint-parallax | 4. 在哪里看山 | gongga.html 与 namcha.html |

以上实验路径都位于 `https://altiora.wonderloom.space`；方法页 `/method.html#meili`、`#gongga`、`#namcha` 返回指定实验。六眼位返回 `/namcha.html?mode=eyes`；拖动模式返回 `/namcha.html`。第三、四篇分别使用 `/writing/articles/mountains-3/` 与 `-4/`；系列导读 `/writing/mountains/`、项目 `/projects/altiora/`。

[16 项原文 README／JSON 目标清单](article-source-links.json)逐项给出路径、大小和公开 URL。原文所链研究资料保持原仓相对路径：GitHub `blob/main/<原路径>/README.md`；JSON 小文件可用 blob，较大 JSON 用 `https://raw.githubusercontent.com/LoveDaisy/Altiora/main/<原路径>/assets/<文件>.json`，不使用私有路径或旧提交 URL。文章计算引擎入口为 `https://github.com/LoveDaisy/Altiora/blob/main/altiora/README.md`。四篇研究、计算引擎与所需数据均在同一源码树；静态实验不在运行时请求 Python 研究目录。

| 项目 | 文章条件 | 本站条件及解释 |
| --- | --- | --- |
| 峰高 | 第一篇主要采用标称峰高；第二篇转用 DSM | 梅里保留 6636 m（标称 6740）；贡嘎 DSM 约 7437.52 m、标记假设点 7508.9；南迦表面代理 7354.8857 m（标称 7782）。峰名标记不证明峰尖可见。 |
| 南迦算法 | 第一篇 R=6371 km、k=0.13，略去峰周 500 m；全向约 50 km 搜索 | 本站 R=6371008.8 m、无折射、1–40 km 有限候选，保留近峰末段。5993.6 m 是表面代理下的已检验单线最优；不等于文章标称峰高的 6421 m。 |
| 南迦眼位 | 第一篇索松村约 18 km、高差 4784 m；第二篇沿历史 A/B 横移约 87 m | 本站西侧 8–12 km 子集不对应索松村实拍；13 站与第二篇两端相承，非等距约 87.34058 m；s05/s06 分别距 A 19.10575/21.83515 m。有限站不证明连续临界或可达性。 |
| 贡嘎眼位 | 第二篇 +175/+185 m，相距 10 m | 本站 −300…+450 m 共 31 站、间隔 25 m，对照 +175/+200。前景控制约从 26.62 km 换到 25 m；第一表面拾取另算。 |
| 梅里填谷 | 第二篇半填中心 +718 m 与 flat_to_eye 同高平地 | 本站整体半填约 +718 m；100% 是曲率网格变形，不等于文章平地。99% 首次撞坡约 2.174 km，限制坡折 2.540 km；99.96% 运算路径敏感。 |
| 山墙指标 | 第二篇 ±50°、14–29 km 露在前山及眼平线上方的角域，总宽／面积；梅里约 95.2° / 266 平方度 | 本站量线 q 的 ±30° 中心连续宽 W / 总宽 T，不应套用文章值。第三篇 3–100 km、80° 扇区改了语义，约 530 平方度并非前后矛盾。 |
| 渲染 | 文章多采用 EOX 2024 纹理，近景可侵蚀锐化；梅里水平视场 70° | 本站示意雪色、光照与雾；梅里 38°竖视场针孔（两翼固定 2:1）、贡嘎 8×4°／2×2°、南迦 60°等角柱面。只能同站同画幅比较，不能按像素跨图量高。 |

表中口径差异应随引用保留。自动浏览器门禁核对文章目的 URL 与章节 ID；它使用本地拦截页面，不证明远端文章或真实手机已通过验证。

读者路径回归：`npm run build && npm run verify-reader -- --out /绝对路径/外部台账`，覆盖1440×900、390×844、320×740的原貌／半填／99／100、两种局部与两翼基准、按住／外部放开、触摸、键盘、贡嘎近坡退回、南迦A/B及六眼位、模式深链和方法条件展开。原有逐场景门禁继续核验几何、像素复位、临界运算和失败重试。`npm run verify-static`串行包含这条读者回归。文章导航使用明确标记的本地目标页探针，不能据此宣称主站新版本、远端锚点渲染或真实设备已联验。
