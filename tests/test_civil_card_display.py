"""Human-readable technology tooltips derive from authoritative rule data."""

from tta.cards.civil.age_i_mix import BASE_DECK
from tta.cards.civil.age_ii_mix import LEADER_POOL as AGE_II_LEADERS, WONDER_POOL as AGE_II_WONDERS
from tta.cards.civil.age_iii_mix import LEADER_POOL as AGE_III_LEADERS, WONDER_POOL as AGE_III_WONDERS
from tta.cards.civil.display import civil_card_display


def display_rules(card_id: str) -> str:
    card = next(card for card in BASE_DECK if card.id == card_id)
    return civil_card_display(card).rules_zh


def test_worker_and_military_technology_tooltips():
    irrigation = display_rules("irrigation")
    assert "科技子类型：农场" in irrigation
    assert "每名工人 4 矿石" in irrigation
    assert "每个蓝箱代表 2 粮食" in irrigation

    alchemy = display_rules("alchemy")
    assert "科技子类型：实验室" in alchemy
    assert "每名工人提供：科技增速 +2" in alchemy

    swordsmen = display_rules("swordsmen")
    assert "科技子类型：步兵" in swordsmen
    assert "每个单位 3 矿石" in swordsmen
    assert "每个单位提供：军力 +2" in swordsmen


def test_government_and_special_technology_tooltips():
    theocracy = display_rules("theocracy")
    assert "和平演变：6 科技点" in theocracy
    assert "革命：1 科技点" in theocracy
    assert "4 个内政行动，3 个军事行动" in theocracy
    assert "额外效果：文化增速 +1，军力 +1，笑脸 +1" in theocracy

    assert "持续效果：内政行动 +1" in display_rules("code_of_laws")
    masonry = display_rules("masonry")
    assert "A/I/II/III 城市建筑费用减免：0/1/1/1" in masonry
    assert "最多建造 2 个奇观阶段" in masonry
    cartography = display_rules("cartography")
    assert "军力 +1" in cartography
    assert "殖民点数 +2" in cartography


def test_age_ii_and_iii_leaders_and_wonders_have_chinese_names():
    for card in (*AGE_II_LEADERS, *AGE_II_WONDERS,
                 *AGE_III_LEADERS, *AGE_III_WONDERS):
        name = civil_card_display(card).name_zh
        assert name != card.name_en, card.id
        assert any('\u4e00' <= character <= '\u9fff' for character in name), card.id


def test_red_cross_tooltip_describes_food_and_assistance_limit():
    card = next(card for card in AGE_III_WONDERS
                if card.id == "international_red_cross")
    # Ignore spacing; exact wording and icon placement are presentation choices.
    rules = "".join(civil_card_display(card).rules_zh.split())
    assert "每位其他玩家每回合最多建造一阶段" in rules
    assert "1个内政行动" in rules and "3🍚" in rules
    assert "实际建造者立即获得6🪉" in rules
    assert "全场每个殖民地使奇观拥有者获得1🪉" in rules
