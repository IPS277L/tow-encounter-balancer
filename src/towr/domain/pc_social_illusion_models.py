"""Scene facts and projections for Friendly Face, Fool's Gold and Glamour."""
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from towr.domain.bilocation_impact_models import BilocationImpactTarget
from towr.domain.condition_models import Condition
from towr.domain.pc_bilocation_models import InitialSpellBody
from towr.domain.pc_magic_source_models import PcSpellId, pc_spell_definition
from towr.domain.talent_catalog import TalentId, TalentStatusTier
from towr.domain.test_models import DiceModifier, QualityModifier, Skill, TestQuality, TestRequest, TestResult

if TYPE_CHECKING:
    from towr.domain.fate_models import FateGloriousSpendResult
    from towr.domain.pc_melee_result_models import PcFateDecline

FACE = PcSpellId.FRIENDLY_FACE
GOLD = PcSpellId.FOOLS_GOLD
GLAMOUR = PcSpellId.GLAMOUR
SOCIAL_ILLUSIONS = (FACE,GOLD,GLAMOUR)


def _identifiers(*values):
    if any(type(value) is not str or not value.strip() for value in values):
        raise ValueError('social Illusions require exact nonempty scene identifiers')


@dataclass(frozen=True, slots=True)
class PcFriendlyFace:
    caster_id: str
    target_id: str
    plausible_acquaintance: str
    gm_confirmation_id: str
    body: InitialSpellBody | None = None

    def __post_init__(self):
        _identifiers(self.caster_id,self.target_id,self.plausible_acquaintance,self.gm_confirmation_id)
        if self.caster_id == self.target_id:
            raise ValueError('Friendly Face needs a distinct Creature for the jovial greeting')
        if self.body is not None and type(self.body) is not InitialSpellBody:
            raise TypeError('Friendly Face needs its exact physical recipient declaration')


@dataclass(frozen=True, slots=True)
class PcFoolsGold:
    caster_id: str
    object_id: str
    zone: int
    original_appearance: str
    apparent_appearance: str
    gm_confirmation_id: str

    def __post_init__(self):
        _identifiers(self.caster_id,self.object_id,self.original_appearance,self.apparent_appearance,self.gm_confirmation_id)
        if type(self.zone) is not int or self.original_appearance == self.apparent_appearance:
            raise ValueError("Fool's Gold needs a real object Zone and a changed appearance")


@dataclass(frozen=True, slots=True)
class PcGlamour:
    caster_id: str
    target_id: str
    more_attractive: bool
    gm_confirmation_id: str
    status_shift: int = 0
    wardrobe_confirmation_id: str | None = None
    body: InitialSpellBody | None = None

    def __post_init__(self):
        _identifiers(self.caster_id,self.target_id,self.gm_confirmation_id)
        if type(self.more_attractive) is not bool or type(self.status_shift) is not int or self.status_shift not in (-1,0,1):
            raise ValueError('Glamour requires a direction and at most one Status step')
        if bool(self.status_shift) != (self.wardrobe_confirmation_id is not None):
            raise ValueError('Glamour changes Status only with confirmed clothing')
        if self.wardrobe_confirmation_id is not None:
            _identifiers(self.wardrobe_confirmation_id)
        if self.body is not None and type(self.body) is not InitialSpellBody:
            raise TypeError('Glamour needs its exact physical recipient declaration')


@dataclass(frozen=True, slots=True)
class PcSocialIllusionCheck:
    spell: PcSpellId
    caster_id: str
    actor_id: str
    target_id: str
    opportunity_id: str
    round_number: int
    gm_confirmation_id: str
    dice_modifier: int = 0

    def __post_init__(self):
        _identifiers(self.caster_id,self.actor_id,self.target_id,self.opportunity_id,self.gm_confirmation_id)
        if type(self.spell) is not PcSpellId or self.spell not in (FACE,GLAMOUR):
            raise ValueError('a social check requires Friendly Face or Glamour')
        if self.actor_id == self.target_id or type(self.round_number) is not int or self.round_number < 1:
            raise ValueError('a social check needs a distinct listener and real round')
        if type(self.dice_modifier) is not int or self.spell is FACE and self.dice_modifier:
            raise ValueError('Friendly Face uses its actual Potency and Glamour an exact GM modifier')


