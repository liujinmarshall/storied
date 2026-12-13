"""City definitions. bbox = (south, west, north, east) in WGS-84.

`core` is the urban area used by the coverage check (doc goal: any point in
the city proper has >= 10 readable stories within 1 km).
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class City:
    id: str
    name_zh: str
    name_en: str
    bbox: tuple[float, float, float, float]
    core: tuple[tuple[float, float, float, float], ...]
    country: str  # ISO code: "US", "CN", "JP", "GB", "HK", "TW", "KR", "FR", "IT", "DE", "AT", "GR", "TR"


CITIES: dict[str, City] = {
    "bayarea": City(
        id="bayarea",
        name_zh="旧金山湾区",
        name_en="SF Bay Area",
        # San Francisco down to San Jose, both sides of the bay
        bbox=(37.18, -122.56, 37.93, -121.75),
        core=(
            (37.70, -122.52, 37.81, -122.36),  # San Francisco
            (37.76, -122.31, 37.88, -122.18),  # Oakland / Berkeley
            (37.38, -122.20, 37.47, -122.10),  # Palo Alto / Mountain View
            (37.30, -122.06, 37.35, -121.98),  # Cupertino
            (37.28, -121.95, 37.37, -121.83),  # San Jose downtown
        ),
        country="US",
    ),
    "xiamen": City(
        id="xiamen",
        name_zh="厦门",
        name_en="Xiamen",
        bbox=(24.40, 117.95, 24.62, 118.25),
        core=(
            (24.438, 118.055, 24.456, 118.077),  # 鼓浪屿
            (24.438, 118.077, 24.475, 118.105),  # 中山路、老城、厦港
            (24.470, 118.080, 24.510, 118.140),  # 思明北部（湖滨、莲坂、筼筜湖周边）
        ),
        country="CN",
    ),
    "shanghai": City(
        id="shanghai",
        name_zh="上海",
        name_en="Shanghai",
        bbox=(30.90, 121.15, 31.45, 121.95),
        core=(
            (31.190, 121.420, 31.260, 121.510),  # 黄浦、静安、徐汇北
            (31.200, 121.500, 31.250, 121.560),  # 陆家嘴
            (31.130, 121.780, 31.220, 121.830),  # 浦东机场周边
        ),
        country="CN",
    ),
    "seattle": City(
        id="seattle",
        name_zh="西雅图",
        name_en="Seattle",
        # Sea-Tac up to Paine Field (Everett), Bainbridge to Redmond
        bbox=(47.42, -122.54, 47.94, -122.06),
        core=(
            (47.592, -122.365, 47.640, -122.300),  # downtown, Pioneer Square, Capitol Hill, Queen Anne
            (47.645, -122.400, 47.680, -122.295),  # Ballard, Fremont, U District
            (47.605, -122.215, 47.625, -122.185),  # Bellevue downtown
        ),
        country="US",
    ),
    "losangeles": City(
        id="losangeles",
        name_zh="洛杉矶",
        name_en="Los Angeles",
        # San Pedro / Long Beach up to the San Fernando Valley, Malibu to Whittier
        bbox=(33.70, -118.70, 34.33, -118.00),
        core=(
            (34.030, -118.275, 34.075, -118.225),  # downtown
            (34.085, -118.360, 34.110, -118.300),  # Hollywood
            (34.005, -118.500, 34.035, -118.470),  # Santa Monica
            (34.130, -118.165, 34.160, -118.120),  # Pasadena
        ),
        country="US",
    ),
    "nanjing": City(
        id="nanjing",
        name_zh="南京",
        name_en="Nanjing",
        # Yangtze north bank and Qixia down to Lukou airport
        bbox=(31.70, 118.45, 32.25, 119.10),
        core=(
            (32.010, 118.755, 32.085, 118.815),  # 明城墙内老城
            (32.035, 118.815, 32.070, 118.860),  # 中山陵、明孝陵一带
        ),
        country="CN",
    ),
    "beijing": City(
        id="beijing",
        name_zh="北京",
        name_en="Beijing",
        # 周口店到慕田峪：含八达岭、明十三陵、卢沟桥、通州
        bbox=(39.65, 115.88, 40.46, 116.75),
        core=(
            (39.872, 116.350, 39.950, 116.435),  # 二环内老城
            (39.980, 116.260, 40.015, 116.335),  # 颐和园、圆明园、清华北大
            (39.900, 116.435, 39.950, 116.480),  # 朝阳 CBD、使馆区
        ),
        country="CN",
    ),
    "tokyo": City(
        id="tokyo",
        name_zh="东京",
        name_en="Tokyo",
        # 23 区，含羽田机场
        bbox=(35.53, 139.56, 35.82, 139.92),
        core=(
            (35.665, 139.735, 35.705, 139.790),  # 千代田、中央
            (35.705, 139.760, 35.730, 139.810),  # 上野、浅草
            (35.655, 139.690, 35.705, 139.735),  # 涩谷、新宿、赤坂
        ),
        country="JP",
    ),
    "newyork": City(
        id="newyork",
        name_zh="纽约",
        name_en="New York",
        # Staten Island ferry side and JFK up to the Bronx; Jersey City and Hoboken
        bbox=(40.55, -74.08, 40.92, -73.72),
        core=(
            (40.7, -74.018, 40.77, -73.97),  # lower and midtown Manhattan
            (40.77, -73.985, 40.83, -73.935),  # upper Manhattan, Harlem
            (40.67, -74.005, 40.705, -73.95),  # Brooklyn Heights to Prospect Park
        ),
        country="US",
    ),
    "boston": City(
        id="boston",
        name_zh="波士顿",
        name_en="Boston",
        # Quincy up to Lexington and Concord, Logan airport
        bbox=(42.22, -71.37, 42.48, -70.95),
        core=(
            (42.338, -71.09, 42.378, -71.045),  # downtown, Back Bay, Charlestown
            (42.36, -71.13, 42.385, -71.085),  # Cambridge
        ),
        country="US",
    ),
    "washington": City(
        id="washington",
        name_zh="华盛顿",
        name_en="Washington, D.C.",
        # Mount Vernon up to Silver Spring, with Arlington and Alexandria
        bbox=(38.7, -77.16, 39.0, -76.9),
        core=(
            (38.88, -77.06, 38.925, -77.0),  # the Mall, downtown, Georgetown, Capitol Hill
            (38.8, -77.06, 38.815, -77.038),  # Old Town Alexandria
        ),
        country="US",
    ),
    "xian": City(
        id="xian",
        name_zh="西安",
        name_en="Xi'an",
        # 咸阳机场、秦咸阳宫到临潼兵马俑、秦岭北麓
        bbox=(34.0, 108.6, 34.5, 109.32),
        core=(
            (34.245, 108.92, 34.28, 108.97),  # 明城墙内
            (34.205, 108.935, 34.245, 108.985),  # 小雁塔、大雁塔、曲江
        ),
        country="CN",
    ),
    "kyoto": City(
        id="kyoto",
        name_zh="京都",
        name_en="Kyoto",
        # 宇治、伏见到鞍马，西到岚山
        bbox=(34.87, 135.62, 35.13, 135.86),
        core=(
            (34.985, 135.74, 35.045, 135.79),  # 御所、河原町、祇园、东山
            (35.01, 135.665, 35.045, 135.735),  # 岚山、嵯峨、金阁寺
        ),
        country="JP",
    ),
    "london": City(
        id="london",
        name_zh="伦敦",
        name_en="London",
        # Heathrow and Hampton Court to Greenwich and Woolwich
        bbox=(51.38, -0.5, 51.6, 0.1),
        core=(
            (51.495, -0.18, 51.53, -0.07),  # the City, Westminster, South Bank
            (51.475, -0.02, 51.49, 0.01),  # Greenwich
        ),
        country="GB",
    ),
    "philadelphia": City(
        id="philadelphia",
        name_zh="费城",
        name_en="Philadelphia",
        # the airport up to Germantown, Camden, Valley Forge road west to Merion
        bbox=(39.86, -75.32, 40.1, -75.0),
        core=(
            (39.935, -75.185, 39.97, -75.138),  # Old City, Center City
        ),
        country="US",
    ),
    "chicago": City(
        id="chicago",
        name_zh="芝加哥",
        name_en="Chicago",
        # Pullman up to Evanston, O'Hare and Oak Park
        bbox=(41.66, -87.93, 42.07, -87.52),
        core=(
            (41.865, -87.65, 41.915, -87.615),  # the Loop, Near North
            (41.78, -87.615, 41.81, -87.58),  # Hyde Park
        ),
        country="US",
    ),
    "neworleans": City(
        id="neworleans",
        name_zh="新奥尔良",
        name_en="New Orleans",
        # the airport to Chalmette battlefield
        bbox=(29.87, -90.28, 30.06, -89.92),
        core=(
            (29.95, -90.08, 29.972, -90.05),  # French Quarter, CBD, Tremé
            (29.918, -90.105, 29.945, -90.07),  # Garden District
        ),
        country="US",
    ),
    "sandiego": City(
        id="sandiego",
        name_zh="圣迭戈",
        name_en="San Diego",
        # Tijuana border up to La Jolla and Mission San Diego
        bbox=(32.53, -117.29, 32.92, -117.0),
        core=(
            (32.705, -117.175, 32.74, -117.145),  # Gaslamp, Balboa Park
            (32.745, -117.205, 32.765, -117.185),  # Old Town
        ),
        country="US",
    ),
    "hangzhou": City(
        id="hangzhou",
        name_zh="杭州",
        name_en="Hangzhou",
        # 良渚到萧山机场、湘湖
        bbox=(30.1, 119.9, 30.45, 120.45),
        core=(
            (30.225, 120.125, 30.275, 120.185),  # 西湖、上城老城
        ),
        country="CN",
    ),
    "suzhou": City(
        id="suzhou",
        name_zh="苏州",
        name_en="Suzhou",
        # 太湖光福、木渎到甪直、同里
        bbox=(31.1, 120.35, 31.45, 120.9),
        core=(
            (31.29, 120.6, 31.335, 120.645),  # 古城
        ),
        country="CN",
    ),
    "guangzhou": City(
        id="guangzhou",
        name_zh="广州",
        name_en="Guangzhou",
        # 番禺莲花山到白云机场，东至黄埔军校
        bbox=(22.9, 113.15, 23.42, 113.55),
        core=(
            (23.105, 113.235, 23.145, 113.285),  # 越秀、荔湾老城
        ),
        country="CN",
    ),
    "luoyang": City(
        id="luoyang",
        name_zh="洛阳",
        name_en="Luoyang",
        # 龙门、关林到汉魏故城、邙山、二里头
        bbox=(34.5, 112.3, 34.8, 112.8),
        core=(
            (34.67, 112.44, 34.695, 112.49),  # 老城、瀍河
        ),
        country="CN",
    ),
    "quanzhou": City(
        id="quanzhou",
        name_zh="泉州",
        name_en="Quanzhou",
        # 古城、洛阳桥到石狮、安海
        bbox=(24.65, 118.4, 25.0, 118.8),
        core=(
            (24.895, 118.575, 24.925, 118.61),  # 古城
        ),
        country="CN",
    ),
    "chengdu": City(
        id="chengdu",
        name_zh="成都",
        name_en="Chengdu",
        # 双流机场到三星堆方向、龙泉驿、郫都
        bbox=(30.5, 103.85, 30.9, 104.3),
        core=(
            (30.64, 104.035, 30.68, 104.09),  # 老城、武侯祠、杜甫草堂
        ),
        country="CN",
    ),
    "hongkong": City(
        id="hongkong",
        name_zh="香港",
        name_en="Hong Kong",
        # 全港
        bbox=(22.15, 113.83, 22.56, 114.43),
        core=(
            (22.275, 114.14, 22.29, 114.185),  # 中环、湾仔
            (22.293, 114.165, 22.325, 114.18),  # 尖沙咀、油麻地、旺角
        ),
        country="HK",
    ),
    "taipei": City(
        id="taipei",
        name_zh="台北",
        name_en="Taipei",
        # 淡水、基隆到新店，含桃园机场以东
        bbox=(24.93, 121.38, 25.22, 121.65),
        core=(
            (25.025, 121.5, 25.065, 121.535),  # 万华、中正、大同
        ),
        country="TW",
    ),
    "seoul": City(
        id="seoul",
        name_zh="首尔",
        name_en="Seoul",
        # 金浦机场到南汉山城、北汉山
        bbox=(37.43, 126.77, 37.7, 127.19),
        core=(
            (37.555, 126.965, 37.59, 127.01),  # 四大门内老城
        ),
        country="KR",
    ),
    "paris": City(
        id="paris",
        name_zh="巴黎",
        name_en="Paris",
        # Versailles to Vincennes, Saint-Denis
        bbox=(48.78, 2.08, 48.95, 2.48),
        core=(
            (48.84, 2.29, 48.875, 2.37),  # central arrondissements
        ),
        country="FR",
    ),
    "rome": City(
        id="rome",
        name_zh="罗马",
        name_en="Rome",
        # inside the ring road, Appian Way; Ostia Antica and Fiumicino
        bbox=(41.75, 12.23, 42.0, 12.62),
        core=(
            (41.88, 12.45, 41.912, 12.51),  # centro storico, Vatican, Forum
        ),
        country="IT",
    ),
    "berlin": City(
        id="berlin",
        name_zh="柏林",
        name_en="Berlin",
        # Potsdam to Köpenick and BER airport
        bbox=(52.36, 12.98, 52.62, 13.66),
        core=(
            (52.495, 13.35, 52.535, 13.43),  # Mitte, Tiergarten, Kreuzberg
        ),
        country="DE",
    ),
    "vienna": City(
        id="vienna",
        name_zh="维也纳",
        name_en="Vienna",
        # Schönbrunn, Kahlenberg, Schwechat airport
        bbox=(48.1, 16.22, 48.31, 16.58),
        core=(
            (48.19, 16.34, 48.225, 16.395),  # Innere Stadt and inner districts
        ),
        country="AT",
    ),
    "athens": City(
        id="athens",
        name_zh="雅典",
        name_en="Athens",
        # Piraeus to Kifissia, Dafni
        bbox=(37.91, 23.59, 38.09, 23.84),
        core=(
            (37.965, 23.715, 37.985, 23.745),  # Acropolis, Plaka, Syntagma
        ),
        country="GR",
    ),
    "istanbul": City(
        id="istanbul",
        name_zh="伊斯坦布尔",
        name_en="Istanbul",
        # Yedikule and Yeşilköy up the Bosporus, Kadıköy, Princes' Islands
        bbox=(40.84, 28.8, 41.2, 29.18),
        core=(
            (41.003, 28.935, 41.035, 28.985),  # historic peninsula, Galata
        ),
        country="TR",
    ),
}
