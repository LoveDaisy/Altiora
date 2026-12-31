# 来源、许可与复用范围

本研究包按用途分开权利：代码、独立图、数值数据、纹理衍生图和实拍没有同一张通用许可证。以下不替第三方增加授权，不暗示来源作者或机构背书。

| 对象 | 来源与权利 | 本仓保留与复用条件 |
| --- | --- | --- |
| 自有 Python 工程与必要研究程序 | 本项目自有实现；未 vendor 第三方代码 | 统一适用根 [MIT](../LICENSE)，含本目录自有 Python 及相应软件说明。非软件研究文字、数据及图像按各自条款；图像 CC 许可不扩展到代码或全部文字 |
| Altiora 独立示意图／数据图 | 四篇原稿逐项明确 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | 这里提供重建程序与参数；文章最终成图见主站。采用原作者署名、注明改动；第三方底层数据条件另行保留 |
| GLO-30／GLO-90 及其数值派生 | [Copernicus 官方产品与条款](https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM)、[AWS 分发说明](https://registry.opendata.aws/copernicus-dem/) | 允许按源条款使用、改编、再分发，必须保留规定署名及免责声明。不是以 CC BY 替换源许可；仅交付复用必要数组、源 URL／SHA256／条件，不附原始 COG 或缓存栅格 |
| EOX 2024 卫星纹理 | [EOX 官方非商业许可](https://cloudless.eox.at/license-non-commercial)、[2024 发布说明](https://eox.at/2025/03/sentinel-2-cloudless-2024/) | CC BY-NC-SA 4.0；免费非商业研究展示及衍生图仍须署名、注明改动与相同方式共享。2016 图层的许可不能替代 2024。这里不分发纹理或其成图 |
| GeoNames cities500 | [官方下载说明](https://download.geonames.org/export/dump/readme.txt) | CC BY 4.0，署名 GeoNames；保留抽取窗口、人口语义与源哈希。目录不是普查，历史包未附带 |
| Natural Earth 海岸轮廓 | [官方条款](https://www.naturalearthdata.com/about/terms-of-use/) | 公共领域；原始矢量不附带，完整第三篇图 01 首次联网读取，短重建不需要它 |
| OSM 工业厂房几何及参考坐标 | [OSM 版权页](https://www.openstreetmap.org/copyright)、[ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/) | © OpenStreetMap contributors；数据库／提取按 ODbL。保留第三方数据库权利，不以独立图许可取代。彼得斯堡仅保留公开工业轮廓，第二篇参考坐标按目录记录 |
| BC 官方地名近似中心 | [Devils Thumb 官方事实页](https://apps.gov.bc.ca/pub/bcgnws/names/25218.html) | 仅使用事实性名称、近似坐标及历史标高，保留出处；不复制叙述文字或推广图，不认证摄影峰尖 |
| 凸起度与标称山高事实表 | [来源列表与数值](altiora/data/prominence.json) | 保留逐事实出处，不复制百科叙述；百科文字本身的许可不被扩展或改写 |
| Python 第三方依赖 | [pyproject.toml](pyproject.toml)、[uv.lock](uv.lock) | 正常从各包发行源安装，未把二进制包或其源码 vendor 到本树；按各发行包许可证使用 |

2026-12-31 已回查上述官方页面，并逐个回读 28 个实际采用实拍的 Commons 文件页确认所列许可链接（珠峰为 PD-self）。[逐页核对结果](source-license-checks.json)保留页面哈希与适用许可；这是公开可复用的来源证据，不是照片机位或作者身份的独立测量。历史精确页面修订、作者归属及来源图像哈希仍以逐照片目录为准，不能用本次当前页面替换历史版本身份。

第一篇 9 张照片由 [article1_photos.json](altiora/data/article1_photos.json)列明；第二篇 2 张见 [article2_photos.json](altiora/data/article2_photos.json)；第三篇 5 张见 [article3_photos.json](altiora/data/article3_photos.json)；第四篇 12 张见 [article4_photos.json](../research/world/article4_photos.json)。各篇 manifest 也只保留实际采用照片的外部来源记录，不携带候选照片或不明许可素材。PD／CC0／CC BY／CC BY-SA 的版本不同，必须逐文件读取，不能整体改称“开源照片”。

照片输入可由指定公共 URL 独立取得并校验 SHA256。前三篇目录直接固定所用来源版本；第四篇除 Namik 外逐字节获取，Namik 按记录先核上游下载哈希，再由 Pillow `thumbnail((1800,1800))`、RGB、JPEG quality=88／optimize=True 重建缩小副本，并核对最终哈希。压缩器版本变化可能使最终 JPEG 不同，失败时保留原版本要求，不能悄悄接受新文件。原页 EXIF／Commons 定位属于同一来源链，不构成独立共址证据。原图既往裁切、拼接、调色等未知时保留未知。

Copernicus 派生材料需保留相应产品署名；第四篇的原记录为：

> produced using Copernicus WorldDEM-90 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved.

> The organisations in charge of the Copernicus programme by law or by delegation do not incur any liability for any use of the Copernicus WorldDEM-90.

前三篇 GLO-30 数值来源署名为 © DLR e.V. 2010–2014 and © Airbus Defence and Space GmbH 2014–2018, provided under COPERNICUS by the European Union and ESA; all rights reserved；发布新的衍生材料仍应按当前源条款附相应产品说明和免责。

EOX 历史记录保留当时的 Sentinel-2 cloudless／s2maps.eu 署名。当前官方页面要求的 2024 署名在新生成器中为：

> EOxCloudless https://cloudless.eox.at by EOX IT Services GmbH (Contains modified Copernicus Sentinel data 2024)

发布纹理衍生图时应将来源／许可链接与署名置于图附近；数值清单中的署名不能替代最终图件旁的署名。实验与文章入口见 [总览](../README.md)。
