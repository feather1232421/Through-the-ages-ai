"""Chinese display metadata for civil cards.

Rules continue to live in the engine.  These strings explain printed cards to
humans and explicitly distinguish playable effects from placeholders.
"""

from dataclasses import dataclass
from tta.cards.symbols import SYMBOLS

from tta.cards.civil.action_cards import IMPLEMENTED_ACTION_CARD_IDS
from tta.cards.civil.technology_registry import CIVIL_TECHNOLOGIES_BY_ID
from tta.cards.models import (
    CIVIL_WORKER_TECHNOLOGY_KINDS,
    MILITARY_UNIT_TECHNOLOGY_KINDS,
    CivilCard,
    CivilKind,
    TechnologyDefinition,
    TechnologyKind,
)


@dataclass(frozen=True)
class CivilCardDisplay:
    name_zh: str
    rules_zh: str = ""


_NAMES_ZH = {
    # Age A leaders.
    "homer": "荷马",
    "moses": "摩西",
    "alexander": "亚历山大大帝",
    "aristotle": "亚里士多德",
    "hammurabi": "汉谟拉比",
    "julius_caesar": "尤利乌斯·凯撒",
    "ashoka": "阿育王",
    "cleopatra": "克利奥佩特拉",
    "sun_tzu": "孙子",
    "confucius": "孔子",
    "boudica": "布狄卡",
    "hippocrates": "希波克拉底",
    # Age A wonders.
    "library_of_alexandria": "亚历山大图书馆",
    "pyramids": "金字塔",
    "colossus": "罗德岛太阳神巨像",
    "hanging_gardens": "空中花园",
    "colosseum": "罗马斗兽场",
    "roman_roads": "罗马大道",
    "stonehenge": "巨石阵",
    "acropolis": "雅典卫城",
    # Age A actions.
    "urban_growth": "城市发展",
    "rich_land": "沃土",
    "frugality": "省吃俭用",
    "engineering_genius": "工程天才",
    "stockpile": "库存物资",
    "cultural_heritage": "文化遗产",
    "patriotism": "爱国主义",
    # Age I leaders.
    "joan_of_arc": "圣女贞德",
    "christopher_columbus": "克里斯托弗·哥伦布",
    "leonardo_da_vinci": "莱昂纳多·达芬奇",
    "michelangelo": "米开朗基罗",
    "frederick_barbarossa": "腓特烈·巴巴罗萨",
    "genghis_khan": "成吉思汗",
    "isabella_of_castile": "伊莎贝拉一世",
    "nostradamus": "诺斯特拉德玛思",
    "jan_zizka": "杨·杰士卡",
    "saladin": "萨拉丁",
    "eleanor_of_aquitaine": "阿基坦的埃莉诺",
    "johannes_gutenberg": "约翰内斯·古登堡",
    # Age I wonders.
    "universitas_carolina": "布拉格查理大学",
    "great_wall": "长城",
    "taj_mahal": "泰姬陵",
    "st_peters_basilica": "圣彼得大教堂",
    "machu_picchu": "马丘比丘古城",
    "himeji_castle": "姬路城",
    "forbidden_city": "紫禁城",
    "silk_road": "丝绸之路",
    # Age I technologies.
    "monarchy": "君主制政体",
    "theocracy": "神权政体",
    "swordsmen": "剑士",
    "knights": "骑士",
    "printing_press": "印刷术",
    "alchemy": "炼金术",
    "theology": "神学",
    "bread_and_circuses": "面包和马戏",
    "drama": "戏剧",
    "iron": "铁矿",
    "irrigation": "灌溉",
    "code_of_laws": "法典",
    "masonry": "砖石建筑",
    "warfare": "战争机构",
    "cartography": "制图学",
    # Age I actions.
    "rich_land_i": "沃土",
    "urban_growth_i": "城市发展",
    "frugality_i": "省吃俭用",
    "engineering_genius_i": "工程天才",
    "patriotism_i": "爱国主义",
    "cultural_heritage_i": "文化遗产",
    "breakthrough": "突破",
    "reserves": "储备物资",
    # Age II technologies.
    "selective_breeding": "选择性育种",
    "coal": "煤矿",
    "scientific_method": "科学理论",
    "organized_religion": "组织化宗教",
    "team_sports": "团队体育",
    "journalism": "新闻业",
    "opera": "歌剧",
    "riflemen": "火枪手",
    "cavalrymen": "近代骑兵",
    "cannon": "加农炮",
    "republic": "共和制政体",
    "constitutional_monarchy": "君主立宪政体",
    "strategy": "战略",
    "justice_system": "司法体系",
    "navigation": "航海学",
    "architecture": "建筑学",
    # Age II actions.
    "breakthrough_ii": "突破",
    "efficient_upgrade_ii": "飞速发展",
    "engineering_genius_ii": "工程天才",
    "frugality_ii": "省吃俭用",
    "patriotism_ii": "爱国主义",
    "reserves_ii": "储备物资",
    "revolutionary_idea_ii": "革命理念",
    "rich_land_ii": "沃土",
    "urban_growth_ii": "城市发展",
    "wave_of_nationalism_ii": "民族主义浪潮",
    # Age II leaders and wonders. Printed effects remain placeholders.
    "james_cook": "詹姆斯·库克",
    "maximilien_robespierre": "马克西米连·罗伯斯庇尔",
    "johann_sebastian_bach": "J·S·巴赫",
    "isaac_newton": "艾萨克·牛顿",
    "william_shakespeare": "威廉·莎士比亚",
    "napoleon_bonaparte": "拿破仑·波拿巴",
    "antoni_gaudi": "安东尼·高第",
    "charles_darwin": "查尔斯·达尔文",
    "james_watt": "詹姆斯·瓦特",
    "alfred_nobel": "阿尔弗雷德·诺贝尔",
    "catherine_the_great": "叶卡捷琳娜女皇",
    "maria_theresa": "玛丽娅·特蕾莎",
    "ocean_liner_service": "远洋邮轮",
    "kremlin": "克里姆林宫",
    "eiffel_tower": "埃菲尔铁塔",
    "transcontinental_railroad": "跨洲铁路",
    "harvard_college": "哈佛学院",
    "statue_of_liberty": "自由女神像",
    "louvre_museum": "卢浮宫博物馆",
    "suez_canal": "苏伊士运河",
    # Age III technologies.
    "mechanized_agriculture": "机械化农业",
    "oil": "油矿",
    "computers": "计算机",
    "professional_sports": "体育竞技",
    "multimedia": "多媒体",
    "movies": "电影",
    "modern_infantry": "现代步兵",
    "tanks": "坦克",
    "rockets": "火箭",
    "air_forces": "战斗机",
    "communism": "共产主义政体",
    "fundamentalism": "原教旨主义政体",
    "democracy": "民主制政体",
    "military_theory": "军事理论",
    "civil_service": "行政服务",
    "satellites": "人造卫星",
    "engineering": "工程学",
    # Age III actions.
    "efficient_upgrade_iii": "飞速发展",
    "endowment_for_the_arts": "艺术培养",
    "engineering_genius_iii": "工程天才",
    "military_build_up": "军事积累",
    "patriotism_iii": "爱国主义",
    "reserves_iii": "储备物资",
    "revolutionary_idea_iii": "革命理念",
    "urban_growth_iii": "城市发展",
    # Age III leaders and wonders. Printed effects remain placeholders.
    "mahatma_gandhi": "圣雄甘地",
    "bill_gates": "比尔·盖茨",
    "sid_meier": "席德·梅尔",
    "winston_churchill": "温斯顿·丘吉尔",
    "albert_einstein": "阿尔伯特·爱因斯坦",
    "charlie_chaplin": "查理·卓别林",
    "marie_curie_sklodowska": "居里夫人",
    "marlene_dietrich": "玛琳·黛德丽",
    "steve_jobs": "史蒂夫·乔布斯",
    "nelson_mandela": "纳尔逊·曼德拉",
    "pierre_de_coubertin": "皮埃尔·德·顾拜旦",
    "ian_fleming": "伊恩·弗莱明",
    "fast_food_chains": "快餐连锁",
    "first_space_flight": "首次太空飞行",
    "hollywood": "好莱坞",
    "internet": "互联网",
    "empire_state_building": "帝国大厦",
    "united_nations": "联合国",
    "international_red_cross": "国际红十字会",
    "manhattan_project": "曼哈顿计划",
}

