# 四篇《寻找高山》的计算与研究入口

这里提供四篇文章实际使用的计算、精选证据与重建程序。正文、最终配图及照片副本位于主站文章，本目录不保存它们。研究数据可以从本仓独立读取，不需要旧研究仓、个人笔记或其他工作树。

| 研究 | 阅读入口 | 主要内容 |
| --- | --- | --- |
| 一：寻找高山 | [研究说明](../articles/01-finding-high-mountains/README.md) | 凸起度、标称峰高与表面峰、距离—高差包络、视场截断 |
| 二：从深谷到山墙 | [研究说明](../articles/02-invisible-valley-to-mountain-wall/README.md) | 18 个眼位、仰角、山墙、隐藏谷地与可见坡面反例 |
| 三：聚落眼位 | [研究说明](../articles/03-looking-up-from-human-settlements/README.md) | 11,853 个聚落初筛、89 个精算点、105 个同扇区眼位 |
| 四：尺度与镜头 | [研究说明](../articles/04-scale-and-lens/README.md) | 机位与焦距、彼得斯堡代理剖面、画幅与视场假设 |

## 安装、核验与短重建

需要 Python 3.11+、[uv](https://docs.astral.sh/uv/)。推荐使用 Python 3.13。依赖锁在 [uv.lock](uv.lock)，包清单在 [pyproject.toml](pyproject.toml)。没有 GDAL 编译依赖。以下命令从仓库根目录执行，所有环境和输出进入新建外部目录：

```sh
RUN="$(mktemp -d)"
export UV_PROJECT_ENVIRONMENT="$RUN/venv"
export MPLCONFIGDIR="$RUN/mpl"
export TMPDIR="$RUN"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMBA_NUM_THREADS=4
uv sync --project altiora --locked --python 3.13
uv run --project altiora --locked python -m altiora.research
uv run --project altiora --locked python -m unittest discover -s altiora/tests -v
uv run --project altiora --locked python -m altiora.research --rebuild "$RUN/figures"
```

首次安装需联网；后三条无需 DEM、照片、卫星图或任何已有缓存。最后一条重建 **11 张 300 DPI 代表图**：第一篇 2 张凸起度图，第二篇 4 张数据图，第三篇 2 张上下角域图，第四篇全部 3 张图。`$RUN/figures/verification.json` 记录本次图件尺寸与哈希；第四篇另有离线 `preview.html` 和数值／许可清单。输出目录必须尚不存在。字体可设 `ALTIORA_FONT=/absolute/font.otf`；Linux 推荐安装 Noto Sans CJK SC。不同字体和 Matplotlib 版本会改变 PNG 字节，不改变数值输入。没有可用中文字体时可能缺字，应先解决字体再采用成图。

[验证说明](VERIFICATION.md)列出实际执行范围、原始结果读取方式与排除项。`research` 检查公开 JSON 身份、代数恒等式、角域积分和独立光学算式，不把一次“通过”解释成现场可见性、连续全域证明或审美认证。

## 数据入口与文章接入

原文引用的 `articles/<篇名>/README.md`、`assets/*.json` 保持原相对路径。每篇的公开 `manifest.json` 仅索引保留的研究数据及实际采用照片的外部来源；其中照片名是来源身份，**不是本仓图像链接**。旧出版清单和公开研究清单使用不同 schema，完整出版校验器应对新生成的外部素材包运行，不能拿公开研究目录冒充成套配图。

GitHub 网页可能不展示大 JSON。每篇说明提供 `raw.githubusercontent.com/LoveDaisy/Altiora/main/` 的同路径读取链接，manifest 的 `data_files[].read_url` 也给出入口。本地可直接用 `json.load`，不需 Git LFS、解压或私有下载地址。

阅读入口：

- 仓库：[LoveDaisy/Altiora 的 main](https://github.com/LoveDaisy/Altiora/tree/main)。README 保持原相对路径；大 JSON 使用上述 raw 域名。
- [系列导读](https://wonderloom.space/writing/mountains/)、[一](https://wonderloom.space/writing/articles/mountains-1/)、[二](https://wonderloom.space/writing/articles/mountains-2/)、[三](https://wonderloom.space/writing/articles/mountains-3/)、[四](https://wonderloom.space/writing/articles/mountains-4/)、[项目介绍](https://wonderloom.space/projects/altiora/)。
- [梅里交互](https://altiora.wonderloom.space/)、[贡嘎](https://altiora.wonderloom.space/gongga.html)、[南迦巴瓦](https://altiora.wonderloom.space/namcha.html)、[六机位](https://altiora.wonderloom.space/namcha.html?mode=eyes)、[方法](https://altiora.wonderloom.space/method.html)。本站交互与文章计算有不同版本及峰顶定义，不能互换读数。

[文章资料与配图索引](../articles/reference-map.json)列出研究文件和主站图片的去向。主站图片地址与本仓研究路径分别列明；本 Python 短验证无需文章正文或照片。

## 大规模重算与输入边界

下列命令是按需的大范围联网重算，未在本次短验证中执行。先配置任务独占的外部缓存；初次会下载大量 DEM／影像。线程数按算力预算设定，本机用 4。不要将输入或输出提交到仓库。

```sh
export ALTIORA_DEM_CACHE="$RUN/dem"
export ALTIORA_IMAGERY_CACHE="$RUN/imagery"
export ALTIORA_CACHE="$RUN/scan"
export ALTIORA_PHOTO_CACHE="$RUN/photos"
uv run --project altiora --locked altiora article1 --threads 4 --out-dir "$RUN/article1"
uv run --project altiora --locked python -m altiora.article1_photos --out-dir "$RUN/article1"
uv run --project altiora --locked python -m altiora.article1_check "$RUN/article1"
uv run --project altiora --locked altiora article2 --threads 4 --out-dir "$RUN/article2"
uv run --project altiora --locked python -m altiora.article2_check "$RUN/article2"
uv run --project altiora --locked altiora article3 --threads 4 --count 90 --out-dir "$RUN/article3"
uv run --project altiora --locked python -m altiora.article3_check "$RUN/article3"
```

前三篇默认 `enhanced` 在近景约 10 m 工作格网上作侵蚀锐化；`--mode faithful` 使用原生 DSM。锐化和加密不是新的测量精度。前三篇通常用球半径 6371 km、折射 k=0.13，第四篇彼得斯堡则用 6371008.8 m 且无折射；必须按数据条件分别读。

第一篇的完整包络未作为额外大数组分发，可从公开 DEM 按 `article1.py` 参数重算；manifest 保存计算眼位与图件参数。第二篇 DEM 身份锁在 `data/article2_dem_sources.json`，34 张实际使用瓦片若不匹配会拒绝；第三篇 JSON 保存逐瓦片 URL、SHA256、公开覆盖缺口和 GeoNames 输入哈希。GeoNames 每日更新，历史 zip 未随仓分发，不能保证重新下载得到同一历史目录；如哈希不同，属于新输入计算，不能宣称逐字节重现本批结果。短重建直接读取保留数组，所以不受这个变化影响。

GLO-30 部分陆地未公开，缺瓦片须保留缺口，不能当海平面。海洋填零仅按源目录的海洋条件使用。DSM 包含地物，但没有针对拍摄日期逐项调查树木、房屋、天气、道路或站位可达性。有限步长和扇区会漏过狭窄山尖，端点排除区也不受通视结论担保。科学条件以各篇说明和 JSON 为准。

第四篇三图可单独运行 `altiora article4 --out-dir "$RUN/article4"`；可选照片及全新地形复算见[第四篇说明](../articles/04-scale-and-lens/README.md)。运行时仅依赖本仓已交付文件和明确列出的公共输入，不需要任何旧仓路径。

## 许可范围

[来源与许可清单](SOURCES.md)是复用入口。本项目自有 Python 源码及相应软件说明统一适用根 [MIT](../LICENSE)。研究文字、数据、照片、第三方素材与衍生图像按各自条款处理；软件许可不扩展到这些材料。

原稿明确授权的 Altiora 独立示意／数据图沿用 CC BY 4.0；底层 Copernicus DEM 条款仍适用。EOX 2024 纹理衍生图为 CC BY-NC-SA 4.0，不能以纯数值图的 CC BY 许可覆盖它。GeoNames 为 CC BY 4.0，OSM 为 ODbL 1.0，Natural Earth 为公共领域。实拍分别按来源页的逐文件许可，不重新授予，不暗示来源作者背书。第三方 Python 包未 vendoring，按其各自发行包许可安装。
