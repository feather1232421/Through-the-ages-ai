"""Scripted economic policy for Through the Ages."""
from copy import deepcopy
from math import ceil
from random import Random

from tta.cards.civil.technology_registry import CIVIL_TECHNOLOGIES_BY_ID as CARDS
from tta.engine.actions import Action, Build, Upgrade, IncreasePopulation, DiscardMilitaryCard
from tta.engine.actions import (TakeCard, EndTurn, SkipPoliticalAction, DevelopTechnology,
    PlayLeader, ChangeGovernment, PlayReserveActionCard, PlayStoredGoodsActionCard,
    PlayActionCard, PlayBuildActionCard, PlayUpgradeActionCard, PlayPopulationActionCard,
    PlayTechnologyActionCard, BuildWonder, PlayWonderActionCard, UseWonderAbility,
    ChooseSaladinBonus, ChooseChurchillBenefit, SubmitEventChoice)
from tta.engine.game import TTAGame
from tta.engine.player_board import TechnologyState

BUILD = (Build, PlayBuildActionCard)
USE = BUILD + (Upgrade, PlayUpgradeActionCard)
POP = (IncreasePopulation, PlayPopulationActionCard)


def card_id(action):
    return getattr(action, 'target_id', getattr(action, 'technology_id', None))


def board_summary(game, seat):
    p = game.players[seat]
    return dict(age=game.current_age, phase=game.phase, food=p.food, ore=p.ore,
        science=p.science, culture=p.culture, idle=p.worker_pool,
        population=p.worker_pool+sum(t.workers for t in p.technologies.values()),
        white=p.available_civil_actions, happiness=p.base_happiness,
        required_happiness=p.required_happiness, consumption=p.food_consumption,
        uprising=p.faces_uprising, corruption=p.corruption,
        **game._production_strength_values(p))


def settle_probe(game, seat):
    """Use real settlement, including corruption, storage limits and consumption."""
    if game.phase != 'civil_action' or game.current_player != seat:
        return None
    probe = deepcopy(game)
    result = dict(settled=False, uprising=False, food_shortfall=0)
    original_finish = probe._finish_ordinary_turn
    original_pay = probe._pay_automatic

    def finish(s):
        if s == seat:
            result['settled'] = True
            result['uprising'] = probe.players[s].faces_uprising
        return original_finish(s)

    def pay(player, kind, amount, *, reason='other'):
        shortfall = original_pay(player, kind, amount, reason=reason)
        if player is probe.players[seat] and reason == 'food_consumption':
            result['food_shortfall'] += shortfall
        return shortfall

    probe._finish_ordinary_turn = finish
    probe._pay_automatic = pay
    if EndTurn() not in probe.legal_actions(seat):
        return None
    probe.apply(seat, EndTurn())
    for _ in range(50):
        if result['settled']:
            break
        actions = [a for a in probe.legal_actions(seat) if isinstance(a, DiscardMilitaryCard)]
        if not actions:
            return None
        probe.apply(seat, actions[0])
    if not result['settled']:
        return None
    result['after_settlement'] = board_summary(probe, seat)
    result['safe'] = not result['uprising'] and result['food_shortfall'] == 0
    return result


RESEARCH_PRIORITY = {'code_of_laws': 89, 'alchemy': 88, 'iron': 87, 'irrigation': 86}
LAW_TECHS = {'code_of_laws', 'justice_system', 'civil_service'}
CULTURE_PRICES = {'drama': 1, 'opera': 2, 'movies': 2, 'journalism': 2, 'multimedia': 2}
GOVERNMENT_PRICES = {'monarchy': 1, 'constitutional_monarchy': 2, 'republic': 1,
                     'democracy': 2, 'communism': 1, 'fundamentalism': 1}
PREVIOUS_TECH = {'coal': 'iron', 'selective_breeding': 'irrigation', 'scientific_method': 'alchemy'}
HAPPINESS_FAMILIES = {'temple', 'arena'}
ACTION_FAMILIES = {'frugality', 'breakthrough', 'urban_growth', 'rich_land',
                   'reserves', 'revolutionary_idea'}
CARD_ASSISTED = (PlayBuildActionCard, PlayUpgradeActionCard, PlayPopulationActionCard,
                 PlayTechnologyActionCard, PlayWonderActionCard)