_ACTION_RULES_ZH = {
    "urban_growth": "建造或升级一个城市建筑，少支付 1 资源。",
    "rich_land": "建造或升级一个农场或矿山，少支付 1 资源。",
    "frugality": "增加人口；支付人口费用后获得 1 食物。",
    "engineering_genius": "建造一个奇观阶段，少支付 2 资源。",
    "stockpile": "获得 1 食物和 1 资源。",
    "cultural_heritage": "获得 1 科技点和 4 文化点。",
    "patriotism": "本回合获得 1 个军事建造临时资源和 1 个临时军事行动。",
    "rich_land_i": "建造或升级一个农场或矿山，少支付 2 资源。",
    "urban_growth_i": "建造或升级一个城市建筑，少支付 2 资源。",
    "frugality_i": "增加人口；支付后获得 2 食物。",
    "engineering_genius_i": "建造一个奇观阶段，少支付 3 资源。",
    "patriotism_i": "本回合获得 2 个军事建造临时资源和 1 个临时军事行动。",
    "cultural_heritage_i": "获得 2 科技点和 2 文化点。",
    "breakthrough": "发展一项科技；支付后获得 2 科技点。",
    "reserves": "获得 2 食物或 2 资源。",
    "breakthrough_ii": "发展一项科技；支付后获得 3 科技点。",
    "efficient_upgrade_ii": "升级一个农场、矿山或城市建筑，少支付 3 资源。",
    "engineering_genius_ii": "建造一个奇观阶段，少支付 4 资源。",
    "frugality_ii": "增加人口；支付后获得 3 食物。",
    "patriotism_ii": "本回合获得 3 个军事建造临时资源和 1 个临时军事行动。",
    "reserves_ii": "获得 3 食物或 3 资源。",
    "revolutionary_idea_ii": "立即获得 4 科技点。",
    "rich_land_ii": "建造或升级一个农场或矿山，少支付 3 资源。",
    "urban_growth_ii": "建造或升级一个城市建筑，少支付 3 资源。",
    "wave_of_nationalism_ii": "本回合每有一个军力高于你的文明，获得临时军事建造资源：2／3／4 人局分别为 6／3／2。",
    "efficient_upgrade_iii": "升级一个农场、矿山或城市建筑，少支付 4 资源。",
    "endowment_for_the_arts": "每有一个当前文化点数高于你的文明，立即获得文化点：2／3／4 人局分别为 6／3／2。",
    "engineering_genius_iii": "建造一个奇观阶段，少支付 5 资源。",
    "military_build_up": "本回合每有一个军力高于你的文明，获得临时军事建造资源：2／3／4 人局分别为 8／5／3。",
    "patriotism_iii": "本回合获得 4 个军事建造临时资源和 1 个临时军事行动。",
    "reserves_iii": "获得 4 食物或 4 资源。",
    "revolutionary_idea_iii": "立即获得 6 科技点。",
    "urban_growth_iii": "建造或升级一个城市建筑，少支付 4 资源。",
}

