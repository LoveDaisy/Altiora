"""Publication-grade matplotlib visualization module (NYT / Economist / NatGeo editorial style)."""

from __future__ import annotations

import math
import os
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
import matplotlib.patheffects as pe
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import Rectangle
import numpy as np
from scipy.ndimage import gaussian_filter

from altiora.render3d import RenderResult, project_point_to_pixel
from altiora.viewshed import SummitViewshedResult, ViewpointAssessment, sample_scatter_points


# Editorial warm-paper palette
PAPER_BG = "#FAF8F3"
PLOT_BG = "#FAF8F3"
INK_PRIMARY = "#1E2226"
INK_SECONDARY = "#525860"
INK_MUTED = "#7D858E"
GRID_COLOR = "#E5E0D5"
SPINE_COLOR = "#C8C2B6"
ACCENT_RED = "#B83A2D"


def _select_zh_font() -> str:
    """Pick the cleanest installed Simplified Chinese sans-serif font on macOS/Linux."""
    if font_path := os.environ.get("ALTIORA_FONT"):
        fm.fontManager.addfont(font_path)
        return fm.FontProperties(fname=font_path).get_name()
    preferred = [
        "Hiragino Sans GB",
        "PingFang SC",
        "Heiti SC",
        "Noto Sans CJK SC",
        "Source Han Sans SC",
        "STHeiti",
        "Arial Unicode MS",
    ]
    available = {f.name for f in fm.fontManager.ttflist}
    for name in preferred:
        if name in available:
            return name
    return "DejaVu Sans"


def apply_editorial_style() -> str:
    """Configure matplotlib rcParams for crisp, restrained magazine-grade figures."""
    zh_font = _select_zh_font()
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": [zh_font, "Helvetica Neue", "Arial", "DejaVu Sans"],
        "axes.unicode_minus": False,
        "figure.facecolor": PAPER_BG,
        "axes.facecolor": PLOT_BG,
        "axes.edgecolor": SPINE_COLOR,
        "axes.linewidth": 0.85,
        "axes.labelcolor": INK_PRIMARY,
        "axes.labelsize": 11,
        "axes.titlesize": 15,
        "xtick.color": INK_SECONDARY,
        "ytick.color": INK_SECONDARY,
        "xtick.labelsize": 9.8,
        "ytick.labelsize": 9.8,
        "grid.color": GRID_COLOR,
        "grid.linewidth": 0.7,
        "grid.alpha": 0.9,
        "savefig.facecolor": PAPER_BG,
        "savefig.edgecolor": "none",
        "savefig.dpi": 300,
    })
    return zh_font


def _style_axes(ax: plt.Axes) -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color(SPINE_COLOR)
    ax.spines["bottom"].set_color(SPINE_COLOR)
    ax.tick_params(direction="out", length=4, width=0.8, color=SPINE_COLOR)
    ax.grid(True, which="major", color=GRID_COLOR, linewidth=0.75, zorder=0)
    ax.set_axisbelow(True)


def _add_header_and_footer(
    fig: plt.Figure,
    title: str,
    subtitle: str,
    footnote: str,
    left: float = 0.08,
    top_title: float = 0.948,
    top_sub: float = 0.898,
) -> None:
    fig.text(
        left,
        top_title,
        title,
        fontsize=16.5,
        fontweight="bold",
        color=INK_PRIMARY,
        ha="left",
        va="top",
    )
    fig.text(
        left,
        top_sub,
        subtitle,
        fontsize=10.4,
        color=INK_SECONDARY,
        ha="left",
        va="top",
    )
    fig.text(
        left,
        0.022,
        footnote,
        fontsize=8.2,
        color=INK_MUTED,
        ha="left",
        va="bottom",
    )


def _halo(lw: float = 2.8, color: str = PAPER_BG) -> list:
    return [pe.withStroke(linewidth=lw, foreground=color)]