WONDERS_BY_AGE = (
    {'pyramids', 'library_of_alexandria', 'acropolis', 'roman_roads'},
    {'machu_picchu', 'silk_road', 'universitas_carolina', 'st_peters_basilica', 'forbidden_city'},
    {'ocean_liner_service', 'kremlin', 'eiffel_tower', 'louvre_museum'},
    {'fast_food_chains'},
)
TAKE_ORDER = {'leader': 4, 'wonder': 3, 'technology': 2, 'action': 1}
ECONOMY_ORDER = {'lab': 3, 'mine': 2, 'farm': 1}
CLEANUP_ECONOMY_ORDER = {'farm': 3, 'lab': 2, 'mine': 1}
FARM_WORKER_LIMITS = {'irrigation': 4, 'selective_breeding': 3}
LIBRARY_TECHS = frozenset(cid for cid, card in CARDS.items() if card.kind.value == 'library')
LAB_TECHS = {'philosophy'} | {cid for cid, card in CARDS.items() if card.kind.value == 'lab'}
LATE_AGE_I_CARDS = 10


def action_family(cid):
    base, _, suffix = cid.rpartition('_')
    return base if suffix in ('i', 'ii', 'iii') else cid


def has_library(game, seat):
    player = game.players[seat]
    return (not LIBRARY_TECHS.isdisjoint(player.technologies)
            or any(game.cards[key].card.id in LIBRARY_TECHS for key in player.civil_hand))


def economic_route_allows(cid, owned):
    tech = CARDS.get(cid)
    if tech is None or tech.kind.value not in ('farm', 'mine') or tech.age == 0:
        return True
    return tech.age in (1, 2) and not any(
        other != cid and other in CARDS and CARDS[other].age > 0
        and CARDS[other].kind == tech.kind for other in owned)


def can_add_farm_worker(game, seat):
    player = game.players[seat]
    routes = set(player.technologies) | {game.cards[key].card.id for key in player.civil_hand}
    limit = min((cap for cid, cap in FARM_WORKER_LIMITS.items() if cid in routes), default=3)
    farmers = sum(state.workers for state in player.technologies.values()
                  if state.card.kind.value == 'farm')
    return farmers < limit


def can_add_worker(game, seat, kind):
    if game.current_age >= 3 and kind in ('farm', 'mine', 'lab'):
        return False
    return kind != 'farm' or can_add_farm_worker(game, seat)


def take_priority(card, price, hand, owned, *, slot=None, wonders_taken=()):
    cid = card.id
    tech = CARDS.get(cid)
    if not economic_route_allows(cid, set(hand) | owned):
        return -2
    if tech and tech.kind.value in ('library', 'lab'):
        for other_id in set(hand) | owned:
            other = CARDS.get(other_id)
            if other is None or other.age == 0 or other.kind.value not in ('library', 'lab'):
                continue
            if ((other.kind == tech.kind and other.age <= tech.age)
                    or (other.kind != tech.kind and other.age == tech.age)):
                return -2
    if str(card.kind) == 'wonder':
        if slot is None or not 0 <= slot < 5 or not 0 <= card.age < len(WONDERS_BY_AGE):
            return -2
        eligible = WONDERS_BY_AGE[card.age]
        return 1 if cid in eligible and eligible.isdisjoint(wonders_taken) else -2
    if cid in LAW_TECHS:
        return 94 - price if price <= 2 and not LAW_TECHS.intersection(owned) else -2
    if cid in GOVERNMENT_PRICES:
        same_age = any(t in CARDS and CARDS[t].kind.value == 'government'
                       and CARDS[t].age == tech.age for t in owned)
        if same_age or price > GOVERNMENT_PRICES[cid]:
            return -2
        return (84 if cid == 'democracy' else 72) - price
    if cid in CULTURE_PRICES:
        has_theater = tech.kind.value == 'theater' and any(
            t in CARDS and CARDS[t].kind == tech.kind for t in owned)
        return 53 - price if price <= CULTURE_PRICES[cid] and not has_theater else -2
    if cid in RESEARCH_PRIORITY:
        return RESEARCH_PRIORITY[cid] - price if price <= 1 else -2
    if cid in PREVIOUS_TECH:
        if PREVIOUS_TECH[cid] in owned:
            return -2
        return 67 - price if price <= 2 else -2
    if tech and tech.kind.value in HAPPINESS_FAMILIES:
        other = HAPPINESS_FAMILIES - {tech.kind.value}
        # Every civilization already knows A-age religion.
        competing = any(t in CARDS and CARDS[t].age > 0 and CARDS[t].kind.value in other
                        for t in owned)
        return 55 if price <= 1 and not competing else -2
    if str(card.kind) == 'action':
        family = action_family(cid)
        if family not in ACTION_FAMILIES or price > 1:
            return -2
        if family in ('reserves', 'revolutionary_idea') and card.age not in (2, 3):
            return -2
        return -2 if any(action_family(t) == family for t in hand) else 54
    if str(card.kind) == 'leader':
        return 56 if price <= 1 else -2
    return -2


