# 第三篇研究：站在人类聚落看山

[Python 安装与验证](../../altiora/README.md)可从干净检出独立运行。本目录仅交付研究说明及数值证据，正文与最终配图见主站文章。

计算先于本批照片线索：GeoNames cities500 的十个区域窗口共 **11,853 个聚落**，GLO-90 全向初筛后选 90 处作 GLO-30 精算，89 处成功，第比利斯因实际需要的公开陆地瓦片缺失而保留缺口。新增 15 处来自初筛目录的定向候选与飞来寺校准，共 **105 个同扇区眼位**，没有重跑初筛，也不主张全球最优。人口只是目录字段，不是普查或实际看山人数。

| 资料 | 内容 | 大 JSON 读取 |
| --- | --- | --- |
| [settlement_scan_regions.json](assets/settlement_scan_regions.json) | 初筛、窗口、人口条件统计、目录及 GLO-90 输入身份 | [raw](https://raw.githubusercontent.com/LoveDaisy/Altiora/main/articles/03-looking-up-from-human-settlements/assets/settlement_scan_regions.json) |
| [pareto_frontier_glo30.json](assets/pareto_frontier_glo30.json) | 89 处统一精算、筛选理由、缺口及各维前沿 | [raw](https://raw.githubusercontent.com/LoveDaisy/Altiora/main/articles/03-looking-up-from-human-settlements/assets/pareto_frontier_glo30.json) |
| [abyss_wall_glo30.json](assets/abyss_wall_glo30.json) | 105 个同扇区上下视域数组与 DEM 来源 | [raw](https://raw.githubusercontent.com/LoveDaisy/Altiora/main/articles/03-looking-up-from-human-settlements/assets/abyss_wall_glo30.json) |
| [discovery_candidates.json](assets/discovery_candidates.json) | 实际采用的发现、匹配范围及未闭合处 | [raw](https://raw.githubusercontent.com/LoveDaisy/Altiora/main/articles/03-looking-up-from-human-settlements/assets/discovery_candidates.json) |
| [render_evidence.json](assets/render_evidence.json) | 图件相机、裁剪、纹理与锐化参数 | [raw](https://raw.githubusercontent.com/LoveDaisy/Altiora/main/articles/03-looking-up-from-human-settlements/assets/render_evidence.json) |
| [manifest.json](assets/manifest.json) | 上述文件身份、计算／来源条件与采用照片的许可 | [raw](https://raw.githubusercontent.com/LoveDaisy/Altiora/main/articles/03-looking-up-from-human-settlements/assets/manifest.json) |

`compute_run.json` 是历史内部执行台账，未公开；可复用证据已经由逐瓦片身份、数组、模型条件和可运行校验器承载。公开校验不要求私人主机名、日志、线程数量或清理声明，也不因此声称重新跑过区域扫描。

## 如何读数组

远山距离窗为 3—100 km。GLO-90 初筛选主山墙方向；GLO-30 固定该方向，在统一 80° 扇区按 0.25° 中点方位计算，不能解释为 30 m 全向最优。地球半径 6371 km、折射 0.13、眼高 +2 m。山墙是距离带中高出全部近坡和眼平线的角域，不是雪线、具名山体或审美排名；扇区两侧仍有过线地形时保留截断标志。

旧 `visible_valley_drop_m` 是全向 100 m—15 km 的可见落差。新增 `same_sector_*` 严格采用主山墙同一 80°／0.25° 方位格与 0.5 m—100 km 径向采样。每条射线由近到远只保留仰角严格抬升的可见记录；100 m 内地形仍遮挡，但不计入落差／俯角。只在远山高于前坡及眼平线的方向，统计山墙之前、负仰角且真实高程低于眼点的可见地形。隐藏谷底、山墙背后及观察点背后的深谷均排除。

`same_sector_valley_drop_m` 是最大真实高差；`same_sector_max_plunge_deg` 是逐方位俯角包络的最大值；`same_sector_downward_area_deg2 = Σ(逐射线最大俯角 × 0.25°)`；平均俯角为此面积／80°，包括零值方向。这不是谷底实体面积、空气体积或心理压迫感分数。平谷也可能有俯角，需与高差一起读。

飞来寺（28.44121°N、98.87596°E）采用同一 GLO-90 最大面积规则选出的 259° 主方向，没有手工朝峰调扇区。校准结果山墙约 529.7 平方度、同向可见落差约 1,228.2 m、平均俯角约 13.46°，在本批面积×落差前沿上；它来自第二篇参照，不能算第三篇新发现。Samolaco／Charrat／Pré-Saint-Didier／Toyama 对应落差约 32.6／2.9／9.3／0.4 m。

Crans-Montana（869.3 m、10.53°）和 Karimabad（323.8 m、6.01°）仅闭合到同一聚落和同一山墙方向，数值属于目录中心，照片机位另列。前者开放长焦图的树木挡住谷底，后者没有 GPS；均不证明全峡谷可见、精确共址或逐峰对应。Pré-Saint-Didier 与 Charrat 采用原页坐标但未知镜头／眼高；Somaggia 只据街名与交叉点推朝向。Charrat 冲突的 EXIF 磁方向被弃用。Charikot 是强定向线索，Villars-sur-Ollon、Quillo 展示全向深谷在正面扇区失效；15 处扩展是有目的的有限样本。

新增两张地形图 `near_clip_m=120` 只跳过相机周围水平半径 120 m 的地形命中；边界若在地下先等射线回到地上，避免假墙。它不抬高眼点、不改变指标；旧图默认 0 m。增强模式约 10 m 工作格网不增加 30 m DSM 的测量精度。季节影像、植被、建筑和道路没有针对照片逐项闭合。

## 复算方式

短验证用 `python -m altiora.research`，对目录区域聚合、完整候选选择及缺口、全局／区域 Pareto、每行高差／仰角、320 方位角域积分、105 行上下视域与前沿关系逐项核验。`--rebuild <新外部目录>` 从保留数组重建图 05、06，无需照片或网络；代码及安装见 Python 入口。

完整重算用 `altiora article3 --threads 4 --count 90 --out-dir <外部目录>`，算力主机可按预算增加线程。阶段为 `--only broad|precision|abyss|charts|terrain|finalize`。若只扩展同扇区，把本篇两个扫描 JSON、`abyss_wall_glo30.json` 和 `discovery_candidates.json` 复制到外部输出目录，按需跑 abyss／charts／terrain／finalize；要重建图 01—04，`--only charts` 还会读取公开 Natural Earth 海岸轮廓，首次需联网。完整出版校验器用于新生成的成套图包，本目录不是图包。

输入 URL 与 SHA256 见数据。GeoNames 历史目录 zip 未附带，当前下载若与 `source.sha256` 不同，只能当作新输入重算；不能承诺还原原批 11,853 条。原始大 DEM／卫星影像也不分发。GLO-30 缺少实际射线所需的陆地瓦片时明确记 `coverage_gaps`，不得填零或暗中换分辨率。照片可按[固定目录](../../altiora/altiora/data/article3_photos.json)独立下载并核对 SHA256；不要求访问旧照片仓。

GeoNames CC BY 4.0；Copernicus GLO-90／GLO-30 各自条款；Natural Earth 公共领域；纹理地形衍生图 CC BY-NC-SA 4.0；实际五张实拍分别遵循逐文件许可。详见 [SOURCES](../../altiora/SOURCES.md)。
