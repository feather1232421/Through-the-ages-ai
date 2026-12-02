import json
import hashlib
from random import Random

from fastapi.testclient import TestClient
from scripts.generate_curriculum_review import generate, witness, choose
from scripts.build_trusted_curriculum_pack import restore, rows_from_text, random_completion
from tta.ai.curation_web import create_app
from tta.engine.actions import action_from_data


def test_new_seed_generator_preserves_legality_and_review_is_not_action_label(tmp_path):
    dataset=tmp_path/'dataset'
    entries=generate(dataset,seed_start=15000008,seeds=2)
    assert len(entries)==2 and len({x['parent_group'] for x in entries})==2
    for entry in entries:
        raw=(dataset/entry['replay']).read_bytes()
        assert hashlib.sha256(raw).hexdigest()==entry['replay_sha256']
        game,context=restore(rows_from_text(raw.decode('utf8')))
        assert context.export()==json.loads((dataset/entry['context']).read_text(encoding='utf8'))
        assert witness(game,0,entry['topic'])
        for data in entry['witness']['actions']:
            action=action_from_data(data)
            assert action in game.legal_actions(0)
            game.apply(0,action)
    game,_=restore(rows_from_text((dataset/entries[0]['replay']).read_text(encoding='utf8')))
    assert random_completion(game,3)['completed']
    dist=tmp_path/'dist';dist.mkdir();(dist/'index.html').write_text('review')
    client=TestClient(create_app(dataset,dist));case=entries[0]['id']
    detail=client.get(f'/api/curation/positions/{case}').json()
    assert 'witness' not in detail and 'replay' not in detail
    assert detail['observation']==json.loads(json.dumps(game.observation(0)))
    assert detail['review_metadata']['title']==entries[0]['title']
    assert client.post(f'/api/curation/positions/{case}/label',json={'index':0}).status_code==403
    assert client.post('/api/curation/openings/1').status_code==403
    assert client.post('/api/curation/openings/1/actions',json={'index':0}).status_code==403
    assert client.post(f'/api/curation/positions/{case}/review',json={'verdict':'wrong'}).status_code==422
    for verdict in ['prerequisite','suitable']:
        assert client.post(f'/api/curation/positions/{case}/review',json={'verdict':verdict,'notes':'review only'}).status_code==200
    assert client.get(f'/api/curation/positions/{case}').json()['review']['verdict']=='suitable'
    assert client.get('/api/curation/positions').json()[0]['labeled']
    assert not (dataset/'labels.jsonl').exists()
    assert not (dataset/'openings').exists()
    assert len((dataset/'reviews.jsonl').read_text().splitlines())==2


def test_scripted_technology_price_and_family_limits():
    from scripts.generate_curriculum_review import CARDS, take_priority
    for tech, predecessor in [('coal','iron'), ('selective_breeding','irrigation'),
                              ('scientific_method','alchemy')]:
        assert take_priority(CARDS[tech],2,[],set()) > 0
        assert take_priority(CARDS[tech],3,[],set()) < 0
        assert take_priority(CARDS[tech],2,[predecessor],{predecessor}) < 0
        assert take_priority(CARDS[tech],1,[],{predecessor}) < 0
    assert take_priority(CARDS['bread_and_circuses'],1,[],{'religion'}) > 0
    assert take_priority(CARDS['bread_and_circuses'],1,['theology'],{'theology'}) < 0
    assert take_priority(CARDS['theology'],1,[],{'bread_and_circuses'}) < 0


def test_scripted_yellow_card_price_age_and_cross_age_hand_limit():
    from types import SimpleNamespace
    from scripts.generate_curriculum_review import take_priority

    for cid, age, earlier in [('frugality_i', 1, 'frugality'),
                              ('breakthrough_ii', 2, 'breakthrough'),
                              ('urban_growth_iii', 3, 'urban_growth_i'),
                              ('rich_land', 0, 'rich_land_ii'),
                              ('reserves_iii', 3, 'reserves_ii'),
                              ('revolutionary_idea_ii', 2, 'revolutionary_idea_iii')]:
        card = SimpleNamespace(id=cid, age=age, kind='action')
        assert take_priority(card, 1, [], set()) > 0
        assert take_priority(card, 2, [], set()) < 0
        assert take_priority(card, 1, [earlier], set()) < 0
    for cid, age in [('reserves', 1), ('stockpile', 0), ('engineering_genius_ii', 2)]:
        assert take_priority(SimpleNamespace(id=cid, age=age, kind='action'), 1, [], set()) < 0