_WONDER_RULES_ZH = {
    "empire_state_building": (
        f"建成时，比较你与所有对手的科技增速{SYMBOLS['science']}、文化增速{SYMBOLS['culture']}、军力{SYMBOLS['strength']}、粮食产量{SYMBOLS['food']}和矿石产量{SYMBOLS['ore']}。"
        f"每项严格高于所有对手时，2／3／4人局分别获得7／8／9{SYMBOLS['culture']}。"
    ),
    "united_nations": (
        "建成时，比较你的已完成奇观数、蓝色特殊科技数和拥有的城市建筑类别数，"
        f"取最大数量，每个获得4{SYMBOLS['culture']}。"
        "然后，你可以展示军事手牌中的一张III时代事件牌，让全体文明立即按该事件结算；"
        "牌仍留在你手中，之后仍可正常放置。"
    ),
    "manhattan_project": (
        f"军力 +13。建成时，立即获得与你当前科技增速{SYMBOLS['science']}相同的文化分{SYMBOLS['culture']}。"
        "包含所有科技增速来源，不按库存科技点计分，不增加文化增速。"
    ),
    "internet": (
        f"建成时，根据你的城市建筑提供的科技增速{SYMBOLS['science']}、文化增速{SYMBOLS['culture']}和军力{SYMBOLS['strength']}，"
        f"立即获得三者总和的文化分{SYMBOLS['culture']}。"
    ),
    "hollywood": (
        f"建成时，根据剧院{SYMBOLS['theater']}和图书馆{SYMBOLS['library']}提供的文化增速{SYMBOLS['culture']}，立即获得其两倍的文化分{SYMBOLS['culture']}。"
    ),
    "first_space_flight": (
        "建成时，每张已打出的科技牌按其时代等级立即给予文化分。"
    ),
    "fast_food_chains": (
        f"建成时，农场{SYMBOLS['farm']}或矿山{SYMBOLS['mine']}上的每个工人立即给予{SYMBOLS['culture']}2，"
        f"城市建筑或军事单位科技上的每个工人立即给予{SYMBOLS['culture']}1。"
    ),
    "louvre_museum": (
        "文化增速 +2。建成时保留阶段上的蓝箱，每个蓝箱额外提供文化增速 +1。"
        f"在你的行动阶段可将任意数量的这些蓝箱归还蓝银行，每个换取{SYMBOLS['ore']}2，"
    ),
    "harvard_college": (
        "文化增速 +1；科技增速 +3。每回合限一次，你可以打出一张本回合拿取的行动牌；"
    ),
    "suez_canal": (
        "建成时，你可以殖民军事手牌中的一张地区牌。"
        f"你的每个殖民地额外生产{SYMBOLS['ore']}1。"
    ),
    "statue_of_liberty": "获得3个人口黄点。你的政体额外生产与其时代等级相同的文化分。",
    "ocean_liner_service": f"每回合限一次，在你的行动阶段免费增加1人口，不支付行动点与{SYMBOLS['food']}。",
    "kremlin": "文化增速 +2；幸福度 −1；内政行动 +1；军事行动 +1。",
    "eiffel_tower": "文化增速 +4；幸福度 +1。",
    "transcontinental_railroad": f"军力 +5。你最高级的有工人矿山{SYMBOLS['mine']}额外生产1个蓝箱。",
    "silk_road": (
        "文化增速 +2；科技增速 +1。在你的回合打出的第一张行动牌收益 +1，"
        "从建成第一阶段起生效，建成当回合从之后打出的第一张行动牌开始计算。"
        "各项数值收益或费用减免各 +1；"
        "爱国主义的临时红点与资源均 +1，比较其他文明的收益先计算再 +1。"
    ),
    "himeji_castle": (
        "文化增速 +2；军力 +2。结算战争或侵略时，可选择一个自己的军事单位，"
        f"临时增加该单位的军力；若你为进攻方获得 3{SYMBOLS['culture']}，防守方则临时额外获得3{SYMBOLS['strength']}。"
        "结算后牺牲所选单位，返回人口银行。"
    ),
    "acropolis": (
        "文化增速 +1；军力 +1；每类城市建筑人数上限 +1。"
        f"每座城市建筑使和平演变政体少支付 1{SYMBOLS['science']}。"
    ),
    "roman_roads": (
        f"获得 1 个人口黄点和 1 个蓝箱。时代 I 额外生产 1{SYMBOLS['ore']}；"
        f"时代 II 额外生产 1{SYMBOLS['science']}；之后的时代额外生产 2{SYMBOLS['culture']}。"
    ),
    "pyramids": "内政行动 +1。",
    "universitas_carolina": "文化增速 +1；科技增速 +2。",
    "machu_picchu": (
        f"获得1个蓝箱。你最高级的A或I时代农场{SYMBOLS['farm']}和矿场{SYMBOLS['mine']}，"
        "各额外生产1个蓝箱。"
    ),
    "forbidden_city": "内政行动 +1。最多忽略2个不满工人，不增加幸福度；超过2个的部分仍需可用工人补足。",
    "taj_mahal": "文化增速 +3；蓝箱 +1。本回合替换过领袖时，从牌列拿取本牌少支付2个内政行动（最低0）。",
    "st_peters_basilica": (
        "文化增速 +2；幸福度 +1。每个原本提供至少1笑脸的其他卡牌或建筑工人，"
        "额外提供1笑脸。"
    ),
    "great_wall": f"文化增速 +1；幸福度 +1；每个步兵{SYMBOLS['infantry']}和炮兵{SYMBOLS['artillery']}单位额外提供1额外军力。",
    "library_of_alexandria": (
        "科技增速 +1、文化增速 +1；内政手牌与军事手牌上限各 +1。"
    ),
    "colossus": "军力 +2；殖民点数 +1；在时代 II 和时代 III 开始时，你抓取 3 张军事牌。",
    "hanging_gardens": f"文化增速 +1；幸福度 +2；完成时获得 2{SYMBOLS['food']}。",
    "stonehenge": (
        "文化增速 +1；幸福度 +1。每完成一个阶段，立即获得与该阶段"
        f"印刷费用相同数量的{SYMBOLS['science']}。"
    ),
    "colosseum": (
        f"军事行动 +1；幸福度 +1。发展步兵{SYMBOLS['infantry']}和骑兵{SYMBOLS['cavalry']}科技时，"
        f"减少与其等级相同点数的{SYMBOLS['science']}。每当你如此执行，获得 2 {SYMBOLS['culture']}。"
    ),
    "international_red_cross": (
        "其他玩家也可以参与建造该奇观，但每位其他玩家每回合最多建造一阶段，"
        f"支付1个内政行动及3{SYMBOLS['food']}。每完成一个阶段，实际建造者立即获得6{SYMBOLS['culture']}。"
        f"建成时，全场每个殖民地使奇观拥有者获得1{SYMBOLS['culture']}。"
    ),
}

