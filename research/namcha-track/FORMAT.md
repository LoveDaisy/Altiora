# 南迦巴瓦有限眼位数据接入

本页说明数据格式与复核入口。先读 [结论与条件](README.md)。正常运行只需现有 `/namcha/` 的 A/B 两帧、本目录的派生帧和 `/namcha-track/track.json`，不需要原始 TIFF、Python、远端或网络地形服务。

```js
import {decode, color, pick, angleY} from '../namcha/model.js';
import {loadSurface} from '../../public/namcha-track/load.mjs';
const track = await (await fetch('/namcha-track/track.json')).json();
const station = track.stations[6];
const surface = await loadSurface(station, decode);
```

`load.mjs` 也可从静态 URL 作为模块加载。它每次只取所选站的一份 gzip，先对压缩字节做 SHA256 和长度校验，再用 `DecompressionStream('gzip')` 解压，最后调用现有唯一的 `decode`；不复制原来的颜色、拾取或地理投影实现。已有 `color` 可直接解释高程／光照／距离。用站点 ID 缓存解码结果；快速拖动时用递增请求序号丢弃迟到结果，或传 `{signal}` 中止请求，完成后再以当前 ID 核对。A/B 引用 `/namcha/max_line.bin.gz` 和 `/namcha/max_stencil.bin.gz`，不重复分发。

`track.stations` 是按 A→B 排序的13个非等距眼位。拖杆单位用 `distance_from_A_m`，按实际米数选择最近站，显示其实际站距；不要把数组序号当等距，也不要把两帧的颜色、深度或坐标变形成未经计算的新站。当前交付没有连续站位和连续临界值。`controls` 独立存放 A 原地升至 B 绝对眼高的假想对照，不纳入13站路径。

| 字段 | 含义 |
|---|---|
| `id`, `fraction`, `lon`, `lat` | 固定站点身份；fraction 是旧有限探针的球面线段比例 |
| `distance_from_A_m`, `heading_change_from_A_deg` | A起算站距与瞄准方位变化 |
| `ground_m`, `eye_m`, `eye_absolute_m`, `kind` | 原生DSM地面、相对眼高、绝对眼高、真实模型／假想对照类型 |
| `azimuth_deg`, `target_distance_m`, `target_angle_deg` | 瞄准同一个 `track.target` 表面代理端点，真北顺时针；不是确认的7782米主峰 |
| `relative10` | 各自朝向右10°的细化天际线估计及其控制地理点；不是该列所有像素的深度 |
| `first_hits["9"]`, `first_hits["10"]` | 同方位、指定绝对仰角的首次命中；null 表示有限采样没找到命中 |
| `surface` | URL、压缩字节数、SHA256、是否复用；NMC1，1201列、48°仰角覆盖 |
| `points[name]` | **同一地理点**在本站的投影、相对角、距离、通视；坐标／高程权威在 `track.targets` |
| `points[name].los` | 含末段有限通视检查、全线最小径向净空及位置、内缩30米诊断、末米最小净空、复算见证点 |
| `source_support`, `target_source_support` | 原始2×2 DSM及FLM／EDM支持像元、插值权重；类别含义沿用前轮记录 |

投影仍为等角圆柱：水平相对角 −30…+30°，仰角 −12…36°，1201列、0.05°列距，竖直量化0.012°。`column_float=(relative_deg+30)/0.05`。全缓冲位置为 `normalized_x` 与 `normalized_y_from_36_deg`；裁剪画布后应重新投影，不可直接把全缓冲的 y 当裁剪后的 y。现有页面以仰角15°居中，横纵每度同尺度：宽 W 高 H 下，`x=W*(relative_deg+30)/60`，`y=H/2-(elevation_deg-15)*W/60`。绘制离散样点时，像素中心的列区间与整幅铺满略有不同（见同视场图的半像素边界）；精确浮标用角度计算，不依赖圆整的代表样点。

拾取层 `pick` 返回区间上沿代表样点的圆整距离／高程，**不是精确点击交点**。这些值不能覆盖 `points[name].los`，更不能把任意点击吸附并改名为两个固定点。固定点浮标即使被挡也只是方向投影：必须随 `los.visible` 明示遮挡，不能把浮标画出来当成该表面可见的证据。`in_buffer` 只判断全缓冲范围，不判断可见，也不判断当前画布裁剪。

`independent.json` 的28组检查属于复核层，可按需另载；`run.json`、research中的输入锁、产物锁和证据属于来源／复现层，不必在首屏加载。`source_lock.repository_path` 是仓内路径，不是承诺可访问的静态URL。需要运行时展示来源时可读取 `source_support` 并链接方法说明，不必向最终用户暴露内部日志。

只能声称这套锁定DSM与规定眼高下的有限站点结果。图像、点击层、精算、实际地形／植被／大气四层保持区别；没有道路、行走、安全、站立条件或可达承诺。