@dataclass(frozen=True, slots=True)
class PcSocialIllusionInspection:
    spell: PcSpellId
    caster_id: str
    observer_id: str
    round_number: int
    gm_confirmation_id: str

    def __post_init__(self):
        _identifiers(self.caster_id,self.observer_id,self.gm_confirmation_id)
        if type(self.spell) is not PcSpellId or self.spell not in (FACE,GOLD):
            raise ValueError("only Friendly Face and Fool's Gold have declared inspections")
        if (self.caster_id == self.observer_id or type(self.round_number) is not int or self.round_number < 1):
            raise ValueError('inspection requires another observer and an actual round')


def _declarations(scene):
    return {FACE:scene.friendly_faces,GOLD:scene.fools_gold,GLAMOUR:scene.glamours}


def social_illusion_declaration(scene, spell, caster):
    return None if scene is None else next(
        (row for row in _declarations(scene)[spell] if row.caster_id == caster), None)


def confirmed_skeleton(scene, actor):
    from towr.domain.pc_necromancy_models import scene_undead_creature
    from towr.domain.undead_creature_models import UndeadForm

    fact = scene_undead_creature(scene, actor)
    return fact is not None and fact.form is UndeadForm.SKELETON


def has_social_illusions(scene):
    return scene is not None and bool(scene.friendly_faces or scene.fools_gold or scene.glamours)


def validate_social_illusion_scene(scene,maximum_zone):
    for rows, value_type in ((scene.friendly_faces,PcFriendlyFace),(scene.fools_gold,PcFoolsGold),
            (scene.glamours,PcGlamour),(scene.social_illusion_checks,PcSocialIllusionCheck),
            (scene.social_illusion_inspections,PcSocialIllusionInspection)):
        if type(rows) is not tuple or any(type(row) is not value_type for row in rows):
            raise TypeError('social Illusions require immutable typed scene facts')
        for row in rows:
            replace(row)
    declarations = _declarations(scene)
    for rows in declarations.values():
        if len({row.caster_id for row in rows}) != len(rows):
            raise ValueError('one declaration per caster and social Illusion')
    from towr.domain.pc_bilocation_models import bilocation_declaration
    if any(row.body is not None and bilocation_declaration(scene,row.target_id) is None
            for row in (*scene.friendly_faces,*scene.glamours)):
        raise ValueError('social Illusion physical recipient requires a Bilocation declaration')
    if len({row.object_id for row in scene.fools_gold}) != len(scene.fools_gold) or any(
            not -3 <= row.zone <= maximum_zone for row in scene.fools_gold):
        raise ValueError("Fool's Gold requires distinct objects in existing ground Zones")
    checks = scene.social_illusion_checks
    inspections = scene.social_illusion_inspections
    if len({(row.spell,row.actor_id,row.target_id,row.opportunity_id,row.round_number) for row in checks}) != len(checks):
        raise ValueError('one modifier per spell and social check')
    if len({(row.spell,row.caster_id,row.observer_id,row.round_number) for row in inspections}) != len(inspections):
        raise ValueError('one inspection per instance, observer and round')
    targets = {(spell,row.caster_id):row.target_id for spell in (FACE,GLAMOUR) for row in declarations[spell]}
    for row in checks:
        expected = row.target_id if row.spell is FACE else row.actor_id
        if targets.get((row.spell,row.caster_id)) != expected or row.spell is FACE and row.caster_id != row.actor_id:
            raise ValueError('social check must involve the declared caster and affected Creature')
    if any(not any(source.caster_id == row.caster_id for source in declarations[row.spell]) for row in inspections):
        raise ValueError('inspection requires its declared Illusion')


def validate_social_illusion_actors(scene,actor_ids,max_rounds,profiles):
    if not has_social_illusions(scene):
        return
    actors = set(actor_ids)
    for rows in _declarations(scene).values():
        if any(row.caster_id not in actors or getattr(row,'target_id',row.caster_id) not in actors for row in rows):
            raise ValueError('social Illusion requires actual initial actors')
    for row in scene.social_illusion_checks:
        if not {row.actor_id,row.target_id} <= actors or row.round_number > max_rounds:
            raise ValueError('social check requires actual actors and round')
    for row in scene.social_illusion_inspections:
        if row.observer_id not in actors or row.round_number > max_rounds:
            raise ValueError('inspection requires an actual observer and round')
        if row.observer_id in profiles:
            profile = profiles[row.observer_id]
            if profile is None or profile.initiative is None or profile.awareness is None:
                raise ValueError('inspection requires actual Initiative and Awareness')


