"""Three print-resolution 2D diagrams; factual labels derive from source JSON."""
from __future__ import annotations

import math
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Polygon, ConnectionPatch
import numpy as np

from altiora.viz import apply_editorial_style, PAPER_BG, INK_PRIMARY, INK_SECONDARY, GRID_COLOR

FIGURES = {
    'fig01_focal_length_vs_distance.png': '换镜头，还是换位置？',
    'fig02_petersburg_layers.png': '港口背后，山隔着四层距离',
    'fig03_framing_and_scale_overview.png': '镜头留下多宽的山，也留下多少生活',
}
BLUE = '#577F94'
GREEN = '#6C8273'
RUST = '#B66A4B'
PALE = '#E4E9E5'
SIZES = {list(FIGURES)[0]: (4800, 3300), list(FIGURES)[1]: (4800, 4200), list(FIGURES)[2]: (4800, 2850)}


def fov(sensor, focal):
    return math.degrees(2 * math.atan(sensor / (2 * focal)))


def geometry():
    rows = []
    for distance in (30, 350):
        mountain_distance = 48000 + distance - 30
        building_angle = math.degrees(math.atan2(12, distance))
        mountain_angle = math.degrees(math.atan2(2621, mountain_distance))
        rows.append(dict(building_distance_m=distance, mountain_distance_m=mountain_distance,
                         building_angle_deg=building_angle, mountain_angle_deg=mountain_angle,
                         angular_ratio=mountain_angle / building_angle,
                         projected_ratio=(2621 / mountain_distance) / (12 / distance)))
    return dict(model='Hypothetical flat-ground pinhole geometry; object bases at horizon; no curvature, occlusion or terrain reconstruction',
                building_height_m=12, mountain_height_m=2621, retreat_m=320, views=rows,
                fixed_viewpoint=dict(view_index=1, focal_lengths_mm=[24, 95], sensor_mm=[36, 24]),
                overview=[dict(label=label, focal_mm=mm, sensor_width_mm=width, horizontal_fov_deg=fov(width, mm))
                          for label, mm, width in [('24 mm', 24, 36), ('27 mm', 27, 36), ('40 mm', 40, 36), ('60 mm', 60, 36), ('95 mm', 95, 36), ('160 mm', 160, 36), ('400 mm · 竖幅', 400, 24)]])


def header(fig, number, title, subtitle):
    fig.text(.055, .962, f'寻找高山 / 04     {number}', fontsize=12, color=GREEN, va='top')
    fig.text(.055, .922, title, fontsize=27, weight='bold', color=INK_PRIMARY, va='top')
    fig.text(.055, .869, subtitle, fontsize=13, color=INK_SECONDARY, va='top')


def note(fig, text):
    fig.text(.055, .027, text, fontsize=10.5, color=INK_SECONDARY, va='bottom', linespacing=1.7)


def save(fig, out, name):
    # Fixed canvas; no tight bbox that changes print dimensions.
    fig.savefig(Path(out) / name, dpi=300, facecolor=PAPER_BG)
    plt.close(fig)


def clean(ax):
    ax.spines[['top', 'right']].set_visible(False)
    ax.grid(axis='y', color=GRID_COLOR, lw=.7)
    ax.set_axisbelow(True)


def scene(ax, focal, view):
    """The same synthetic angular scene through two ideal pinhole crops."""
    ax.set(xlim=(0, 1), ylim=(0, 1))
    ax.set_xticks([]); ax.set_yticks([])
    for spine in ax.spines.values():
        spine.set_edgecolor('#BFC5BE')
    horizon = .24
    ax.axhline(horizon, color='#9EAAA7', lw=1)
    # World slopes x/d and H/d, then exact pinhole projection f * slope.
    xs = np.array([-2400, -1500, -850, -200, 0, 350, 800, 1500, 2300]) / view['mountain_distance_m']
    hs = np.array([0, 700, 900, 1900, 2621, 1400, 1700, 600, 0]) / view['mountain_distance_m']
    x = .50 + focal * xs / 36
    y = horizon + focal * hs / 24
    ax.fill(x, y, color='#C2D0D7', zorder=2)
    ax.plot(x, y, color=BLUE, lw=1.7, zorder=3)
    # Warehouse offset is fixed in world direction and unchanged by focal length.
    left = .50 + focal * .009 / 36
    width = focal * .021 / 36
    height = focal * (12 / view['building_distance_m']) / 24
    ax.add_patch(Rectangle((left, horizon), width, height, color=RUST, zorder=4))
    ax.text(.03, .06, '山与仓库的投影高度比  %.3f' % view['projected_ratio'], fontsize=11, color=INK_SECONDARY, transform=ax.transAxes)