IMPLEMENTED_TECH_CARD_IDS = frozenset(CIVIL_TECHNOLOGIES_BY_ID)

_LEADER_RULES_ZH = {
    "ian_fleming": (
        f"最高级的在岗图书馆{SYMBOLS['library']}和剧院{SYMBOLS['theater']}，"
        f"分别按各自卡牌时代等级额外生产等量{SYMBOLS['culture']}，每类只取一座。"
        "在你的政治行动阶段开始时，可以查看一名其他玩家的军事手牌；"
        "不能连续两回合选择同一名玩家。查看时的手牌由你私下记录，可在之后重看。"
    ),
    "pierre_de_coubertin": (
        f"每名在岗竞技场{SYMBOLS['arena']}工人额外生产2{SYMBOLS['culture']}。"
        "每局限一次，在政治行动阶段前可宣布举办奥林匹克运动会："
        f"立即获得8{SYMBOLS['culture']}；在你的下一回合开始前，"
        f"打出战争或侵略牌的玩家损失8{SYMBOLS['culture']}。"
    ),
    "nelson_mandela": (
        f"内政行动点+1；文化增速+2{SYMBOLS['culture']}。"
        "若拿取本牌时没有不满工人，额外支付3个内政行动点。"
        f"回合结束时，按文明当前幸福度{SYMBOLS['happiness']}（上限8）"
        f"超过所需幸福度的点数，获得等量{SYMBOLS['culture']}。"
    ),
    "steve_jobs": (
        f"最高级的一名在岗实验室{SYMBOLS['lab']}工人，按实验室时代等级提供等量"
        f"幸福度{SYMBOLS['happiness']}。"
        f"每当你发展一项科技，可选择支付1{SYMBOLS['ore']}，获得4{SYMBOLS['culture']}。"
    ),
    "marlene_dietrich": (
        f"当前最高级且有工人的剧院{SYMBOLS['theater']}，每名工人额外生产1{SYMBOLS['culture']}"
        f"并提供1{SYMBOLS['happiness']}。"
        f"组成阵型时，你的一个步兵{SYMBOLS['infantry']}、骑兵{SYMBOLS['cavalry']}"
        f"或炮兵{SYMBOLS['artillery']}单位可算作两个；单位自身军力不翻倍，殖民时也适用。"
    ),
    "marie_curie_sklodowska": (
        f"最高级的在岗矿山{SYMBOLS['mine']}按时代等级额外生产等量科技增速{SYMBOLS['science']}；"
        f"最高级的在岗实验室{SYMBOLS['lab']}按时代等级额外提供等量军力{SYMBOLS['strength']}。"
        f"居里夫人的文化增速{SYMBOLS['culture']}取上述两项等级数值较高者，各只计算一次。"
    ),
    "charlie_chaplin": (
        f"幸福度+2{SYMBOLS['happiness']}。"
        f"你最高级的一名在岗剧院{SYMBOLS['theater']}工人，提供两倍的文化增速{SYMBOLS['culture']}。"
    ),
    "albert_einstein": (
        f"有工人的最高级实验室{SYMBOLS['lab']}或图书馆{SYMBOLS['library']}，"
        f"按其时代等级额外提供等量科技增速{SYMBOLS['science']}，只取最高值一次。"
        f"每当你成功发展一项科技，获得3{SYMBOLS['culture']}。"
    ),
    "winston_churchill": (
        f"在你的回合限一次，选择获得3{SYMBOLS['culture']}；"
        f"或获得3{SYMBOLS['science']}临时科技点（仅用于研发军事单位科技）"
        f"和3{SYMBOLS['ore']}临时军事资源（仅用于建造／升级军事单位）。"
    ),
    "sid_meier": (
        f"每座实验室{SYMBOLS['lab']}按其卡牌时代等级额外提供等量文化增速{SYMBOLS['culture']}，"
        f"但每座实验室的科技增速{SYMBOLS['science']}减少1。"
    ),
    "bill_gates": (
        f"每座实验室{SYMBOLS['lab']}按其卡牌时代等级额外生产等量{SYMBOLS['ore']}。"
        f"比尔·盖茨离场或游戏结束时，按这部分额外矿石产量获得等量{SYMBOLS['culture']}。"
    ),
    "mahatma_gandhi": (
        f"文化增速+2{SYMBOLS['culture']}。"
        "你不能发起侵略或战争；对手向你发起侵略或战争时，须额外支付3个军事行动点。"
    ),
    "alfred_nobel": (
        f"军力+2{SYMBOLS['strength']}，科技增速+2{SYMBOLS['science']}。"
        "替换诺贝尔时不返还内政行动点，改为永久设立诺贝尔奖："
        f"此后任一文明在同一回合发展至少2项科技，该文明在回合结束时获得4{SYMBOLS['culture']}。"
        "其他非替换离场不会设立奖项。"
    ),
    "james_watt": (
        f"发展II时代农场{SYMBOLS['farm']}／矿山{SYMBOLS['mine']}科技少付2{SYMBOLS['science']}，"
        f"建造费用少付2{SYMBOLS['ore']}；III时代分别少付4。"
        f"瓦特离场时，在最高级的在岗农场与矿山中，按实际单工人产量较高者获得等量{SYMBOLS['culture']}。"
    ),
    "maria_theresa": (
        f"每增加或获得人口，获得1{SYMBOLS['science']}和1{SYMBOLS['culture']}。"
        f"在你的行动阶段开始时，获得1{SYMBOLS['ore']}临时军事资源，"
        "若你是军力最低的两名文明之一，则改为获得3；2人局为军力最低时触发。"
        "临时资源仅用于建造或升级军事单位，回合结束清空。"
    ),
    "charles_darwin": (
        f"每座寺庙{SYMBOLS['temple']}提供的幸福度-1；"
        f"每座实验室{SYMBOLS['lab']}和图书馆{SYMBOLS['library']}额外生产1{SYMBOLS['culture']}。"
        "从牌列拿取科技牌少花1内政行动点，最低仍花1点。"
    ),
    "antoni_gaudi": (
        f"发展城市建筑科技时，每种已有工人的其他城市建筑类别让你少支付1{SYMBOLS['science']}。"
        f"每种有工人的城市建筑类别，其中最高级的建筑额外生产1{SYMBOLS['culture']}文化；"
    ),
    "catherine_the_great": (
        f"文化增速+2{SYMBOLS['culture']}，军事行动点+1。"
        f"每局一次，作为政治行动，使每个军力{SYMBOLS['strength']}比你低的文明"
        "从黄色银行失去1个黄色标记；若至少1个文明实际失去标记（4人局需2个），"
        "你向黄色银行获得1个黄色标记。"
    ),
    "johann_sebastian_bach": (
        f"文化增速+2{SYMBOLS['culture']}。每座剧院{SYMBOLS['theater']}额外提供1文化增速。"
        f"打出剧院科技牌时少支付2{SYMBOLS['science']}。"
        f"每回合一次，可支付1内政行动点及正常矿石差价{SYMBOLS['ore']}，"
        "将一座非剧院城市建筑升级为同级或更高级的剧院。"
    ),
    "james_cook": (
        f"殖民时，最多弃置2张非奖励卡军事牌，每弃置1张获得1{SYMBOLS['colonization']}殖民点数。"
        f"当前拥有1个殖民地时提供2{SYMBOLS['culture']}文化增速；每多1个再增加1。"
    ),
    "maximilien_robespierre": (
        f"军事行动点+1。发动革命时，必须花光全部未使用的永久军事行动点，"
        f"每当你如此发动革命，获得3{SYMBOLS['culture']}。"
    ),
    "isaac_newton": (
        f"有工人的最高级实验室{SYMBOLS['lab']}或图书馆{SYMBOLS['library']}，"
        f"按其时代等级额外提供等量科技增速{SYMBOLS['science']}，只取最高值一次。"
        "每当你成功发展一项科技，返还1个已使用的内政行动点，最多回到当前上限。"
    ),
    "william_shakespeare": (
        f"幸福度+1{SYMBOLS['happiness']}。若图书馆{SYMBOLS['library']}上有工人，"
        f"研发剧院{SYMBOLS['theater']}少支付3{SYMBOLS['science']}，建造剧院少支付2{SYMBOLS['ore']}；"
        "若剧院上有工人，图书馆享受相同减免。"
        "图书馆和剧院每配成一对工人，文化增速+2。"
    ),
    "napoleon_bonaparte": (
        "军事行动点 +1。你拥有的每种军事单位额外提供2军力："
    ),
    "saladin": (
        f"每次行动阶段结束，立即选择：军力+2{SYMBOLS['strength']}，"
        "或内政行动点+1。所选效果持续至下一次选择或萨拉丁离场。"
    ),
    "johannes_gutenberg": (
        f"每回合一次，可用额外1个内政行动拿取、研发、建造或升级图书馆{SYMBOLS['library']}"
        f"或实验室{SYMBOLS['lab']}。拿牌少花1白；研发另少支付1{SYMBOLS['science']}，"
        f"建造或升级另少支付1{SYMBOLS['ore']}，费用最低0。"
        f"每次使用此能力，获得2{SYMBOLS['culture']}；可在执行时选择普通行动或使用能力。"
    ),
    "nostradamus": (
        f"每当你放置事件牌，额外获得3{SYMBOLS['culture']}。"
        "你可查看对手新放置的事件牌；已见过的牌进入当前事件牌堆后，"
        "只保留牌身份知识，不能获知堆中顺序。"
        f"结算事件并判定军力最低文明时，你的军力临时+3{SYMBOLS['strength']}；"
        f"防御侵略时也临时+3{SYMBOLS['strength']}，判定最高军力或结算战争时不加。"
        "对手放置事件时私下记住牌面；洗入当前堆后仍可查看已见牌，不显示堆中顺序。"
    ),
    "jan_zizka": (
        f"军事行动 +1。组成阵型时，每座农场{SYMBOLS['farm']}可视作一名时代A步兵{SYMBOLS['infantry']}"
        f"或炮兵{SYMBOLS['artillery']}；农场本身不提供军力。"
        f"每套已组成的部队额外生产1{SYMBOLS['culture']}。"
    ),
    "eleanor_of_aquitaine": (
        f"每当你放置事件牌，抓取2张军事牌。"
        f"在你的回合结束时，每弃置1张军事牌，获得1{SYMBOLS['culture']}。"
        "埃莉诺被替换时，返还3个内政行动点而非1个，不能超过当前白点上限。"
    ),
    "isabella_of_castile": (
        f"每回合额外生产1{SYMBOLS['ore']}，获得2个蓝箱。"
        f"竞拍殖民地时，可支付1／3／6{SYMBOLS['ore']}，分别获得+1／+2／+3{SYMBOLS['colonization']}。"
    ),
    "joan_of_arc": (
        f"文化增速{SYMBOLS['culture']}1，军事行动+1。"
        f"寺庙{SYMBOLS['temple']}和政体牌上的每个{SYMBOLS['happiness']}提供额外{SYMBOLS['strength']}1。"
        "在政治行动阶段开始时，你可以查看当前事件牌堆顶部的卡牌。"
    ),
    "michelangelo": (
        f"你的城市建筑及奇观每有一个{SYMBOLS['happiness']}，额外生产 1{SYMBOLS['culture']}。"
        f"从牌列拿取奇观时，不支付已完成奇观数量的额外内政行动，并获得 1{SYMBOLS['ore']}。"
    ),
    "leonardo_da_vinci": (
        f"你有工人的最高级实验室{SYMBOLS['lab']}或图书馆{SYMBOLS['library']}，"
        f"额外提供与其时代等级相同的{SYMBOLS['science']}科技增速，只计一次。"
        f"每当你发展一项科技时，获得 1{SYMBOLS['ore']}。"
    ),
    "christopher_columbus": (
        "作为一个政治行动，可将本牌从游戏中移除，殖民军事手牌中的一个地区。"
        "该行动不需要牺牲任何军事单位。"
        "政治阶段点击本领袖并选择手牌中的地区；立即获得该地区及其奖励。"
    ),
    "frederick_barbarossa": (
        "支付1个军事行动，增加一次人口并立即建造一个新的军事单位，"
        f"少支付1{SYMBOLS['food']}和1{SYMBOLS['ore']}（最低0）。必须同时执行，可在同一回合多次使用。"
    ),
    "genghis_khan": (
        f"组成阵型时，你的一个或多个步兵{SYMBOLS['infantry']}可视作骑兵{SYMBOLS['cavalry']}。"
        "你的回合结束时，若是军力最高的两个文明之一（2人局为最高文明），"
        f"获得3{SYMBOLS['culture']}文化；平局时你获胜。"
        "组成阵型时自动选择军力最高的步兵／骑兵分配；殖民时仅使用实际派出的单位。"
    ),
    "hippocrates": (
        "你的回合开始时，从盒中储存1个未来黄色标记，最多3个。"
        "时代I、II、III结束时，从黄色银行移除至多2个标记后，"
        "将储存中的1个标记放入黄色银行。"
    ),
    "sun_tzu": (
        "军力 +1。你打出的阵型保持私有，不作为公共阵型；回合结束额外抓取2张军事牌。"
        "孙子离场时，当前阵型永久获得 +1 军力；私有阵型在下个回合进入公共区，"
        "更换后不能从公共区重新学习尚未公开的阵型。"
    ),
    "confucius": (
        f"每当放置事件牌，以及孔子离场时，获得1{SYMBOLS['science']}。"
        f"可将非事件军事牌作为事件放置，翻出时每名玩家获得1{SYMBOLS['science']}。"
    ),
    "cleopatra": (
        f"在你的行动阶段，有1{SYMBOLS['ore']}临时资源，仅用于建造奇观或建造、升级城市建筑。"
    ),
    "boudica": (
        "行动阶段开始时，若是军力最低的两个文明之一（2人局为最低文明），"
        f"获得2{SYMBOLS['ore']}临时资源，仅用于本回合建造或升级军事单位。"
        f"否则选择获得1{SYMBOLS['food']}、1{SYMBOLS['ore']}或1{SYMBOLS['science']}"
    ),
    "ashoka": (
        f"内政手牌有至少2种颜色时额外生产1{SYMBOLS['ore']}；"
        f"至少3种颜色时改为额外生产1{SYMBOLS['food']}和1{SYMBOLS['ore']}。"
    ),
    "hammurabi": (
        "每回合限一次，将1个军事行动当作1个内政行动使用。"
        "优先使用内政行动；费用刚好缺1个内政行动时，自动消耗1个军事行动。"
    ),
    "julius_caesar": (
        "军力 +1，军事行动 +1。执行完一次政治行动后，可执行一次额外的政治行动；"
        "每回合最多两次政治行动。"
    ),
    "aristotle": f"从牌列拿取一张科技牌时，获得1{SYMBOLS['science']}。",
    "homer": (
        f"幸福度 +1。每回合有1{SYMBOLS['ore']}临时资源，仅用于建造或升级军事单位。"
        "替换时可压在一座已完成奇观下，使该奇观提供幸福度 +1；"
        "如此做不返还更换领袖的内政行动。"
    ),
    "moses": f"增加人口少支付1{SYMBOLS['food']}",
    "alexander": (
        f"每个军事单位额外提供1{SYMBOLS['strength']}军力，包括步兵、骑兵、炮兵和空军。"
        "政治行动可移除本牌，并向黄色人口银行增加一个黄色标记。"
    ),
}

