# 彼得斯堡：从港口到岩柱的研究数据

完整科学边界及照片对应关系见[第四篇研究说明](../../../articles/04-scale-and-lens/README.md)。这里提供独立的原始计算证据及小规模取源入口，不保存照片、缓存栅格或成图。

| 文件 | 内容 |
| --- | --- |
| [comparison.json](comparison.json) | 模型与相机条件、地名近似中心、代理峰、五组情景、名义视场 |
| [profiles.json](profiles.json) | 49.2004° 及 47.5／50.5／52° 四条591点完整剖面 |
| [contours.json](contours.json) | 601 个方向 × 3 距离带包络及支配距离／高程 |
| [harbor-map.json](harbor-map.json) | OSM 工业厂房轮廓、版本、原响应哈希与顶点距离 |
| [terrain.json](terrain.json) | 四个 GLO-90 COG 对象 URL、ETag、SHA256、窗口、格网身份 |
| [sources.json](sources.json) | 实际采用的两张照片来源、EXIF、许可、BC 地名出处与地形署名 |

仅读取上述 JSON 不需网络。安装 [Python 工程](../../../altiora/README.md)后，用 `python -m altiora.research` 可复核保留数组全部球面仰角及光学算式。

若要绕过缓存全新取源并核验地形插值，从仓库根目录运行（`RUN` 沿用 Python 入口新建的外部目录）：

```sh
uv run --project altiora --locked python -B research/world/petersburg/fetch_terrain.py --out "$RUN/petersburg-terrain"
uv run --project altiora --locked python -B research/world/petersburg/compute.py --terrain-dir "$RUN/petersburg-terrain" --check
python3 -B research/world/petersburg/verify.py --terrain-dir "$RUN/petersburg-terrain" --out "$RUN/petersburg-independent.json"
```

前两条使用工程锁定依赖，最后一条独立验证器仅需 Python 3.11+ 标准库，不导入 NumPy 或主计算程序。`requirements.txt` 是原计算环境版本记录，当前可运行环境以工程 `uv.lock` 为准。取源脚本逐个读取四个官方 COG（合计约14.1 MB），只在内存解码一个对象；比较固定的全对象 SHA256 与派生格网 SHA256 后写外部小窗。上游变化会失败，不自动改锁。目标输出文件已存在会拒绝覆盖，不删除用户目录。

保留窗口 56.75—57.4°N、−133—−131.95°E，为 781×841、PixelIsPoint 原生中心、1/1200° 纬与 1/800° 经，约93×76 m，四舍五入整米 int16 little-endian。`compute.py --check` 对三份重算结果作完整 JSON 语义比较；用 `--out <新外部目录>` 可保存结果。独立链用三维单位向量目的点、标量双线性插值与 ECEF／ENU 角度核对 1,803 个包络支配点、2,364 个剖面点、五组完整前段情景和地图顶点。共用 DEM 与球半径，不是独立地形测量，不证明未采样区或末端排除区连续通视。

照片只用于事后模型解释，没有为对齐照片优化机位、地形或岩针高度。约48 km到模型代理，不是峰尖测距；绝对海拔10 m是假设，前1 km未建模、目标前最后1 km不纳入最高前脊检查。元数据点距27.19 m不等于实测站距。完整条件必须随数值保留，不能单独摘取2.90°或1.4%作现场结论。

地形许可：[Copernicus DEM](https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM)，[AWS 来源](https://registry.opendata.aws/copernicus-dem/)。

> produced using Copernicus WorldDEM-90 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved.

> The organisations in charge of the Copernicus programme by law or by delegation do not incur any liability for any use of the Copernicus WorldDEM-90.

地图 © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright)，[ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/)。两张实拍 David Brossard，CC BY-SA 2.0，下载与原许可见 sources；本目录无照片副本。地名只保留事实性名称、近似坐标与历史标高，不复制宣传图片或地名页叙述。未新增授予研究文字或源代码通用许可；统一说明见 [SOURCES](../../../altiora/SOURCES.md)。