def fig01(out, g):
    fig = plt.figure(figsize=(16, 11))
    header(fig, '01', FIGURES[list(FIGURES)[0]], '焦距改变取景范围；拍摄距离改变前后景的相对尺度。')
    fig.text(.055, .829, '①  站在同一处：只放大中心', fontsize=17, weight='bold')
    view = g['views'][1]
    a = fig.add_axes([.095, .498, .30, .30 * 16 / 11 / 1.5])
    b = fig.add_axes([.595, .498, .30, .30 * 16 / 11 / 1.5])
    scene(a, 24, view); scene(b, 95, view)
    fig.text(.54, .829, f'角高不变：仓库 {view["building_angle_deg"]:.2f}° / 山 {view["mountain_angle_deg"]:.2f}°', fontsize=12, color=INK_SECONDARY)
    a.set_title('24 mm · 宽取景', loc='left', fontsize=14, pad=12)
    b.set_title('95 mm · 窄取景', loc='left', fontsize=14, pad=12)
    # Zoom centered on the same optical axis/horizon offset.
    scale = 24 / 95
    left, bottom = .5 - scale / 2, .24 - .24 * scale
    a.add_patch(Rectangle((left, bottom), scale, scale, fill=False, ec=RUST, lw=1.4, ls='--', zorder=8))
    fig.add_artist(ConnectionPatch((left + scale, bottom + scale), (0, 1), 'data', 'axes fraction', axesA=a, axesB=b, color=RUST, lw=1, ls='--'))
    fig.text(.065, .463, '虚框与右图是同一片中心画面；山、仓库一起放大，角度比与遮挡都不变。', fontsize=12, color=INK_SECONDARY)
    fig.text(.055, .423, '②  向后退：仓库缩小得更快', fontsize=17, weight='bold')
    for x0, row, label in zip((.065, .535), g['views'], ('近处看', '后退 320 m')):
        ax = fig.add_axes([x0, .142, .405, .235])
        ax.set(xlim=(-.2, 2.7), ylim=(-.14, 2.02)); ax.axis('off')
        ratio = row['projected_ratio']
        ax.add_patch(Polygon([[1.35, 0], [1.75, ratio], [2.3, 0]], color=BLUE, alpha=.8))
        ax.add_patch(Rectangle((.45, 0), .50, 1, color=RUST))
        ax.plot([.1, 2.5], [0, 0], color='#BFC5BE')
        ax.text(.7, 1.08, '仓库 = 1', ha='center', fontsize=12, color=RUST)
        ax.text(1.80, ratio + .08, f'山 = {ratio:.3f}', ha='center', fontsize=12, color=BLUE)
        ax.text(0, 1.85, label, fontsize=14, weight='bold')
        ax.text(0, 1.59, f'仓库 {row["building_distance_m"]} m  /  山 {row["mountain_distance_m"]/1000:.2f} km', fontsize=11, color=INK_SECONDARY)
    fig.text(.065, .103, '各自把仓库画成同样高：山相对仓库变大约 %.1f 倍。' % (g['views'][1]['projected_ratio'] / g['views'][0]['projected_ratio']), fontsize=13, color=BLUE)
    note(fig, '教学假设：仓库高 12 m，山高 2621 m，山脚与仓库脚同在地平线；角高分别为 atan(H/d)。\n下排比较针孔投影高度比，位置为示意；忽略曲率、高程差与遮挡，不对应 Petersburg 两张照片的实测机位。')
    save(fig, out, list(FIGURES)[0])


def profile_peak(profile, lo, hi):
    ids = [i for i, d in enumerate(profile['distance_m']) if lo <= d < hi]
    i = max(ids, key=lambda j: profile['elevation_deg'][j])
    return {key: profile[key][i] for key in ('distance_m', 'height_m', 'elevation_deg')}


def layer_values(data):
    profile = data['profiles.json']['proxy_direction']
    return dict(front=profile_peak(profile, 1000, 25000), mid=profile_peak(profile, 25000, 40000),
                before_proxy=profile_peak(profile, 40000, data['comparison.json']['proxy']['distance_m'] - 1000),
                proxy=data['comparison.json']['proxy'], harbor=data['harbor-map.json']['feature']['vertex_distance_range_m'])


