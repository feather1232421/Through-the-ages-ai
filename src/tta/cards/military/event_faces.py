"""Chinese display text for the read-only event and territory catalog.

These summaries follow docs/cards/age-*.md. They do not implement event effects.
"""

EVENT_FACES: dict[str, tuple[str, str]] = {
    # Age A
    "development_of_warfare": ("军事的发展", "每名有未使用工人的玩家，可以立即免费建造 1 个战士。"),
    "development_of_religion": ("宗教的发展", "每名有未使用工人的玩家，可以立即免费建造 1 个 A 时代寺庙。"),
    "development_of_agriculture": ("农业的发展", "每个文明获得 2 食物。"),
    "development_of_science": ("科学的发展", "每个文明获得 2 科技点。"),
    "development_of_crafts": ("工艺的发展", "每个文明获得 2 资源。"),
    "development_of_settlement": ("殖民的发展", "每个文明免费增加 1 人口。"),
    "development_of_politics": ("政治的发展", "每名玩家抽 3 张军事牌。"),
    "development_of_trade_routes": ("商路的发展", "每个文明获得 1 科技点、1 食物和 1 资源。"),
    "development_of_civilization": ("文明的发展", "每个文明可选择增加人口、建造农场／矿山／城市建筑，或发展科技；本次支付的食物、资源或科技点减少 1。"),
    "development_of_markets": ("市场的发展", "每个文明选择获得 2 食物或 2 资源。"),
    "development_of_planning": ("规划的发展", "从开局未用于组成当前事件堆的 A 时代事件中随机抽 3 张作为候选；每名玩家为自己的文明选择并执行其中一个效果，多名玩家可以选择同一效果。"),
    # Age I
    "barbarians": ("蛮族入侵", "文化最高者若属于军力最弱者之一，失去 1 人口。"),
    "foray": ("劫掠", "军力最强的两名文明各得合计 3 食物／资源。"),
    "raiders": ("强盗", "军力最弱的两名文明各失去合计 2 食物／资源。"),
    "pestilence": ("瘟疫", "每个文明失去 1 人口。"),
    "rats": ("鼠害", "每个文明失去全部储存食物。"),
    "scientific_breakthrough": ("科学突破", "每个文明立即获得等于自身科技增速的科技点。"),
    "new_deposits": ("新的矿脉", "每个文明立即生产资源，忽略腐败。"),
    "good_harvest": ("丰收", "每个文明立即生产食物，忽略腐败与消耗。"),
    "rebellion": ("叛乱", "每个文明按其不满工人立即支付 2 倍内政行动点。"),
    "border_conflict": ("边境冲突", "军力最弱者自毁一座城市建筑／农场／矿山，军力最强者得 3 资源。"),
    "crusades": ("十字军东征", "军力最强者得 4 文化，最弱者失去 4 文化。"),
    "reign_of_terror": ("暴政", "军力最弱者失去 1 人口。"),
    "uncertain_borders": ("边界分歧", "军力最强者从最弱者的黄色银行取 1 黄标。"),
    "immigration": ("移民", "幸福最高的所有文明各增加 1 人口。"),
    "cultural_influence": ("文化影响", "每个文明立即获得等于自身文化增速的文化点。"),
    "dark_ages": ("黑暗时代", "科技点超过 4 的文明失去超出部分的一半（向上取整）。"),
    "knowledge_of_the_ancients": ("先祖智慧", "每座已完成奇观得 1 科技点，未完成奇观另得 1 资源；A 时代奇观奖励翻倍。"),
    "call_to_arms": ("冲锋号角", "最弱者失去2内政行动抓2军事牌，若不为2人局，次弱者失去1内政行动，抓1军事牌。"),
    # Age II
    "politics_of_strength": ("政治力量", "军力最强者摸 5 张军事牌，最弱者弃 3 张；终局时代改为文化得失（+5/-3）。"),
    "popularization_of_science": ("科普教育", "每个文明获得等于自身科技增速的文化。"),
    "independence_declaration": ("独立宣言", "军力最弱者失去一块殖民地，由该玩家选择哪一块。"),
    "emigration": ("移民出境", "每个文明失去一半不满工人（向上取整），退回黄色银行。"),
    "crime_wave": ("犯罪率飙升", "军力最弱的两个文明各失去 3 文化并移除 1 蓝标。"),
    "national_pride": ("民族骄傲", "文化最高者得 5 文化。"),
    "civil_unrest": ("国内动荡", "每个文明按不满工人数每名失去 4 文化；不满最多者另移除 1 蓝标，如果所有人都没有不满工人则不结算。"),
    "terrorism": ("恐怖主义", "文化最低者分别摧毁其他每个文明的一座城市建筑。"),
    "ravages_of_time": ("岁月摧残", "每人将一座 A／I 时代已完成奇观翻面，失去原有效果，改为文化增速 +2。"),
    "prosperity": ("繁荣", "每个文明按幸福点数获得食物，最多 8。"),
    "iconoclasm": ("圣像破坏", "在任领袖若不是当前时代，须将其移除。"),
    "economic_progress": ("经济增长", "每个文明立即依次结算腐败、资源生产、食物消耗、食物生产。"),
    "international_agreement": ("国际条约", "军力最强者可放弃下次政治行动，从牌列拿总计至多 5 内政行动成本的牌。"),
    "cold_war": ("冷战", "军力最强的两个文明各得 6 科技。"),
    "refugees": ("难民", "军力最强者得 3 文化并增 1 人口，最弱者失去 3 文化和 1 人口。"),
    "arms_industry": ("军火产业", "比较步兵、骑兵、炮兵最高科技等级，各项并列最高者得 2 资源。"),
    "freedom_of_movement": ("迁徙自由", "每个文明可将一名工人从一张科技牌移到另一张，若新位置建造费较高需补差额。"),
    "international_negotiations": ("国际谈判", "翻出者在 3 食物、3 资源、3 科技中选一种，最强者从最弱者夺取；只能选最弱者至少有 3 的项目。"),
    # Age III
    "impact_of_population": ("人口的影响", "每个超过 10 名满足工人的文明，每超过 1 个，得 2 文化。"),
    "impact_of_wonders": ("奇迹的影响", "每座已完成奇观按时代得文化：A／I／II／III 分别 5／4／3／2。"),
    "impact_of_colonies": ("殖民的影响", "每块殖民地得 3 文化。"),
    "impact_of_competition": ("竞争的影响", "每个军事单位和竞技场单位的每个等级得 1 文化。"),
    "impact_of_agriculture": ("农业的影响", "按食物产量得文化；若产量超过消耗，额外得 4 文化。"),
    "impact_of_progress": ("发展的影响", "政体及蓝色特殊科技每级得 2 文化。"),
    "impact_of_industry": ("工业的影响", "按矿山生产的资源得文化，不计其他来源。"),
    "impact_of_science": ("科学的影响", "按科技增速排名计分：4 人 15／10／5／0，3 人 14／7／0，2 人 10／0；平手依规则处理。"),
    "impact_of_technology": ("技术的影响", "每项 III 级科技得 4 文化；短局改按 II 级科技。"),
    "impact_of_happiness": ("幸福的影响", "每个幸福点得 2 文化，最多 16；每名不满工人失去 2 文化。"),
    "impact_of_architecture": ("建筑的影响", "城市建筑每级得 1 文化。"),
    "impact_of_strength": ("军事的影响", "按相对军力排名计分：4 人 15／10／5／0，3 人 14／7／0，2 人 10／0；平手依规则处理。"),
    "impact_of_government": ("政体的影响", "每个内政行动点得 2 文化，每个军事行动点得 1 文化。"),
    "impact_of_variety": ("多样化的影响", "每种军事单位、城市建筑和蓝色特殊科技各得 2 文化。"),
    "impact_of_balance": ("平衡的影响", "在科技、文化、食物、资源四种产量中取最小值并乘 2 得文化；不计腐败和消耗。"),
    "impact_of_harmony": ("和谐的影响", "农场与矿山总数、城市建筑数、军事单位数取最小值，每个得 4 文化。"),
    "impact_of_culture": ("文化的影响", "按文化增速排名计分：4 人 15／10／5／0，3 人 14／7／0，2 人 10／0；平手依规则处理。"),
}


