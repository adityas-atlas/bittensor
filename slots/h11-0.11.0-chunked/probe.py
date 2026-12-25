import h11

HEAD = b"POST / HTTP/1.1\r\nHost: a\r\nTransfer-Encoding: chunked\r\n\r\n"


def run(x):
    conn = h11.Connection(h11.SERVER)
    body = x["body"].encode("ascii")
    data, end, error = b"", False, False
    # an empty read means EOF to h11, so empty parts are skipped
    parts = [HEAD, body[:x["cut"]], body[x["cut"]:]]
    try:
        for part in parts:
            if not part:
                continue
            conn.receive_data(part)
            while not end:
                event = conn.next_event()
                if event is h11.NEED_DATA or event is h11.PAUSED:
                    break
                if isinstance(event, h11.Data):
                    data += bytes(event.data)
                end = isinstance(event, h11.EndOfMessage)
    except h11.RemoteProtocolError:
        error = True
    rest = bytes(conn.trailing_data[0]) if end else b""
    return {"data": data.decode("latin-1"), "end": end, "error": error, "rest": rest.decode("latin-1")}