def fig02(out, d):
    comp = d['comparison.json']; layers = layer_values(d); proxy = layers['proxy']; f = comp['fov']
    fig = plt.figure(figsize=(16, 14))
    header(fig, '02', FIGURES[list(FIGURES)[1]], 'Petersburg Harbor → Devil’s Thumb 方向  /  从港区尺度，读到约 48 km 的模型代理')
    # Four readable distance cards above a literal source profile.
    front, mid, before = (layers[k] for k in ('front', 'mid', 'before_proxy'))
    cards = [
        ('港区厂房 · 地图参照', f'{layers["harbor"][0]:.0f}—{layers["harbor"][1]:.0f} m', 'OSM 工业厂房轮廓', RUST),
        ('前方林脊 · 方向样点', f'{front["distance_m"]/1000:.1f} km', f'{front["height_m"]:.0f} m  /  {front["elevation_deg"]:.2f}°', GREEN),
        ('中段高脊 · 两处高点', f'{mid["distance_m"]/1000:.1f}—{before["distance_m"]/1000:.1f} km', f'{mid["height_m"]:.0f}—{before["height_m"]:.0f} m  /  {mid["elevation_deg"]:.2f}—{before["elevation_deg"]:.2f}°', BLUE),
        ('Devil’s Thumb · 代理', f'{proxy["distance_m"]/1000:.1f} km', f'{proxy["height_m"]:.0f} m  /  {proxy["elevation_deg"]:.2f}°', '#3B586E'),
    ]
    for x, (title, distance, detail, color) in zip((.055, .285, .515, .745), cards):
        fig.text(x, .804, title, fontsize=12, color=color)
        fig.text(x, .776, distance, fontsize=21, weight='bold', color=color)
        fig.text(x, .747, detail, fontsize=10.4, color=INK_SECONDARY)
    ax = fig.add_axes([.09, .535, .845, .175]); clean(ax)
    pr = d['profiles.json']['proxy_direction']
    ds = np.array(pr['distance_m']) / 1000
    hs = np.array(pr['height_m'])
    ax.fill_between(ds, 0, hs, color='#D5DDDA', lw=0)
    ax.plot(ds, hs, color=GREEN, lw=1.4)
    for row, color in ((front, GREEN), (mid, BLUE), (before, BLUE), (proxy, '#3B586E')):
        ax.scatter(row['distance_m'] / 1000, row['height_m'], color=color, s=32, zorder=5)
    ax.annotate('模型代理', (proxy['distance_m']/1000, proxy['height_m']), xytext=(42, 3000), fontsize=11, color='#3B586E', arrowprops=dict(arrowstyle='-', color=BLUE))
    ax.text(.015, .90, '代理方向的实际采样剖面', transform=ax.transAxes, fontsize=12)
    ax.set(xlim=(0, 52), ylim=(0, 3350), yticks=[0, 1000, 2000, 3000], xticks=[0, 10, 20, 30, 40, 50], ylabel='海拔 / m', xlabel='距参考眼位 / km')
    ax.tick_params(labelsize=10)
    fig.text(.09, .484, '纵向夸张；厂房地图参考不在这条射线上。山脚起伏是真实模型剖面，不是照片里的可见边界。', fontsize=11, color=INK_SECONDARY)
    # Angular envelopes read directly from contours, in their own coordinate panel.
    ax = fig.add_axes([.09, .316, .385, .127]); clean(ax)
    az = np.array(d['contours.json']['azimuth_deg']) - proxy['azimuth_deg']
    for row, color in zip(d['contours.json']['layers'], (GREEN, BLUE, '#3B586E')):
        ax.plot(az, row['elevation_deg'], color=color, lw=1.5)
    ax.scatter([0], [proxy['elevation_deg']], color=RUST, s=26, zorder=5)
    ax.set(xlim=(-6, 6), ylim=(0, 4.2), yticks=[0, 1, 2, 3, 4], xlabel='相对代理方向 / °', ylabel='仰角 / °')
    ax.set_title('三个距离带的地形角度包络', loc='left', fontsize=13, pad=12)
    for x, label, color in zip((.09, .22, .35), ('1—25 km', '25—40 km', '40—60 km'), (GREEN, BLUE, '#3B586E')):
        fig.text(x, .242, label, fontsize=10.5, color=color)
    # Common angular scale. Tall 400 mm portrait vs retained 95 mm landscape crop.
    ax = fig.add_axes([.555, .276, .38, .164]); ax.axis('off')
    ax.set(xlim=(-32, 32), ylim=(-23, 24)); ax.set_aspect('equal')
    windows = [(60, f['hypothetical_wide_3to2_vertical_deg'], '#B8C4C4'),
               (f['landscape_95mm_36mm_width_deg'], f['landscape_95mm_retained_height_deg'], BLUE),
               (f['portrait_400mm_24mm_width_deg'], f['portrait_400mm_36mm_height_deg'], RUST)]
    for w, h, color in windows:
        ax.add_patch(Rectangle((-w/2, -h/2), w, h, fill=False, ec=color, lw=1.7))
    ax.axhline(0, color='#BFC5BE', lw=.6)
    ax.set_title('同中心角窗 · 等角度标尺', loc='left', fontsize=13, pad=12)
    fig.text(.555, .252, f'水平 × 垂直：400 mm  {f["portrait_400mm_24mm_width_deg"]:.2f}° × {f["portrait_400mm_36mm_height_deg"]:.2f}°', fontsize=11, color=RUST)
    fig.text(.555, .229, f'95 mm  {f["landscape_95mm_36mm_width_deg"]:.2f}° × {f["landscape_95mm_retained_height_deg"]:.2f}°  /  假想广角 {f["hypothetical_wide_deg"]}° × {f["hypothetical_wide_3to2_vertical_deg"]:.2f}°', fontsize=11, color=BLUE)
    # Use source values, not rounded labels, for the frame fractions.
    a = f['proxy_above_horizon_fraction_60deg_3to2'] * 100
    b = f['proxy_above_fore_fraction_60deg_3to2'] * 100
    fig.text(.09, .171, f'若换成假想 60° 宽画面', fontsize=17, weight='bold')
    fig.text(.09, .137, f'模型代理高出地平线：画高的 {a:.1f}%     高出前方最高采样脊线：画高的 {b:.1f}%', fontsize=17, color=BLUE)
    fig.text(.09, .105, '针孔 3:2、水平相机；这是模型角高的投影比例，不是岩柱裸露高度。95 mm 仍是长焦。', fontsize=11, color=INK_SECONDARY)
    note(fig, '来源：Copernicus GLO-90、BC 官方地名、© OpenStreetMap contributors（ODbL 1.0）；完整署名见随图清单。\n约 48 km 不是实测峰尖距离。海拔 10 m 假设，球曲率、无折射；前 1 km 未模拟，目标前最后 1 km 不在前脊检查内。\n两图元数据位置差约 27 m，实际站位差未核；名义视场有全幅／仅纵裁前提，源裁幅未认证。')
    save(fig, out, list(FIGURES)[1])