TERRITORY_FACES: dict[str, tuple[str, str]] = {
    # Age I
    "developed_territory": ("发达的地区", "殖民奖励：3 科技点、1 黄标、1 蓝标。"),
    "vast_territory": ("广袤的地区", "殖民奖励：3 食物、3 黄标，扣 1 蓝标。"),
    "wealthy_territory": ("富饶的地区", "殖民奖励：6 资源、3 蓝标。"),
    "inhabited_territory": ("适宜居住的地区", "殖民奖励：2 黄标，立即增加 1 人口；标记转移细节待核对。"),
    "historic_territory": ("历史性的地区", "殖民奖励：6 文化与幸福。"),
    "strategic_territory": ("战略性的地区", "殖民奖励：2 军力、从当前时代牌堆摸 3 张军事牌。"),
    # Age II
    "vast_territory_ii": ("广袤的地区", "殖民奖励：4 食物、4 黄标，扣 1 蓝标。"),
    "inhabited_territory_ii": ("适宜居住的地区", "殖民奖励：3 黄标，立即增加 2 人口。"),
    "wealthy_territory_ii": ("富饶的地区", "殖民奖励：9 资源、4 蓝标。"),
    "historic_territory_ii": ("历史性的地区", "殖民奖励：11 文化、2 幸福。"),
    "strategic_territory_ii": ("战略性的地区", "殖民奖励：从当前时代牌堆摸 5 张军事牌、4 军力。"),
    "developed_territory_ii": ("发达的地区", "殖民奖励：5 科技点、2 黄标、2 蓝标。"),
    "autonomous_territory": ("自治的地区", "殖民时从 4 科技、5 资源、6 食物、7 文化中选一项；增加 1 白点和 1 红点，失去 2 蓝箱。"),
}