def plot_peaks_envelope(
    results: dict[str, SummitViewshedResult],
    gongga_point: ViewpointAssessment | None,
    out_path: Path,
) -> None:
    """Sample A: Multi-peak distance-relief lower envelope comparison chart."""
    apply_editorial_style()

    fig = plt.figure(figsize=(11.6, 7.4))
    ax = fig.add_axes([0.105, 0.125, 0.855, 0.715])
    _style_axes(ax)

    x_max = 80.0
    y_max = 8850.0
    ax.set_xlim(0.0, x_max)
    ax.set_ylim(y_max, 0.0)  # 0 at top, downward relief

    # Faint iso-elevation angle rays (5, 10, 15, 20, 30 deg) — foreshadowing Article 2
    x_ray = np.linspace(0.5, x_max, 300)
    ray_angles = [5, 10, 15, 20, 30]
    for ang in ray_angles:
        y_ray = x_ray * 1000.0 * math.tan(math.radians(ang))
        mask = y_ray <= y_max
        ax.plot(
            x_ray[mask],
            y_ray[mask],
            color="#D2CBBF",
            linestyle="--",
            linewidth=0.85,
            alpha=0.85,
            zorder=1,
        )
        if ang == 5:
            ax.text(
                28.5, 2400, "5° 等仰角参考线",
                fontsize=8.3, color="#9C9589", ha="left", va="bottom",
                rotation=-16, path_effects=_halo(2.0), zorder=2,
            )
        elif ang == 10:
            ax.text(49.0, 8680, "10°", fontsize=8.2, color="#9C9589", ha="center", va="bottom", path_effects=_halo(2.0), zorder=2)
        elif ang == 15:
            ax.text(29.0, 8400, "15°", fontsize=8.2, color="#9C9589", ha="center", va="bottom", path_effects=_halo(2.0), zorder=2)
        elif ang == 20:
            ax.text(23.7, 8790, "20°", fontsize=8.2, color="#9C9589", ha="center", va="bottom", path_effects=_halo(2.0), zorder=2)
        elif ang == 30:
            ax.text(15.2, 8790, "30°", fontsize=8.2, color="#9C9589", ha="center", va="bottom", path_effects=_halo(2.0), zorder=2)

    # Excluded 500 m summit zone shading
    ax.axvspan(0.0, 0.5, color="#D97B66", alpha=0.18, zorder=1)
    ax.scatter([0.0], [0.0], marker="x", s=44, linewidths=1.8, color=ACCENT_RED, zorder=8, clip_on=False)

    # Plot curves with layered visual hierarchy
    order = ["gyala_peri", "namcha_barwa", "rakaposhi", "nanga_parbat", "kangchenjunga"]
    lw_map = {
        "kangchenjunga": 2.35,
        "nanga_parbat": 2.2,
        "rakaposhi": 2.2,
        "namcha_barwa": 1.85,
        "gyala_peri": 1.75,
    }
    alpha_map = {
        "kangchenjunga": 0.96,
        "nanga_parbat": 0.95,
        "rakaposhi": 0.95,
        "namcha_barwa": 0.88,
        "gyala_peri": 0.86,
    }

    for key in order:
        if key not in results:
            continue
        res = results[key]
        valid = np.isfinite(res.max_relief_m)
        ax.plot(
            res.r_bins_km[valid],
            res.max_relief_m[valid],
            color=res.peak.color,
            linewidth=lw_map[key],
            alpha=alpha_map[key],
            solid_capstyle="round",
            solid_joinstyle="round",
            zorder=4 if key in ("kangchenjunga", "nanga_parbat", "rakaposhi") else 3,
        )

    # Direct inline labels + story callouts (zero overlaps, inside frame)
    # 1. Rakaposhi: 10-20 km leader -> bottom-left clear space
    r_rak = results["rakaposhi"]
    y_rak_14 = float(np.interp(14.0, r_rak.r_bins_km, r_rak.max_relief_m))
    ax.annotate(
        "拉卡波希峰\n10-20 km 领跑（约 6000 m）",
        xy=(14.0, y_rak_14),
        xytext=(3.0, 7250),
        fontsize=9.2,
        fontweight="bold",
        color=r_rak.peak.color,
        ha="left",
        va="top",
        path_effects=_halo(2.8),
        arrowprops=dict(
            arrowstyle="-", color=r_rak.peak.color, lw=1.05, alpha=0.8,
            connectionstyle="arc3,rad=0.14",
        ),
        zorder=7,
    )

    # 2. Nanga Parbat: sharp drop at ~25 km -> bottom-middle-left
    r_np = results["nanga_parbat"]
    y_np_27 = float(np.interp(27.0, r_np.r_bins_km, r_np.max_relief_m))
    ax.annotate(
        "南迦帕尔巴特峰\n25 km 跃入印度河谷，落差近 7000 m",
        xy=(27.0, y_np_27),
        xytext=(24.8, 7690),
        fontsize=9.1,
        fontweight="bold",
        color=r_np.peak.color,
        ha="left",
        va="top",
        path_effects=_halo(2.8),
        arrowprops=dict(
            arrowstyle="-", color=r_np.peak.color, lw=1.05, alpha=0.8,
            connectionstyle="arc3,rad=-0.12",
        ),
        zorder=7,
    )

    # 3. Kangchenjunga: 30+ km dominance -> bottom-right clean space below gold line
    r_kan = results["kangchenjunga"]
    y_kan_66 = float(np.interp(66.0, r_kan.r_bins_km, r_kan.max_relief_m))
    ax.annotate(
        "干城章嘉峰 · 30 km 外独领风骚，大吉岭方向直逼 8000 m",
        xy=(66.0, y_kan_66),
        xytext=(79.0, 8620),
        fontsize=9.2,
        fontweight="bold",
        color="#A16A10",
        ha="right",
        va="bottom",
        path_effects=_halo(2.8),
        arrowprops=dict(
            arrowstyle="-", color="#A16A10", lw=1.05, alpha=0.8,
            connectionstyle="arc3,rad=0.10",
        ),
        zorder=7,
    )

    # 4. Namcha Barwa: clear whitespace above purple curve around 22 km
    r_nb = results["namcha_barwa"]
    y_nb_22 = float(np.interp(22.0, r_nb.r_bins_km, r_nb.max_relief_m))
    ax.annotate(
        "南迦巴瓦峰（7782 m）",
        xy=(22.0, y_nb_22),
        xytext=(22.0, 3950),
        fontsize=9.1,
        fontweight="bold",
        color=r_nb.peak.color,
        ha="center",
        va="bottom",
        path_effects=_halo(2.8),
        arrowprops=dict(arrowstyle="-", color=r_nb.peak.color, lw=1.0, alpha=0.75),
        zorder=7,
    )

    if "gyala_peri" in results:
        # 5. Gyala Peri: clear whitespace above green curve around 48 km
        r_gp = results["gyala_peri"]
        y_gp_46 = float(np.interp(46.0, r_gp.r_bins_km, r_gp.max_relief_m))
        ax.annotate(
            "加拉白垒峰（7294 m）",
            xy=(46.0, y_gp_46),
            xytext=(43.5, 3450),
            fontsize=9.1,
            fontweight="bold",
            color=r_gp.peak.color,
            ha="center",
            va="bottom",
            path_effects=_halo(2.8),
            arrowprops=dict(arrowstyle="-", color=r_gp.peak.color, lw=1.0, alpha=0.75),
            zorder=7,
        )

    if gongga_point is not None:
        # 6. Gongga Dadu River counter-example point (prominent box fully inside frame)
        gx = gongga_point.distance_km
        gy = gongga_point.relief_m
        ax.scatter(
            [gx], [gy],
            s=98,
            facecolor=PAPER_BG,
            edgecolor=ACCENT_RED,
            linewidths=2.2,
            zorder=9,
        )
        ax.scatter(
            [gx], [gy],
            s=26,
            facecolor=ACCENT_RED,
            edgecolor="none",
            zorder=10,
        )
        ax.annotate(
            f"反例：大渡河山梁看贡嘎\n{gx:.1f} km · 高差 {gy:.0f} m\n前景之上仅露约 {gongga_point.angular_clearance_deg * 60:.0f} 角分小尖",
            xy=(gx, gy),
            xytext=(60.5, 3550),
            fontsize=8.9,
            fontweight="bold",
            color=ACCENT_RED,
            ha="left",
            va="bottom",
            bbox=dict(
                boxstyle="round,pad=0.42",
                facecolor="#FDF3F1",
                edgecolor="#DFB1A9",
                linewidth=0.95,
            ),
            arrowprops=dict(
                arrowstyle="->", color=ACCENT_RED, lw=1.25,
                connectionstyle="arc3,rad=0.14",
            ),
            zorder=10,
        )

    ax.set_xlabel("与顶峰的水平距离（km）", labelpad=8)
    ax.set_ylabel("可直视相对高差（m）", labelpad=8)
    ax.set_xticks(np.arange(0, 81, 10))
    ax.set_yticks(np.arange(0, 8500, 1000))
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{int(v):,}" if v > 0 else "0 (顶峰)"))

    _add_header_and_footer(
        fig,
        title=f"{'五' if len(results) == 5 else '四'}座名山的可直视「距离—高差」包络线：各擅胜场的分段王者",
        subtitle="纵轴以顶峰为 0 向下展开，曲线越低表示可直视落差越大；拉卡波希、南迦帕尔巴特与干城章嘉分段领跑",
        footnote=(
            "数据源：Copernicus DEM GLO-30（30 m） · 口径：球面地球 R=6371 km + 标准折射 k=0.13，排除峰顶周 500 m，峰顶取权威标称海拔"
        ),
        left=0.105,
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=300)
    plt.close(fig)


