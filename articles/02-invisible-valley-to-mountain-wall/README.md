# 第二篇研究：看不见的谷地与可见山墙

[Python 工程与安装](../../altiora/README.md)提供独立运行入口。这里保存原文所链数值资料，正文及最终配图见主站文章。

| 资料 | 用途 | 大 JSON 读取 |
| --- | --- | --- |
| [metrics_world_viewpoints.json](assets/metrics_world_viewpoints.json) | 18 个参考眼位、峰顶身份、距离带、轮廓、剖面、DEM 输入哈希 | [raw](https://raw.githubusercontent.com/LoveDaisy/Altiora/main/articles/02-invisible-valley-to-mountain-wall/assets/metrics_world_viewpoints.json) |
| [mechanism_evidence.json](assets/mechanism_evidence.json) | 隐藏谷地挖填、可见坡面抬高、左右翼假想反例 | [raw](https://raw.githubusercontent.com/LoveDaisy/Altiora/main/articles/02-invisible-valley-to-mountain-wall/assets/mechanism_evidence.json) |
| [render_evidence.json](assets/render_evidence.json) | 实际相机、锐化衰减、共用纹理及各假想态参数 | [raw](https://raw.githubusercontent.com/LoveDaisy/Altiora/main/articles/02-invisible-valley-to-mountain-wall/assets/render_evidence.json) |
| [manifest.json](assets/manifest.json) | 公开资料身份与实际采用照片的外部来源许可 | [raw](https://raw.githubusercontent.com/LoveDaisy/Altiora/main/articles/02-invisible-valley-to-mountain-wall/assets/manifest.json) |

以 Copernicus GLO-30 AWS 2021 release、R=6371 km、标准折射 k=0.13 为统一基线。高差 H 是 **DEM 目标点减眼点**，θ 为该点仰角；H sin θ 沿用 [Kai Xu, Beyond Elevation](https://arxiv.org/abs/2208.01600v2) 及原稿公式。标称峰高只作参考，不补造峰尖。峰级 ORS／steepness 需要整峰积分，本套没有拿眼位指标代替它。18 个参考点并非都与实拍相机共址。

`compute_metrics(dem, observer, peak=None, sector=None)` 可独立使用；只传 `TargetSector` 也可计算山墙。山墙统计指定 `near_m≤r≤far_m` 内超过全部近地形和眼平线的角域，不是雪线或具名山体分割。总宽 W 累加全部过线段，中心连续宽只取含中心的一段，extent 跨度还包含断口；球面立体角和平方度都保留。扇区边缘截断不能当作山体结束。

前景角窗只衡量独立前山与指定远山距离带。中心完整射线另有有限采样净空，末端 30 m 为表面连接区而排除；角窗为正不等于峰尖连续通视。“视线下空隙比例”是中心剖面中视线与地形之间正空隙面积／以本剖面最低视高度归一的完整幕帘面积，不是心理空间感量表。

梅里假想实验：中心约 +718 m 的整体半填和 −718 m 局部深挖不改变眼平线上方取样轮廓；8 km 坡面 +718 m 是可见正对照。`flat_to_eye` 把峡谷填到观察点地面海拔，需区分脚下地形和眼平线上方山墙。两翼改动保护中心左右各 700 m 及 14.5 km 内前景。不要把上述假想态当成真实地形变化。

地形图默认 enhanced 近场约 10 m 侵蚀工作格网，远山保持原生轮廓；faithful 不做增强。梅里三态共用基线锐化和纹理，12 km 后锐化归零；贡嘎两历史站 +175／+185 m 相隔 10 m；南迦巴瓦历史 A／B 相隔约 87 m，世界朝向和视场相同，眼高随当地地面 +2 m。这里的历史站集不同于交互站当前的离散步数，不能混读。

`python -m altiora.research` 检查眼点高差、H sin θ、逐方位角域积分、隐藏谷地不变量和可见正对照，并与独立 DEM 输入锁核对；`--rebuild <新外部目录>` 重建全部四张数据图，无需下载。大规模重新取 DEM、算指标和渲染用 `altiora article2 --out-dir <外部目录> --threads 4`，`--mode faithful` 可切换原生几何；原始瓦片和影像进入外部缓存。`--only metrics|charts|terrain` 是分阶段诊断，后两项须先把本篇指标和机制 JSON 放到输出目录，部分包不会通过完整出版检查。

地形源锁位于 [article2_dem_sources.json](../../altiora/altiora/data/article2_dem_sources.json)，34 张实际采用瓦片固定官方对象身份，内容漂移会失败。照片为飞来寺的瑞丽江的河水（CC BY-SA 4.0）和费瓦湖的 Jean-Marie Hullot／Jmhullot（CC BY 3.0，2022 年 UnpetitproleX 处理）；[照片目录](../../altiora/altiora/data/article2_photos.json)保存版本、URL 与指纹，完整生成器独立下载并校验。本仓不保存照片副本。

EOX 2024 纹理衍生图须 CC BY-NC-SA 4.0；纯数据图沿用原稿 CC BY 4.0 并保留 DEM 条款。完整署名和数据许可见 [SOURCES](../../altiora/SOURCES.md)。
