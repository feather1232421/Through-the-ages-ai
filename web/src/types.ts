export type SeatType = 'human' | 'random' | 'rule' | 'model'
export type CivilCardColor = 'brown' | 'gray' | 'green' | 'blue' | 'red' | 'orange' | 'purple' | 'yellow'

export type TerritoryRewardKind = 'science' | 'ore' | 'food' | 'culture' | 'population'
  | 'military_cards' | 'strength' | 'happiness' | 'yellow' | 'blue' | 'blue_loss' | 'white' | 'red'
export type TerritoryRewardMark = [TerritoryRewardKind, number]
export interface TerritoryRewards {
  center: TerritoryRewardMark[]
  lower?: TerritoryRewardMark[]
  left?: TerritoryRewardMark[]
  right?: TerritoryRewardMark[]
}

export type TacticUnit = 'infantry' | 'cavalry' | 'artillery'
export interface TacticFace {
  units: TacticUnit[]
  strengths: number[]
  strength_note: string | null
}

export interface MilitaryCatalogCard {
  id: string
  name_en: string
  name_zh: string | null
  kind: 'event' | 'territory' | 'tactic' | 'bonus' | 'treaty' | 'aggression' | 'war'
  age: number
  count: number
  bonus_strength: number | null
  bonus_colonization: number | null
  red_action_count: number | null
  effect_zh: string | null
  territory_rewards: TerritoryRewards | null
  tactic_face: TacticFace | null
}

export interface MilitaryHandCard extends MilitaryCatalogCard {
  instance_id: string
}

export interface KnownEvent {
  card: MilitaryHandCard
  pile: 'future' | 'current' | 'public'
}

export interface FlemingPeek {
  target_player_id: number
  cards: MilitaryHandCard[]
  epoch: number
}

export interface EventOriginCount {
  source: 'player' | 'opening' | 'unknown'
  player_id: number | null
  age: number
  count: number
}

export interface TacticView {
  card: MilitaryHandCard
  sun_tzu_legacy: boolean
}

export interface MilitaryCatalog {
  player_count: number
  cards: MilitaryCatalogCard[]
}

export interface CivilCardCatalog {
  selection: Array<{ age: number; leaders: CardFace[]; wonders: CardFace[] }>
  cards: Array<{ card: CardFace; count: number }>
}

export interface ProductionStats {
  food: number
  ore: number
  science_production: number
  culture_production: number
  strength: number
  happiness: number
}

export interface CardFace {
  color: CivilCardColor
  card_id: string
  name: string
  name_en: string
  name_zh: string
  rules_zh: string
  attached_leader_name?: string | null
  destroyed?: boolean
  implementation_status: 'implemented' | 'partially_implemented' | 'playable_no_effect' | 'not_implemented'
  kind: 'leader' | 'wonder' | 'action' | 'technology'
  age: number
  edition: string
  technology_kind: string | null
  wonder_costs: number[]
  retained_wonder_tokens: number
  wonder_cost_kind: 'ore' | 'food'
  research_cost: number | null
  revolution_cost: number | null
  civil_actions: number
  military_actions: number
  urban_building_limit: number | null
  production: ProductionStats | null
  effect_badges: Array<{
    kind: 'culture' | 'happiness' | 'strength' | 'science' | 'colonization' | 'ore_production'
      | 'blue_tokens' | 'yellow_tokens' | 'wonder_stages' | 'construction_discount'
    value: number | string
  }>
}

export interface TechnologyView extends ProductionStats {
  color: CivilCardColor
  name_en: string
  name_zh: string
  card_face: CardFace | null
  kind: string
  age: number
  workers: number
  blue_tokens: number
  research_cost: number | null
  build_cost: number | null
  effective_build_cost: number | null
}

export interface GovernmentView {
  id: string
  name_en: string
  name_zh: string
  age: number
  civil_actions: number
  military_actions: number
  urban_building_limit: number | null
  strength: number
  happiness: number
  science_production: number
  culture_production: number
}

