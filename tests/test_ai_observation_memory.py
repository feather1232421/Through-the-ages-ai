"""Knowledge boundaries, replay and strategic observations used by the AI."""

from copy import deepcopy
import json

from tta.ai.encoding import encode_players_area, encode_private_known_area, encode_public_area
from tta.engine.actions import PrepareEvent
from tta.engine.game import TTAGame
from test_event_preparation import first_drawn_events
from test_wars import war_game, war_action, end_current_turn


def prepared_game():
    game = first_drawn_events()
    action = next(a for a in game.legal_actions(0) if isinstance(a, PrepareEvent))
    game.apply(0, action)
    return game, action.instance_id


def test_own_event_memory_is_private_replayable_and_encoded():
    game, key = prepared_game()
    own = game.observation(0)["own_prepared_events"]
    assert len(own) == 1
    assert own[0] == {"card": {"id": game._event_card(key).id,
                              "age": game._event_card(key).age,
                              "kind": game._event_card(key).kind.value},
                      "pile": "future", "count": 1, "revealed_count": 0}
    for seat in (1, None):
        assert game.observation(seat)["own_prepared_events"] == []
    private = encode_private_known_area(game.observation(0), 0)
    assert private["own_prepared_events"][0]["card"]["card_id"] == game._event_card(key).id
    assert key not in json.dumps(private)
    restored = TTAGame.from_jsonl(game.to_jsonl())
    assert restored.observation(0) == game.observation(0)


def test_current_memory_cannot_identify_which_duplicate_was_revealed():
    game, own_key = prepared_game()
    duplicate = "test-other-copy"
    game.military_draw_cards[duplicate] = game._event_card(own_key)
    game.event_placement_sources[duplicate] = 1
    game.public_board.future_events.append(duplicate)
    game.public_board.current_events.clear()
    game._promote_future_events()
    assert game.observation(0)["own_prepared_events"][0]["pile"] == "current"
    other = deepcopy(game)
    # Both players see the same face; the actual owner of the revealed copy
    # must not change the memory observation.
    game.public_board.current_events.remove(own_key)
    game.public_board.past_events.append(own_key)
    other.public_board.current_events.remove(duplicate)
    other.public_board.past_events.append(duplicate)
    own = game.observation(0)["own_prepared_events"]
    assert own == other.observation(0)["own_prepared_events"]
    assert own[0]["count"] == 1 and own[0]["revealed_count"] == 1
    game.public_board.current_events.clear()
    game._promote_future_events()
    assert game.observation(0)["own_prepared_events"] == []


def test_memory_does_not_expose_hidden_pile_order_or_other_faces():
    game, key = prepared_game()
    second = next(a for a in game.military_draw_cards
                  if game._event_card(a).kind.value in ("event", "territory")
                  and game._event_card(a).id != game._event_card(key).id)
    game.public_board.future_events.append(second)
    game.event_placement_sources[second] = 1
    before = game.observation(0)["own_prepared_events"]
    game.public_board.future_events.reverse()
    assert game.observation(0)["own_prepared_events"] == before
    assert game._event_card(second).id not in json.dumps(before)
    game.public_board.current_events.clear()
    game._promote_future_events()
    before = game.observation(0)["own_prepared_events"]
    game.public_board.current_events.reverse()
    assert game.observation(0)["own_prepared_events"] == before


def test_endgame_clock_and_nobel_progress_reach_encoding():
    game = TTAGame(2, seed=0)
    assert encode_public_area(game.observation(0), 0)["final_turns_remaining"] is None
    game.final_turns_remaining = 2
    game.nobel_prize_established = True
    game.players[1].technologies_developed_this_turn = 1
    view = game.observation(1)
    public = encode_public_area(view, 1)
    assert public["final_turns_remaining"] == 2
    assert public["nobel_prize_established"] is True
    players = encode_players_area(view, 1)["players"]
    assert players[0]["status"]["technologies_developed_this_turn"] == 1
    assert players[1]["status"]["technologies_developed_this_turn"] == 0


def test_declared_war_is_already_visible_to_both_encoded_seats_until_resolution():
    game = war_game()
    action = war_action(game)
    game.apply(0, action)
    for seat in (0, 1):
        public = encode_public_area(game.observation(seat), seat)
        war = public["pending_wars"][0]
        assert war["attacker_offset"] == (0 - seat) % 2
        assert war["defender_offset"] == (1 - seat) % 2
        assert war["card"]["card_id"] == "war_over_territory"
    end_current_turn(game)
    assert encode_public_area(game.observation(1), 1)["pending_wars"]
    end_current_turn(game)
    assert encode_public_area(game.observation(0), 0)["pending_wars"] == []