def validate_social_illusion_body_sources(scene,initial_spells,active_bilocators):
    if scene is None:
        return
    initial = set(initial_spells)
    for spell in (FACE,GLAMOUR):
        for fact in _declarations(scene)[spell]:
            confirmed = (spell,fact.caster_id) in initial
            if fact.body is InitialSpellBody.BOTH and not confirmed:
                raise ValueError('inherited social Illusion requires a confirmed initial spell')
            split = fact.target_id in active_bilocators
            if (split and fact.body is None or confirmed and not split and fact.body is not None):
                raise ValueError('social Illusion requires its actual physical recipient')


def social_illusion_effect_placements(state,spell,effect,*,initial=None,creation_index=None):
    if spell is GOLD:
        return (effect.target_id,)
    from towr.domain.pc_bilocation_combat import formal_effect_placements
    initial_body = (None if initial is None else social_illusion_declaration(
        state.source.battlefield,spell,initial.instance.caster_id).body)
    return formal_effect_placements(state,effect,initial=initial,creation_index=creation_index,
        initial_body=initial_body)


def social_illusion_placements(state,row,effect):
    from towr.domain.pc_ongoing_spell_models import PcInitialOngoingSpell
    initial = type(row) is PcInitialOngoingSpell
    spell = next(spell for spell in SOCIAL_ILLUSIONS
        if row.instance.preflight.definition == pc_spell_definition(spell))
    return social_illusion_effect_placements(state,spell,effect,initial=row if initial else None,
        creation_index=None if initial else row.creation_history_index)


def social_illusion_target_placement(state,spell,caster):
    from towr.domain.pc_bilocation_combat import declared_bilocation_placement
    fact = social_illusion_declaration(state.source.battlefield,spell,caster)
    if fact is None or fact.body is InitialSpellBody.BOTH:
        return None
    return declared_bilocation_placement(state,fact.target_id,fact.body)


def live_social_illusions(state,spell):
    if not has_social_illusions(state.source.battlefield):
        return ()
    from towr.domain.pc_ongoing_lifetime_models import active_initial_spell_effects, pc_cast_spell_lifetimes
    definition = pc_spell_definition(spell)
    initial = tuple((row,effect) for row in state.source.ongoing_spells
        if row.instance.preflight.definition == definition for effect in active_initial_spell_effects(state,row)
        if social_illusion_placements(state,row,effect))
    runtime = tuple((row,effect) for row in pc_cast_spell_lifetimes(state)
        if row.instance.preflight.definition == definition for effect in row.active_effects
        if social_illusion_placements(state,row,effect))
    return (*initial,*runtime)


def social_illusion_plan(state,actor,spell,targets,potency):
    from towr.domain.pc_actor_models import pc_active_actor_ids
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.pc_formal_spell_scene_models import ground_zone_id
    from towr.domain.pc_magic_models import SpellChoice, spell_effect_potency
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    from towr.domain.pc_smash_models import blocked_scene_objects

    scene = state.source.battlefield
    if not has_social_illusions(scene):
        return SpellChoice()
    fact = social_illusion_declaration(scene,spell,actor)
    if fact is None or any(row.instance.caster_id == actor for row,_ in live_social_illusions(state,spell)):
        return SpellChoice()
    if spell is GOLD:
        target = fact.object_id
        reachable = (state.battlefield.spatial.placement_for(actor).zone_id == ground_zone_id(state,fact.zone)
            and target not in blocked_scene_objects(state))
    else:
        owner = fact.target_id
        target = social_illusion_target_placement(state,spell,actor)
        reachable = (target is not None and owner in pc_active_actor_ids(state)
            and battlefield_range(state.battlefield,actor,target) is RangedWeaponRange.CLOSE)
        if reachable and spell is FACE:
            from towr.domain.pc_undead_minion_models import pc_undead_minion_source
            from towr.domain.undead_minion_models import undead_minion_effect_immunities
            from towr.domain.condition_models import EffectClassification
            reachable = not confirmed_skeleton(scene,owner) and not any(
                immunity.classification is EffectClassification.PSYCHOLOGICAL
                for immunity in undead_minion_effect_immunities(pc_undead_minion_source(state,owner),owner))
        reachable = reachable and spell_effect_potency(state,owner,pc_spell_definition(spell),potency) > 0
    if reachable and (targets is None or target in targets):
        return SpellChoice(spell,(target,),.8)
    return SpellChoice()


