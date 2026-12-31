# 构建、验证与发布

静态站点部署在域名根路径。主站路径与显式章节 ID 见 [文章与实验](article-integration.md)。本页说明部署方法，不记录线上服务状态。

Node 22.12+、Python 3.11+（四篇研究推荐 3.13），首次 `npm ci` 安装依赖。`npm test`、`python3 -B research/replay.py`、`npm run build` 完成后，`npm run verify-static -- --out /absolute/external/evidence` 串行执行普通静态构建的桌面／手机触控回归。需要 Chrome/Chromium；通过 `CHROME` 指向可执行文件。可用 `npx playwright-core install chromium` 安装，再以 `node --input-type=module -e "import {chromium} from 'playwright-core'; console.log(chromium.executablePath())"` 查路径。

本地 `npm run preview` 便于看图；验收用 `--static` 的纯 HTTP 服务，仅按文件发送 `dist/`，不导入 Vite 配置或运行 gzip 插件。`.gz` 是下载对象，不是让服务器另行解压的页面：HTTP 字节应与压缩文件 SHA256 一致，无 Content-Encoding 时由浏览器 `DecompressionStream('gzip')` 解压。贡嘎的 `.bin` 本身也是 gzip；六眼位能核对已有原始别名的透明解码结果，13 站严格要求原始 gzip 字节。反向代理若改变编码，须重新跑此门禁，不能静默关闭完整性检查。

`dist/site-manifest.json` 为构建中除清单本身外的全部文件逐一记录 SHA256；MIT 与 Three.js 全文、数据例外一同发布。静态构建不请求外部研究资料或 Python 包；CI 另用锁定依赖验证本仓四篇研究。当前 HTML 和资源按域名根路径部署；GitHub 项目子路径不在本版路由契约内。

工作流 `.github/workflows/pages.yml`：PR 只安装、检查、构建、纯静态浏览器验证并上传证据；main 的 push／手动运行也先走同一验证，然后密封源码 SHA、站点清单 SHA 和验证结果。部署 job 只下载同一份制品、复核每个文件哈希，然后交给 Pages，绝不重建。失败阻止部署。Pages 与 DNS 需在托管服务中配置。

在 GitHub Pages 选择 Actions，配置 `altiora.wonderloom.space`，检查 HTTPS/安全上下文；验收 `/`、`gongga.html`、`namcha.html`、`?mode=eyes`、`method.html`，原始 gzip 字节与 SHA，手机真实拖动和按住原貌，再联调主站显式章节 ID。CI 的手机为 Chromium 触控模拟，不代表 iOS Safari 或真实硬件通过。
