import json
import sqlite3
from contextlib import contextmanager
from dataclasses import asdict, is_dataclass


class Problem(Exception):
    def __init__(self, code, status=400):
        super().__init__(code)
        self.code = code
        self.status = status


class Pending(Exception):
    """A request that has been accepted but cannot produce a final result yet."""

    status = 202

    def __init__(self, payload=None):
        super().__init__('pending')
        self.payload = {'status': 'pending'} if payload is None else payload


def fields(data, required, optional=()):
    if not isinstance(data, dict):
        raise Problem('object_required')
    keys = set(data)
    if set(required) - keys or keys - set(required) - set(optional):
        raise Problem('invalid_fields')


def text(value):
    if not isinstance(value, str) or not value.strip():
        raise Problem('invalid_text')
    try:
        value.encode('utf-8')
    except UnicodeEncodeError:
        raise Problem('invalid_text') from None
    return value


def number(value):
    if type(value) is not int or not 1 <= value <= 2**63 - 1:
        raise Problem('invalid_number')
    return value


def station_name(value):
    if value not in ('main', 'backup'):
        raise Problem('unknown_station')
    return value


def data_of(value):
    return asdict(value) if is_dataclass(value) else value


def encode(value):
    return json.dumps(data_of(value), ensure_ascii=False, separators=(',', ':'))


def connect(database):
    db = sqlite3.connect(database, isolation_level=None, timeout=5)
    db.execute('PRAGMA foreign_keys = ON')
    return db


@contextmanager
def write(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise
