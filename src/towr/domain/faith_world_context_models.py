"""Initial concrete world sources for Faith, not future Test/effect receipts.

The actor registry can include real noncombatants. Declaring one here grants
no side, combat membership or turn. Native binding supplies the actual scene
registry and zones separately. Row GM IDs retain their own provenance under
the context's scene confirmation; they need not be the same identifier.
"""
from dataclasses import dataclass

from towr.domain.faith_world_models import (
    world_id,world_ids,world_bool,world_source,NaturalShelterOffer,HarvestOffer,LivingCensus,
    ShipFacts,ShipSight,SocialSetting,GazeFact,EagleViewFact,WorldSessionStart,RanaldGameFact,
)
from towr.domain.faith_world_favour_models import (
    RhyaMealFact,RhyaWelcomeFact,TaalFollowingFact,MorrMortalityFact,MorrCorpseAgeFact,
    WorldPenaltyFact,WildWolfFact,RanaldGamblingFact,RanaldWitnessFact,
    VerenaSpeechFact,VerenaReferenceFact,ManannWaterFacts,
)
from towr.domain.faith_object_prayer_models import FaithFastenerState,FaithDeceptionFact
from towr.domain.faith_undead_prayer_models import FaithCorpseFact
from towr.domain.faith_weapon_prayer_models import SwordJusticeOutcome
from towr.domain.faith_ongoing_prayer_models import VegetatedPrayerZone
from towr.domain.faith_beast_goal_models import BeastCombatGoal


@dataclass(frozen=True,slots=True)
class SwordJusticeJudgementFact:
    """Initial GM permission, bound to the real battle only by its native owner."""
    gm_confirmation_id:str
    target_id:str
    outcome:SwordJusticeOutcome

    def __post_init__(self):
        world_id(self.gm_confirmation_id,'criminal judgement GM confirmation')
        world_id(self.target_id,'criminal judgement target')
        if type(self.outcome) is not SwordJusticeOutcome:
            raise TypeError('criminal judgement requires its exact typed GM outcome')


@dataclass(frozen=True,slots=True)
class BeastCommandOffer:
    """A known permissible order; no future Complication or die result."""
    gm_confirmation_id:str
    beast_id:str|None
    intended_order_id:str
    within_understanding:bool
    great_danger:bool
    far_from_hunting_grounds:bool
    accessible_actor_ids:tuple[str,...]
    combat_goal:BeastCombatGoal|None=None
    misunderstood_goal:BeastCombatGoal|None=None
    beast_arrival_source:'PlatterArrivalSource|None'=None

    def __post_init__(self):
        for name in ('gm_confirmation_id','intended_order_id'):
            world_id(getattr(self,name),name)
        if (self.beast_id is None)==(self.beast_arrival_source is None):
            raise ValueError('beast order requires its actual beast or arrival source')
        if self.beast_arrival_source is None:
            world_id(self.beast_id,'beast_id')
        else:
            from towr.domain.pc_platter_models import PlatterArrivalSource
            world_source(self.beast_arrival_source,PlatterArrivalSource)
            if self.combat_goal is None:
                raise ValueError('an arriving beast requires its actual concrete combat goal')
        for name in ('within_understanding','great_danger','far_from_hunting_grounds'):
            world_bool(getattr(self,name),name)
        world_ids(self.accessible_actor_ids,'actual beast-command access')
        for goal in (self.combat_goal,self.misunderstood_goal):
            if goal is not None:
                world_source(goal,BeastCombatGoal)
                if (goal.target_id is not None and goal.target_id==self.beast_id
                        or goal.target_arrival_source is not None and goal.target_arrival_source==self.beast_arrival_source):
                    raise ValueError('beast combat goal cannot target or follow itself')
        if self.misunderstood_goal is not None and self.combat_goal is None:
            raise ValueError('a misunderstood combat goal requires its actual intended combat goal')


