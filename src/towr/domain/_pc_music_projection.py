"""Committed musical actions and signals through the shared finalizer."""

from dataclasses import replace
from towr.domain.pc_heavy_wound_models import critical_for_incidental_hand_use
from towr.domain.pc_melee_result_models import _party_update, _ready


def project_pc_music_step(state,proof,finish):
    from towr.domain.pc_musician_effect_models import PcMusicianActionProof, PcMusicianSignalProof
    from towr.domain.pc_musician_tactics import PcMusicianIntentProof,expected_musician_intent
    from towr.domain.pc_musician_equipment_models import PcMusicianEquipmentProof,project_musician_equipment
    from towr.domain.pc_musician_tactics import committed_musician_intent
    if type(proof) is PcMusicianEquipmentProof:
        _ready(state)
        intent=committed_musician_intent(state,proof.actor_id)
        if intent is not None and intent.choice.music_pickup:
            raise ValueError('dropped music gear needs its paid standard Recover')
        item=None if intent is None else intent.choice.music_item_id
        if state.round_state.active_turn.action_slots:
            raise ValueError('incidental music gear must precede its committed ordinary action')
        return finish(**project_musician_equipment(state,proof,item))
    from towr.domain.pc_battlefield_musician_models import PcMusicianRecoverProof,project_pc_musician_recover
    if type(proof) is PcMusicianRecoverProof:
        _ready(state)
        return finish(**project_pc_musician_recover(state,proof))
    if type(proof) is PcMusicianIntentProof:
        _ready(state)
        expected=expected_musician_intent(state)
        if expected is None or proof!=expected:
            raise ValueError('music intent changed its automatic action, instrument or pre-price choice')
        return finish()
    if type(proof) is PcMusicianActionProof:
        _ready(state)
        from towr.domain.pc_battlefield_musician_models import project_pc_musician_action
        return finish(**project_pc_musician_action(state,proof))
    if type(proof) is PcMusicianSignalProof:
        _ready(state)
        from towr.domain.pc_battlefield_musician_models import build_pc_musician_signal
        from towr.rules.battlefield_musician_resolution import issue_battlefield_musician_signal
        request=build_pc_musician_signal(state,proof.result.source_request.kind)
        if request is None or proof.result!=issue_battlefield_musician_signal(request):
            raise ValueError('music signal changed its actual instrument, source turn or hearing audience')
        actor=request.source.actor_id
        if actor in state.source.pc_activation_order:
            member=state.participant(actor)
            injury=member.injury
            from towr.domain.pc_weapon_inventory import pc_hand
            for hand in request.source.tool_use.used_hands:
                injury=critical_for_incidental_hand_use(replace(member,injury=injury),pc_hand(hand))
            return finish(party=_party_update(state,actor,injury=injury))
        from towr.domain.pc_npc_champion_models import is_npc_champion,npc_champion_updates
        if is_npc_champion(state,actor):
            from towr.domain.pc_hand_use_models import pc_injury_after_hand_use
            injury=pc_injury_after_hand_use(state,actor,None,request.source.tool_use.used_hands)
            return finish(**npc_champion_updates(state,actor,injury=injury))
        return finish()
    return None