def test_government_law_and_culture_routes():
    from scripts.generate_curriculum_review import CARDS, research_priority, take_priority
    def take(cid, price, *held_or_active):
        return take_priority(CARDS[cid], price, [], set(held_or_active))
    assert take('democracy', 2, 'republic') > take('communism', 1) > 0
    assert take('democracy', 3) < 0 and take('fundamentalism', 2) < 0
    assert take('democracy', 1, 'fundamentalism') < 0 and take('republic', 1, 'constitutional_monarchy') < 0
    assert take('civil_service', 2) > 0 and take('justice_system', 1, 'code_of_laws') < 0
    assert all(take(cid, 1) < 0 for cid in ('strategy','engineering','navigation','oil','mechanized_agriculture'))
    for cid in ('opera','movies','journalism','multimedia'):
        assert take(cid, 2) > 0 and take(cid, 3) < 0
    assert take('opera', 1, 'drama') < 0 and take('multimedia', 2, 'printing_press') < 0
    assert take('drama', 2) < 0 and take('drama', 1) > 0
    assert research_priority('drama', 1, {}) < 0
    order=['civil_service','scientific_method','coal','selective_breeding','theology','journalism','opera']
    priorities=[research_priority(cid,2,{'temple':115}) for cid in order]
    assert all(a>b for a,b in zip(priorities,priorities[1:])) and priorities[-1]>0


def test_library_in_hand_or_developed_stops_further_lab_investment():
    from test_leaders_and_action_cards import put_in_hand
    from tta.agents.rule_agent import CARDS, job_rank, research_priority, take_priority
    from tta.engine.game import TTAGame
    from tta.engine.player_board import TechnologyState

    assert take_priority(CARDS['printing_press'], 1, [], set()) < 0
    for library in ('journalism', 'multimedia'):
        game = TTAGame(2, seed=19)
        player = game.players[0]
        game.current_age = CARDS[library].age
        player.technologies['alchemy'] = TechnologyState(CARDS['alchemy'], workers=1)
        assert (job_rank(game, 0, CARDS['scientific_method'], False) is not None) == (game.current_age < 3)
        instance = put_in_hand(game, 0, library)
        for developed in (False, True):
            if developed:
                player.civil_hand.remove(instance)
                player.technologies[library] = TechnologyState(CARDS[library])
            hand = [game.cards[key].card.id for key in player.civil_hand]
            owned = set(hand) | set(player.technologies)
            for cleanup in (False, True):
                for building in (False, True):
                    assert job_rank(game, 0, CARDS['scientific_method'], building, cleanup=cleanup) is None
                assert job_rank(game, 0, CARDS[library], True, cleanup=cleanup) is not None
            assert take_priority(CARDS['scientific_method'], 1, hand, owned) < 0
            assert research_priority('scientific_method', game.current_age, {}, owned) < 0
            assert take_priority(CARDS['iron'], 1, hand, owned) > 0
            assert research_priority('code_of_laws', game.current_age, {}, owned) > 0


def test_library_and_lab_acquisition_check_printed_age_in_hand_and_on_board():
    from tta.agents.rule_agent import CARDS, take_priority

    for candidate, held, eligible in (
        ('alchemy', 'philosophy', True), ('scientific_method', 'philosophy', True),
        ('scientific_method', 'alchemy', False), ('journalism', 'printing_press', False),
        ('multimedia', 'journalism', False), ('multimedia', 'computers', False),
        ('journalism', 'scientific_method', False), ('scientific_method', 'journalism', False),
        ('journalism', 'alchemy', True), ('multimedia', 'scientific_method', True),
        ('scientific_method', 'multimedia', True), ('journalism', 'multimedia', True),
        ('scientific_method', 'printing_press', True), ('alchemy', 'printing_press', False),
        ('printing_press', 'philosophy', False), ('computers', 'philosophy', False),
    ):
        for hand, owned in (([held], set()), ([], {held})):
            assert (take_priority(CARDS[candidate], 1, hand, owned) > 0) == eligible, (candidate, held)


