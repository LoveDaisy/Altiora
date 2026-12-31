# 南迦巴瓦的两种交互

默认 13 个非等距眼位；`?mode=eyes` 打开六眼位、分带／累计、地图与反例。表面代理 7354.8857 m 未认证真峰。球半径 6371008.8 m，无折射。模型与图像的稠密采样不提高原生约 30 m DSM 的精度。

[端点与来源边界](../../research/namcha/ENDPOINTS.md)、[前沿搜索](../../research/namcha/README.md)、[视差](../../research/namcha-parallax/README.md)、[13 站和单独抬眼](../../research/namcha-track/README.md)分别提供条件、输入锁、图和复算。

```sh
npm run build
node scripts/namcha/verify_browser.mjs --static --out /absolute/external/eyes
node scripts/namcha/verify_parallax.mjs --static --out /absolute/external/parallax
node scripts/namcha/derive_raw_identities.mjs --check
python3 scripts/namcha/build_scene.py --help
```

压缩对象须先验 SHA256 再解压。六眼位同时接受经已锁定原始身份核对的 HTTP 透明解码结果；13 站加载要求原始 gzip 字节，错误转码会显式拒绝。普通静态服务不要把 `.gz` 对象错误标成非匹配的 Content-Encoding。路径与验证见 [发布说明](../publishing.md)。[许可声明](../../public/namcha/NOTICE.txt)随场景发布。