def fig03(out, g):
    fig = plt.figure(figsize=(16, 9.5))
    header(fig, '03', FIGURES[list(FIGURES)[2]], '统一角轴上的取景范围：焦距越长，留下的中心角窗越窄。')
    ax = fig.add_axes([.27, .29, .65, .47]); clean(ax)
    rows = g['overview']
    colors = [GREEN, GREEN, '#8B927D', '#8B927D', BLUE, BLUE, RUST]
    for i, (row, color) in enumerate(zip(rows, colors)):
        w = row['horizontal_fov_deg']; y = 6 - i
        ax.plot([-w/2, w/2], [y, y], color=color, lw=12, solid_capstyle='butt', alpha=.85)
        ax.text(39, y, f'{w:.2f}°', fontsize=12, va='center', color=color)
        ax.text(-41, y, row['label'].split(' · ')[0], fontsize=13, ha='right', va='center', color=INK_PRIMARY)
    ax.set(xlim=(-40, 46), ylim=(-.6, 6.6), yticks=[], xticks=[-30, -15, 0, 15, 30], xlabel='偏离画面中心的水平角 / °')
    ax.axvline(0, color='#BFC5BE', lw=1, ls='--', zorder=0)
    ax.spines[['left', 'top', 'right']].set_visible(False)
    ax.grid(False)
    fig.text(.055, .761, '广角街口', fontsize=14, weight='bold', color=GREEN)
    fig.text(.055, .718, '房墙、道口与整片坡面', fontsize=11, color=INK_SECONDARY)
    fig.text(.055, .613, '标准焦段', fontsize=14, weight='bold', color='#777F68')
    fig.text(.055, .570, '牛、泥路和村屋给尺度', fontsize=11, color=INK_SECONDARY)
    fig.text(.055, .465, '中长焦', fontsize=14, weight='bold', color=BLUE)
    fig.text(.055, .422, '列车、灯杆与一段雪脊', fontsize=11, color=INK_SECONDARY)
    fig.text(.055, .317, '400 mm 竖幅', fontsize=14, weight='bold', color=RUST)
    fig.text(.055, .274, '港区之外的大部分被省略', fontsize=11, color=INK_SECONDARY)
    fig.text(.27, .16, '窄取景放大远山，也放大同框的生活尺度；\n要解释前后景为什么“贴近”，还得知道相机离前景有多远。', fontsize=16, color=BLUE, linespacing=1.7)
    note(fig, '24—160 mm 均按 35 mm 等效／36 mm 横边；400 mm 竖幅按 24 mm 横边。不是不同相机 EXIF 实际焦距的直接横比。\n例：Chamonix 27 mm 等效、Ushguli 40 mm 等效；富山电车 105 mm 为 E-M5 实际焦距，未放进这条等效标尺。\n等角轴不是针孔照片宽度比例；没有跨照片共址、无裁幅或肉眼大小的主张。')
    save(fig, out, list(FIGURES)[2])


def build_figures(out, data, optical):
    font = apply_editorial_style()
    if font == 'DejaVu Sans':
        raise ValueError('A Chinese publication font is required; set ALTIORA_FONT')
    fig01(out, optical); fig02(out, data); fig03(out, optical)
    return font