def plot_namcha_scatter(
    res: SummitViewshedResult,
    suosong: ViewpointAssessment,
    cliff: ViewpointAssessment,
    out_path: Path,
) -> None:
    """Sample B: Namcha Barwa visible scatter density + lower envelope + human contrast."""
    apply_editorial_style()

    fig = plt.figure(figsize=(11.0, 7.2))
    ax = fig.add_axes([0.105, 0.125, 0.85, 0.715])
    _style_axes(ax)

    x_max = 50.0
    y_max = 7100.0
    ax.set_xlim(0.0, x_max)
    ax.set_ylim(y_max, 0.0)

    # 2D density background (soft alpine slate-teal wash) + delicate subsampled points
    d_km, relief_m = sample_scatter_points(res, r_max_km=x_max, max_points=55_000, seed=42)

    hist, xedges, yedges = np.histogram2d(
        d_km, relief_m, bins=[140, 110], range=[[0.5, x_max], [0.0, y_max]]
    )
    hist_log = np.log1p(hist.T)
    hist_masked = np.ma.masked_where(hist_log <= 0.1, hist_log)

    density_cmap = LinearSegmentedColormap.from_list(
        "alpine_wash",
        ["#FAF8F3", "#DCE7EC", "#9CBCD0", "#5A89A8", "#2E5E7E"],
    )
    ax.pcolormesh(
        xedges,
        yedges,
        hist_masked,
        cmap=density_cmap,
        alpha=0.66,
        shading="auto",
        zorder=1,
    )

    rng = np.random.default_rng(7)
    n_pts = min(14_000, len(d_km))
    idx = rng.choice(len(d_km), size=n_pts, replace=False)
    ax.scatter(
        d_km[idx],
        relief_m[idx],
        s=5.0,
        color="#2B5B7A",
        alpha=0.14,
        edgecolors="none",
        rasterized=True,
        zorder=2,
    )

    # Faint iso-elevation angle references
    x_ray = np.linspace(0.5, x_max, 200)
    for ang in (10, 20, 30):
        y_ray = x_ray * 1000.0 * math.tan(math.radians(ang))
        m = y_ray <= y_max
        ax.plot(x_ray[m], y_ray[m], color="#C8C1B4", ls="--", lw=0.8, alpha=0.8, zorder=2)
        if ang == 10:
            ax.text(39.8, 6950, "10° 仰角", fontsize=8.3, color="#8D8679", ha="left", path_effects=_halo(2.0))
        elif ang == 20:
            ax.text(19.0, 6950, "20°", fontsize=8.3, color="#8D8679", ha="left", path_effects=_halo(2.0))
        else:
            ax.text(12.0, 6950, "30°", fontsize=8.3, color="#8D8679", ha="left", path_effects=_halo(2.0))

    # Excluded 500 m zone
    ax.axvspan(0.0, 0.5, color="#D97B66", alpha=0.22, zorder=3)
    ax.scatter([0.0], [0.0], marker="x", s=45, lw=1.9, color=ACCENT_RED, zorder=8, clip_on=False)

    # Lower envelope curve
    valid = np.isfinite(res.max_relief_m) & (res.r_bins_km <= x_max)
    ax.plot(
        res.r_bins_km[valid],
        res.max_relief_m[valid],
        color=INK_PRIMARY,
        linewidth=2.3,
        solid_capstyle="round",
        zorder=5,
    )

    # Place lower envelope label cleanly in empty space below the curve (clear of green callout)
    env_y24 = float(np.interp(24.0, res.r_bins_km[valid], res.max_relief_m[valid]))
    ax.annotate(
        "下侧包络线\n（各距离可直视最大高差）",
        xy=(24.0, env_y24),
        xytext=(24.8, 6360),
        fontsize=8.7,
        fontweight="bold",
        color=INK_PRIMARY,
        ha="center",
        va="top",
        path_effects=_halo(2.8),
        arrowprops=dict(arrowstyle="-", color=INK_PRIMARY, lw=0.95, alpha=0.75),
        zorder=7,
    )

    # Human contrast callout 1: Suosong Village (easily reachable)
    sx, sy = suosong.distance_km, suosong.relief_m
    ax.scatter([sx], [sy], s=98, facecolor=PAPER_BG, edgecolor="#2F7D57", lw=2.3, zorder=8)
    ax.scatter([sx], [sy], s=28, facecolor="#2F7D57", edgecolor="none", zorder=9)
    ax.annotate(
        f"索松村拍摄点（轻松可达）\n距峰 {sx:.1f} km · 高差 {sy:.0f} m · 仰角 {suosong.summit_elev_angle_deg:.1f}°\n公路直达村落，正面雪墙宽阔",
        xy=(sx, sy),
        xytext=(1.6, 5780),
        fontsize=8.8,
        color="#1E563B",
        ha="left",
        va="top",
        bbox=dict(boxstyle="round,pad=0.40", facecolor="#F1F8F4", edgecolor="#A8D0BA", lw=0.95),
        arrowprops=dict(arrowstyle="->", color="#2F7D57", lw=1.25, connectionstyle="arc3,rad=-0.16"),
        zorder=10,
    )

    # Human contrast callout 2: Yarlung Tsangpo Cliff (inaccessible extreme)
    cx, cy = cliff.distance_km, cliff.relief_m
    ax.scatter([cx], [cy], s=98, facecolor=PAPER_BG, edgecolor=ACCENT_RED, lw=2.3, zorder=8)
    ax.scatter([cx], [cy], s=28, facecolor=ACCENT_RED, edgecolor="none", zorder=9)
    ax.annotate(
        f"雅鲁藏布江东侧悬崖（人迹罕至）\n距峰 {cx:.1f} km · 高差 {cy:.0f} m · 仰角 {cliff.summit_elev_angle_deg:.1f}°\n高出江面约 700 m，悬崖无路可达",
        xy=(cx, cy),
        xytext=(33.8, 5200),
        fontsize=8.9,
        color="#8F281E",
        ha="left",
        va="bottom",
        bbox=dict(boxstyle="round,pad=0.42", facecolor="#FDF3F1", edgecolor="#E1B2AA", lw=0.95),
        arrowprops=dict(arrowstyle="->", color=ACCENT_RED, lw=1.25, connectionstyle="arc3,rad=0.16"),
        zorder=10,
    )

    ax.set_xlabel("与南迦巴瓦主峰的水平距离（km）", labelpad=8)
    ax.set_ylabel("可直视相对高差（m）", labelpad=8)
    ax.set_xticks(np.arange(0, 51, 5))
    ax.set_yticks(np.arange(0, 7100, 1000))
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{int(v):,}" if v > 0 else "0 (顶峰)"))

    _add_header_and_footer(
        fig,
        title="南迦巴瓦峰的通视分布：数字极限在无人悬崖，经典风景在人间村落",
        subtitle="每个蓝灰像素代表峰顶 360° 视线触及的一处地面；所有可直视点皆位于黑色包络线之上",
        footnote=(
            f"数据源：Copernicus DEM GLO-30（30 m） · 南迦巴瓦标称海拔 {res.used_summit_m:.0f} m"
            f"（GLO-30 最高像元 {res.dsm_summit_m:.0f} m） · 球面曲率 R=6371 km，折射 k=0.13"
        ),
        left=0.105,
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=300)
    plt.close(fig)