def research_priority(cid, age, needs, owned=(), *, developed=()):
    if not economic_route_allows(cid, developed):
        return -2
    if cid in LAB_TECHS and not LIBRARY_TECHS.isdisjoint(owned):
        return -2
    if cid in LAW_TECHS:
        return 89
    if cid in RESEARCH_PRIORITY:
        return RESEARCH_PRIORITY[cid]
    if cid in PREVIOUS_TECH:
        return {'lab': 88, 'mine': 87, 'farm': 86}[CARDS[cid].kind.value]
    if cid in CULTURE_PRICES:
        if age < 2:
            return -2
        return 50 if CARDS[cid].kind.value == 'library' else 49
    tech = CARDS.get(cid)
    if tech and tech.kind.value in HAPPINESS_FAMILIES and needs[tech.kind.value] > 0:
        return 85
    return -2


def safe_after(game,seat,action):
    branch=deepcopy(game)
    branch.apply(seat,action)
    risk=settle_probe(branch,seat)
    return bool(risk and risk['safe'])


def job_rank(game, seat, card, building, opening=None, *, cleanup=False, source_id=None):
    player = game.players[seat]
    kind = card.kind.value
    if game.current_age >= 3:
        if kind in ('library', 'theater'):
            board = deepcopy(player)
            if source_id:
                board.technologies[source_id].workers -= 1
            # Tests and cost estimates may rank a prospective technology.
            if card.id not in board.technologies:
                board.technologies[card.id] = TechnologyState(card)
            board.technologies[card.id].workers += 1
            return (4, board.base_culture_production - player.base_culture_production, int(kind == 'library'))
        if kind in HAPPINESS_FAMILIES and card.id != 'religion':
            deficit = player.required_happiness - player.base_happiness
            if deficit >= 0:
                return (6 if deficit else 3, card.happiness, card.age)
        return None
    if kind == 'lab' and has_library(game, seat):
        return None
    if kind in ('farm', 'mine') and card.age >= 3:
        return None
    if building and not can_add_worker(game, seat, kind):
        return None
    scoring_job = kind in ('library', 'theater') and card.culture_production > 1
    if cleanup:
        if kind in HAPPINESS_FAMILIES and card.id != 'religion':
            deficit = player.required_happiness - player.base_happiness
            if deficit > 0:
                return (5, card.age, 0)
            if building and deficit == 0:
                return (2, card.age, 0)
        if kind in CLEANUP_ECONOMY_ORDER:
            return (3 + int(not building), CLEANUP_ECONOMY_ORDER[kind], card.age)
        if game.current_age >= 2 and scoring_job:
            return (1, int(kind == 'library'), card.age)
        return None
    if opening == card.id and building:
        return (5, 0, 0)
    if kind in ECONOMY_ORDER and not building:
        return (4, card.age, ECONOMY_ORDER[kind])
    if kind in HAPPINESS_FAMILIES:
        if building and card.id != 'religion':
            deficit = player.required_happiness - player.base_happiness
            if deficit == 1:
                return (5, card.age, 0)
            if deficit == 0:
                # Below wonder construction, immediately above libraries.
                return (1, 2, card.age)
        late_religion = (game.current_age >= 2 or
                         (game.current_age == 1 and len(game.public_board.civil_deck) <= LATE_AGE_I_CARDS))
        if card.id == 'religion' and not late_religion:
            return None
        near_shortage = (card.id == 'religion' and not player.technologies['religion'].workers
                         and player.base_happiness <= player.required_happiness)
        if player.discontent_workers or near_shortage:
            return (3, card.age, 0)
    if game.current_age >= 2 and scoring_job:
        return (1, int(kind == 'library'), card.age)
    return None


def farm_below_target(game, seat):
    player = game.players[seat]
    net_food = game._production_strength_values(player)["food_production"] - player.food_consumption
    return net_food < (player.population_cost or 0)


def fixed_economy_priorities(game, seat):
    """Feed one additional worker per turn, then alternate mine and lab investments."""
    next_kind = "mine"
    for row in reversed(game.action_history):
        if row["player_id"] != seat or row["action"] not in (
                "build", "upgrade", "play_build_action_card", "play_upgrade_action_card"):
            continue
        cid = row.get("target_id") or row.get("technology_id")
        tech = game.players[seat].technologies.get(cid)
        card = tech.card if tech is not None else CARDS.get(cid)
        if card and card.kind.value in ("mine", "lab"):
            next_kind = "lab" if card.kind.value == "mine" else "mine"
            break
    return {"farm": 3 if farm_below_target(game, seat) else 0, "mine": 2 if next_kind == "mine" else 1,
            "lab": 2 if next_kind == "lab" else 1}


