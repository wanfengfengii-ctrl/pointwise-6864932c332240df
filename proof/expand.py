from proof.results import ProofLine
from script.cues import OpeningCue, ReferenceCue, expand_cue_text


def expand_proof_lines(edition, preset, opening):
    lines = []
    for cue in edition.cues:
        guide_id = None
        source_cue = None
        hall = None
        if isinstance(cue, ReferenceCue):
            guide_id = preset.guide_id
            source_cue = opening.cue_no
            hall = preset.hall
        elif isinstance(cue, OpeningCue):
            guide_id = cue.guide_id
            source_cue = cue.cue_no
        lines.append(ProofLine(
            cue.cue_no, cue.kind, expand_cue_text(cue, hall), edition.edition_id, guide_id, source_cue,
        ))
    return tuple(lines)
