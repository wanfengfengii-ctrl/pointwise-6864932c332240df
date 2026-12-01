from dataclasses import dataclass, field

from common import Problem, fields, number, text


@dataclass(frozen=True)
class OpeningCue:
    cue_no: int
    guide_id: str
    text: str
    kind: str = field(default='opening', init=False)


@dataclass(frozen=True)
class ReferenceCue:
    cue_no: int
    template: str
    kind: str = field(default='reference', init=False)


@dataclass(frozen=True)
class FixedCue:
    cue_no: int
    text: str
    kind: str = field(default='fixed', init=False)


Cue = OpeningCue | ReferenceCue | FixedCue
HALL_TOKEN = '{hall}'


def parse_cue(data):
    if not isinstance(data, dict):
        raise Problem('invalid_cue')
    kind = data.get('kind')
    if kind == 'opening':
        fields(data, ('cue_no', 'kind', 'guide_id', 'text'))
        return OpeningCue(number(data['cue_no']), text(data['guide_id']), text(data['text']))
    if kind == 'reference':
        fields(data, ('cue_no', 'kind', 'template'))
        template = text(data['template'])
        if template.count(HALL_TOKEN) != 1:
            raise Problem('invalid_reference_template')
        return ReferenceCue(number(data['cue_no']), template)
    if kind == 'fixed':
        fields(data, ('cue_no', 'kind', 'text'))
        return FixedCue(number(data['cue_no']), text(data['text']))
    raise Problem('unknown_cue_kind')


def order_cues(cues):
    ordered = sorted(cues, key=lambda cue: cue.cue_no)
    if len({cue.cue_no for cue in ordered}) != len(ordered):
        raise Problem('duplicate_cue')
    if not ordered:
        raise Problem('empty_script')
    return tuple(ordered)


def find_cue(cues, cue_no):
    for cue in cues:
        if cue.cue_no == cue_no:
            return cue
    raise Problem('unknown_cue', 404)


def expand_cue_text(cue, hall=None):
    if isinstance(cue, ReferenceCue):
        if hall is None:
            raise Problem('unresolved_reference', 409)
        return cue.template.replace(HALL_TOKEN, hall)
    return cue.text