def economic_shortfalls(game, seat, legal):
    """Missing share of a two-own-turn budget, based on visible opportunities."""
    p = game.players[seat]
    rates = game._production_strength_values(p)
    hand = {game.cards[k].card.id for k in p.civil_hand}
    owned = hand | set(p.technologies) | {p.government.id}
    options = set(hand)
    for a in legal:
        if isinstance(a, TakeCard):
            card = game.cards[game.public_board.civil_row[a.slot]].card
            price = game._take_card_cost(seat, a.slot)
            if a.use_gutenberg:
                price = p.gutenberg_civil_cost(card.technology_kind, True, price)
            if card.id in CARDS and take_priority(card, price, hand, owned, slot=a.slot) > 0:
                options.add(card.id)
    targets = [CARDS[c] for c in options if c in CARDS and c not in p.technologies
               and c != p.government.id and CARDS[c].research_cost is not None]
    research = sorted((p.effective_research_cost(c) for c in targets), reverse=True)
    builds = [c for c in [*(t.card for t in p.technologies.values()), *targets]
              if c.build_cost is not None and c.kind.value in ("farm", "mine", "lab", "library", "theater")
              and not (c.kind.value == "lab" and has_library(game, seat))
              and can_add_worker(game, seat, c.kind.value)]
    # Budget one installation per turn and at most two distinct known research projects.
    ore_goal = 2 * max((p.effective_build_cost(c) for c in builds), default=0)
    food_goal = 2 * p.food_consumption + max(0, 2 - p.worker_pool) * (p.population_cost or 0)
    budgets = {
        "farm": (food_goal, p.food + 2 * rates["food_production"]),
        "mine": (ore_goal, p.ore + 2 * max(0, rates["ore_production"] - p.corruption)),
        "lab": (sum(research[:2]), p.science + 2 * rates["science_production"]),
    }
    return {kind: max(0, need - have) / max(1, need) for kind, (need, have) in budgets.items()}


def technology_investment(game, seat, legal, shortages, *, allow_hand_release=True, food_first=False):
    """Find a legal take/develop/use or develop/use route for the bottleneck."""
    p = game.players[seat]
    hand = {game.cards[k].card.id for k in p.civil_hand}
    owned = hand | set(p.technologies) | {p.government.id}
    needs = {k: p.discontent_workers for k in HAPPINESS_FAMILIES}
    candidates = []
    for a in legal:
        if isinstance(a, TakeCard):
            card = game.cards[game.public_board.civil_row[a.slot]].card
            price = game._take_card_cost(seat, a.slot)
            if a.use_gutenberg:
                price = p.gutenberg_civil_cost(card.technology_kind, True, price)
            if take_priority(card, price, hand, owned, slot=a.slot) <= 0:
                continue
            cid = card.id
        elif isinstance(a, (DevelopTechnology, PlayTechnologyActionCard)):
            cid = a.technology_id
        else:
            continue
        card = CARDS.get(cid)
        if card is None or shortages.get(card.kind.value, 0) <= 0:
            continue
        if research_priority(cid, game.current_age, needs, owned, developed=p.technologies) <= 0:
            continue
        candidates.append((shortages[card.kind.value], not isinstance(a, TakeCard), a, cid))
    for need, _, first, cid in sorted(candidates, key=lambda entry: entry[:2], reverse=True):
        branch = deepcopy(game)
        branch.apply(seat, first)
        starts = [(branch, (first,))]
        if isinstance(first, TakeCard):
            starts = []
            for research in branch.legal_actions(seat):
                if isinstance(research, (DevelopTechnology, PlayTechnologyActionCard)) and research.technology_id == cid:
                    researched = deepcopy(branch)
                    researched.apply(seat, research)
                    starts.append((researched, (first, research)))
        for current, prefix in starts:
            if food_first and CARDS[cid].kind.value == "farm" and not farm_below_target(current, seat):
                continue
            uses = [a for a in current.legal_actions(seat) if isinstance(a, USE) and card_id(a) == cid
                    and (not isinstance(a, BUILD) or can_add_worker(current, seat, CARDS[cid].kind.value))]
            for action in sorted(uses, key=lambda a: (isinstance(a, BUILD), not isinstance(a, CARD_ASSISTED))):
                if safe_after(current, seat, action):
                    return need, tuple((step, "完成当前短缺产能的研发与投产") for step in (*prefix, action))
    # Playing a useful yellow card can free a full hand for a visible technology.
    if allow_hand_release and len(p.civil_hand) >= p.civil_hand_limit and not p.worker_pool:
        for first in legal:
            if not isinstance(first, PlayPopulationActionCard):
                continue
            branch = deepcopy(game)
            branch.apply(seat, first)
            need, plan = technology_investment(branch, seat, branch.legal_actions(seat), shortages,
                                              allow_hand_release=False, food_first=food_first)
            if plan and isinstance(plan[0][0], TakeCard):
                return need, ((first, "用黄牌拉人，腾出手牌位"), *plan)
    return 0, ()