def _related_checks(state,actor,listener,opportunity):
    scene = state.source.battlefield
    if not has_social_illusions(scene):
        return ()
    return tuple(row for row in scene.social_illusion_checks
        if (row.actor_id,row.target_id,row.opportunity_id,row.round_number) ==
            (actor,listener,opportunity,state.round_state.round_number))


def _check_effect(state,row):
    target = row.target_id if row.spell is FACE else row.actor_id
    return next((effect for lifetime,effect in live_social_illusions(state,row.spell)
        if lifetime.instance.caster_id == row.caster_id and target in social_illusion_placements(state,lifetime,effect)),None)


def _can_see_subject(state,observer,subject):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_scene_feature_models import scene_sight_clear, scene_target_hidden
    return (not pc_actor_injury(state,observer).conditions.has(Condition.BLINDED)
        and scene_sight_clear(state,observer,subject)
        and (observer == subject or not scene_target_hidden(state,observer,subject)))


def modify_social_illusion_test(state,actor,listener,opportunity,skill,test):
    if skill not in (Skill.CHARM,Skill.LEADERSHIP):
        return test
    from towr.domain.pc_actor_models import pc_actor_injury

    additions = []
    drained = pc_actor_injury(state,actor).conditions.has(Condition.DRAINED)
    for row in _related_checks(state,actor,listener,opportunity):
        effect = _check_effect(state,row)
        if effect is None:
            continue
        if row.spell is FACE:
            amount = effect.potency
        elif not _can_see_subject(state,listener,actor):
            continue
        else:
            amount = max(-effect.potency,min(effect.potency,row.dice_modifier))
        if amount and (amount < 0 or not drained):
            additions.append(DiceModifier(effect.spell_rule_id,amount))
    return replace(test,dice_modifiers=(*test.dice_modifiers,*additions)) if additions else test


def glamour_apparent_status(state,actor,listener,opportunity,status):
    if status is None:
        return None
    for row in _related_checks(state,actor,listener,opportunity):
        if row.spell is not GLAMOUR or _check_effect(state,row) is None:
            continue
        if not _can_see_subject(state,listener,actor):
            continue
        fact = next(fact for fact in state.source.battlefield.glamours if fact.caster_id == row.caster_id)
        tiers = tuple(TalentStatusTier)
        index = tiers.index(status)+fact.status_shift
        if fact.status_shift and 0 <= index < len(tiers):
            return tiers[index]
    return None


@dataclass(frozen=True, slots=True)
class PcSocialIllusionInspectionProof:
    offer: PcSocialIllusionInspection
    instance_id: str
    potency: int
    test: TestRequest
    result: TestResult
    decline: 'PcFateDecline | None' = None
    glorious: 'FateGloriousSpendResult | None' = None
    body: BilocationImpactTarget | None = None

    @property
    def actor_id(self):
        return self.offer.observer_id

    @property
    def recognized(self):
        return self.result.effective_successes >= self.potency


def recognized_social_illusion(state,instance_id,observer):
    return any(type(proof) is PcSocialIllusionInspectionProof and proof.instance_id == instance_id
        and proof.actor_id == observer and proof.recognized for proof in state.history)


def friendly_face_dispel_access(state,instance_id):
    return tuple(dict.fromkeys(proof.actor_id for proof in state.history
        if type(proof) is PcSocialIllusionInspectionProof and proof.offer.spell is FACE
        and proof.instance_id == instance_id and proof.recognized))


def fools_gold_appearance(state,object_id,observer):
    """Project what this observer sees from the original object and live cast."""
    scene = state.source.battlefield
    if scene is None:
        return None
    fact = next((row for row in scene.fools_gold if row.object_id == object_id),None)
    if fact is None:
        return None
    from towr.domain.pc_smash_models import blocked_scene_objects
    if object_id in blocked_scene_objects(state):
        return None
    for lifetime,effect in live_social_illusions(state,GOLD):
        if effect.target_id == object_id and observer != lifetime.instance.caster_id and not recognized_social_illusion(
                state,lifetime.instance.id,observer):
            return fact.apparent_appearance
    return fact.original_appearance


