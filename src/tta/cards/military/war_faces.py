"""Read-only Chinese faces for war cards in the military catalog."""


WAR_FACES: dict[str, tuple[str, str]] = {
    "war_over_territory": (
        "领土战争",
        "胜者从败者的黄银行夺取 1 个黄标；军力差每满 5，再夺取 1 个黄标。",
    ),
    "war_over_technology": (
        "科技战争",
        "胜者从败者夺取等于军力差的科技点；也可夺取蓝色特殊科技，并以其费用抵扣可夺取的科技点数。",
    ),
    "war_over_culture": (
        "文化战争",
        "胜者从败者夺取 5 文化，再夺取等于军力差的文化。",
    ),
    "hybrid_war": (
        "混合战争",
        "双方幸福度各 −2，直到战争结算；胜者从败者夺取等于军力差的文化。",
    ),
}