def pick_work(game, seat, legal, rng, opening=None, *, staff_only=False, cleanup=False, shortages=None, food_first=False):
    candidates = []
    for action in legal:
        if staff_only and not isinstance(action, BUILD):
            continue
        if isinstance(action, (BuildWonder, PlayWonderActionCard)):
            if cleanup or getattr(action, 'target_player_id', None) not in (None, seat):
                continue
            wonder = game.cards[game.players[seat].unfinished_wonder].card
            if game.current_age >= 3 and wonder.age != 2:
                continue
            rank = (5 if game.current_age >= 3 else 2, 0, getattr(action, 'stages', 1))
        elif isinstance(action, USE):
            card = game.players[seat].technologies[card_id(action)].card
            rank = job_rank(game, seat, card, isinstance(action, BUILD), opening,
                            cleanup=cleanup, source_id=getattr(action, 'source_id', None))
            if (food_first and card.kind.value == "farm" and shortages["farm"]
                    and isinstance(action, BUILD) and can_add_farm_worker(game, seat)
                    and card.age < 3):
                rank = (4, shortages["farm"], 0)
            if rank is not None and shortages is not None and card.kind.value in shortages:
                need = shortages[card.kind.value]
                if need <= 0:
                    continue
                rank = (4, need, int(not isinstance(action, BUILD)))
                if food_first:
                    rank += (card.age,)
        else:
            continue
        if rank is None or (opening and card_id(action) != opening):
            continue
        candidates.append((rank, isinstance(action, CARD_ASSISTED), rng.random(), action))
    for _, _, _, action in sorted(candidates, key=lambda item: item[:3], reverse=True):
        if safe_after(game, seat, action):
            return action
    return None


def population_plan(game, seat, legal, rng, opening=None, *, shortages=None, food_first=False):
    player = game.players[seat]
    if player.worker_pool or not player.can_pay_civil_actions(2):
        return ()
    firsts = sorted((a for a in legal if isinstance(a, POP)),
                    key=lambda a: (isinstance(a, CARD_ASSISTED), rng.random()), reverse=True)
    for first in firsts:
        branch = deepcopy(game)
        branch.apply(seat, first)
        after_priorities = fixed_economy_priorities(branch, seat) if food_first else shortages
        second = pick_work(branch, seat, branch.legal_actions(seat), rng, opening, staff_only=True,
                           shortages=after_priorities, food_first=food_first)
        if second is not None:
            return ((first, '拉人，本回合已确认能付费上岗'), (second, '让刚拉的人立即上岗'))
    return ()


def spare_action_plan(game, seat, legal, rng, opening, *, shortages=None, food_first=False):
    """Spend remaining civil actions after the normal construction and card priorities."""
    player = game.players[seat]
    if not player.can_pay_civil_actions():
        return ()
    if game.current_age >= 3:
        return population_plan(game, seat, legal, rng, opening)
    if player.worker_pool:
        work = pick_work(game, seat, legal, rng, opening, cleanup=True, shortages=shortages, food_first=food_first)
        if work is not None:
            return ((work, '收尾按时代、笑脸及粮科矿顺序安排岗位'),)
        if shortages is not None:
            return ()
    growth = [a for a in legal if isinstance(a, POP)]
    if not growth:
        return ()
    first = max(growth, key=lambda a: (isinstance(a, CARD_ASSISTED), rng.random()))
    plan = ((first, '用剩余白点拉人'),)
    branch = deepcopy(game)
    branch.apply(seat, first)
    after_growth = branch.legal_actions(seat)
    after_priorities = fixed_economy_priorities(branch, seat) if food_first else shortages
    work = pick_work(branch, seat, after_growth, rng, opening, cleanup=True,
                     shortages=after_priorities, food_first=food_first)
    if work is not None:
        return (*plan, (work, '收尾按时代、笑脸及粮科矿顺序安排岗位'))
    return plan


def ore_needed_for_investment(game, seat, opening):
    player = game.players[seat]
    costs = set()
    for target in player.technologies.values():
        card = target.card
        if card.build_cost is None:
            continue
        if player.worker_pool and job_rank(game, seat, card, True, opening) is not None:
            costs.add(player.effective_build_cost(card))
        for source in player.technologies.values():
            if source.workers and source.card.kind == card.kind and source.card.age < card.age:
                if job_rank(game, seat, card, False, opening, source_id=source.card.id) is not None:
                    costs.add(player.effective_upgrade_cost(source.card, card))
    return costs


