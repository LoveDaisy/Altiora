# 贡嘎交互与重建

31 个眼位由原生约 30 m GLO-30 表面双线性取样，以 WGS84 测地线与折射 k=0.13 的有效半径计算。每站地面 +2 m，东西偏移 −300…+450 m、步长 25 m。共同视场 8°×4°、中心放大 2°×2°。点表面读数和最大仰角控制坡是不同对象。

7508.9 m 为假设点；DSM 最高样本约 7437.52 m，未拔高地形。[方法](../../research/gongga/METHOD.md)、[来源](../../research/gongga/SOURCES.md)和[数值结果](../../research/gongga/results.json)可复查。文章 +175/+185 m 不等于交互 +175/+200 m。

```sh
npm run build
node scripts/gongga/verify_browser.mjs --static --out /absolute/external/gongga
# 原始重建需 Python 科学依赖与外部锁定瓦片缓存
python3 scripts/gongga/build_scene.py --help
```

构建脚本的 `--cache`、`--out` 详见 `--help`。输入锁为 research/gongga/data-manifest.json，逐站资产锁为 public/gongga/scene.json。[许可声明](../../public/gongga/NOTICE.txt)随场景发布。[当前验证](../validation.md)。
