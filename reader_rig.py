import argparse
import json
import socket
import subprocess
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from screen.http import ShowHTTPHandler, serve
from tests import ShowRig, load_sample

ROOT = Path(__file__).resolve().parent


class ReadyHandler(ShowHTTPHandler):
    def do_GET(self):
        if self.path == "/ready":
            self._send_json(200, {"ready": True})
        else:
            self._send_json(404, {"error": "unknown_route"})


def expect(reply, status=200):
    actual, payload = reply
    if actual != status:
        raise AssertionError((status, actual, payload))
    return payload


@contextmanager
def station(command, db):
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    argv = [part.replace("{db}", str(db)).replace("{port}", str(port)) for part in command]
    process = subprocess.Popen(argv, cwd=ROOT)
    try:
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError(f"Reader exited with {process.returncode}")
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.25):
                    break
            except OSError:
                time.sleep(0.05)
        else:
            raise RuntimeError("Reader did not start listening")
        yield port
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)


def reader_call(port, payload, *, discard=False):
    request = Request(
        f"http://127.0.0.1:{port}/reader",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        response = build_opener(ProxyHandler({})).open(request, timeout=5)
    except HTTPError as error:
        response = error
    with response:
        if discard:
            response.read()
            return None
        return response.code, json.load(response)


def display(maker, session, cue_no):
    render_id = f"r{cue_no}"
    expect(maker.call("render_cue", dict(session_id=session, station="main",
                                         cue_no=cue_no, request_id=render_id), "all"))
    return expect(maker.call("show_cue", dict(session_id=session, render_id=render_id,
                                              request_id=f"s{cue_no}"), "all"))


def open_source(maker, session):
    def main_call(operation, **data):
        return maker.call(operation, data, "all")

    edition = expect(main_call("publish", **load_sample()))
    proof = expect(main_call("proof_preview", edition_id=edition["edition_id"], preset_guide="甲"))
    expect(main_call("open", session_id=session, proof_id=proof["proof_id"]))
    first = display(maker, session, 10)
    source = display(maker, session, 30)
    assert source["source_show_id"] == first["request_id"]
    return main_call, source


def baseline(maker, scene):
    session = "普通晚场"
    control, source = open_source(maker, session)
    assert source["text"] == "".join(scene["old"])
    assert expect(control("read_show", session_id=session, request_id=source["request_id"])) == source
    closed = expect(control("close", session_id=session, request_id="close"))
    manifest = expect(control("read_close", **closed))
    assert [line["text"] for line in manifest["lines"]] == ["请跟我走", "到东厅"]
    assert "reader_correction" not in manifest
    print(json.dumps(manifest, ensure_ascii=False))


def exercise(maker, db, command, scene, *, timing, other_terminal=None):
    session = {"lost": "旧词失答", "prepared": "在途待决", "delayed": "原单晚到"}[timing]
    control, source = open_source(maker, session)
    scope = dict(session_id=session, show_id=source["request_id"])
    closing = dict(session_id=session, request_id="close")

    def correction(action, **extra):
        return control("reader_correction", **scope, action=action, request_id="edit", **extra)

    def reader(port, action, request_id, *, discard=False, **extra):
        return reader_call(port, dict(scope, action=action, request_id=request_id, **extra), discard=discard)

    old_two = dict(track="old", word_no=2)
    with station(command, db) as port:
        expect(reader(port, "load", "load", source=source, words=scene["old"]))
        first = expect(reader(port, "read", "word-one", track="old", word_no=1))
        assert (first["sequence"], first["word"]) == (1, "到")
        if timing == "lost":
            reader(port, "read", "word-two", discard=True, **old_two)
        elif timing == "prepared":
            expect(reader(port, "read", "word-two", phase="prepare", **old_two), 202)

    issued = expect(correction("register", words=scene["target"]))
    expect(control("close", **closing), 202)
    assert display(maker, session, 40)["sequence"] == 3
    with station(command, db) as port:
        delivery = dict(material=issued["material"])
        status, response = reader(port, "correct", "fix", **delivery)
        assert status in (200, 202), response
        old_status, old_receipt = reader(port, "read", "word-two", **old_two)
        allowed = {"lost": (200,), "prepared": (200, 409), "delayed": (409,)}
        assert old_status in allowed[timing], old_receipt
        cut = expect(reader(port, "correct", "fix", **delivery))["cut"]
        assert cut == (2 if old_status == 200 else 1)
        expect(reader(port, "read", "late", **old_two), 409)
        if old_status == 200:
            assert (old_receipt["sequence"], old_receipt["word"]) == (2, "东厅")
        maker.stop("all")
        try:
            completed = scene["heard_if_east"] if cut == 2 else scene["heard_if_only_to"]
            for offset, word in enumerate(completed[cut:], 1):
                receipt = expect(reader(port, "read", f"new-{offset}", track="correction", word_no=offset))
                assert (receipt["sequence"], receipt["word"]) == (cut + offset, word)
            terminal_result = expect(reader(port, "get", "fix"))
        finally:
            maker.start("all")

    terminal = terminal_result["terminal"]
    with station(command, db) as port:
        assert expect(reader(port, "get", "fix")) == terminal_result
        if old_status == 200:
            assert expect(reader(port, "read", "word-two", **old_two)) == old_receipt
            expect(reader(port, "read", "word-two", track="old", word_no=1), 409)
        else:
            expect(reader(port, "read", "word-two", **old_two), 409)
    reads = terminal_result["reads"]
    assert terminal_result["cut"] == cut
    assert [row["word"] for row in reads] == completed
    assert [row["sequence"] for row in reads] == list(range(1, len(completed) + 1))
    if other_terminal is not None:
        expect(correction("receive", terminal=other_terminal), 409)
        expect(control("close", **closing), 202)
    expect(correction("receive", terminal=terminal))
    closed = expect(control("close", **closing))
    manifest = expect(control("read_close", **closed))
    maker.restart()
    assert expect(control("close", **closing)) == closed
    assert expect(control("read_close", **closed)) == manifest
    original = [row for row in manifest["lines"] if row["request_id"] == source["request_id"]]
    assert len(original) == 1 and original[0]["text"] == source["text"]
    correction_line = manifest["reader_correction"]
    assert (correction_line["show_id"], correction_line["correction_id"]) == (scope["show_id"], "edit")
    assert (correction_line["words"], correction_line["cut"], correction_line["reads"]) == (scene["target"], cut, reads)
    print(json.dumps(manifest, ensure_ascii=False))
    return terminal


def main():
    parser = argparse.ArgumentParser()
    modes = parser.add_subparsers(dest="mode", required=True)
    start = modes.add_parser("serve")
    start.add_argument("--host", choices=("127.0.0.1",), required=True)
    start.add_argument("--port", type=int, required=True)
    start.add_argument("--db", default="festival.sqlite3")
    modes.add_parser("baseline")
    run = modes.add_parser("exercise")
    run.add_argument("--reader-command", required=True)
    args = parser.parse_args()
    if args.mode == "serve":
        with serve(args.db, port=args.port, handler=ReadyHandler) as listener:
            listener.serve_forever()
        return

    scene = json.loads((ROOT / "samples" / "reader.json").read_text(encoding="utf-8"))
    command = None
    if args.mode == "exercise":
        command = json.loads(args.reader_command)
        if not isinstance(command, list) or not command or not all(isinstance(part, str) for part in command):
            parser.error("--reader-command must be a JSON argv array")
        if not all(any(field in part for part in command) for field in ("{port}", "{db}")):
            parser.error("--reader-command must use {port} and {db}")

    with tempfile.TemporaryDirectory(prefix="reader-rehearsal-") as root:
        maker = ShowRig(Path(root) / "maker.sqlite3")
        try:
            maker.start("all")
            if args.mode == "baseline":
                baseline(maker, scene)
            else:
                terminal = None
                for timing in ("lost", "prepared", "delayed"):
                    db = Path(root) / f"headset-{timing}.sqlite3"
                    terminal = exercise(maker, db, command, scene, timing=timing, other_terminal=terminal)
        finally:
            maker.close()


if __name__ == "__main__":
    main()