def _hypsometric_shaded_rgb(
    elev_m: np.ndarray,
    dist_m: np.ndarray,
    shade: np.ndarray,
    el_deg: np.ndarray,
) -> np.ndarray:
    """Compose a relief-shaded, altitude-colored 360-deg panorama with aerial haze & sky gradient."""
    n_el, n_az = elev_m.shape

    stops_h = np.array([500.0, 1600.0, 2800.0, 3900.0, 4900.0, 5900.0, 7200.0], dtype=np.float32)
    stops_c = np.array([
        [0.11, 0.25, 0.17],  # deep subtropical Yarlung gorge green
        [0.21, 0.36, 0.24],  # lush canyon forest
        [0.44, 0.49, 0.33],  # montane valley olive
        [0.67, 0.61, 0.46],  # warm subalpine ridge ochre
        [0.78, 0.72, 0.60],  # high alpine scree / pale tan
        [0.88, 0.89, 0.91],  # glacier / snow shoulder
        [0.97, 0.98, 0.99],  # crisp summit snow
    ], dtype=np.float32)

    valid = np.isfinite(elev_m)
    h_clip = np.clip(np.where(valid, elev_m, 0.0), stops_h[0], stops_h[-1])

    base = np.zeros((n_el, n_az, 3), dtype=np.float32)
    for ch in range(3):
        base[:, :, ch] = np.interp(h_clip, stops_h, stops_c[:, ch])

    # Gentle display smoothing on shade to soften blocky near-slope pixels at 500 m
    sh_raw = np.where(np.isfinite(shade), shade, 0.75).astype(np.float32)
    sh = gaussian_filter(sh_raw, sigma=(0.6, 0.8))
    sh_boost = np.clip(0.36 + 0.84 * sh, 0.32, 1.12)
    shaded = base * sh_boost[:, :, None]

    # Subtle aerial distance haze so far ridges separate cleanly from near slopes
    d_km = np.where(np.isfinite(dist_m), dist_m / 1000.0, 0.0)
    haze = 1.0 - np.exp(-d_km / 95.0)
    haze = np.clip(haze * 0.42, 0.0, 0.42)
    mist_rgb = np.array([0.74, 0.81, 0.88], dtype=np.float32)
    terrain_rgb = shaded * (1.0 - haze[:, :, None]) + mist_rgb[None, None, :] * haze[:, :, None]

    # Soft sky gradient
    el_norm = np.clip((el_deg - (-5.0)) / (5.0 - (-5.0)), 0.0, 1.0)[:, None]
    sky_hor = np.array([0.78, 0.85, 0.91], dtype=np.float32)
    sky_top = np.array([0.22, 0.42, 0.64], dtype=np.float32)
    sky_row = sky_hor[None, :] * (1.0 - el_norm) + sky_top[None, :] * el_norm
    sky_rgb = np.broadcast_to(sky_row[:, None, :], (n_el, n_az, 3))

    rgb = np.where(valid[:, :, None], terrain_rgb, sky_rgb)
    return np.clip(rgb, 0.0, 1.0)


