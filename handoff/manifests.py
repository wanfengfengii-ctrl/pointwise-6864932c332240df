from dataclasses import dataclass

from render.context import RenderBasis
from screen.receipts import list_show_receipts


@dataclass(frozen=True)
class ManifestLine:
    sequence: int
    request_id: str
    edition_id: int
    cue_no: int
    kind: str
    text: str
    basis: RenderBasis | None
    source_show_id: str | None

    @classmethod
    def from_data(cls, data):
        return cls(**{**data, 'basis': RenderBasis.from_data(data['basis'])})


@dataclass(frozen=True)
class Manifest:
    session_id: str
    lines: tuple[ManifestLine, ...]
    reader_correction: dict | None = None


def freeze_manifest(db, session_id):
    lines = tuple(
        ManifestLine(
            receipt.sequence, receipt.request_id, receipt.edition_id, receipt.cue_no,
            receipt.kind, receipt.text, receipt.basis, receipt.source_show_id,
        )
        for receipt in list_show_receipts(db, session_id)
    )
    reader_correction = _freeze_reader_correction(db, session_id)
    return Manifest(session_id, lines, reader_correction)


def _freeze_reader_correction(db, session_id):
    from corrections.storage import list_session_corrections

    records = list_session_corrections(db, session_id)
    received = [record for record in records if record['status'] == 'received']
    if not received:
        return None
    if len(received) > 1:
        raise RuntimeError('at most one reader correction per show is allowed')
    record = received[0]
    return {
        'show_id': record['show_id'],
        'correction_id': record['correction_id'],
        'words': list(record['target_words']),
        'cut': record['cut'],
        'reads': record['reads'],
    }
