from dataclasses import dataclass

from common import Problem, fields, text


@dataclass(frozen=True)
class GuideTerm:
    guide_id: str
    hall: str


def parse_guide_terms(data):
    if not isinstance(data, list):
        raise Problem('invalid_guides')
    terms = []
    for item in data:
        fields(item, ('guide_id', 'hall'))
        terms.append(GuideTerm(text(item['guide_id']), text(item['hall'])))
    return tuple(terms)


def index_guide_terms(terms):
    indexed = {}
    for term in terms:
        if term.guide_id in indexed:
            raise Problem('duplicate_guide')
        indexed[term.guide_id] = term
    return indexed


def resolve_guide_term(indexed, guide_id):
    try:
        return indexed[guide_id]
    except KeyError:
        raise Problem('unknown_guide') from None