export interface PlayerView {
  player_id: number
  catherine_used_this_game: boolean
  yellow_bank: number
  yellow_tokens_out_of_game: number
  blue_bank: number
  worker_pool: number
  government: string
  government_details: GovernmentView
  government_card_face: CardFace | null
  civil_actions: number
  military_actions: number
  civil_hand_limit: number
  military_hand_limit: number
  population_cost: number | null
  leader_ability_costs: Record<string, { food: number; ore: number }>
  technologies: Record<string, TechnologyView>
  food: number
  ore: number
  science: number
  culture: number
  food_production: number
  ore_production: number
  science_production: number
  culture_production: number
  strength: number
  happiness: number
  hybrid_war_happiness_penalty: number
  colonization_bonus: number
  wonder_stages_per_action: number
  required_happiness: number
  discontent_workers: number
  ignored_discontent_workers: number
  food_consumption: number
  corruption: number
  faces_uprising: boolean
  available_civil_actions: number
  available_military_actions: number
  civil_hand: CardFace[]
  civil_hand_colors: string[]
  effective_research_costs: Record<string, number>
  gutenberg_research_costs: Record<string, number>
  military_hand: MilitaryHandCard[] | null
  colonies: MilitaryHandCard[]
  military_hand_count: number
  military_hand_ages: number[]
  private_tactics: TacticView[]
  current_tactic_instance_id: string | null
  tactic_used_this_turn: boolean
  leader: CardFace | null
  future_yellow_tokens: number
  leader_military_resources: number
  temporary_military_science: number
  churchill_used_this_turn: boolean
  leader_construction_resources: number
  leader_replaced_this_turn: boolean
  leader_replacement_refund: number
  hammurabi_used_this_turn: boolean
  gutenberg_used_this_turn: boolean
  bach_used_this_turn: boolean
  saladin_bonus: 'strength' | 'civil_actions' | null
  action_card_bonus: number
  action_card_bonus_used_this_turn: boolean
  hammurabi_conversion_available: boolean
  wonder_attached_leaders: Record<string, string>
  homer_legacy_happiness: number
  unfinished_wonder: CardFace | null
  unfinished_wonder_progress: number
  completed_wonders: CardFace[]
  wonder_abilities_used_this_turn: string[]
  temporary_military_resources: number
  temporary_military_actions: number
}

export interface AggressionState {
  himeji_attacker_unit_id?: string | null
  attacker_id: number
  defender_id: number
  instance_id: string
  attacker_strength: number
  defender_strength: number
  red_cost: number
  card: MilitaryHandCard
}

export interface AggressionResult extends AggressionState {
  himeji_defender_unit_id?: string | null
  defended: boolean
  defense_cards_used: number
  transfer_kind?: 'science' | 'culture'
  transfer_amount?: number
  food_lost?: number
  resources_lost?: number
  food_gained?: number
  resources_gained?: number
  population_lost?: number
  science_transferred?: number
  culture_transferred?: number
  destroyed_buildings?: string[]
  raid_resource_award?: number
  removed_card?: CardFace
  stolen_card?: CardFace
  stolen_colony?: MilitaryHandCard
  culture_gained?: number
}

export interface PendingAttackChoice {
  attacker_id: number
  defender_id: number
  chooser_id: number
  card: MilitaryHandCard
  raid_step?: number
}

export interface PactState {
  instance_id: string
  proposer_id: number
  target_player_id: number
  a_player_id: number
  b_player_id: number
  card: MilitaryHandCard
  exchange_used_player_ids?: number[]
}

export interface PactResult extends PactState {
  accepted: boolean
}

export interface WarState {
  attacker_id: number
  defender_id: number
  instance_id: string
  red_cost: number
  happiness_penalty?: number
  card: MilitaryHandCard
}

export interface WarResult extends WarState {
  himeji_attacker_unit_id?: string | null
  himeji_defender_unit_id?: string | null
  attacker_strength: number
  defender_strength: number
  winner_id: number | null
  loser_id: number | null
  strength_difference: number
  transfer_kind?: 'culture'
  transfer_amount?: number
  yellow_tokens_transferred?: number
  science_limit?: number
  science_transferred?: number
  stolen_technologies?: string[]
  stolen_technology_names?: string[]
  destroyed_technologies?: string[]
  destroyed_technology_names?: string[]
}

export interface PendingTechnologyWar {
  turn_player_id: number
  winner_id: number
  loser_id: number
  science_limit: number
  stage: 'winner_choice' | 'return_blue'
  technology_ids?: string[]
}

export interface PendingHimejiWar {
  turn_player_id: number
  instance_id: string
  attacker_id: number
  defender_id: number
  participants: number[]
  choices: Record<string, string | null>
  card: MilitaryHandCard
}

export interface PendingEventChoice {
  card: MilitaryHandCard
  revealer_id: number
  submitted_player_ids: number[]
  candidates: MilitaryHandCard[]
}

export interface EventChoiceResult {
  card: MilitaryHandCard
  revealer_id: number
  choices: Array<{ player_id: number; type: 'submit_event_choice'; effect_id: string;
    choice: string; technology_id?: string; payment?: Payment; use_jobs?: boolean;
    food_amount?: number; resource_amount?: number;
    instance_id?: string; blue_loss?: BlueTokenLoss;
    target_player_id?: number;
    source_technology_id?: string;
    slot?: number;
    effect_name_zh?: string | null }>
}

