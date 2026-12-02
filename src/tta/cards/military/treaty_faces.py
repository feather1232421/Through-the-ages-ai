"""Read-only Chinese faces for treaty cards in the military catalog."""


TREATY_FACES: dict[str, tuple[str, str]] = {
    "trade_routes_agreement": (
        "贸易通路条约",
        "A 方每回合可用 1 食物换 1 资源一次；B 方每回合可用 1 资源换 1 食物一次。",
    ),
    "open_borders_agreement": (
        "开放边境条约",
        "双方各增加 1 个军事行动点；其中一方向另一方进攻时，进攻方获得 2 军力加值。",
    ),
    "naval_trade_agreement": (
        "海上贸易条约",
        "A 方殖民点数 +1、蓝标减少 1；B 方增加 2 个蓝标。",
    ),
    "promise_of_military_protection": (
        "军事保护条约",
        "A 方文化增速 +1；B 方军力 +4、文化增速 −1。双方互相攻击时条约终止。",
    ),
    "international_trade_agreement": (
        "国际贸易条约",
        "A 方额外生产 1 资源；B 方额外生产 1 食物。",
    ),
    "scientific_cooperation": (
        "科学合作条约",
        "一方研发科技时少付 2 科技点，另一方须支付 1 科技点；若另一方无法支付，则不能研发。",
    ),
    "acceptance_of_supremacy": (
        "霸权下的妥协",
        "双方不能互相攻击；A 方矿产 +1，B 方矿产 −1。",
    ),
    "military_pact": (
        "军事条约",
        "双方军力各 +3；其中一方向另一方进攻时条约终止。",
    ),
    "international_tourism": (
        "国际旅游条约",
        "双方各按对方拥有的已完成奇观数量，额外生产等量文化。",
    ),
    "peace_treaty": (
        "和平条约",
        "双方不能互相攻击；双方文化增速各 +1。",
    ),
    "loss_of_sovereignty": (
        "丧失主权条约",
        "双方不能互相攻击；A 方文化增速 +2，B 方文化增速 −1；其他文明也不能向 B 方宣战。",
    ),
}


# Only printed A/B pacts require a side choice when offered.
ASYMMETRIC_TREATY_IDS = frozenset({
    "trade_routes_agreement",
    "naval_trade_agreement",
    "promise_of_military_protection",
    "international_trade_agreement",
    "acceptance_of_supremacy",
    "loss_of_sovereignty",
})