def plot_namcha_summit_360(
    res: SummitViewshedResult,
    suosong: ViewpointAssessment,
    cliff: ViewpointAssessment,
    gyala_az_deg: float,
    gyala_el_deg: float,
    out_path: Path,
) -> None:
    """Sample C: Namcha Barwa 360-degree summit panoramic viewshed."""
    apply_editorial_style()

    fig = plt.figure(figsize=(13.6, 5.25))
    ax = fig.add_axes([0.065, 0.21, 0.848, 0.56])
    cax = fig.add_axes([0.926, 0.21, 0.014, 0.56])

    elev_wrap = np.concatenate([res.hit_elev_m, res.hit_elev_m[:, :1]], axis=1)
    dist_wrap = np.concatenate([res.hit_dist_m, res.hit_dist_m[:, :1]], axis=1)
    shade_wrap = np.concatenate([res.hit_shade, res.hit_shade[:, :1]], axis=1)

    rgb = _hypsometric_shaded_rgb(elev_wrap, dist_wrap, shade_wrap, res.el_deg)

    ax.imshow(
        rgb,
        origin="lower",
        extent=[0.0, 360.0, float(res.el_deg[0]), float(res.el_deg[-1])],
        aspect="auto",
        interpolation="bilinear",
    )

    ax.axhline(0.0, color="#FFFFFF", linewidth=0.7, linestyle=":", alpha=0.55)

    for side in ("top", "right", "left", "bottom"):
        ax.spines[side].set_color(SPINE_COLOR)
        ax.spines[side].set_linewidth(0.8)

    xticks = [0, 45, 90, 135, 180, 225, 270, 315, 360]
    xticklabels = [
        "0°\n正北 N", "45°\n东北 NE", "90°\n正东 E", "135°\n东南 SE",
        "180°\n正南 S", "225°\n西南 SW", "270°\n正西 W", "315°\n西北 NW", "360°\n正北 N",
    ]
    ax.set_xticks(xticks)
    ax.set_xticklabels(xticklabels, fontsize=8.8)
    ax.set_yticks([-40, -30, -20, -10, 0])
    # Use ASCII hyphen-minus so Hiragino Sans GB never falls back to tofu box
    ax.set_yticklabels(["-40°", "-30°", "-20°", "-10°", "0°"])
    ax.set_ylabel("俯仰角（°）", labelpad=6)

    suosong_from_summit = (suosong.azimuth_deg + 180.0) % 360.0
    cliff_from_summit = (cliff.azimuth_deg + 180.0) % 360.0

    # 1. Gyala Peri peak
    ax.annotate(
        "加拉白垒峰（7294 m）",
        xy=(gyala_az_deg, gyala_el_deg + 0.5),
        xytext=(gyala_az_deg - 24.0, 2.7),
        fontsize=9.2,
        fontweight="bold",
        color="#FFFFFF",
        ha="center",
        va="center",
        path_effects=[pe.withStroke(linewidth=2.4, foreground="#1E354D")],
        arrowprops=dict(arrowstyle="-|>", color="#FFFFFF", lw=1.0, alpha=0.92),
        zorder=8,
    )

    # 2. Yarlung Tsangpo deep gorge (east cliff direction)
    ax.annotate(
        "雅鲁藏布大峡谷深切谷地（东侧悬崖方向）",
        xy=(cliff_from_summit, -10.5),
        xytext=(108.0, 2.6),
        fontsize=9.1,
        fontweight="bold",
        color="#FFFFFF",
        ha="center",
        va="center",
        path_effects=[pe.withStroke(linewidth=2.4, foreground="#1E354D")],
        arrowprops=dict(arrowstyle="-|>", color="#FFFFFF", lw=1.0, alpha=0.92),
        zorder=8,
    )

    # 3. Great Bend northern loop
    ax.annotate(
        "大峡谷北绕拐弯",
        xy=(22.0, -10.5),
        xytext=(34.0, 2.6),
        fontsize=8.9,
        fontweight="bold",
        color="#FFFFFF",
        ha="center",
        va="center",
        path_effects=[pe.withStroke(linewidth=2.4, foreground="#1E354D")],
        arrowprops=dict(arrowstyle="-|>", color="#FFFFFF", lw=0.95, alpha=0.9),
        zorder=8,
    )

    # 4. Suosong Village direction
    ax.annotate(
        "索松村方向（河谷来水）",
        xy=(suosong_from_summit, -16.5),
        xytext=(suosong_from_summit - 6.0, 2.6),
        fontsize=9.1,
        fontweight="bold",
        color="#FFFFFF",
        ha="center",
        va="center",
        path_effects=[pe.withStroke(linewidth=2.4, foreground="#1E354D")],
        arrowprops=dict(arrowstyle="-|>", color="#FFFFFF", lw=1.0, alpha=0.92),
        zorder=8,
    )

    stops_c = [
        (0.0, (0.11, 0.25, 0.17)),
        ((1600 - 500) / 6700, (0.21, 0.36, 0.24)),
        ((2800 - 500) / 6700, (0.44, 0.49, 0.33)),
        ((3900 - 500) / 6700, (0.67, 0.61, 0.46)),
        ((4900 - 500) / 6700, (0.78, 0.72, 0.60)),
        ((5900 - 500) / 6700, (0.88, 0.89, 0.91)),
        (1.0, (0.97, 0.98, 0.99)),
    ]
    hypso_cmap = LinearSegmentedColormap.from_list("natgeo_hypso", stops_c)
    sm = plt.cm.ScalarMappable(cmap=hypso_cmap, norm=plt.Normalize(vmin=500, vmax=7200))
    cb = fig.colorbar(sm, cax=cax)
    cb.outline.set_edgecolor(SPINE_COLOR)
    cb.outline.set_linewidth(0.75)
    cb.set_ticks([1000, 2500, 4000, 5500, 7000])
    cb.set_ticklabels(["1000 m", "2500 m", "4000 m", "5500 m", "7000 m"])
    cb.ax.tick_params(labelsize=8.3, color=SPINE_COLOR, labelcolor=INK_SECONDARY)
    cax.set_title("海拔", fontsize=8.8, color=INK_SECONDARY, pad=6)

    _add_header_and_footer(
        fig,
        title="站在南迦巴瓦顶峰环顾 360°：视线所及之处，皆可反望神山",
        subtitle="利用光路可逆原理从峰顶向四周发射射线，深绿色低谷即雅鲁藏布大峡谷自西南绕北东折而下的轨迹",
        footnote=(
            "数据源：Copernicus DEM GLO-30（30 m） · 方位角分辨率 0.12° × 俯仰角 0.10° · "
            "排除峰顶周 500 m，半径 50 km · 叠加地形法线光照与轻微空气透视"
        ),
        left=0.065,
        top_title=0.955,
        top_sub=0.875,
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=300)
    plt.close(fig)


