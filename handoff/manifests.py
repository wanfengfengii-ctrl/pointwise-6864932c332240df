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


def freeze_manifest(db, session_id):
    lines = tuple(
        ManifestLine(
            receipt.sequence, receipt.request_id, receipt.edition_id, receipt.cue_no,
            receipt.kind, receipt.text, receipt.basis, receipt.source_show_id,
        )
        for receipt in list_show_receipts(db, session_id)
    )
    return Manifest(session_id, lines)