# Printed reward symbols for the catalog preview. These are display data, not
# implemented colonization effects. Each slot contains (symbol kind, amount).
TERRITORY_REWARDS: dict[str, dict[str, tuple[tuple[str, int], ...]]] = {
    "developed_territory": {"center": (("science", 3),), "left": (("yellow", 1),), "right": (("blue", 1),)},
    "vast_territory": {"center": (("food", 3),), "left": (("yellow", 3),), "right": (("blue_loss", 1),)},
    "wealthy_territory": {"center": (("ore", 6),), "lower": (("blue", 3),)},
    "inhabited_territory": {"center": (("population", 1),), "lower": (("yellow", 2),)},
    "historic_territory": {"center": (("culture", 6),), "lower": (("happiness", 1),)},
    "strategic_territory": {"center": (("military_cards", 3),), "lower": (("strength", 2),)},
    "vast_territory_ii": {"center": (("food", 4),), "left": (("yellow", 4),), "right": (("blue_loss", 1),)},
    "inhabited_territory_ii": {"center": (("population", 2),), "lower": (("yellow", 3),)},
    "wealthy_territory_ii": {"center": (("ore", 9),), "lower": (("blue", 4),)},
    "historic_territory_ii": {"center": (("culture", 11),), "lower": (("happiness", 2),)},
    "strategic_territory_ii": {"center": (("military_cards", 5),), "lower": (("strength", 4),)},
    "developed_territory_ii": {"center": (("science", 5),), "left": (("yellow", 2),), "right": (("blue", 2),)},
    "autonomous_territory": {
        "center": (("science", 4), ("ore", 5), ("food", 6), ("culture", 7)),
        "left": (("white", 1),), "lower": (("blue_loss", 2),), "right": (("red", 1),),
    },
}