def plot_3d_plate(
    render: RenderResult,
    title: str,
    subtitle: str,
    footnote: str,
    markers: list[dict],
    out_path: Path,
) -> None:
    """Wrap a 3D perspective terrain render in a clean NatGeo / NYT magazine plate."""
    apply_editorial_style()

    h, w, _ = render.image_rgb.shape
    aspect = w / h
    fig_w = 12.2
    img_h_in = (fig_w * 0.90) / aspect
    fig_h = img_h_in + 1.55

    fig = plt.figure(figsize=(fig_w, fig_h))
    bottom = 0.065
    img_frac_h = img_h_in / fig_h
    ax = fig.add_axes([0.05, bottom, 0.90, img_frac_h])

    ax.imshow(render.image_rgb, origin="upper")
    ax.set_xlim(0, w)
    ax.set_ylim(h, 0)
    ax.set_xticks([])
    ax.set_yticks([])
    for side in ("top", "right", "left", "bottom"):
        ax.spines[side].set_color(SPINE_COLOR)
        ax.spines[side].set_linewidth(0.85)

    for mk in markers:
        proj = project_point_to_pixel(
            render.camera,
            render.cam_elev_m,
            mk["lat"],
            mk["lon"],
            mk["elev_m"],
        )
        if proj is None:
            continue
        u, v = proj
        if 0 <= u <= w and 0 <= v <= h:
            dy = mk.get("offset_y", -72)
            dx = mk.get("offset_x", 0)
            ax.annotate(
                mk["label"],
                xy=(u, v - 5),
                xytext=(u + dx, v + dy),
                color="#FFFFFF",
                fontsize=9.6,
                fontweight="bold",
                ha=mk.get("ha", "center"),
                va="bottom",
                path_effects=[pe.withStroke(linewidth=2.6, foreground="#162230")],
                arrowprops=dict(
                    arrowstyle="-|>",
                    color="#FFFFFF",
                    lw=1.1,
                    alpha=0.92,
                ),
            )

    equiv_mm = 36.0 / (2.0 * math.tan(math.radians(render.camera.hfov_deg) / 2.0))
    meta_text = (
        f"视角海拔 {render.cam_elev_m:.0f} m · 朝向 {render.camera.azimuth_deg:.0f}° · "
        f"水平视场 {render.camera.hfov_deg:.0f}°（等效焦距 ~{equiv_mm:.0f} mm）"
    )
    ax.text(
        w - 18,
        h - 16,
        meta_text,
        color="#F4F6F8",
        fontsize=8.3,
        ha="right",
        va="bottom",
        bbox=dict(boxstyle="round,pad=0.32", facecolor="#131D28", alpha=0.58, edgecolor="none"),
    )

    _add_header_and_footer(
        fig,
        title=title,
        subtitle=subtitle,
        footnote=footnote,
        left=0.05,
        top_title=0.962,
        top_sub=0.908,
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=300)
    plt.close(fig)


