from hn.sources import same_place


def hit(display, name=None, category="building", rank=30):
    return {"place_rank": rank, "display_name": display, "name": name if name is not None else display.split(",")[0], "category": category}


def test_fuzzy_hits_are_refused():
    assert not same_place(hit("杭州, 环城东路, 长明寺巷社区, 小营街道, 上城区, 杭州市, 浙江省, 310009, 中国"), "洞桥", "富阳区洞桥镇洞桥村陈林自然村", "杭州")
    assert not same_place(hit("上仓桥, 中河南路, 紫阳街道, 上城区, 杭州市, 中国", category="highway"), "仓桥", "城厢街道城河上", "杭州")
    assert not same_place(hit("杭州动物园, 虎跑路, 西湖街道, 西湖区, 杭州市, 中国"), "龙井", "西湖区凤篁岭上", "杭州")


def test_namesake_elsewhere_is_refused():
    assert not same_place(hit("观音桥, 五常街道, 余杭区, 杭州市, 中国"), "观音桥", "仁和街道东风村獐山桥自然村", "杭州")
    assert not same_place(hit("汇丰银行大楼, 陆家嘴环路, 陆家嘴, 陆家嘴街道, 浦东新区, 上海市, 中国"), "汇丰银行大楼", "中山东一路10～12号", "上海")


def test_name_or_house_number_is_accepted():
    assert same_place(hit("安乐塔, 安乐路, 南渠社区, 余杭街道, 余杭区, 杭州市, 中国"), "安乐塔", "余杭区", "杭州")
    assert same_place(hit("上海市公安局, 185, 福州路, 外滩街道, 黄浦区, 上海市, 中国"), "总巡捕房", "福州路185号", "上海")


def test_wrong_number_or_whole_road_is_refused():
    assert not same_place(hit("福州路, 外滩街道, 黄浦区, 上海市, 中国", category="highway", rank=26), "总巡捕房", "福州路185号", "上海")