def allowed_event_choice(game, seat, action):
    if not isinstance(action, SubmitEventChoice) or action.choice not in (
            'build', 'move_worker', 'develop_technology'):
        return True
    cid = action.technology_id
    player = game.players[seat]
    if cid in LAB_TECHS and has_library(game, seat):
        return False
    if action.choice == 'develop_technology':
        return economic_route_allows(cid, player.technologies)
    if cid not in player.technologies:
        return True
    target = player.technologies[cid].card
    if target.kind.value in ('farm', 'mine') and target.age >= 3:
        return False
    source = player.technologies.get(action.source_technology_id)
    if game.current_age >= 3:
        return job_rank(game, seat, target, source is None, source_id=action.source_technology_id) is not None
    return ((source is not None and source.card.kind == target.kind)
            or can_add_worker(game, seat, target.kind.value))


def _ordinary_plan(game, seat, rng, *, own_turn=None, dynamic_economy=False):
    """Choose a legal sequence, keeping paid growth and its placement together."""
    legal = game.legal_actions(seat)
    if game.phase == 'event_choice':
        legal = tuple(a for a in legal if allowed_event_choice(game, seat, a))
        if not dynamic_economy and game.current_age in (1, 2) and not farm_below_target(game, seat):
            # Keep mandatory choices playable when every available choice is agricultural.
            others = tuple(a for a in legal if not (
                isinstance(a, SubmitEventChoice) and a.choice in ("build", "move_worker")
                and a.technology_id in game.players[seat].technologies
                and game.players[seat].technologies[a.technology_id].card.kind.value == "farm"))
            legal = others or legal
        if game.current_age >= 3:
            jobs = [a for a in legal if isinstance(a, SubmitEventChoice)
                    and a.choice in ('build', 'move_worker') and a.technology_id in game.players[seat].technologies]
            if jobs:
                def rank_event(a):
                    card = game.players[seat].technologies[a.technology_id].card
                    return job_rank(game, seat, card, a.source_technology_id is None,
                                    source_id=a.source_technology_id)
                return ((max(jobs, key=rank_event), '按末期岗位顺序处理事件'),)
    for ability, reason in ((ChooseSaladinBonus('civil_actions'), '萨拉丁选择增加一白'),
                            (ChooseChurchillBenefit('culture'), '丘吉尔获得三点文化')):
        if ability in legal:
            return ((ability, reason),)
    for action in legal:
        if (isinstance(action, SubmitEventChoice) and action.effect_id == 'development_of_religion'
                and action.choice == 'build'):
            return ((action, '宗教发展事件免费建造宗教'),)
    if game.phase == 'political_action' and SkipPoliticalAction() in legal:
        return ((SkipPoliticalAction(), '跳过政治行动，准备阶段不主动发动冲突'),)
    agreement = any(isinstance(a, SubmitEventChoice) and a.effect_id == 'international_agreement'
                    for a in legal)
    if game.phase not in ('opening', 'civil_action') and not agreement:
        end = next((a for a in legal if isinstance(a, EndTurn)), None)
        return ((end or rng.choice(legal), '按合法动作处理非民政阶段'),)

    p = game.players[seat]
    shortages = None
    food_first = False
    opening = None
    if game.phase == 'civil_action':
        if own_turn == 1 and p.technologies['bronze'].workers < 3:
            opening = 'bronze'
        elif own_turn == 2 and p.technologies['philosophy'].workers < 2:
            opening = 'philosophy'
        if game.current_age in (1, 2) and own_turn is not None and own_turn > 2:
            food_first = not dynamic_economy
            shortages = (fixed_economy_priorities(game, seat) if food_first
                         else economic_shortfalls(game, seat, legal))
        work = pick_work(game, seat, legal, rng, opening, shortages=shortages, food_first=food_first)
        if shortages and max(shortages.values()) > 0:
            work_card = CARDS.get(card_id(work)) if work is not None else None
            if food_first and isinstance(work, USE):
                work_card = p.technologies[card_id(work)].card
            protected = (isinstance(work, (BuildWonder, PlayWonderActionCard))
                         or work_card and work_card.kind.value in HAPPINESS_FAMILIES)
            if not protected:
                current_need = shortages.get(work_card.kind.value, 0) if work_card else 0
                if max(shortages.values()) > current_need:
                    need, plan = technology_investment(game, seat, legal, shortages, food_first=food_first)
                    if need > current_need:
                        return plan
        if work is not None:
            if (game.current_age >= 3 and p.base_happiness < p.required_happiness
                    and not p.worker_pool and card_id(work) not in {
                        t.card.id for t in p.technologies.values() if t.card.kind.value in HAPPINESS_FAMILIES}):
                pair = population_plan(game, seat, legal, rng, opening, shortages=shortages, food_first=food_first)
                if pair and p.technologies[card_id(pair[-1][0])].card.kind.value in HAPPINESS_FAMILIES:
                    return pair
            if isinstance(work, (BuildWonder, PlayWonderActionCard)):
                reason = '修建在建奇观'
            else:
                reason = '执行开局建设' if opening else '升级生产岗位或安排工人上岗'
            return ((work, reason),)
        pair = population_plan(game, seat, legal, rng, opening, shortages=shortages, food_first=food_first)
        liner = UseWonderAbility('ocean_liner_service')
        if liner in legal:
            use_liner = (liner, '拉人判定结束，使用远洋邮轮免费增加人口')
            if pair:
                after = deepcopy(game)
                for action, _ in pair:
                    after.apply(seat, action)
                if liner in after.legal_actions(seat):
                    return (*pair, use_liner)
            # Reserve the last yellow token if paid growth would disable the ship.
            return (use_liner,)
        if pair:
            return pair

    hand = [game.cards[i].card.id for i in p.civil_hand]
    owned = set(hand) | set(p.technologies) | {p.government.id}
    wonders_taken = {row['card_id'] for row in game.action_history
                     if row['player_id'] == seat and row['action'] == 'take_card'}
    wonders_taken.update(game.cards[key].card.id for key in p.completed_wonders)
    needs = {k: p.discontent_workers for k in HAPPINESS_FAMILIES}
    candidates = []
    for a in legal:
        rank = None
        if isinstance(a, PlayLeader):
            rank, reason = (3, 1, int(a.use_hammurabi)), '优先打出手中的领袖'
        elif isinstance(a, (DevelopTechnology, PlayTechnologyActionCard)):
            priority = research_priority(a.technology_id, game.current_age, needs, owned,
                                         developed=p.technologies)
            if priority > 0:
                rank, reason = (3, 0, priority), '按白点、科研、矿、粮、脸、图书馆、剧院顺序研发'
        elif isinstance(a, ChangeGovernment):
            government = CARDS[a.technology_id]
            if government.civil_actions > p.government.civil_actions or government.id == 'democracy':
                rank, reason = (3, 0, 12 if a.revolution else 68), '换用白点更多的政体或民主制'
        elif isinstance(a, PlayReserveActionCard):
            if a.gain_kind == 'food':
                cost = p.population_cost
                feeds_worker = not p.worker_pool and cost is not None and p.food < cost <= p.food + a.amount
                if feeds_worker or p.food + game._production_strength_values(p)['food_production'] < p.food_consumption:
                    rank, reason = (3, 0, 96), '用储备补足供养或拉人的粮食'
            else:
                costs = ore_needed_for_investment(game, seat, opening)
                if any(p.ore < amount <= p.ore + a.amount for amount in costs):
                    rank, reason = (3, 0, 96), '用储备补足建造或升级所缺的矿'
        elif isinstance(a, PlayActionCard) and action_family(a.card_id) == 'revolutionary_idea':
            if any(research_priority(cid, game.current_age, needs, owned, developed=p.technologies) > 0 and
                   p.effective_research_cost(CARDS[cid]) > p.science for cid in hand):
                rank, reason = (3, 0, 95), '用革命理念补足手中科技的研发费用'
        elif isinstance(a, PlayStoredGoodsActionCard):
            rank, reason = (3, 0, 35), '使用行动牌补充粮矿'
        elif isinstance(a, TakeCard) or (agreement and a.choice == 'take_card'):
            card = game.cards[game.public_board.civil_row[a.slot]].card
            price = game._take_card_cost(seat, a.slot)
            if getattr(a, 'use_gutenberg', False):
                price = p.gutenberg_civil_cost(card.technology_kind, True, price)
            priority = take_priority(card, price, hand, owned, slot=a.slot, wonders_taken=wonders_taken)
            if priority > 0:
                rank, reason = (2, TAKE_ORDER[str(card.kind)], priority), f'按类别优先级拿牌（{price}白）'
        elif isinstance(a, EndTurn) or (agreement and a.choice == 'pass'):
            rank, reason = (1, 0, 0), '保留资源并结束回合'
        if rank is not None:
            candidates.append((rank, isinstance(a, CARD_ASSISTED), rng.random(), a, reason))
    if not candidates:
        return ((rng.choice(legal), '处理引擎要求的回合选择'),)
    best = max(candidates, key=lambda item: item[:3])
    if isinstance(best[3], EndTurn) and game.phase == 'civil_action':
        spare = spare_action_plan(game, seat, legal, rng, opening, shortages=shortages, food_first=food_first)
        if spare:
            return spare
    return ((best[3], best[4]),)