def prepare_social_illusion_inspection(state):
    scene = state.source.battlefield
    turn = state.round_state.active_turn
    if (scene is None or not scene.social_illusion_inspections or turn is None or turn.action_slots
            or state.pending or state.pending_wound is not None or state.magic_pending is not None
            or state.casting_window is not None or state.ongoing_dispel_window is not None or state.interceptions):
        return None
    from towr.domain.pc_actor_models import pc_active_actor_ids, pc_actor_injury
    from towr.domain.pc_battlefield_models import _zone_distance
    from towr.domain.pc_bilocation_combat import bilocation_targets_by_placement, bilocation_body_view
    from towr.domain.pc_formal_spell_scene_models import ground_zone_id
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.pc_scrutiny_models import _social_test
    from towr.domain.pc_smash_models import blocked_scene_objects
    from towr.domain.pc_spatial_illusion_models import columns_between
    from towr.domain.talent_actor_models import actor_has_talent

    observer = turn.actor_id
    if observer not in pc_active_actor_ids(state) or not state.live_party or not state.live_enemies:
        return None
    conditions = pc_actor_injury(state,observer).conditions
    if conditions.has(Condition.BLINDED) or conditions.has(Condition.DEFENCELESS):
        return None
    for offer in scene.social_illusion_inspections:
        if (offer.observer_id,offer.round_number) != (observer,state.round_state.round_number):
            continue
        wizard = actor_has_talent(state,observer,TalentId.WIZARD)
        if offer.spell is FACE and not wizard:
            continue
        for lifetime,effect in live_social_illusions(state,offer.spell):
            instance = lifetime.instance
            if (instance.caster_id != offer.caster_id or recognized_social_illusion(state,instance.id,observer)
                    or any(type(proof) is PcSocialIllusionInspectionProof and proof.offer == offer for proof in state.history)):
                continue
            if offer.spell is FACE:
                fact = social_illusion_declaration(scene,FACE,offer.caster_id)
                focus = fact.target_id
                if focus not in pc_active_actor_ids(state):
                    continue
                body = None
                view = state
                bodies = bilocation_targets_by_placement(state)
                # See the currently used body first, then the parked body if
                # the observer is distinct and can see that affected location.
                for placement in social_illusion_placements(state,lifetime,effect):
                    if placement != focus and observer == focus:
                        continue
                    body = bodies.get(placement)
                    view = state if body is None else bilocation_body_view(state,body)
                    if _can_see_subject(view,observer,focus):
                        break
                else:
                    continue
            else:
                focus = None
                body = None
                view = state
                fact = next(row for row in scene.fools_gold if row.object_id == effect.target_id)
                spatial = state.battlefield.spatial
                origin = spatial.placement_for(observer).zone_id
                zone = ground_zone_id(state,fact.zone)
                from towr.domain.pc_scene_feature_models import scene_light_allows_sight
                from towr.domain.ranged_weapon_profiles import RangedWeaponRange
                distance = _zone_distance(spatial.graph,origin,zone)
                band = (RangedWeaponRange.SHORT,RangedWeaponRange.MEDIUM,
                    RangedWeaponRange.LONG,RangedWeaponRange.EXTREME)[min(distance,3)]
                darkness_blocks = not scene_light_allows_sight(state,observer,zone,band)
                if effect.target_id in blocked_scene_objects(state) or columns_between(state,origin,zone) or darkness_blocks:
                    continue
            identifier = pc_melee_action_id(state,observer)+':inspect:'+instance.id
            test = _social_test(view,observer,identifier,Skill.AWARENESS,focus,honour=False,detects_magic=True)
            if (offer.spell is GOLD and not conditions.has(Condition.DRAINED)
                    and (wizard or actor_has_talent(state,observer,TalentId.TOUCHED_BY_THE_WINDS))):
                test = replace(test,quality_modifiers=(*test.quality_modifiers,
                    QualityModifier(effect.spell_rule_id,TestQuality.GLORIOUS)))
            return offer,instance.id,effect.potency,test,body
    return None


def project_social_illusion_inspection(state,proof):
    from towr.domain._pc_projection_common import _same
    from towr.domain.pc_distraction_models import project_distract_test
    from towr.domain.pc_magic_models import consume_magic_modifiers
    prepared = prepare_social_illusion_inspection(state)
    if prepared is None:
        raise ValueError('social Illusion inspection needs its actual observer and live spell')
    offer,instance,potency,test,body = prepared
    updates = {}
    test = project_distract_test(state,updates,offer.observer_id,Skill.AWARENESS,test,
        proof.result,proof.decline,proof.glorious,allow_honour=False)
    _same(proof,PcSocialIllusionInspectionProof(offer,instance,potency,test,proof.result,proof.decline,proof.glorious,body),
        'social Illusion inspection changed the actual instance, Potency or Test')
    updates['magic_modifiers'] = consume_magic_modifiers(state.magic_modifiers,proof)
    return updates
