# 梅里验证入口

`independent-geometry.json` 是保留的独立 WGS84 ECEF / ENU / 针孔基准值，当前测试重新计算球形模型并按声明容差核对。它不是新一次原始 DEM 测量。

```sh
python3 scripts/independent_geometry.py
node scripts/verify_geometry.mjs
node scripts/verify_browser.mjs --static --out /absolute/external/meili
node scripts/verify_local_cases.mjs --static --out /absolute/external/local
node scripts/verify_wall_cases.mjs --static --out /absolute/external/wall
```

先运行 `npm ci && npm run build`，设置 CHROME 或安装标准位置的 Chrome/Chromium。输出放外部目录。[当前验证记录](../validation.md)与[隐藏谷地](../../research/hidden-valley/README.md)区分科学证据和浏览器交互复测。
