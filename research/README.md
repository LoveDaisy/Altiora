# 三山研究指南

这里保留与三山交互直接相关的机制、反例、来源与精简派生数据。图像是地形计算示意，不是照片；科学数据及图像适用 [来源与许可例外](../THIRD_PARTY_NOTICES.md)。

| 问题 | 依据与重建入口 |
| --- | --- |
| <a id="meili"></a>看不见谷底，挖深为何不改变直接可见几何？ | [隐藏谷地](hidden-valley/README.md)：固定光照、六态、剖面正间隙积分与覆盖证明。 |
| <a id="wall"></a>同一穿峰剖面，左右山墙可以怎样变化？ | [山墙](wall-width/README.md)、[鞍部](wall-width/SADDLE.md)：中心连续宽与总宽、断口、非等距 q、微小采样反例。 |
| <a id="gongga"></a>眼位几步，控制视线的前坡换成哪里？ | [贡嘎](gongga/README.md)、[来源](gongga/SOURCES.md)、[方法](gongga/METHOD.md)：完整剖线与有限候选搜索；[交互](../docs/gongga/README.md)。 |
| <a id="namcha"></a>更低的地面是否代表更大的可见高差？ | [南迦前沿](namcha/README.md)、[端点审计](namcha/ENDPOINTS.md)：四种端点条件、分带／累计、九点测试与近峰裁剪反例。 |
| <a id="parallax"></a>近坡让出的究竟是哪个固定远坡点？ | [两端视差](namcha-parallax/README.md)、[13 站](namcha-track/README.md)：迎眼目标、近峰末段、相同世界朝向与抬眼对照。 |
| <a id="sources"></a>关键点来自怎样的编辑／填补？ | [表面来源](terrain-sources/README.md)：少量 DEM/FLM/EDM 支持像元、插值权重与闭区间。类别不是测量精度。 |

## 轻量复核

```sh
npm ci
npm test
python3 -B research/replay.py
python3 -B -m unittest discover -s research -p test_replay.py -v
python3 -B -m unittest discover -s research/terrain-sources -p 'test_*.py' -v
python3 -B scripts/independent_geometry.py
node scripts/verify_geometry.mjs
node scripts/measure.mjs
python3 -B research/namcha-track/verify.py
node research/namcha-track/verify_buffers.mjs
```

统一复放的六组分别为 meili / hidden / saddle / gongga / namcha / masks，可用 `--only` 重复指定。它重新计算当前小网格或保留表格的几何和哈希；不重新下载原始 DEM，也不把历史光栅检查冒充当前重渲染。Python 独立 ECEF/ENU 与前端球体近似共用交付 DSM，无法消除共同数据误差。容差是计算/存储核对条件，不是测量精度。

## 从原始输入重建

<a id="rebuild"></a>
各目录 README 的 `reproduce.py --cache ... --out ...` 在外部目录下载锁定 URL / SHA256，按独立 requirements.txt 安装。梅里网格另用 [build_terrain.py](../scripts/build_terrain.py) 读取 AWS 窗口；贡嘎／六眼位场景分别用 [build_scene.py](../scripts/gongga/build_scene.py) 和 [build_scene.py](../scripts/namcha/build_scene.py)，13 站见其 README。不存在私有 Git 祖先依赖。

原始重算与离线复核是不同成本。原始 DEM、输入缓存、依赖环境和重复输出应放外部独占目录，按入口限制线程。输入版本不可获取时报告未重现，不自动接纳新版或重签数据身份。正常交互不需 Python 科学包、原始瓦片或文章引擎。[文章与实验条件核对](../docs/article-integration.md)另列峰高、折射、视场、眼位与指标差异。
