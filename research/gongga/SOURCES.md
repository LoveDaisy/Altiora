# 数据来源与使用条件

检索日期：2026-12-26。这里只记录计算输入与可核对的来源，不导入旧研究输出。

| 输入 | 来源与用途 |
|---|---|
| 地形 | Copernicus GLO-30 Public，AWS `copernicus-dem-30m`，N29E101、N29E102，原始 COG 的完整 URL、SHA-256、尺寸和仿射变换见 `data-manifest.json`。对象是本次实际下载版本，不把它称为 CDSE 最新版。 |
| COG 像元中心 | [AWS 数据说明](https://copernicus-dem-30m.s3.amazonaws.com/readme.html)：原始东侧与南侧重复行列已去除；西列中心为整数经度，北行中心为下一整数纬度。代码读取仿射变换核对，禁止再加半像元。 |
| 产品、基准、许可入口 | [Copernicus Data Space 产品页](https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM)，[产品手册 5.0](https://ec.europa.eu/eurostat/documents/7116161/21574904/geo1988-copernicusdem-spe-002_producthandbook_i5.0.pdf/3e3ef7f3-4032-01b5-fd3a-546b0b966d78)，[GLO-30 许可](https://docs.sentinel-hub.com/api/latest/static/files/data/dem/resources/license/License-COPDEM-30.pdf)。经纬度 WGS84，垂直参考 EGM2008；DSM 包含植被和建筑，不等同裸地。全球精度统计不作为此处陡峭雪峰的误差保证。 |
| 贡嘎峰高 | [国家林草局转发的公布信息](https://www.forestry.gov.cn/c/www/kjkjxw/529581.jhtml)、[云南省自然资源厅转载公告](https://dnr.yn.gov.cn/html/2023/ziranziyuanxinxi_1102/43508.html)：2023 年第 52 号公告，7508.9 m。公告本页没有供本研究使用的精确峰顶平面坐标或 EGM2008 转换量。计算把此数作为采用的目标高度，并测试偏移；不声称已经完成国家高程基准到 EGM2008 的严密转换。 |
| 峰位检索种子 | [Mount Gongga](https://en.wikipedia.org/w/index.php?title=Mount_Gongga&oldid=1369567084) 的 29°35′45″ N、101°52′45″ E 只用于定位 1 km 搜索圆，最终目标取圆内 DSM 最高原生像元中心。 |
| 遗址检索锚点 | [强渡大渡河遗址](https://zh.wikipedia.org/w/index.php?title=強渡大渡河遺址&oldid=93085204) 的 29.27514694 N、102.28449611 E 只用于界定邻域，不把网页坐标当作测量点、江面或旧文视点。 |

数据 DOI：[10.5270/ESA-c5d3d65](https://doi.org/10.5270/ESA-c5d3d65)。本目录剖面、抽样和图像均为由 GLO-30 改编的研究输出。底图没有额外道路、行政界或可达性数据。

produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved.

The organisations in charge of the Copernicus programme by law or by delegation do not incur any liability for any use of the Copernicus WorldDEM-30.

以上数据署名和免责适用于本目录的 `profiles/`、`figures/`、搜索表及其衍生计算。代码为本项目实现，数据权利不因代码交付而改变。