_TECHNOLOGY_KIND_NAMES = {
    TechnologyKind.FARM: "农场",
    TechnologyKind.MINE: "矿山",
    TechnologyKind.LAB: "实验室",
    TechnologyKind.TEMPLE: f"寺庙{SYMBOLS['temple']}",
    TechnologyKind.LIBRARY: "图书馆",
    TechnologyKind.THEATER: "剧院",
    TechnologyKind.ARENA: "竞技场",
    TechnologyKind.INFANTRY: "步兵",
    TechnologyKind.CAVALRY: "骑兵",
    TechnologyKind.ARTILLERY: "炮兵",
    TechnologyKind.AIR_FORCE: "空军",
    TechnologyKind.GOVERNMENT: "政体",
    TechnologyKind.CIVIL_SPECIAL: "法典类特殊科技",
    TechnologyKind.CONSTRUCTION_SPECIAL: "建造术类特殊科技",
    TechnologyKind.COLONIZATION_SPECIAL: "航海类特殊科技",
    TechnologyKind.MILITARY_SPECIAL: "战略类特殊科技",
}


def _provided_effects(technology: TechnologyDefinition) -> list[str]:
    effects: list[str] = []
    if technology.ore_production:
        effects.append(f"矿石产量 {technology.ore_production:+d}")
    if technology.science_production:
        effects.append(f"科技增速 {technology.science_production:+d}")
    if technology.culture_production:
        effects.append(f"文化增速 {technology.culture_production:+d}")
    if technology.strength:
        effects.append(f"军力 {technology.strength:+d}")
    if technology.happiness:
        effects.append(f"笑脸 {technology.happiness:+d}")
    return effects