export interface PendingColonization {
  card: MilitaryHandCard
  revealer_id: number
  stage: 'bid' | 'send' | 'reward'
  bid: number
  winner_id: number | null
  active_player_ids: number[]
}

export interface ColonizationResult {
  card: MilitaryHandCard
  instance_id: string
  winner_id: number | null
  bid: number
  force?: number
  units?: Array<[string, number]>
  bonus_cards?: string[]
  cook_card_count?: number
  isabella_ore?: number
  columbus?: boolean
  suez?: boolean
  bonus_card_faces?: MilitaryHandCard[]
}

export interface FinalEventResult {
  instance_id: string
  card: MilitaryHandCard
  culture_changes: number[]
}

export interface FinalStanding {
  player_id: number
  culture: number
  rank: number
}

export interface UnitedNationsReveal {
  owner_id: number
  instance_id: string
  card: MilitaryHandCard
  culture_changes: number[]
}

export interface Observation {
  action_log: Array<{ sequence: number; player_id: number; label: string }>
  common_tactics: TacticView[]
  pending_wars: WarState[]
  last_war_result: WarResult | null
  pending_technology_war: PendingTechnologyWar | null
  pending_himeji_war: PendingHimejiWar | null
  active_pacts: PactState[]
  pending_pact: PactState | null
  last_pact_result: PactResult | null
  pending_aggression: AggressionState | null
  last_aggression_result: AggressionResult | null
  pending_attack_choice: PendingAttackChoice | null
  pending_event: PendingEventChoice | null
  pending_colonization: PendingColonization | null
  last_colonization_result: ColonizationResult | null
  last_event_choice_result: EventChoiceResult | null
  final_event_results: FinalEventResult[]
  final_standings: FinalStanding[]
  united_nations_reveals: UnitedNationsReveal[]
  olympics_used_this_game: boolean
  olympics_active_player_id: number | null
  civil_card_selection: Array<{ age: number; leaders: CardFace[]; wonders: CardFace[] }>
  civil_deck_count: number
  military_deck_count: number | null
  discarded_military_counts: Record<string, number>
  military_strength_ranking: number[]
  boudica_pending_choice: boolean
  saladin_pending_choice: boolean
  pending_blue_token_returns: Array<{ player_id: number; amount: number; reason: string }>
  phase: string
  current_age: number
  current_player: number
  starting_player: number
  final_turns_remaining: number | null
  nobel_prize_established: boolean
  civil_row: Array<CardFace | null>
  civil_row_costs: number[]
  remaining_civil_cards: Record<string, number>
  current_event_count: number
  current_events_by_age: Array<{ age: number; count: number }>
  current_event_origin_snapshot: EventOriginCount[]
  current_event_revealed_since_shuffle: number
  nostradamus_seen_events: KnownEvent[]
  joan_peek_card: MilitaryHandCard | null
  joan_peek_epoch: number | null
  fleming_last_peek: FlemingPeek | null
  future_event_count: number
  future_events_by_age: Array<{ age: number; count: number }>
  future_event_origins_by_age: EventOriginCount[]
  past_events: MilitaryHandCard[]
  latest_revealed_event: MilitaryHandCard | null
  retired_age_a_count: number
  players: PlayerView[]
}

export type Payment = Array<[string, number]>
export type Gain = Array<[string, number]>
export interface BlueTokenLoss {
  from_bank: number
  from_technologies: Array<[string, number]>
}

export type LegalAction =
  | { type: 'exchange_wonder_tokens'; wonder_id: string; tokens: number; resource_gain: Gain }
  | { type: 'use_wonder_ability'; wonder_id: string }
  | { type: 'choose_boudica_reward'; reward: 'food' | 'resources' | 'science'; gain?: Gain }
  | { type: 'choose_saladin_bonus'; bonus: 'strength' | 'civil_actions' }
  | { type: 'return_blue_tokens'; blue_loss: BlueTokenLoss }
  | { type: 'exchange_pact_goods'; proposer_id: number }
  | { type: 'take_card'; slot: number; use_gutenberg?: boolean }
  | { type: 'end_turn' }
  | { type: 'skip_political_action' }
  | { type: 'hold_olympics' }
  | { type: 'skip_olympics' }
  | { type: 'peek_fleming_hand'; target_player_id: number }
  | { type: 'skip_fleming_peek' }
  | { type: 'remove_alexander' }
  | { type: 'use_catherine_ability' }
  | { type: 'colonize_with_columbus'; instance_id: string }
  | { type: 'colonize_with_suez'; instance_id: string }
  | { type: 'skip_suez_colonization' }
  | { type: 'reveal_united_nations_event'; instance_id: string }
  | { type: 'skip_united_nations_event' }
  | { type: 'prepare_event'; instance_id: string }
  | { type: 'bid_colony'; amount: number }
  | { type: 'pass_colony' }
  | { type: 'send_colonists'; units: Array<[string, number]>; bonus_cards: string[]; isabella_ore: number; cook_cards?: string[] }
  | { type: 'choose_colony_reward'; kind: 'science' | 'ore' | 'food' | 'culture' }
  | { type: 'submit_event_choice'; effect_id: string; choice: string;
      technology_id?: string; payment?: Payment; use_jobs?: boolean;
      food_amount?: number; resource_amount?: number;
      instance_id?: string; blue_loss?: BlueTokenLoss; target_player_id?: number;
      source_technology_id?: string; slot?: number }
  | { type: 'declare_aggression'; instance_id: string; target_player_id: number; himeji_unit_id?: string }
  | { type: 'declare_war'; instance_id: string; target_player_id: number }
  | { type: 'offer_pact'; instance_id: string; target_player_id: number; proposer_is_a: boolean }
  | { type: 'respond_pact'; accept: boolean }
  | { type: 'cancel_pact'; proposer_id: number }
  | { type: 'defend_aggression'; instance_ids: string[]; himeji_unit_id?: string }
  | { type: 'concede_aggression' }
  | { type: 'choose_himeji_unit'; technology_id?: string }
  | { type: 'submit_attack_choice'; choice: string;
      food_amount?: number; resource_amount?: number; technology_id?: string;
      instance_id?: string; card_id?: string; blue_loss?: BlueTokenLoss }
  | { type: 'submit_technology_war'; technology_ids: string[]; blue_loss?: BlueTokenLoss }
  | { type: 'discard_military_card'; instance_id: string }
  | { type: 'play_tactic'; instance_id: string }
  | { type: 'copy_tactic'; instance_id: string }
  | { type: 'choose_churchill_benefit'; benefit: 'culture' | 'military' }
  | { type: 'develop_technology'; technology_id: string; use_gutenberg?: boolean; use_jobs?: boolean }
  | { type: 'change_government'; technology_id: string; revolution: boolean; use_jobs?: boolean }
  | { type: 'play_leader'; leader_id: string; homer_wonder_id?: string; blue_loss?: BlueTokenLoss; use_hammurabi?: boolean }
  | { type: 'play_action_card'; card_id: string }
  | { type: 'play_build_action_card'; card_id: string; technology_id: string; resource_cost: number; payment: Payment }
  | { type: 'play_upgrade_action_card'; card_id: string; source_id: string; target_id: string; resource_cost: number; payment: Payment }
  | { type: 'play_population_action_card'; card_id: string; food_cost: number; payment: Payment; food_gain: Gain }
  | { type: 'play_stored_goods_action_card'; card_id: string; food_gain: Gain; resource_gain: Gain }
  | { type: 'play_reserve_action_card'; card_id: string; gain_kind: 'food' | 'resources'; amount: number; gain: Gain }
  | { type: 'play_technology_action_card'; card_id: string; technology_id: string; science_cost: number; science_gain: number; use_jobs?: boolean }
  | { type: 'play_wonder_action_card'; card_id: string; wonder_id: string; resource_cost: number; payment: Payment; food_gain?: Gain }
  | { type: 'build_wonder'; wonder_id: string; stages: number; resource_cost: number; payment: Payment; target_player_id?: number; food_gain?: Gain }
  | { type: 'increase_population'; payment: Payment }
  | { type: 'build'; technology_id: string; payment: Payment; use_gutenberg?: boolean }
  | { type: 'upgrade'; source_id: string; target_id: string; payment: Payment; use_gutenberg?: boolean; use_bach?: boolean }
  | { type: 'destroy'; technology_id: string }
  | { type: 'build_military_unit'; technology_id: string; payment: Payment }
  | { type: 'recruit_with_barbarossa'; technology_id: string; food_payment: Payment; payment: Payment }
  | { type: 'upgrade_military_unit'; source_id: string; target_id: string; payment: Payment }
  | { type: 'disband_military_unit'; technology_id: string }

export interface MatchView {
  match_id: string
  play_mode: "hotseat" | "seated"
  viewer_id: number
  seat_claimed: boolean[]
  revision: number
  seat_types: SeatType[]
  player_names?: string[]
  current_controller: SeatType
  can_undo: boolean
  observation: Observation
  legal_actions: LegalAction[]
}
