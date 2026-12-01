from common import Problem, data_of, station_name, text, write
from screen.sessions import load_session, set_active_station
from screen.visible_context import read_visible_guide


def takeover(db, session_id, station):
    session_id = text(session_id)
    station = station_name(station)
    with write(db):
        session = load_session(db, session_id)
        if session.ended:
            raise Problem('session_closed', 409)
        set_active_station(db, session_id, station)
        visible = read_visible_guide(db, session_id)
        return {'session_id': session_id, 'station': station, 'visible_guide': data_of(visible)}
