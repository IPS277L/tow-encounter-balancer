"""GM declarations and live spatial illusions for PG1.4 VIII168/170."""
from dataclasses import dataclass, replace
from enum import Enum

from towr.domain.pc_magic_source_models import PcSpellId, pc_spell_definition
from towr.domain.condition_models import Condition
from towr.domain.fate_models import FateGloriousSpendResult
from towr.domain.reload_models import ReloadableWeaponState
from towr.domain.test_models import DiceModifier, QualityModifier, Skill, TestQuality, TestRequest, TestResult
from towr.domain.turn_models import ActionExecutionReceipt
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcFateDecline


COLUMN = PcSpellId.COLUMN_OF_CRYSTAL
BEAST = PcSpellId.SHIMMERING_BEAST
TWIN = PcSpellId.SHIMMERING_TWIN
SPATIAL_ILLUSIONS = (COLUMN,BEAST,TWIN)
COLUMN_RULE_ID = pc_spell_definition(COLUMN).rule_id
BEAST_RULE_ID = pc_spell_definition(BEAST).rule_id
TWIN_RULE_ID = pc_spell_definition(TWIN).rule_id


def _id(value):
    if type(value) is not str or not value.strip():
        raise TypeError('spatial illusion needs an exact nonempty source identifier')


@dataclass(frozen=True, slots=True)
class PcCrystalColumn:
    caster_id: str
    first_zone: int
    second_zone: int
    gm_confirmation_id: str
    informed_actor_ids: tuple[str, ...] = ()
    known_shots: tuple[tuple[str, str], ...] = ()

    def __post_init__(self):
        _id(self.caster_id)
        _id(self.gm_confirmation_id)
        if type(self.first_zone) is not int or type(self.second_zone) is not int or self.second_zone != self.first_zone+1:
            raise ValueError('Crystal Column requires one ordered edge between adjacent ground Zones')
        if type(self.informed_actor_ids) is not tuple or type(self.known_shots) is not tuple:
            raise TypeError('Crystal Column knowledge requires immutable scene facts')
        for actor in self.informed_actor_ids:
            _id(actor)
        for pair in self.known_shots:
            if type(pair) is not tuple or len(pair) != 2 or pair[0] == pair[1]:
                raise ValueError('known Shot requires its shooter and distinct target')
            for actor in pair:
                _id(actor)
        if len(set(self.informed_actor_ids)) != len(self.informed_actor_ids) or len(set(self.known_shots)) != len(self.known_shots):
            raise ValueError('Crystal Column knowledge cannot repeat')


class ShimmeringBeastSize(str, Enum):
    SMALL = 'small'
    BEAST = 'beast'
    HUMAN_SIZED = 'human_sized'
    MIGHTY = 'mighty'

    @property
    def casting_value(self):
        return (ShimmeringBeastSize.SMALL,ShimmeringBeastSize.BEAST,
            ShimmeringBeastSize.HUMAN_SIZED,ShimmeringBeastSize.MIGHTY).index(self)+1


@dataclass(frozen=True, slots=True)
class PcShimmeringBeast:
    caster_id: str
    zone: int
    size: ShimmeringBeastSize
    appearance: str
    gm_confirmation_id: str

    def __post_init__(self):
        for value in (self.caster_id,self.appearance,self.gm_confirmation_id):
            _id(value)
        if type(self.zone) is not int or type(self.size) is not ShimmeringBeastSize:
            raise TypeError('Shimmering Beast requires its exact Zone and size')


@dataclass(frozen=True, slots=True)
class PcShimmeringTwin:
    caster_id: str
    zone: int
    gm_confirmation_id: str

    def __post_init__(self):
        for value in (self.caster_id,self.gm_confirmation_id):_id(value)
        if type(self.zone) is not int:
            raise TypeError('Shimmering Twin requires its exact Zone')


class BeastSceneAction(str, Enum):
    MOVE = 'move'
    INSPECT = 'inspect'
    ATTACK = 'attack'


@dataclass(frozen=True, slots=True)
class PcShimmeringBeastAction:
    caster_id: str
    actor_id: str
    round_number: int
    kind: BeastSceneAction
    gm_confirmation_id: str
    destination_zone: int | None = None

    def __post_init__(self):
        for value in (self.caster_id,self.actor_id,self.gm_confirmation_id):
            _id(value)
        if type(self.round_number) is not int or self.round_number < 1:
            raise ValueError('Shimmering Beast action needs a positive round')
        if type(self.kind) is not BeastSceneAction:
            raise TypeError('Shimmering Beast action needs its exact kind')
        if self.kind is BeastSceneAction.MOVE:
            if self.caster_id != self.actor_id or type(self.destination_zone) is not int:
                raise ValueError('only the caster moves the Beast to a declared Zone')
        elif self.destination_zone is not None or self.caster_id == self.actor_id:
            raise ValueError('only a distinct observer inspects or attacks the Beast')


def validate_spatial_illusions(scene,maximum_zone):
    for rows, value_type in ((scene.crystal_columns,PcCrystalColumn),
            (scene.shimmering_beasts,PcShimmeringBeast),(scene.shimmering_twins,PcShimmeringTwin),
            (scene.shimmering_beast_actions,PcShimmeringBeastAction)):
        if type(rows) is not tuple or any(type(row) is not value_type for row in rows):
            raise TypeError('spatial illusions require immutable typed scene facts')
        for row in rows:
            replace(row)
    for rows in (scene.crystal_columns,(*scene.shimmering_beasts,*scene.shimmering_twins)):
        if len({row.caster_id for row in rows}) != len(rows):
            raise ValueError('one declared spatial illusion of each kind per caster')
    if any(not -3 <= row.first_zone < row.second_zone <= maximum_zone for row in scene.crystal_columns):
        raise ValueError('Crystal Column edge must be part of the battlefield')
    if any(not -3 <= row.zone <= maximum_zone for row in (*scene.shimmering_beasts,*scene.shimmering_twins)):
        raise ValueError('Shimmering illusion must start in a real ground Zone')
    casters = {row.caster_id for row in (*scene.shimmering_beasts,*scene.shimmering_twins)}
    actions = scene.shimmering_beast_actions
    if any(row.caster_id not in casters or row.destination_zone is not None
            and not -3 <= row.destination_zone <= maximum_zone for row in actions):
        raise ValueError('Shimmering Beast action needs its declared caster and ground Zone')
    if len({(row.actor_id,row.round_number,row.kind) for row in actions}) != len(actions):
        raise ValueError('one Beast declaration of each kind per actor and round')


def validate_spatial_illusion_actors(scene,actors,max_rounds):
    if scene is None:
        return
    known = set(actors)
    for row in scene.crystal_columns:
        if not {row.caster_id,*row.informed_actor_ids,*(actor for pair in row.known_shots for actor in pair)} <= known:
            raise ValueError('Crystal Column facts require actual scene actors')
    if any(row.caster_id not in known for row in (*scene.shimmering_beasts,*scene.shimmering_twins)) or any(
            row.actor_id not in known or row.round_number > max_rounds for row in scene.shimmering_beast_actions):
        raise ValueError('Shimmering Beast facts require actual actors and rounds')


def validate_shimmering_twin_source(source):
    scene=source.battlefield
    if scene is None or not scene.shimmering_twins:
        return
    from towr.domain.pc_magic_actor_models import source_actor_wizard
    from towr.domain.pc_magic_source_models import wizard_knows_spell
    for row in scene.shimmering_twins:
        if not wizard_knows_spell(source_actor_wizard(source,row.caster_id),TWIN):
            raise ValueError('Shimmering Twin requires its actual Hermit Witch source')


def validate_beast_observers(scene,profiles):
    if scene is None:
        return
    for row in scene.shimmering_beast_actions:
        if row.kind is BeastSceneAction.INSPECT and row.actor_id in profiles:
            profile = profiles[row.actor_id]
            if profile is None or profile.initiative is None or profile.awareness is None:
                raise ValueError('Shimmering Beast inspection requires actual Initiative and Awareness')


def shimmering_beast_declaration(scene, actor):
    return None if scene is None else next(
        (row for row in scene.shimmering_beasts if row.caster_id == actor), None)


def shimmering_twin_declaration(scene, actor):
    return None if scene is None else next((row for row in scene.shimmering_twins if row.caster_id==actor),None)


def shimmering_beast_definition(size):
    return replace(pc_spell_definition(BEAST), casting_value=size.casting_value)


def spatial_illusion_definition(state,actor,spell,*,use_ashur=False):
    if spell is BEAST:
        source = shimmering_beast_declaration(state.source.battlefield, actor)
        if source is not None:
            return shimmering_beast_definition(source.size)
    definition = pc_spell_definition(spell)
    if use_ashur:
        from towr.domain.pc_improvised_spell_models import PcImprovisedSpell
        if type(spell) is not PcImprovisedSpell:
            raise ValueError('Book of Ashur discounts only a declared Improvised Spell')
        definition = replace(definition,casting_value=max(1,(definition.casting_value+1)//2))
    return definition


def spatial_illusion_lifetimes(state,spell):
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    from towr.domain.pc_ongoing_lifetime_models import active_initial_spell_sources, pc_cast_spell_lifetimes
    initial = active_initial_spell_sources(state,spell)
    origins = {cast.ongoing_origin.instance.id for cast in completed_casting_proofs(state.history)
        if cast.spell_id is spell and cast.ongoing_origin is not None}
    return (*initial, *(row for row in pc_cast_spell_lifetimes(state)
        if row.active and row.instance.id in origins)) if origins else initial


def spatial_illusion_plan(state,actor,spell,targets):
    from towr.domain.pc_battlefield_models import _zone_distance
    from towr.domain.pc_formal_spell_scene_models import ground_zone_id
    from towr.domain.pc_magic_models import SpellChoice
    scene = state.source.battlefield
    if scene is None or any(row.instance.caster_id == actor for row in spatial_illusion_lifetimes(state,spell)):
        return SpellChoice()
    spatial = state.battlefield.spatial
    origin = spatial.placement_for(actor).zone_id
    if spell is COLUMN:
        row = next((row for row in scene.crystal_columns if row.caster_id == actor),None)
        if row is not None and (targets is None or actor in targets) and origin in column_edge(state,row):
            return SpellChoice(spell,(actor,),.9)
    else:
        row = (shimmering_twin_declaration(scene,actor) if spell is TWIN else shimmering_beast_declaration(scene, actor))
        if row is not None:
            zone = ground_zone_id(state,row.zone)
            if (targets is None or zone in targets) and _zone_distance(spatial.graph,origin,zone) <= 2:
                value=.85
                if spell is TWIN and any(action.caster_id==actor and action.kind is BeastSceneAction.ATTACK
                        and action.round_number>=state.round_state.round_number for action in scene.shimmering_beast_actions):
                    value=1.5
                return SpellChoice(spell,(zone,),value)
    return SpellChoice()


def column_edge(state,row):
    from towr.domain.pc_formal_spell_scene_models import ground_zone_id
    return ground_zone_id(state,row.first_zone),ground_zone_id(state,row.second_zone)


def live_columns(state):
    scene = state.source.battlefield
    if scene is None or not scene.crystal_columns:
        return ()
    facts = {row.caster_id:row for row in scene.crystal_columns}
    return tuple((lifetime,facts[lifetime.instance.caster_id]) for lifetime in spatial_illusion_lifetimes(state,COLUMN))


def column_path_allowed(state,actor,path,battlefield,close_to_ids=()):
    columns = live_columns(state)
    if not columns:
        return True
    spatial = battlefield.spatial
    origin = spatial.placement_for(actor).zone_id
    destination = path[-1] if path else origin
    edges = [frozenset(pair) for pair in zip((origin,*path),path)]
    edges.extend(frozenset((destination,spatial.placement_for(target).zone_id)) for target in close_to_ids)
    return all(actor == fact.caster_id or actor in fact.informed_actor_ids or frozenset(column_edge(state,fact)) not in edges
        for _,fact in columns)


def columns_between(state,first,second):
    if first == second:
        return ()
    columns = live_columns(state)
    if not columns:
        return ()
    # The current arena is a line of ground Zones with optional attached airspace.
    # The illusory edge exists at ground level.
    field = state.battlefield
    if first in dict(field.air_to_ground) or second in dict(field.air_to_ground):
        return ()
    low, high = sorted((int(first.rsplit(':',1)[1]),int(second.rsplit(':',1)[1])))
    return tuple(fact for _,fact in columns if low <= fact.first_zone < high)


@dataclass(frozen=True, slots=True)
class PcCrystalColumnCrossing:
    instance_id: str
    caster_id: str
    movement_index: int

    @property
    def id(self):
        return f'{self.instance_id}:crossed:{self.movement_index}'


def expected_column_crossing(state):
    columns = live_columns(state)
    if not columns:
        return None
    from towr.domain.pc_battlefield_models import build_pc_initial_battlefield
    from towr.domain.pc_battlefield_movement_models import pc_battlefield_after_history_entry
    from towr.domain.pc_petty_hazard_models import _entered_zones_for_proof
    from towr.domain.pc_terminal_equipment_models import native_terminal_equipment_changes
    from towr.domain.pc_spatial_miscast_models import miscast_transport_from_proof

    field = build_pc_initial_battlefield(state.source)
    terminal = native_terminal_equipment_changes(state)
    for index, proof in enumerate(state.history):
        after = pc_battlefield_after_history_entry(state,field,index,proof,terminal.get(index,()))
        if after is not field and miscast_transport_from_proof(proof) is None:
            for actor,origin,path in _entered_zones_for_proof(proof,field,after):
                for lifetime,fact in columns:
                    if actor != fact.caster_id or index <= lifetime.creation_history_index:
                        continue
                    edge = frozenset(column_edge(state,fact))
                    if any(frozenset(pair) == edge for pair in zip((origin,*path),path)):
                        return PcCrystalColumnCrossing(lifetime.instance.id,actor,index)
        field = after
    return None


@dataclass(frozen=True, slots=True)
class LiveShimmeringBeast:
    instance_id: str
    caster_id: str
    zone_id: str
    potency: int
    appearance: str
    recognized_by: frozenset[str] = frozenset()
    spell: PcSpellId = BEAST

    @property
    def rule_id(self):
        return TWIN_RULE_ID if self.spell is TWIN else BEAST_RULE_ID


@dataclass(frozen=True, slots=True)
class PcShimmeringBeastProof:
    offer: PcShimmeringBeastAction
    beast: LiveShimmeringBeast
    zone_id: str
    test: TestRequest | None = None
    result: TestResult | None = None
    decline: 'PcFateDecline | None' = None
    glorious: FateGloriousSpendResult | None = None
    weapon_id: str | None = None
    previous_reload: ReloadableWeaponState | None = None
    reload: ReloadableWeaponState | None = None
    receipt: ActionExecutionReceipt | None = None
    ammunition_rule_id: str | None = None

    @property
    def id(self):
        return f'{self.beast.instance_id}:{self.offer.round_number}:{self.actor_id}:{self.offer.kind.value}'

    @property
    def actor_id(self):
        return self.offer.actor_id


def live_shimmering_beasts(state):
    scene = state.source.battlefield
    if scene is None or not (scene.shimmering_beasts or scene.shimmering_twins):
        return ()
    facts = {row.caster_id:row for row in scene.shimmering_beasts}
    live = {row.instance.id:LiveShimmeringBeast(row.instance.id,row.instance.caster_id,effect.target_id,
        effect.potency,facts[row.instance.caster_id].appearance)
        for row in spatial_illusion_lifetimes(state,BEAST) for effect in row.instance.execution.follow_ups}
    twins={row.caster_id:row for row in scene.shimmering_twins}
    live.update({row.instance.id:LiveShimmeringBeast(row.instance.id,row.instance.caster_id,effect.target_id,
        effect.potency,'mirror-image:'+row.instance.caster_id,spell=TWIN)
        for row in spatial_illusion_lifetimes(state,TWIN) for effect in row.instance.execution.follow_ups
        if row.instance.caster_id in twins})
    for proof in state.history:
        if type(proof) is not PcShimmeringBeastProof or proof.beast.instance_id not in live:
            continue
        beast = live[proof.beast.instance_id]
        if proof.offer.kind is BeastSceneAction.MOVE:
            live[beast.instance_id] = replace(beast,zone_id=proof.zone_id)
        elif proof.offer.kind is BeastSceneAction.INSPECT and proof.result.effective_successes >= beast.potency:
            live[beast.instance_id] = replace(beast,recognized_by=beast.recognized_by | {proof.actor_id})
    return tuple(live.values())


def scene_target_distance(state,actor,beast,*,melee=False):
    from towr.domain.pc_battlefield_models import _zone_distance
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    spatial = state.battlefield.spatial
    origin = spatial.placement_for(actor).zone_id
    distance = _zone_distance(spatial.graph,origin,beast.zone_id)
    local_range = RangedWeaponRange.CLOSE if melee else RangedWeaponRange.SHORT
    return (local_range,RangedWeaponRange.MEDIUM,RangedWeaponRange.LONG,
        RangedWeaponRange.EXTREME)[min(3,distance)]


def scene_target_visible(state,actor,beast):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_scene_feature_models import scene_light_allows_sight
    if pc_actor_injury(state,actor).conditions.has(Condition.BLINDED):
        return False
    field = state.battlefield.spatial
    if columns_between(state,field.placement_for(actor).zone_id,beast.zone_id):
        return False
    return scene_light_allows_sight(state,actor,beast.zone_id,scene_target_distance(state,actor,beast))


def _scene_target_shot_range(state,actor,beast,use):
    from towr.domain.pc_morr_body_models import morr_strength
    from towr.domain.pc_short_opening_models import pc_has_close_enemy
    from towr.domain.weapon_range_models import WeaponRangeContext, assess_weapon_attack_range
    return assess_weapon_attack_range(use.kind,WeaponRangeContext(scene_target_distance(state,actor,beast),
        strength=morr_strength(state,actor),has_enemy_in_close_range=pc_has_close_enemy(state,actor),
        gm_shooting_maximum=state.source.battlefield.two_handed_max_range))


def scene_target_attack_use(state,actor,beast):
    from towr.domain.pc_npc_weapon_inventory import npc_attack_weapon_use
    from towr.domain.pc_oath_models import oath_allows_attack
    from towr.domain.pc_weapon_inventory import pc_attack_weapon_use
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    from towr.domain.weapon_catalog import WeaponKind
    pc = actor in state.source.pc_activation_order
    use = pc_attack_weapon_use(state,actor) if pc else npc_attack_weapon_use(state,actor)
    if use is None or not oath_allows_attack(state,actor,use.skill,weapon_use=use):
        return None
    if use.skill in (Skill.MELEE,Skill.BRAWN):
        return use if scene_target_distance(state,actor,beast,melee=True) is RangedWeaponRange.CLOSE else None
    if use.skill is not Skill.SHOOTING:
        return None
    from towr.domain.pc_aim_models import current_pc_aim
    from towr.domain.pc_npc_aim_models import current_npc_aim
    aim = current_pc_aim(state,actor) if pc else current_npc_aim(state,actor)
    if use.kind is WeaponKind.HOCHLAND_LONG_RIFLE and aim is None:
        return None
    from towr.domain.pc_npc_ranged_models import _held_npc_ranged
    from towr.domain.pc_ranged_models import _held_pc_ranged
    try:
        (_held_pc_ranged if pc else _held_npc_ranged)(state,actor,loaded=True)
    except ValueError:
        return None
    assessment = _scene_target_shot_range(state,actor,beast,use)
    if not assessment.allowed:
        return None
    if assessment.context.target_range is RangedWeaponRange.EXTREME and aim is None:
        return None
    return use


def selected_beast_action(state,*,paid):
    scene = state.source.battlefield
    turn = state.round_state.active_turn
    if (scene is None or not scene.shimmering_beast_actions or turn is None or state.pending
            or state.pending_wound is not None or state.magic_pending is not None
            or state.casting_window is not None or state.ongoing_dispel_window is not None or state.interceptions):
        return None
    from towr.domain.pc_actor_models import pc_active_actor_ids, pc_actor_injury
    from towr.domain.pc_pit_of_despair_models import pit_burial
    from towr.domain.turn_models import CombatActionKind

    actor = turn.actor_id
    if turn.action_slots and paid and (len(turn.action_slots) != 1 or turn.action_slots[-1].closed
            or turn.action_slots[-1].declaration.kind is not CombatActionKind.ATTACK):
        return None
    offers = tuple(row for row in scene.shimmering_beast_actions if row.actor_id == actor
        and row.round_number == state.round_state.round_number and (row.kind is BeastSceneAction.ATTACK) is paid)
    if not offers or actor not in pc_active_actor_ids(state) or not state.live_party or not state.live_enemies:
        return None
    conditions = pc_actor_injury(state,actor).conditions
    if conditions.has(Condition.DEFENCELESS) or paid and (
            conditions.has(Condition.BROKEN) or pit_burial(state,actor) is not None):
        return None
    beasts = {row.caster_id:row for row in live_shimmering_beasts(state)}
    for offer in offers:
        beast = beasts.get(offer.caster_id)
        from towr.domain.pc_actor_models import pc_actor_side
        if (beast is not None and beast.spell is TWIN and offer.kind is not BeastSceneAction.MOVE
                and pc_actor_side(state,actor) is pc_actor_side(state,beast.caster_id)):
            continue
        if beast is None or actor in beast.recognized_by or any(
                type(proof) is PcShimmeringBeastProof and proof.offer == offer for proof in state.history):
            continue
        if offer.kind is not BeastSceneAction.MOVE and not scene_target_visible(state,actor,beast):
            continue
        use = scene_target_attack_use(state,actor,beast) if paid else None
        if not paid or use is not None:
            return offer,beast,use
    return None


def beast_action_test(state,offer,beast,use):
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.pc_scrutiny_models import _social_test
    identifier = pc_melee_action_id(state,offer.actor_id)+':shimmering-beast'
    if offer.kind is BeastSceneAction.MOVE:
        return None
    if offer.kind is BeastSceneAction.INSPECT:
        test = _social_test(state,offer.actor_id,identifier+':awareness',Skill.AWARENESS,None,
            honour=False,detects_magic=True)
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.talent_actor_models import actor_has_talent
        from towr.domain.talent_catalog import TalentId
        from towr.domain.pc_magic_actor_models import actor_wizard
        perceives=actor_wizard(state,offer.actor_id) is not None or any(
            actor_has_talent(state,offer.actor_id,talent) for talent in (TalentId.WIZARD,TalentId.TOUCHED_BY_THE_WINDS))
        if not pc_actor_injury(state,offer.actor_id).conditions.has(Condition.DRAINED) and perceives:
            test = replace(test,quality_modifiers=(*test.quality_modifiers,QualityModifier(beast.rule_id,TestQuality.GLORIOUS)))
        return test
    return scene_target_attack_test(state,offer.actor_id,beast,use,identifier+':attack')


def scene_target_attack_test(state,actor,beast,use,identifier):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_melee_result_models import _pc_test, pc_selected_npc_attack_profile
    from towr.domain.pc_ongoing_test_models import pc_ongoing_test_modifiers
    from towr.domain.pc_oath_models import filter_honour_test
    from towr.domain.ranged_weapon_profiles import RangedWeaponId, RangedWeaponRange, ranged_weapon_combat_profile
    from towr.domain.ranged_weapon_attack_preparation_models import (
        SHORT_RANGE_SHOOTING_BONUS_RULE_ID,
    )
    from towr.domain.weapon_effect_preparation import weapon_test_modifiers

    pc = actor in state.source.pc_activation_order
    conditions = pc_actor_injury(state,actor).conditions
    if pc:
        test = _pc_test(state,actor,identifier,use.skill,weapon_use=use,attack=True,honour=False)
    else:
        from towr.domain.pc_armour_models import actor_armour_quality_modifiers
        from towr.domain.pc_npc_champion_models import npc_champion_test_modifiers
        from towr.domain.talent_actor_models import actor_acquired_talents
        profile = pc_selected_npc_attack_profile(state,actor)
        dice, qualities = pc_ongoing_test_modifiers(state,actor,use.skill)
        traits = weapon_test_modifiers(use,conditions,talents=actor_acquired_talents(state,actor)).modifiers
        body_dice, body_quality = npc_champion_test_modifiers(state,actor,use.skill,attack=True)
        from towr.domain.pc_npc_potion_models import npc_enhanced_profile
        test = TestRequest(identifier,npc_enhanced_profile(state,actor,use.skill,profile.test_profile),(*dice,*traits,*body_dice),
            (*qualities,*body_quality,*actor_armour_quality_modifiers(state,actor)))
    modifiers = []
    if use.skill is Skill.SHOOTING:
        from towr.domain.pc_ranged_models import pc_repeater_attack_modifiers
        profile = ranged_weapon_combat_profile(RangedWeaponId(use.kind.value))
        if profile.unaimed_attack_grim:
            from towr.domain.pc_npc_aim_models import current_npc_aim
            from towr.domain.ranged_weapon_attack_preparation_models import SHARPSHOOTER_UNAIMED_RULE_ID
            from towr.domain.test_models import QualityModifier, TestQuality
            if current_npc_aim(state, actor) is None:
                test = replace(test, quality_modifiers=(*test.quality_modifiers,
                    QualityModifier(SHARPSHOOTER_UNAIMED_RULE_ID, TestQuality.GRIM)))
        distance = scene_target_distance(state,actor,beast)
        modifiers.extend(_scene_target_shot_range(state,actor,beast,use).dice_modifiers)
        if distance is RangedWeaponRange.SHORT and profile.short_range_shooting_bonus_dice:
            modifiers.append(DiceModifier(SHORT_RANGE_SHOOTING_BONUS_RULE_ID,profile.short_range_shooting_bonus_dice))
        if pc:
            modifiers.extend(pc_repeater_attack_modifiers(state,actor))
    from towr.domain.pc_daemonologist_magic_models import daemon_vessel_attack_quality
    test=replace(test,quality_modifiers=(*test.quality_modifiers,*daemon_vessel_attack_quality(state,actor,use.skill)))
    dice = (*test.dice_modifiers,*modifiers)
    if conditions.has(Condition.DRAINED):
        dice = tuple(row for row in dice if row.amount <= 0)
    from towr.domain.pc_professional_pride_models import weapon_pride_test
    test=weapon_pride_test(state,actor,replace(test,dice_modifiers=dice),use)
    from towr.domain.pc_luckstone_models import prepare_luckstone_test
    return prepare_luckstone_test(state,actor,filter_honour_test(test))


def complete_beast_action(state,offer,beast,use,test,result,decline=None,glorious=None):
    from towr.domain.pc_formal_spell_scene_models import ground_zone_id
    if offer.kind is BeastSceneAction.MOVE:
        return PcShimmeringBeastProof(offer,beast,ground_zone_id(state,offer.destination_zone))
    if offer.kind is BeastSceneAction.INSPECT:
        return PcShimmeringBeastProof(offer,beast,beast.zone_id,test,result,decline,glorious)
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    previous,current,receipt,ammunition = scene_target_attack_resources(state,offer.actor_id,use,test,
        beast.rule_id,pc_melee_action_id(state,offer.actor_id)+':shimmering-beast:execute')
    return PcShimmeringBeastProof(offer,beast,beast.zone_id,test,result,decline,glorious,use.primary_item_id,
        previous,current,receipt,ammunition)


def scene_target_attack_resources(state,actor,use,test,rule_id,execution_id):
    from towr.domain.reload_models import begin_reload_cycle
    from towr.domain.ranged_weapon_profiles import (
        REPEATER_SHOOTING_BONUS_RULE_ID,RangedReloadTrigger,RangedWeaponId,ranged_weapon_reload_profile,
    )
    from towr.domain.weapon_inventory_models import weapon_reload_cycle_id

    turn = state.round_state.active_turn
    slot = turn.action_slots[-1]
    if slot.closed or slot.declaration.kind.value != 'attack':
        raise ValueError('attacking the scene target requires its actual unused Attack slot')
    previous = current = ammunition = None
    if use.skill is Skill.SHOOTING:
        from towr.domain.pc_ignite_missiles_models import selected_ignited_shot_rule
        previous = current = use.primary.reload
        trigger = ranged_weapon_reload_profile(RangedWeaponId(use.kind.value)).trigger
        optional_bonus = any(row.rule_id == REPEATER_SHOOTING_BONUS_RULE_ID
            for row in test.dice_modifiers)
        if previous is not None and (trigger is RangedReloadTrigger.AFTER_EVERY_SHOT or optional_bonus):
            current = begin_reload_cycle(previous,weapon_reload_cycle_id(use.primary.id,len(previous.reload_cycle_ids)+1))
        ammunition = selected_ignited_shot_rule(state,use)
    action_id = execution_id
    receipt = ActionExecutionReceipt(action_id,rule_id,test.id,test.id,actor,
        state.round_state.round_number,slot.index,slot.declaration)
    return previous, current, receipt, ammunition


def apply_scene_target_attack(state, updates, actor, use, proof):
    from towr.domain.pc_magic_models import consume_magic_modifiers
    from towr.domain.pc_magic_weapon_models import replace_actor_inventory
    from towr.domain.pc_morr_body_models import MorrPhysicalView

    turn = state.round_state.active_turn
    slot = replace(turn.action_slots[-1],execution=proof.receipt)
    updates['round_state'] = replace(state.round_state,active_turn=replace(turn,action_slots=(*turn.action_slots[:-1],slot)))
    if proof.reload != proof.previous_reload:
        inventory = use.inventory.with_item(replace(use.primary,reload=proof.reload))
        updates = replace_actor_inventory(MorrPhysicalView(state,updates),actor,inventory,updates)
    updates['magic_modifiers'] = consume_magic_modifiers(state.magic_modifiers,proof)
    return updates


def project_beast_action(state,proof):
    from towr.domain._pc_projection_common import _same
    from towr.domain.pc_distraction_models import project_distract_test
    from towr.domain.pc_magic_models import consume_magic_modifiers
    from towr.domain.turn_models import CombatActionKind

    paid = proof.offer.kind is BeastSceneAction.ATTACK
    selected = selected_beast_action(state,paid=paid)
    if selected is None:
        raise ValueError('Shimmering Beast proof needs an actual unused declaration')
    offer,beast,use = selected
    updates = {}
    test = beast_action_test(state,offer,beast,use)
    if test is not None:
        test = project_distract_test(state,updates,offer.actor_id,use.skill if paid else Skill.AWARENESS,
            test,proof.result,proof.decline,proof.glorious,action=CombatActionKind.ATTACK if paid else None,
            hands=() if use is None else use.used_hands,allow_honour=False)
    canonical = complete_beast_action(state,offer,beast,use,test,proof.result,proof.decline,proof.glorious)
    _same(proof,canonical,'Shimmering Beast changed its declared target, Test, action or expenditure')
    if canonical.receipt is not None:
        return apply_scene_target_attack(state, updates, offer.actor_id, use, canonical)
    updates['magic_modifiers'] = consume_magic_modifiers(state.magic_modifiers,proof)
    return updates
