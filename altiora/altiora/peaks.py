"""Authoritative metadata for Step 1 peaks and classic viewpoints."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Peak:
    key: str
    name_zh: str
    name_en: str
    lat: float
    lon: float
    nominal_elev_m: float
    color: str
    search_radius_m: float = 600.0
    note: str = ""


@dataclass(frozen=True)
class Viewpoint:
    key: str
    name_zh: str
    name_en: str
    lat: float
    lon: float
    target_peak_key: str
    eye_height_m: float = 2.0
    note: str = ""


def _dms(d: int, m: int, s: float) -> float:
    return d + m / 60.0 + s / 3600.0


# Publication-grade muted alpine palette (distinguishable, colorblind-friendly)
PEAKS: dict[str, Peak] = {
    "everest": Peak("everest", "珠穆朗玛峰", "Mount Everest", 27.9881, 86.9250, 8848.86, "#2B6A99"),
    "rakaposhi": Peak(
        key="rakaposhi",
        name_zh="拉卡波希峰",
        name_en="Rakaposhi",
        lat=_dms(36, 8, 33),
        lon=_dms(74, 29, 22),
        nominal_elev_m=7788.0,
        color="#2B6A99",  # deep glacier steel blue
        note="喀喇昆仑 · 10–20 km 领跑",
    ),
    "nanga_parbat": Peak(
        key="nanga_parbat",
        name_zh="南迦帕尔巴特峰",
        name_en="Nanga Parbat",
        lat=_dms(35, 14, 14),
        lon=_dms(74, 35, 21),
        nominal_elev_m=8126.0,
        color="#C9563B",  # muted terracotta / alpine rust
        note="西喜马拉雅 · 25 km 处印度河谷骤降",
    ),
    "kangchenjunga": Peak(
        key="kangchenjunga",
        name_zh="干城章嘉峰",
        name_en="Kangchenjunga",
        lat=_dms(27, 42, 12),
        lon=_dms(88, 8, 51),
        nominal_elev_m=8586.0,
        color="#C4831D",  # warm ochre gold
        note="东喜马拉雅 · 30+ km 独领风骚",
    ),
    "namcha_barwa": Peak(
        key="namcha_barwa",
        name_zh="南迦巴瓦峰",
        name_en="Namcha Barwa",
        lat=_dms(29, 37, 52),
        lon=_dms(95, 3, 19),
        nominal_elev_m=7782.0,
        color="#6E4C7A",  # muted plum slate
        search_radius_m=1500.0,  # captures GLO-30 ASTER-filled summit proxy (7354.9 m)
        note="东喜马拉雅 · 雅鲁藏布大峡谷",
    ),
    "gyala_peri": Peak(
        key="gyala_peri",
        name_zh="加拉白垒峰",
        name_en="Gyala Peri",
        lat=_dms(29, 48, 52),
        lon=_dms(94, 58, 7),
        nominal_elev_m=7294.0,
        color="#448567",  # pine sage green
        note="东喜马拉雅 · 南坡极陡",
    ),
    "gongga": Peak(
        key="gongga",
        name_zh="贡嘎山",
        name_en="Minya Konka",
        lat=_dms(29, 35, 43),
        lon=_dms(101, 52, 47),
        nominal_elev_m=7509.0,  # Official 2023 survey: 7508.9 m
        color="#5C6B73",
        note="横断山脉 · 蜀山之王",
    ),
}

ENVELOPE_PEAK_KEYS = [
    "rakaposhi",
    "nanga_parbat",
    "kangchenjunga",
    "namcha_barwa",
    "gyala_peri",
]

VIEWPOINTS: dict[str, Viewpoint] = {
    "everest_ebc": Viewpoint("everest_ebc", "绒布河谷北坡大本营", "Rongbuk / North EBC", 28.1414, 86.8528, "everest"),
    "rakaposhi_kkh": Viewpoint("rakaposhi_kkh", "N35 罕萨河谷口", "KKH Hunza entrance", 36.2574, 74.3606, "rakaposhi"),
    "nanga_fairy_meadows": Viewpoint("nanga_fairy_meadows", "童话草甸", "Fairy Meadows", 35.3801, 74.5776, "nanga_parbat"),
    "nanga_indus": Viewpoint("nanga_indus", "印度河北岸", "Indus north bank", 35.4372, 74.2769, "nanga_parbat"),
    "kangchenjunga_darjeeling": Viewpoint("kangchenjunga_darjeeling", "大吉岭北侧丘陵", "Darjeeling hills", 27.0850, 88.2550, "kangchenjunga"),
    "gyala_south": Viewpoint("gyala_south", "加拉白垒南坡谷地", "Gyala Peri south face", 29.7700, 94.9900, "gyala_peri"),
    "namcha_suosong": Viewpoint(
        key="namcha_suosong",
        name_zh="索松村河谷高台",
        name_en="Suosong Valley Overlook",
        lat=29.5750,
        lon=94.8943,
        target_peak_key="namcha_barwa",
        eye_height_m=2.0,
        note="俯瞰雅鲁藏布江与南迦巴瓦整面雪墙的经典视角",
    ),
    "namcha_suosong_village": Viewpoint(
        key="namcha_suosong_village",
        name_zh="索松村拍摄点",
        name_en="Suosong Village Terrace",
        lat=29.5910,
        lon=94.9220,
        target_peak_key="namcha_barwa",
        eye_height_m=2.0,
        note="公路直达村落，距主峰约 14.9 km、高差约 4845 m",
    ),
    "namcha_cliff": Viewpoint(
        key="namcha_cliff",
        name_zh="雅鲁藏布江悬崖",
        name_en="Yarlung Tsangpo Cliff",
        lat=29.618160,
        lon=95.403764,
        target_peak_key="namcha_barwa",
        eye_height_m=2.0,
        note="人迹罕至、无路可达的东侧悬崖",
    ),
    "gongga_dadu": Viewpoint(
        key="gongga_dadu",
        name_zh="大渡河山梁看贡嘎",
        name_en="Dadu River Ridge -> Gongga",
        lat=29.314844,
        lon=102.282437,
        target_peak_key="gongga",
        eye_height_m=2.0,
        note="约 50 km、6231 m 高差，却只露出一小尖",
    ),
}