def test_wonder_row_position_surcharge_and_printed_age_quota():
    from tta.cards.civil.age_i_mix import WONDER_POOL
    from scripts.generate_curriculum_review import take_priority
    city = next(card for card in WONDER_POOL if card.id == 'forbidden_city')
    assert take_priority(city, 3, [], set(), slot=4, wonders_taken={'pyramids'}) > 0
    assert take_priority(city, 1, [], set(), slot=5) < 0
    assert take_priority(city, 1, [], set(), slot=0, wonders_taken={'machu_picchu'}) < 0
    wall = next(card for card in WONDER_POOL if card.id == 'great_wall')
    assert take_priority(wall, 1, [], set(), slot=0) < 0


def test_ship_is_used_even_without_food_actions_or_a_job():
    from test_wonders import ocean_liner_game, build_next_stages
    from tta.engine.actions import UseWonderAbility
    game = ocean_liner_game()
    for _ in range(4):
        build_next_stages(game)
    p = game.players[0]
    p.technologies['agriculture'].blue_tokens = 0
    assert p.available_civil_actions == 0 and p.worker_pool > 0
    liner, _ = choose(game, 0, Random(0))
    assert liner == UseWonderAbility('ocean_liner_service')
    game.apply(0, liner)
    assert liner not in game.legal_actions(0)


def test_scripted_leader_abilities():
    from test_leaders_and_action_cards import hammurabi_game, put_in_hand
    from tta.engine.actions import ChooseChurchillBenefit, ChooseSaladinBonus, PlayLeader
    game = hammurabi_game()
    p = game.players[0]
    replacement = next(i.card.id for i in game.cards.values() if str(i.card.kind) == 'leader' and i.card.age == 1)
    put_in_hand(game, 0, replacement)
    action, _ = choose(game, 0, Random(0))
    assert action == PlayLeader(replacement, use_hammurabi=True)
    game.apply(0, action)
    p.leader_card_id = 'winston_churchill'
    action, _ = choose(game, 0, Random(0))
    assert action == ChooseChurchillBenefit('culture')
    before = p.culture
    game.apply(0, action)
    assert p.culture == before + 3
    p.leader_card_id = 'saladin'
    game.phase = 'saladin_choice'
    assert choose(game, 0, Random(0))[0] == ChooseSaladinBonus('civil_actions')


def test_opening_population_pair_requires_affordable_second_action():
    from phase_helpers import finish_turn
    from scripts.generate_curriculum_review import BUILD, POP, card_id, choose_plan
    from tta.engine.game import TTAGame

    game = TTAGame(2, seed=19)
    finish_turn(game, 0)
    finish_turn(game, 1)
    bronze, _ = choose(game, 0, Random(0), own_turn=1)
    assert isinstance(bronze, BUILD) and card_id(bronze) == 'bronze'
    game.apply(0, bronze)
    finish_turn(game, 0)
    finish_turn(game, 1)
    p = game.players[0]
    p.available_civil_actions = 2
    legal_plan = choose_plan(game, 0, Random(0), own_turn=2)
    assert len(legal_plan) == 2
    (first, _), (second, _) = legal_plan
    assert isinstance(first, POP) and isinstance(second, BUILD) and card_id(second) == 'philosophy'
    p.technologies['bronze'].blue_tokens = 0
    assert any(isinstance(a, POP) for a in game.legal_actions(0))
    assert not isinstance(choose(game, 0, Random(0), own_turn=2)[0], POP)


def test_spare_white_builds_farm_and_last_white_can_grow_without_ore():
    from phase_helpers import finish_turn
    from tta.agents.rule_agent import BUILD, POP, card_id, choose_plan
    from tta.engine.game import TTAGame

    game = TTAGame(2, seed=19)
    finish_turn(game, 0)
    finish_turn(game, 1)
    # No cards to take, forcing the normal policy to reach its end-turn decision.
    game.public_board.civil_row = [None] * 13
    player = game.players[0]
    player.available_civil_actions = 1
    # Starting agriculture already nets the two food required for one worker.
    enough, _ = choose_plan(game, 0, Random(0), own_turn=3)[0]
    assert isinstance(enough, BUILD) and card_id(enough) == 'bronze'
    player.technologies['agriculture'].workers -= 1
    work, _ = choose_plan(game, 0, Random(0), own_turn=3)[0]
    assert isinstance(work, BUILD) and card_id(work) == 'agriculture'
    game.apply(0, work)
    player.available_civil_actions = 1
    assert not player.worker_pool and not player.ore
    plan = choose_plan(game, 0, Random(0), own_turn=3)
    assert len(plan) == 1 and isinstance(plan[0][0], POP)
    game.apply(0, plan[0][0])
    assert player.worker_pool == 1 and player.available_civil_actions == 0


