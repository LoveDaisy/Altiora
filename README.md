# Altiora · 寻找高山

一座山看起来有多高？固定相机填一条峡谷，或沿山梁挪动眼位，观察距离、高差与遮挡怎样进入画面。保留真实表面模型、假想改动和读数之间的区别；雪色、光照和雾只是示意。

实验入口：

| 实验 | 发布地址 | 亲手试什么 |
| --- | --- | --- |
| 梅里 | https://altiora.wonderloom.space/ | 整体填谷、按住原貌、还原、局部挖填、山脊两翼、剖面选点 |
| 贡嘎 | https://altiora.wonderloom.space/gongga.html | 31 眼位；+175 → +200；共同视场与中心放大 |
| 南迦巴瓦 | https://altiora.wonderloom.space/namcha.html | 拖动 13 个非等距眼位；S05 / S06；抬眼假想对照 |
| 南迦巴瓦六眼位 | https://altiora.wonderloom.space/namcha.html?mode=eyes | 分带／累计曲线、地图、北移与近峰裁剪反例 |
| 方法 | https://altiora.wonderloom.space/method.html | 模型条件、文章差异、回到具体实验 |

[系列导读](https://wonderloom.space/writing/mountains/) · [第一篇](https://wonderloom.space/writing/articles/mountains-1/) · [第二篇](https://wonderloom.space/writing/articles/mountains-2/) · [第三篇](https://wonderloom.space/writing/articles/mountains-3/) · [第四篇](https://wonderloom.space/writing/articles/mountains-4/) · [项目介绍](https://wonderloom.space/projects/altiora/)。页头“文章”可回到相关章节；[文章与实验的条件核对](docs/article-integration.md)解释两者的口径差异。

四篇资料：[一：寻找高山](articles/01-finding-high-mountains/README.md) · [二：从深谷到山墙](articles/02-invisible-valley-to-mountain-wall/README.md) · [三：聚落眼位](articles/03-looking-up-from-human-settlements/README.md) · [四：尺度与镜头](articles/04-scale-and-lens/README.md)。[Python 计算与离线重建](altiora/README.md)提供统一入口。

需要 Node.js 22.12+、Python 3.11+（四篇研究推荐 3.13）。现代浏览器需 Canvas 2D、DecompressionStream；梅里需 WebGL 2，南迦需安全上下文 Web Crypto。使用 HTTPS 或本机回环地址，不能双击 HTML。首次安装需联网；交互随后只读本地派生数据，无地图、字体、照片在线依赖。

```sh
npm ci
npm run dev
# 打开终端给出的回环地址
npm test
python3 -B research/replay.py
npm run build
npm run preview
```

构建位于 `dist/`，可放在域名根路径的普通静态服务器或 GitHub Pages。PR 只验证；main 检查通过后部署同一份带哈希清单的构建，不在部署阶段重建。Pages、域名与文章锚点的配置见 [部署与复核](docs/publishing.md)。

```sh
# 安装本机 Chrome/Chromium；非标准位置通过 CHROME 指定
npm run verify-static -- --out /absolute/external/evidence
```

可单跑本次读者路径：`npm run verify-reader -- --out /absolute/external/evidence`（需先构建）。

此命令针对普通静态托管（无 Vite 插件）运行桌面、手机触控与 gzip 回归，输出 JSON 和截图。更多数值、原始输入重建入口见 [研究指南](research/README.md)；[验证范围](docs/validation.md)列出可重复执行的门禁与边界。

**读数的边界：** 梅里 6636 m 是模型峰顶，标称 6740 m 未被补造；贡嘎 7508.9 m 是假设点，DSM 高点约 7437.52 m；南迦约 7354.9 m 是 ASTER 填补区表面代理，未闭合到标称 7782 m 真峰。1 m 射线或细滑杆不增加约 30–60 m DSM 的精度。各站投影不同，只在同站画幅内比较，不提供现场可达性或“更壮观”的心理结论。

自有软件按 [MIT](LICENSE) 发布；地形、掩膜、派生数据、科学图像和外部组件各有例外，见 [逐类来源与许可](THIRD_PARTY_NOTICES.md)。本构建不含文章正文、地区照片展、原始大栅格或私有历史。文章计算引擎见 [altiora/README.md](altiora/README.md)，静态实验运行不需要 Python。
