# 四篇研究的核验范围

按 [安装与短重建](README.md)创建外部环境，使用 uv.lock 锁定依赖。以下检查无需照片、DEM、旧仓或私有缓存；输出由读者在外部目录保存。

| 命令 | 判据及边界 |
| --- | --- |
| `python -m altiora.research` | 10 份 manifest 索引的研究 JSON 身份；第一篇保留眼位的高差／角隙；第二篇 18 眼位与角域积分；第三篇 11,853 初筛、89 精算与 105 同扇区逐行关系；第四篇 2364 剖面点、1803 包络点及独立光学算式 |
| `python -m unittest discover -s altiora/tests -v` | 几何、遮挡、原生远山不变量、裁剪、人口聚合、缺失输入、篡改和错误光学假设等反例 |
| `python -m altiora.research --rebuild "$RUN/figures"` | 从保留数组重建 2＋4＋2＋3 张 300 DPI 代表图；verification.json 记录尺寸与 SHA256；第四篇另核离线图册与数值来源 |

前三篇完整 DEM 扫描、全景包络及 EOX 纹理渲染不属于上述离线核验。第三篇历史 GeoNames zip 不分发，每日新版可能与原哈希不同。缺失陆地瓦片、端点排除区、有限角／径向采样、原生 DSM 分辨率、标称峰与表面代理的区别始终保留；计算通过不证明现场通视、可达性或审美结论。

可选照片获取与第四篇全新地形复算见 [第四篇说明](../articles/04-scale-and-lens/README.md)和[彼得斯堡说明](../research/world/petersburg/README.md)。源 URL、版本、哈希及许可见 [SOURCES](SOURCES.md)与各篇 manifest。照片来源记录不是本仓图像文件；来源页定位也不是独立的相机共址证据。