def test_spare_economy_priority_and_farm_limits():
    from test_leaders_and_action_cards import put_in_hand
    from tta.agents.rule_agent import CARDS, allowed_event_choice, job_rank, research_priority, take_priority
    from tta.engine.actions import SubmitEventChoice
    from tta.engine.game import TTAGame
    from tta.engine.player_board import TechnologyState

    for cid, limit in [('irrigation', 4), ('selective_breeding', 3)]:
        game = TTAGame(2, seed=19)
        player = game.players[0]
        techs = player.technologies
        def rank(key, building):
            return job_rank(game, 0, techs[key].card, building, cleanup=True)
        assert rank('agriculture', True) > rank('philosophy', True) > rank('bronze', True)
        techs['agriculture'].workers = 3
        assert rank('agriculture', True) is None
        instance = put_in_hand(game, 0, cid)
        assert (rank('agriculture', True) is not None) == (limit == 4)
        player.civil_hand.remove(instance)
        techs['agriculture'].workers = 2
        techs[cid] = TechnologyState(CARDS[cid], workers=limit - 3)
        assert rank(cid, False) > rank('agriculture', True)
        techs[cid].workers += 1
        assert rank(cid, True) is None and rank('agriculture', True) is None
        assert rank(cid, False) is not None and job_rank(game, 0, CARDS[cid], False) is not None
        def event(choice, source=None):
            return SubmitEventChoice('freedom_of_movement' if source else 'development_of_civilization',
                                     choice, technology_id=cid, source_technology_id=source)
        assert not allowed_event_choice(game, 0, event('build'))
        assert not allowed_event_choice(game, 0, event('move_worker', 'bronze'))
        assert allowed_event_choice(game, 0, event('move_worker', 'agriculture'))
    for first, second in [('coal', 'iron'), ('iron', 'coal'), ('irrigation', 'selective_breeding'),
                          ('selective_breeding', 'irrigation')]:
        assert take_priority(CARDS[second], 1, [first], set()) < 0
        assert take_priority(CARDS[second], 1, [], {first}) < 0
        assert research_priority(second, 2, {}, developed={first}) < 0
    assert take_priority(CARDS['coal'], 2, ['irrigation'], {'bronze'}) > 0
    assert take_priority(CARDS['selective_breeding'], 2, ['iron'], {'agriculture'}) > 0


def test_age_iii_stops_farms_mines_and_labs_and_allows_culture():
    from tta.agents.rule_agent import CARDS, allowed_event_choice, job_rank
    from tta.engine.actions import SubmitEventChoice
    from tta.engine.game import TTAGame
    from tta.engine.player_board import TechnologyState

    game = TTAGame(2, seed=19)
    for target, base in [('irrigation', 'agriculture'), ('iron', 'bronze'), ('alchemy', 'philosophy')]:
        tech = CARDS[target]
        game.players[0].technologies[target] = TechnologyState(tech)
        for age in (2, 3, 4):
            game.current_age = age
            assert (job_rank(game, 0, tech, True, cleanup=True) is not None) == (age == 2)
            for cleanup in (False, True):
                assert (job_rank(game, 0, tech, False, cleanup=cleanup) is not None) == (age == 2)
                for culture in ('journalism', 'opera'):
                    assert job_rank(game, 0, CARDS[culture], True, cleanup=cleanup) is not None
            build = SubmitEventChoice('development_of_civilization', 'build', technology_id=target)
            def move(source):
                return SubmitEventChoice('freedom_of_movement', 'move_worker',
                                         technology_id=target, source_technology_id=source)
            assert allowed_event_choice(game, 0, build) == (age == 2)
            assert allowed_event_choice(game, 0, move('religion')) == (age == 2)
            assert allowed_event_choice(game, 0, move(base)) == (age == 2)