def future_wonder_turns(game, seat):
    """Own turns after this one, assuming the fastest possible public row turnover."""
    count = len(game.players)
    if game.final_turns_remaining is not None:
        return [4] * ((game.final_turns_remaining - 1) // count)
    row = game.public_board.civil_row
    discard = 5 - count
    next_refill = len(row) - sum(key is not None for key in row[discard:])
    deck_left = max(0, len(game.public_board.civil_deck) - next_refill)
    transition = 1 + ceil(deck_left / len(row))
    to_starter = (game.starting_player - seat - transition) % count
    end = transition + to_starter + count
    return [3 if turn < transition else 4 for turn in range(count, end, count)]


def own_wonder_action(game, seat):
    legal = game.legal_actions(seat)
    stages = (a for a in legal if isinstance(a, (BuildWonder, PlayWonderActionCard))
              and getattr(a, 'target_player_id', None) in (None, seat))
    stage = max(stages, key=lambda a: (getattr(a, 'stages', 1), -a.resource_cost,
                                       -sum(n for _, n in a.payment.final_tokens)), default=None)
    if stage is not None:
        return stage
    # The only whitelisted age III wonder, Fast Food Chains, costs ore.
    best = None
    most_ore = game.players[seat].ore
    for action in legal:
        if not (isinstance(action, PlayStoredGoodsActionCard)
                or isinstance(action, PlayReserveActionCard) and action.gain_kind == 'resources'):
            continue
        branch = deepcopy(game)
        branch.apply(seat, action)
        if branch.players[seat].ore > most_ore:
            best, most_ore = action, branch.players[seat].ore
    return best


def can_finish_wonder_later(game, seat):
    """Project legal construction after passing now, with no help from future draws."""
    future = future_wonder_turns(game, seat)
    if not future:
        return False
    probe = deepcopy(game)
    player = probe.players[seat]
    # Keep real production, consumption, corruption and the civil-action reset.
    # Advance only this player's economy; opponents and hidden draws are unknown.
    probe._draw_military_cards = lambda *_: None
    probe._replenish_for_ordinary_turn = lambda: None
    probe.final_turns_remaining = None
    for age in future:
        probe._finish_ordinary_turn(seat)
        if probe.phase == 'saladin_choice':
            player.choose_saladin_bonus('civil_actions')
            probe._complete_ordinary_turn(seat)
        if probe.current_age != age:
            probe._resolve_end_of_age(3)
            probe.current_age = age
        probe.current_player = probe.turn_owner_id = seat
        probe.phase = 'civil_action'
        while player.unfinished_wonder is not None:
            action = own_wonder_action(probe, seat)
            if action is None:
                break
            probe.apply(seat, action)
        if player.unfinished_wonder is None:
            return True
    return False


def choose_plan(game, seat, rng, *, own_turn=None, dynamic_economy=False):
    plan = _ordinary_plan(game, seat, rng, own_turn=own_turn, dynamic_economy=dynamic_economy)
    player = game.players[seat]
    if (game.phase != 'civil_action' or game.current_age < 3 or not player.unfinished_wonder
            or game.cards[player.unfinished_wonder].card.age != 3):
        return plan
    if isinstance(plan[0][0], (ChooseChurchillBenefit, UseWonderAbility)) or EndTurn() not in game.legal_actions(seat):
        return plan
    can_wait = can_finish_wonder_later(game, seat)
    if not can_wait:
        stage = own_wonder_action(game, seat)
        if stage is not None:
            return ((stage, '再等一轮可能无法完工，本轮修建奇观'),)
    if isinstance(plan[0][0], EndTurn) or not can_wait:
        return plan
    branch = deepcopy(game)
    for action, _ in plan:
        branch.apply(seat, action)
    if branch.phase == 'civil_action' and not can_finish_wonder_later(branch, seat):
        liner = UseWonderAbility('ocean_liner_service')
        if liner in game.legal_actions(seat):
            return ((liner, '使用远洋邮轮免费增加人口'),)
        return ((EndTurn(), '为末轮完成奇观保留资源'),)
    return plan


def choose(game, seat, rng, *, own_turn=None):
    return choose_plan(game, seat, rng, own_turn=own_turn)[0]



class RuleAgent:
    """Select one engine action at a time, retaining verified follow-up actions."""

    def __init__(self, seed: int = 0, *, dynamic_economy: bool = False):
        self.dynamic_economy = dynamic_economy
        self.rng = Random(seed)
        self._pending = ()
        self._next_step = None

    def decision(self, game: TTAGame, player_id: int) -> Action:
        step = len(game.action_history)
        legal = game.legal_actions(player_id)
        if not legal:
            raise ValueError("this seat has no pending decision")
        if (not self._pending or self._next_step != (game, player_id, step)
                or self._pending[0][0] not in legal):
            # Each seat ends its opening draft before its first ordinary turn.
            own_turn = max(1, sum(row["player_id"] == player_id and row["action"] == "end_turn"
                                  for row in game.action_history))
            self._pending = choose_plan(game, player_id, self.rng, own_turn=own_turn,
                                        dynamic_economy=self.dynamic_economy)
        (action, _), *self._pending = self._pending
        self._next_step = (game, player_id, step + 1) if self._pending else None
        return action
