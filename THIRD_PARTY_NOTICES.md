# 来源与许可例外

根 MIT 仅覆盖本项目自有软件与相应软件说明（src、scripts、tests、altiora/altiora 自有 Python、研究计算程序、HTML/CSS 和构建配置）。依据 imports、文件头与依赖清单：未发现另行嵌入的第三方引擎、在线地图组件、字体或照片包。第三方包由锁文件安装，适用各自许可。研究数据、派生地形和图像不因共处仓库而改为 MIT。

| 内容范围 | 来源与身份 | 适用条款／处理 |
| --- | --- | --- |
| public/data 的梅里网格与元数据 | Copernicus GLO-30 AWS N28E098；窗口、原生坐标和 SHA256 在 meili.json | Copernicus DEM 许可；约 60 m 抽稀、米取整与曲率投影 |
| public/gongga、public/namcha、public/namcha-track 的场景、二进制、表格 | GLO-30 N29E101/102、N29E094/095；源对象与派生 SHA 在各 scene.json、track.json、research/gongga/data-manifest.json | Copernicus DEM 许可；双线性取样、角域投影、量化、可见表面编码与示意光照；不是实测照片 |
| research 三山的 CSV/JSON/压缩表、DEM/FLM/EDM 支持证据及相应图件 | 各目录输入锁、evidence-manifest、results/manifest；无原始 TIFF | Copernicus DEM 许可；图件是抽样、统计或地形示意；自有图形表达不消除底层数据义务 |
| 南迦端点 AW3D30 比较（followup、剖面与 endpoint_* 图） | © JAXA；Japan Aerospace Exploration Agency (2021), ALOS World 3D 30 meter DEM V3.2, distributed by OpenTopography；[DOI](https://doi.org/10.5069/G94M92HB) | [JAXA 研究数据条款](https://earth.jaxa.jp/en/data/policy/)；来源署名与免责；商业用途需依条款提前通知。当前为非商业科学展示，不据此授予无限制 MIT 数据权利 |
| 南迦 Skadi/Mapzen 比较与少量剖面 | Mapzen; SRTM and GMTED2010 terrain data courtesy of the U.S. Geological Survey；[来源构成](https://github.com/tilezen/joerd/blob/master/docs/data-sources.md)、[逐源署名](https://github.com/tilezen/joerd/blob/master/docs/attribution.md) | 本区域全球高程来自 USGS 公共领域资料；保留 Mapzen 与 USGS 署名。没有声称逐像元填补血缘或跨产品独立性；不再分发混合全球瓦片 |
| 南迦 endpoint_sources.png 中的小窗卫星图及元数据 | Copernicus Sentinel-2 L2A 2025；Element84 Earth Search / AWS COG 转换托管；确切 item、窗口与像素 SHA 在 results/followup.json | [Sentinel 数据法律声明](https://sentinels.copernicus.eu/documents/247904/690755/Sentinel_Data_Legal_Notice)，Contains modified Copernicus Sentinel data 2025；欧盟与提供者无保证、不承担使用责任 |
| 少量峰名坐标事实 | [GeoNames](https://www.geonames.org/)，[导出许可](https://download.geonames.org/export/dump/readme.txt) | CC BY 4.0；峰名和坐标只是参考，未复制百科正文或图像；其他参考网页仅提供事实定位与来源链接 |
| 运行时 Three.js 0.182.0 | three.js authors，npm 锁定版本 | MIT；全文随构建放在 licenses/THREE.txt |
| 开发验证 Vite 7.3.8 / playwright-core 1.57.0 | package-lock.json 固定安装；不作为运行时服务 | Vite MIT（其依赖各自许可见安装包 LICENSE），Playwright Apache-2.0；不随源树复制依赖包。浏览器由用户或 CI 另行安装 |
| 四篇 Python 引擎 | altiora/uv.lock：imagecodecs、matplotlib、numba、numpy、pillow、scipy、tifffile | 分别 BSD-3-Clause、Matplotlib/PSF 系、BSD-2-Clause、BSD-3-Clause、MIT-CMU、BSD-3-Clause、BSD-3-Clause；按发行包及其所链接原生库的附带条款安装，不随仓 vendor。 |
| 可选 Python 科学包 | requirements.txt 中 numpy、rasterio、pyproj、matplotlib、numba、shapely | 分别 BSD-3-Clause、BSD-3-Clause、MIT、Matplotlib/PSF 系、BSD-2-Clause、BSD-3-Clause；仅列安装依赖，不打包这些库或字体 |

Copernicus DEM [许可原文](https://docs.sentinel-hub.com/api/latest/static/files/data/dem/resources/license/License-COPDEM-30.pdf)允许复制、分发和改编，同时要求来源、改编声明、责任限制与不暗示背书。上述改编地形及图件统一保留：

> produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved.

> The organisations in charge of the Copernicus programme by law or by delegation do not incur any liability for any use of the Copernicus WorldDEM-30.

这些署名与义务随再分发保留；本项目不代表提供者背书。DSM 含植被、建筑、编辑和外部填补；图中雪、雾、光照不是额外实测资料。端点未验证、源基准未统一等限制见各研究 README。

四篇研究的 GeoNames、OSM、Natural Earth、Copernicus GLO-90/GLO-30、EOX 重建及 28 张实拍的逐文件外部来源见 [altiora/SOURCES.md](altiora/SOURCES.md)和各篇 manifest。articles 的数值数组、research/world 的彼得斯堡地形／工业轮廓及照片来源目录保留这些数据条件；研究文字与非软件素材权利不由 MIT 统授。独立示意／数据图为 CC BY 4.0，EOX 2024 纹理衍生图为 CC BY-NC-SA 4.0，且保留底层数据义务。

本仓不分发地区实拍副本、候选图像、原始大数据、EOX 2024 纹理或文章最终配图。文章及其素材具有独立的逐文件许可，不受本版 MIT 覆盖。JAXA 旧 terms 页面当前跳转维护页，本次以 JAXA 现行研究数据条款及官方 DOI 适用声明复核；原版本身份仍按锁定字节记录，不冒称最新版数据。