def test_happiness_placement_at_one_missing_face_and_at_balance():
    from tta.agents.rule_agent import CARDS, job_rank
    from tta.engine.game import TTAGame

    game = TTAGame(2, seed=19)
    game.current_age = 2
    p = game.players[0]
    religion = p.technologies['religion']
    for cid in ('theology', 'bread_and_circuses'):
        p.yellow_bank = 16
        religion.workers = 0
        assert p.required_happiness - p.base_happiness == 1
        highest = job_rank(game, 0, CARDS[cid], True)
        assert highest > job_rank(game, 0, CARDS['iron'], False)
        assert highest > job_rank(game, 0, religion.card, True)
        assert job_rank(game, 0, CARDS[cid], True, cleanup=True) > job_rank(game, 0, CARDS['iron'], False, cleanup=True)

        p.yellow_bank = 18
        assert p.required_happiness == p.base_happiness
        balanced = job_rank(game, 0, CARDS[cid], True)
        assert (2, 0, 1) > balanced > job_rank(game, 0, CARDS['journalism'], True)
        balanced_cleanup = job_rank(game, 0, CARDS[cid], True, cleanup=True)
        assert job_rank(game, 0, CARDS['iron'], True, cleanup=True) > balanced_cleanup > job_rank(game, 0, CARDS['journalism'], True, cleanup=True)
        religion.workers = 1
        assert p.base_happiness > p.required_happiness
        assert job_rank(game, 0, CARDS[cid], True) is None


def test_cleanup_uses_post_growth_faces_and_late_age_culture_order():
    from phase_helpers import finish_turn
    from tta.agents.rule_agent import CARDS, POP, card_id, spare_action_plan, choose_plan
    from tta.engine.game import TTAGame
    from tta.engine.player_board import TechnologyState

    game = TTAGame(2, seed=19)
    finish_turn(game, 0)
    finish_turn(game, 1)
    player = game.players[0]
    player.worker_pool = 0
    player.technologies['bronze'].blue_tokens = 10
    player.technologies['agriculture'].blue_tokens = 6
    for cid in ('bread_and_circuses', 'journalism', 'opera'):
        player.technologies[cid] = TechnologyState(CARDS[cid])

    def cleanup_job():
        plan = spare_action_plan(game, 0, game.legal_actions(0), Random(0), None)
        assert len(plan) == 2 and isinstance(plan[0][0], POP)
        return card_id(plan[1][0])

    game.current_age = 2
    player.yellow_bank = 18  # 17 after growth: still balanced at zero faces.
    assert cleanup_job() == 'agriculture'
    player.yellow_bank = 17  # 16 after growth: one missing face.
    assert cleanup_job() == 'bread_and_circuses'
    player.yellow_bank = 18
    for age in (3, 4):
        game.current_age = age
        assert cleanup_job() == 'opera'
        player.worker_pool = 1
        assert card_id(choose_plan(game, 0, Random(0), own_turn=10)[0][0]) == 'opera'
        player.worker_pool = 0
    player.technologies['multimedia'] = TechnologyState(CARDS['multimedia'])
    player.technologies['bronze'].blue_tokens = 12
    assert cleanup_job() == 'multimedia'
    player.yellow_bank = 17
    assert cleanup_job() == 'bread_and_circuses'


