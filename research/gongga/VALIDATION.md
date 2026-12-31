# 贡嘎验证与范围

保留结果来自约30 m DSM 的有限候选搜索与独立 ECEF 复核；数值条件见 [METHOD](METHOD.md) 与 [results.json](results.json)。这不是现场站位认证。

源 URL、字节数与 SHA256 由 `identity.py` 在下载和读取入口分别核对；不匹配即拒绝，不把重新算出的哈希当期望值。标准库身份负例为 `python3 scripts/gongga/check_identity.py`。来源 DSM 的实测大栅格改动负例需要外部锁定缓存，可运行 `scripts/gongga/probe_real_identity.py --help`；本版未重新下载原始瓦片。

当前生产静态交互复核入口与覆盖范围见 [交互说明](../../docs/gongga/README.md) 和 [发布验证](../../docs/validation.md)。原始重建来源指纹保留在 run.json；它不是当前版本重新执行的证明。
