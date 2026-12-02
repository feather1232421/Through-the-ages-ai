"""JSON action contract shared by the API and browser."""

import pytest

from tta.engine.actions import (
    Build,
    BuildMilitaryUnit,
    RecruitWithBarbarossa,
    BuildWonder,
    ChooseSaladinBonus,
    ChangeGovernment,
    Destroy,
    DisbandMilitaryUnit,
    DevelopTechnology,
    EndTurn,
    IncreasePopulation,
    PlayActionCard,
    PlayBuildActionCard,
    PlayLeader,
    PlayPopulationActionCard,
    PlayReserveActionCard,
    PlayStoredGoodsActionCard,
    PlayTechnologyActionCard,
    PlayUpgradeActionCard,
    PlayWonderActionCard,
    TakeCard,
    Upgrade,
    UpgradeMilitaryUnit,
    action_from_data,
    action_to_data,
)
from tta.engine.player_board import TokenGain, TokenPayment


@pytest.mark.parametrize("action", [
    TakeCard(4),
    RecruitWithBarbarossa("warriors", TokenPayment((("agriculture", 1),)), TokenPayment((("bronze", 1),))),
    EndTurn(),
    ChooseSaladinBonus("civil_actions"),
    DevelopTechnology("iron"),
    ChangeGovernment("monarchy"),
    ChangeGovernment("theocracy", revolution=True),
    PlayLeader("hammurabi"),
    PlayLeader("hammurabi", use_hammurabi=True),
    PlayActionCard("cultural_heritage"),
    PlayBuildActionCard(
        "rich_land", "agriculture", 1,
        TokenPayment((("bronze", 1),)),
    ),
    PlayUpgradeActionCard(
        "urban_growth_i", "religion", "theology", 0,
        TokenPayment((("bronze", 2),)),
    ),
    PlayPopulationActionCard(
        "frugality_i", 3,
        TokenPayment((("agriculture", 0),)),
        TokenGain((("agriculture", 2),)),
    ),
    PlayStoredGoodsActionCard(
        "stockpile",
        TokenGain((("agriculture", 3),)),
        TokenGain((("bronze", 3),)),
    ),
    PlayReserveActionCard(
        "reserves", "food", 2,
        TokenGain((("agriculture", 4),)),
    ),
    PlayTechnologyActionCard("breakthrough", "iron", 5, 2),
    PlayWonderActionCard(
        "engineering_genius", "pyramids", 1,
        TokenPayment((("bronze", 1),)),
    ),
    IncreasePopulation(TokenPayment((("agriculture", 1),))),
    Build("philosophy", TokenPayment((("bronze", 2),))),
    Upgrade("warriors", "swordsmen", TokenPayment((("bronze", 0),))),
    Destroy("religion"),
    BuildMilitaryUnit("swordsmen", TokenPayment((("bronze", 1),))),
    BuildWonder(
        "pyramids", 1, 3,
        TokenPayment((("bronze", 0),)),
    ),
    UpgradeMilitaryUnit(
        "warriors", "swordsmen", TokenPayment((("bronze", 0),)),
    ),
    DisbandMilitaryUnit("warriors"),
])
def test_action_json_round_trip(action):
    assert action_from_data(action_to_data(action)) == action


@pytest.mark.parametrize("data", [
    None,
    {},
    {"type": "take_card", "slot": True},
    {"type": "build", "technology_id": "bronze", "payment": "free"},
    {"type": "unknown"},
])
def test_invalid_action_json_is_rejected(data):
    with pytest.raises(ValueError):
        action_from_data(data)