def _technology_rules_zh(technology: TechnologyDefinition) -> str:
    lines = [f"科技子类型：{_TECHNOLOGY_KIND_NAMES[technology.kind]}"]
    if technology.kind == TechnologyKind.GOVERNMENT:
        lines.extend((
            f"和平演变：{technology.research_cost} 科技点",
            f"革命：{technology.revolution_cost} 科技点",
            (f"政体效果：{technology.civil_actions} 个内政行动，"
             f"{technology.military_actions} 个军事行动"),
        ))
        if technology.urban_building_limit is not None:
            lines.append(
                f"每种城市建筑最多 {technology.urban_building_limit} 个"
            )
        effects = _provided_effects(technology)
        if effects:
            lines.append("额外效果：" + "，".join(effects))
        return "\n".join(lines)

    lines.append(f"研发费用：{technology.research_cost} 科技点")
    if technology.kind in CIVIL_WORKER_TECHNOLOGY_KINDS:
        lines.append(f"建造费用：每名工人 {technology.build_cost} 矿石")
        if technology.kind == TechnologyKind.FARM:
            lines.append(
                f"每回合每名工人生产 1 个蓝箱；每个蓝箱代表 {technology.food} 粮食"
            )
        elif technology.kind == TechnologyKind.MINE:
            lines.append(
                f"每回合每名工人生产 1 个蓝箱；每个蓝箱代表 {technology.ore} 矿石"
            )
        else:
            effects = _provided_effects(technology)
            if effects:
                lines.append("每名工人提供：" + "，".join(effects))
        return "\n".join(lines)

    if technology.kind in MILITARY_UNIT_TECHNOLOGY_KINDS:
        lines.extend((
            f"征募费用：每个单位 {technology.build_cost} 矿石",
            f"每个单位提供：军力 +{technology.strength}",
        ))
        return "\n".join(lines)

    effects: list[str] = []
    if technology.civil_actions:
        effects.append(f"内政行动 +{technology.civil_actions}")
    if technology.military_actions:
        effects.append(f"军事行动 +{technology.military_actions}")
    effects.extend(_provided_effects(technology))
    if technology.colonization_bonus:
        effects.append(f"殖民点数 +{technology.colonization_bonus}")
    if technology.blue_token_bonus:
        effects.append(f"蓝箱 +{technology.blue_token_bonus}")
    if any(technology.urban_building_cost_reduction):
        reductions = "/".join(
            str(value) for value in technology.urban_building_cost_reduction
        )
        effects.append(f"A/I/II/III 城市建筑费用减免：{reductions}")
    if technology.wonder_stages_per_action > 1:
        effects.append(
            f"每个内政行动最多建造 {technology.wonder_stages_per_action} 个奇观阶段"
        )
    if effects:
        lines.append("持续效果：" + "；".join(effects))
    return "\n".join(lines)