def plot_3d_compare_plate(
    render_a: RenderResult,
    render_b: RenderResult,
    title: str,
    subtitle: str,
    footnote: str,
    crop_box_norm: tuple[float, float, float, float],
    crop_label: str,
    markers: list[dict],
    out_path: Path,
) -> None:
    """Side-by-side A/B comparison plate with zoomed inset detail crops below.

    crop_box_norm: (x0, y0, w_frac, h_frac) in normalized [0, 1] image coordinates.
    """
    apply_editorial_style()

    h, w, _ = render_a.image_rgb.shape
    cx0 = int(round(crop_box_norm[0] * w))
    cy0 = int(round(crop_box_norm[1] * h))
    cw = int(round(crop_box_norm[2] * w))
    ch = int(round(crop_box_norm[3] * h))
    cx1 = min(w, cx0 + cw)
    cy1 = min(h, cy0 + ch)

    fig = plt.figure(figsize=(15.2, 9.6))

    # Top row: full frames (left = A, right = B)
    ax_a = fig.add_axes([0.035, 0.485, 0.455, 0.370])
    ax_b = fig.add_axes([0.510, 0.485, 0.455, 0.370])
    # Bottom row: 2.5x zoomed detail crops
    ax_za = fig.add_axes([0.035, 0.085, 0.455, 0.345])
    ax_zb = fig.add_axes([0.510, 0.085, 0.455, 0.345])

    panels = [
        (ax_a, ax_za, render_a, "版本 A · 原生 GLO-30 (30m) + 10m 卫星影像（忠实数据）"),
        (ax_b, ax_zb, render_b, "版本 B · 10m 水力侵蚀雕刻 + 刃脊锐化 + 卫星微法线/AO"),
    ]

    for ax_full, ax_zoom, res, label in panels:
        ax_full.imshow(res.image_rgb, origin="upper")
        ax_full.set_xlim(0, w)
        ax_full.set_ylim(h, 0)
        ax_full.set_xticks([])
        ax_full.set_yticks([])
        for side in ("top", "right", "left", "bottom"):
            ax_full.spines[side].set_color(SPINE_COLOR)
            ax_full.spines[side].set_linewidth(0.85)

        # Panel tag in top-left corner
        ax_full.text(
            16,
            16,
            label,
            color="#FFFFFF",
            fontsize=9.4,
            fontweight="bold",
            ha="left",
            va="top",
            bbox=dict(boxstyle="round,pad=0.34", facecolor="#15202B", alpha=0.68, edgecolor="none"),
        )

        # Peak marker
        for mk in markers:
            proj = project_point_to_pixel(
                res.camera, res.cam_elev_m, mk["lat"], mk["lon"], mk["elev_m"]
            )
            if proj is None:
                continue
            u, v = proj
            if 0 <= u <= w and 0 <= v <= h:
                ax_full.annotate(
                    mk["label"],
                    xy=(u, v - 4),
                    xytext=(u + mk.get("offset_x", 0), v + mk.get("offset_y", -72)),
                    color="#FFFFFF",
                    fontsize=8.6,
                    fontweight="bold",
                    ha="center",
                    va="bottom",
                    path_effects=[pe.withStroke(linewidth=2.3, foreground="#162230")],
                    arrowprops=dict(arrowstyle="-|>", color="#FFFFFF", lw=0.95, alpha=0.9),
                )

        # Dashed zoom box on full frame
        rect = Rectangle(
            (cx0, cy0),
            cx1 - cx0,
            cy1 - cy0,
            linewidth=1.35,
            edgecolor="#FFE082",
            facecolor="none",
            linestyle="--",
            zorder=9,
        )
        ax_full.add_patch(rect)

        # Zoomed crop panel
        crop_rgb = res.image_rgb[cy0:cy1, cx0:cx1, :]
        ax_zoom.imshow(crop_rgb, origin="upper", aspect="auto")
        ax_zoom.set_xticks([])
        ax_zoom.set_yticks([])
        for side in ("top", "right", "left", "bottom"):
            ax_zoom.spines[side].set_color("#D8B85A")
            ax_zoom.spines[side].set_linewidth(1.1)

        zoom_tag = f"局部放大（{crop_label}） · " + ("版本 A" if res.mode == "faithful" else "版本 B")
        ax_zoom.text(
            12,
            12,
            zoom_tag,
            color="#FFFFFF",
            fontsize=8.7,
            fontweight="bold",
            ha="left",
            va="top",
            bbox=dict(boxstyle="round,pad=0.30", facecolor="#15202B", alpha=0.68, edgecolor="none"),
        )

    _add_header_and_footer(
        fig,
        title=title,
        subtitle=subtitle,
        footnote=footnote,
        left=0.035,
        top_title=0.968,
        top_sub=0.922,
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=260)
    plt.close(fig)