def test_late_wonder_priority_deadline_and_resource_reservation():
    from phase_helpers import finish_turn
    from test_leaders_and_action_cards import put_in_hand
    from tta.cards.civil.age_ii_mix import WONDER_POOL as age_ii_wonders
    from tta.cards.civil.age_iii_mix import WONDER_POOL as age_iii_wonders
    from tta.cards.models import CardInstance
    from tta.agents.rule_agent import CARDS, card_id, choose_plan, future_wonder_turns
    from tta.engine.actions import BuildWonder, EndTurn, PlayReserveActionCard
    from tta.engine.game import TTAGame
    from tta.engine.player_board import TechnologyState

    game = TTAGame(2, seed=19)
    finish_turn(game, 0)
    finish_turn(game, 1)
    p = game.players[0]
    game.current_age = 3
    game.public_board.civil_row = [None] * 13
    p.technologies['bronze'].blue_tokens = 12
    p.worker_pool = 1
    for cid in ('opera', 'bread_and_circuses'):
        p.technologies[cid] = TechnologyState(CARDS[cid])

    def set_wonder(cid):
        wonder = next(c for c in (*age_ii_wonders, *age_iii_wonders) if c.id == cid)
        key = 'test-' + cid
        game.cards[key] = CardInstance(key, wonder)
        p.unfinished_wonder = key
        p.wonder_card_ids[key] = cid

    def decide():
        return choose_plan(game, 0, Random(0), own_turn=12)[0][0]

    set_wonder('eiffel_tower')
    p.yellow_bank = 16
    assert card_id(decide()) == 'bread_and_circuses'
    p.yellow_bank = 18
    assert isinstance(decide(), BuildWonder)
    set_wonder('fast_food_chains')
    game.current_age = 4
    game.final_turns_remaining = 3
    assert future_wonder_turns(game, 0) == [4]
    p.unfinished_wonder_progress = 2
    # Eight ore needed next turn. Buying opera now would leave too little.
    assert isinstance(decide(), EndTurn)
    p.technologies['bronze'].blue_tokens = 18
    assert card_id(decide()) == 'opera'
    game.final_turns_remaining = 2
    assert future_wonder_turns(game, 0) == []
    p.technologies['bronze'].blue_tokens = 6
    put_in_hand(game, 0, 'reserves_iii')
    for kind in (BuildWonder, PlayReserveActionCard, BuildWonder):
        action = decide()
        assert isinstance(action, kind)
        game.apply(0, action)
    assert p.unfinished_wonder is None


def test_dynamic_economy_selects_the_uncovered_worker_resource():
    from phase_helpers import finish_turn
    from tta.agents.rule_agent import card_id, pick_work, spare_action_plan
    from tta.engine.game import TTAGame

    game = TTAGame(2, seed=19)
    finish_turn(game, 0)
    finish_turn(game, 1)
    p = game.players[0]
    p.worker_pool = 1
    p.technologies["bronze"].blue_tokens = 5
    p.technologies["agriculture"].blue_tokens = 4
    p.yellow_bank = 18
    legal = game.legal_actions(0)
    shortages = {"farm": 0., "mine": 0., "lab": 0.}
    for kind, expected in (("farm", "agriculture"), ("mine", "bronze"), ("lab", "philosophy")):
        action = pick_work(game, 0, legal, Random(0), cleanup=True,
                           shortages={**shortages, kind: 0.5})
        assert card_id(action) == expected
    assert spare_action_plan(game, 0, legal, Random(0), None, shortages=shortages) == ()


def test_fixed_economy_rechecks_food_cost_and_rotates_available_mine_lab_jobs():
    from phase_helpers import finish_turn
    from tta.agents.rule_agent import CARDS, farm_below_target, fixed_economy_priorities
    from tta.engine.player_board import TechnologyState
    from tta.engine.actions import Build
    from tta.engine.game import TTAGame

    game = TTAGame(2, seed=19)
    finish_turn(game, 0)
    finish_turn(game, 1)
    player = game.players[0]
    player.yellow_bank = 12  # 4 per worker plus 2 consumption.
    player.technologies["irrigation"] = TechnologyState(CARDS["irrigation"], workers=2)
    player.technologies["agriculture"].workers = 1
    player.technologies["agriculture"].blue_tokens = 7
    assert farm_below_target(game, 0)  # Stockpiled food does not change production.
    player.technologies["agriculture"].workers += 1
    assert not farm_below_target(game, 0)
    player.technologies["bronze"].blue_tokens = 8
    player.worker_pool = 2
    player.available_civil_actions = 3
    for kind, target in (("mine", "bronze"), ("lab", "philosophy")):
        priorities = fixed_economy_priorities(game, 0)
        assert priorities[kind] == max(priorities.values())
        game.apply(0, next(a for a in game.legal_actions(0)
                           if isinstance(a, Build) and a.technology_id == target))
    assert fixed_economy_priorities(game, 0)["mine"] == 2
    player.yellow_bank = 8
    assert farm_below_target(game, 0)  # Next population tier raises both costs.
