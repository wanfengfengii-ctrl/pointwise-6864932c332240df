from dataclasses import dataclass

from render.context import RenderBasis
from screen.receipts import find_show_receipt


@dataclass(frozen=True)
class VisibleGuide:
    basis: RenderBasis
    source_show_id: str


def initialize_visible_context(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS visible_guides (
            session_id TEXT PRIMARY KEY,
            show_id TEXT NOT NULL,
            FOREIGN KEY (session_id, show_id) REFERENCES show_receipts(session_id, request_id)
        )
    ''')


def read_visible_guide(db, session_id):
    row = db.execute('SELECT show_id FROM visible_guides WHERE session_id = ?', (session_id,)).fetchone()
    if row is None:
        return None
    receipt = find_show_receipt(db, session_id, row[0])
    if receipt is None or receipt.kind != 'opening' or receipt.basis is None:
        raise RuntimeError('visible guide has no opening receipt')
    return VisibleGuide(receipt.basis, receipt.request_id)


def advance_visible_guide(db, receipt):
    if receipt.kind != 'opening' or receipt.basis is None or receipt.source_show_id != receipt.request_id:
        raise ValueError('visible guide requires an opening receipt')
    db.execute('''
        INSERT INTO visible_guides(session_id, show_id) VALUES (?, ?)
        ON CONFLICT(session_id) DO UPDATE SET show_id = excluded.show_id
    ''', (receipt.session_id, receipt.request_id))


def basis_matches(visible, rendered_basis):
    return visible is not None and rendered_basis == visible.basis