def civil_card_display(card: CivilCard, *, technology: TechnologyDefinition | None = None) -> CivilCardDisplay:
    rules = _ACTION_RULES_ZH.get(card.id, "")
    if card.kind == CivilKind.WONDER:
        rules = _WONDER_RULES_ZH.get(card.id, "")
    if technology is None:
        technology = CIVIL_TECHNOLOGIES_BY_ID.get(card.id)
    if technology is not None:
        rules = _technology_rules_zh(technology)
    if card.kind == CivilKind.LEADER:
        rules = ("花费 1 个内政行动上任；普通替换返还 1 个内政行动。"
                 + _LEADER_RULES_ZH.get(card.id, "当前版本尚未实现该领袖的印刷能力。"))
    return CivilCardDisplay(_NAMES_ZH.get(card.id, card.name_en), rules)


def implementation_status(card: CivilCard) -> str:
    if card.kind == CivilKind.LEADER:
        return "implemented" if card.id in _LEADER_RULES_ZH else "playable_no_effect"
    if card.kind == CivilKind.ACTION:
        return ("implemented" if card.id in IMPLEMENTED_ACTION_CARD_IDS
                else "not_implemented")
    if card.kind == CivilKind.WONDER:
        return ("implemented" if card.id in {
            "pyramids", "library_of_alexandria", "hanging_gardens",
            "colosseum", "stonehenge", "roman_roads", "acropolis",
            "universitas_carolina",
            "great_wall",
            "taj_mahal",
            "st_peters_basilica",
            "colossus",
            "forbidden_city",
            "machu_picchu",
            "himeji_castle",
            "silk_road",
            "transcontinental_railroad",
            "eiffel_tower",
            "kremlin",
            "ocean_liner_service",
            "statue_of_liberty",
            "suez_canal",
            "harvard_college",
            "louvre_museum",
            "fast_food_chains",
            "first_space_flight",
            "hollywood",
            "internet",
            "manhattan_project",
            "empire_state_building",
            "international_red_cross",
            "united_nations",
        } else "not_implemented")
    if card.kind == CivilKind.TECHNOLOGY:
        return ("implemented" if card.id in IMPLEMENTED_TECH_CARD_IDS
                else "not_implemented")
    return "not_implemented"