WORLD_COLLECTION_TYPES=(
    ('beast_orders',BeastCommandOffer),('shelter_offers',NaturalShelterOffer),
    ('harvest_offers',HarvestOffer),('ships',ShipFacts),('ship_sights',ShipSight),
    ('social_settings',SocialSetting),('gazes',GazeFact),('eagle_views',EagleViewFact),
    ('ranald_games',RanaldGameFact),('rhya_meals',RhyaMealFact),('rhya_homes',RhyaWelcomeFact),
    ('taal_following',TaalFollowingFact),('morr_mortality',MorrMortalityFact),
    ('morr_corpse_ages',MorrCorpseAgeFact),('penalties',WorldPenaltyFact),
    ('wild_wolves',WildWolfFact),('gambling_opportunities',RanaldGamblingFact),
    ('ranald_witnesses',RanaldWitnessFact),('verena_speech',VerenaSpeechFact),
    ('verena_references',VerenaReferenceFact),('manann_water',ManannWaterFacts),
    ('fasteners',FaithFastenerState),('deceptions',FaithDeceptionFact),('corpses',FaithCorpseFact),
    ('justice_judgements',SwordJusticeJudgementFact),
    ('vegetation',VegetatedPrayerZone),
)


@dataclass(frozen=True,slots=True)
class FaithWorldContext:
    gm_confirmation_id:str
    actor_ids:tuple[str,...]
    beast_orders:tuple[BeastCommandOffer,...]=()
    shelter_offers:tuple[NaturalShelterOffer,...]=()
    harvest_offers:tuple[HarvestOffer,...]=()
    living_census:LivingCensus|None=None
    ships:tuple[ShipFacts,...]=()
    ship_sights:tuple[ShipSight,...]=()
    social_settings:tuple[SocialSetting,...]=()
    gazes:tuple[GazeFact,...]=()
    eagle_views:tuple[EagleViewFact,...]=()
    session_start:WorldSessionStart|None=None
    ranald_games:tuple[RanaldGameFact,...]=()
    rhya_meals:tuple[RhyaMealFact,...]=()
    rhya_homes:tuple[RhyaWelcomeFact,...]=()
    taal_following:tuple[TaalFollowingFact,...]=()
    morr_mortality:tuple[MorrMortalityFact,...]=()
    morr_corpse_ages:tuple[MorrCorpseAgeFact,...]=()
    penalties:tuple[WorldPenaltyFact,...]=()
    wild_wolves:tuple[WildWolfFact,...]=()
    gambling_opportunities:tuple[RanaldGamblingFact,...]=()
    ranald_witnesses:tuple[RanaldWitnessFact,...]=()
    verena_speech:tuple[VerenaSpeechFact,...]=()
    verena_references:tuple[VerenaReferenceFact,...]=()
    manann_water:tuple[ManannWaterFacts,...]=()
    fasteners:tuple[FaithFastenerState,...]=()
    deceptions:tuple[FaithDeceptionFact,...]=()
    corpses:tuple[FaithCorpseFact,...]=()
    justice_judgements:tuple[SwordJusticeJudgementFact,...]=()
    vegetation:tuple[VegetatedPrayerZone,...]=()

    def __post_init__(self):
        world_id(self.gm_confirmation_id,'world scene GM confirmation')
        world_ids(self.actor_ids,'actual world actor registry')
        known=set(self.actor_ids)
        for name,kind in WORLD_COLLECTION_TYPES:
            rows=getattr(self,name)
            if type(rows) is not tuple:
                raise TypeError(name+' retains its exact immutable source order')
            for row in rows:world_source(row,kind)
        if self.living_census is not None:world_source(self.living_census,LivingCensus)
        if self.session_start is not None:world_source(self.session_start,WorldSessionStart)

        def actors(values,label):
            if not set(values)<=known:
                raise ValueError(label+' references an absent actual world actor')

        for row in self.beast_orders:
            owner=row.beast_id if row.beast_arrival_source is None else row.beast_arrival_source.owner_id
            actors((owner,*row.accessible_actor_ids),'beast order')
            for goal in (row.combat_goal,row.misunderstood_goal):
                if goal is not None and goal.target_id is not None:
                    actors((goal.target_id,),'actual beast-goal target')
                if goal is not None and goal.target_arrival_source is not None:
                    actors((goal.target_arrival_source.owner_id,),'actual beast-goal arrival owner')
        for name in ('shelter_offers','harvest_offers','rhya_meals','rhya_homes','taal_following',
                'morr_mortality','morr_corpse_ages','penalties','wild_wolves','gambling_opportunities',
                'ranald_witnesses','verena_speech','verena_references','ranald_games'):
            for row in getattr(self,name):actors((row.actor_id,),name)
        for row in self.manann_water:
            if row.actor_id is not None:actors((row.actor_id,),'manann_water')
            else:row.body_source.validate_actors(tuple(self.actor_ids))
        for row in self.harvest_offers:actors(row.fed_actor_ids,'Harvest companions')
        for row in self.rhya_homes:actors(row.companion_ids,'Rhya travelling companions')
        for row in self.morr_mortality:actors((row.person_id,),'actual conversation target')
        for row in self.morr_corpse_ages:actors(row.corpse.ritual_access_actor_ids,'actual corpse ritual access')
        for row in self.wild_wolves:actors((row.wolf_id,),'actual wild wolf')
        for row in self.ranald_witnesses:actors(row.witness_ids,'actual witnesses')
        for row in self.deceptions:actors(row.nearby_actor_ids,'nearby deception observers')
        for row in self.corpses:actors(row.ritual_access_actor_ids,'actual corpse ritual access')
        for row in self.justice_judgements:actors((row.target_id,),'actual criminal judgement target')
        for row in self.verena_speech:actors(row.actual_listener_ids,'actual listeners')
        for row in self.ships:actors(row.blessing_access_actor_ids,'boat blessing access')
        for row in self.ship_sights:actors((row.observer_id,),'actual ship observer')
        for row in self.gazes:actors((row.observer_id,row.target_id),'actual gaze')
        for row in self.eagle_views:actors((row.owner_actor_id,),'actual eagle owner')

        def unique(values,label):
            if len(set(values))!=len(values):
                raise ValueError(label+' cannot duplicate or alias an actual source identity')

        from towr.domain.pc_platter_models import PlatterArrivalKind
        from towr.domain.pc_companion_models import mount_companion_actor_id
        for row in self.beast_orders:
            selector = row.beast_arrival_source
            if selector is not None and selector.kind is PlatterArrivalKind.MOUNT_COMPANION:
                mount_id = mount_companion_actor_id(selector.owner_id)
                if any(other.beast_id == mount_id and other.intended_order_id == row.intended_order_id
                        and set(other.accessible_actor_ids).intersection(row.accessible_actor_ids)
                        for other in self.beast_orders):
                    raise ValueError('beast orders cannot alias the same original mount and order')
        keys=(
            ('beast_orders',lambda row:(row.beast_id,row.beast_arrival_source,row.intended_order_id)),
            ('shelter_offers',lambda row:(row.actor_id,row.shelter_id,row.origin_location_id,row.chosen_direction_id)),
            ('social_settings',lambda row:row.id),
            ('gazes',lambda row:(row.observer_id,row.target_id)),
            ('eagle_views',lambda row:row.eagle_id),
            ('ship_sights',lambda row:(row.observer_id,row.ship_id)),
            ('rhya_meals',lambda row:(row.actor_id,row.meal_id)),
            ('rhya_homes',lambda row:(row.actor_id,row.settlement_id,frozenset(row.companion_ids))),
            ('taal_following',lambda row:row.actor_id),
            ('morr_mortality',lambda row:(row.actor_id,row.person_id)),
            ('morr_corpse_ages',lambda row:(row.actor_id,row.corpse.corpse_id)),
            ('penalties',lambda row:(row.actor_id,row.source_id)),
            ('wild_wolves',lambda row:(row.actor_id,row.wolf_id)),
            ('gambling_opportunities',lambda row:(row.actor_id,row.environment_id,row.opportunity_id)),
            ('ranald_witnesses',lambda row:(row.actor_id,row.incident_id)),
            ('verena_speech',lambda row:(row.actor_id,row.utterance_id)),
            ('verena_references',lambda row:(row.actor_id,row.library_id,row.query_id)),
            ('manann_water',lambda row:(row.actor_id,row.body_source,row.context_id)),
            ('fasteners',lambda row:row.id),('deceptions',lambda row:row.id),
            ('corpses',lambda row:row.corpse_id),
            ('justice_judgements',lambda row:row.target_id),
            ('vegetation',lambda row:row.zone_id),
        )
        for name,key in keys:unique(tuple(key(row) for row in getattr(self,name)),name)
        unique(tuple(row.ship_id for row in self.ships),'actual ship definitions')
        ships={row.ship_id for row in self.ships}
        if any(row.ship_id not in ships for row in self.ship_sights):
            raise ValueError('a ship sighting must reference an actual declared ship')
        unique(tuple(row.connection_id for row in self.gazes),'current gaze connections')
        observations=tuple(row.id for row in (*self.ship_sights,*self.gazes,*self.ranald_games))
        unique(observations,'actual GM observation/game sources')

        # References to the same actor/beast/ship are lawful. New physical
        # creations, in contrast, cannot alias an actor or another object.
        physical={actor:'actor' for actor in self.actor_ids}
        def new(identifier,kind):
            if identifier in physical:
                raise ValueError('new '+kind+' identity aliases an existing '+physical[identifier])
            physical[identifier]=kind
        for row in self.ships:new(row.ship_id,'ship')
        for row in self.fasteners:new(row.id,'fastener')
        shelters={}
        for row in self.shelter_offers:
            identity=(row.kind,row.location_id)
            if row.shelter_id in shelters:
                if shelters[row.shelter_id]!=identity:
                    raise ValueError('a repeated shelter reference cannot replace its actual physical location or kind')
            else:
                new(row.shelter_id,'natural shelter');shelters[row.shelter_id]=identity
        for row in self.harvest_offers:
            new(row.batch_id,'Harvest batch')
            for food in row.food:new(food.id,'Harvest food')
        for row in self.eagle_views:new(row.eagle_id,'spectral eagle')
        if self.living_census is not None:
            for row in self.living_census.individuals:
                if row.id not in known:new(row.id,'living individual')
        corpse_identities={}
        for corpse in (*self.corpses,*(row.corpse for row in self.morr_corpse_ages)):
            identity=(corpse.zone_id,corpse.death_confirmation_id)
            if corpse.corpse_id in corpse_identities:
                if corpse_identities[corpse.corpse_id] != identity:
                    raise ValueError('one actual corpse cannot have contradictory initial physical/death facts')
            else:
                if corpse.corpse_id not in known:new(corpse.corpse_id,'corpse')
                corpse_identities[corpse.corpse_id]=identity
        if self.living_census is not None and any(row.id in corpse_identities for row in self.living_census.individuals):
            raise ValueError('an actual corpse cannot simultaneously be a living census individual')
        if self.session_start is not None:
            actors(self.session_start.pc_actor_ids,'actual session-start PCs')
            if self.session_start.id in observations:
                raise ValueError('a session boundary cannot alias an actual game or observation')
        unique(tuple((row.session_id,row.actor_id) for row in self.ranald_games),'actual session-start games')
        for row in self.ranald_games:
            session=self.session_start
            if (session is None or row.session_id!=session.session_id or row.session_start_id!=session.id
                    or row.actor_id not in session.pc_actor_ids):
                raise ValueError('an actual Ranald game must bind this declared session start and real PC')

    def validate_scene(self,gm_confirmation_id:str,actor_ids:tuple[str,...],zone_ids:tuple[str,...],*,portal_scene=None)->None:
        """Bind source declarations to the native owner's actual world registry."""
        world_source(self,FaithWorldContext)
        world_id(gm_confirmation_id,'owning scene GM confirmation')
        world_ids(actor_ids,'known actual world/native actors');world_ids(zone_ids,'known actual scene Zones')
        if gm_confirmation_id!=self.gm_confirmation_id:
            raise ValueError('Faith world belongs to another GM scene confirmation')
        if not set(self.actor_ids)<=set(actor_ids):
            raise ValueError('Faith world declares an actor absent from the actual owning world')
        wanted=set(self.living_census.complete_zone_ids) if self.living_census is not None else set()
        wanted.update(row.corpse.zone_id for row in self.morr_corpse_ages)
        wanted.update(row.zone_id for row in self.corpses)
        wanted.update(row.zone_id for row in self.fasteners)
        wanted.update(row.zone_id for row in self.vegetation)
        for row in self.beast_orders:
            for goal in (row.combat_goal,row.misunderstood_goal):
                if goal is not None:
                    if goal.zone_id is not None:wanted.add(goal.zone_id)
                    if goal.exit is not None:wanted.add(goal.exit.zone_id)
                    if goal.exit is not None:
                        from towr.domain.faith_beast_goal_models import validate_beast_exit_path
                        validate_beast_exit_path(goal.exit,portal_scene)
        if not wanted<=set(zone_ids):
            raise ValueError('Faith world census/corpse locations reference unknown actual scene Zones')
