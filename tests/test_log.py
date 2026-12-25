import pytest

from antipode.log import LONGEST_HOLD, BadLog, Book, Reader, digest, head, key_from, public, signed

MB = 1 << 20


def file(name=b"x", **change):
    owner, guard = key_from(name, b"owner"), key_from(name, b"guard")
    body = {"size": MB, "root": "00" * 32, "owner": public(owner), "guard": public(guard), "hold": 1000} | change
    return owner, guard, digest(body), {"block": 10, "until": 9000, "ask": signed(owner, {"op": "store", **body})}


def ask(key, op, file_id, block, at=None):
    return {"block": block, "ask": signed(key, {"op": op, "id": file_id, "at": block if at is None else at})}


def test_a_thief_with_the_live_key_cannot_erase():
    owner, guard, i, store = file()
    book = Book([store, ask(owner, "delete", i, 20)])
    assert i in book.living(1019) and i not in book.living(1020)
    with pytest.raises(BadLog, match="already waiting"):  # or anyone could fill the log with copies of it
        book.add(ask(owner, "delete", i, 21))
    with pytest.raises(BadLog, match="signature"):
        book.add(ask(owner, "veto", i, 22))
    book.add(ask(guard, "veto", i, 60))
    assert i in book.living(9999) and i not in book.living(10000)  # paid to 9000, then the hold
    with pytest.raises(BadLog, match="signature"):
        book.add(ask(owner, "delete", i, 61))
    book.add(ask(guard, "delete", i, 61))
    assert book.files[i].gone == 1061


def test_old_requests_of_the_guard_cannot_be_sent_again():
    _, guard, i, store = file()
    delete, veto = ask(guard, "delete", i, 20), ask(guard, "veto", i, 30)
    book = Book([store, delete, veto])
    for old in (delete, veto):
        with pytest.raises(BadLog, match="again"):
            book.add({**old, "block": 40})
    assert book.files[i].gone is None and book.last == 30


def test_a_direct_veto_works_without_the_operator():
    owner, guard, i, store = file()
    book = Book([store, ask(owner, "delete", i, 20)])
    assert i not in book.living(2000) and i in book.living(2000, {i: 25})
    book.add(ask(guard, "delete", i, 50))  # the owner of the offline kit can still really delete
    assert i not in book.living(2000, {i: 25}) and i in book.living(2000, {i: 51})
    book.add(ask(guard, "veto", i, 3000))  # late, when the operator is back: the file can be paid for again
    book.add({"block": 3001, "until": 20000, "ask": {"op": "renew", "id": i}})
    assert i in book.living(20000)


def test_the_operator_cannot_forge_or_drop():
    owner, _, i, store = file()
    _, _, _, other = file(b"y")
    r = Reader()
    r.update([store], (1, head([store])), 15, 15)
    with pytest.raises(BadLog, match="chain"):
        r.update([other, store], (2, head([other, store])), 30, 30)
    with pytest.raises(BadLog, match="after its commitment"):
        r.update([store, ask(owner, "delete", i, 40)], (2, head([store, ask(owner, "delete", i, 40)])), 30, 50)
    with pytest.raises(BadLog, match="signature"):
        Book([{**store, "ask": {**store["ask"], "hold": 1}}])
    assert list(r.files(16)) == [i]


def test_a_backdated_deletion_still_waits_the_whole_hold(tmp_path):
    """A hacked operator and a stolen live key, after a quiet month."""
    owner, _, i, store = file()
    entries = [store, ask(owner, "delete", i, 11)]
    r = Reader(tmp_path / "log.json")
    r.update([store], (1, head([store])), 15, 15)
    r.update(entries, (2, head(entries)), 5000, 5002)
    assert r.book.files[i].gone == 6002
    assert Reader(tmp_path / "log.json").book.files[i].gone == 6002  # also after a restart
    normal = Reader()
    normal.update([store], (1, head([store])), 15, 15)
    normal.update(entries, (2, head(entries)), 13, 60)
    assert normal.book.files[i].gone == 1011  # small delays do not make readers disagree


@pytest.mark.parametrize("change", [
    {"size": 1}, {"size": MB + 1}, {"size": -MB}, {"size": 2.0 * MB}, {"size": True}, {"root": "zz"}, {"root": None},
    {"guard": "00"}, {"hold": 0}, {"hold": LONGEST_HOLD + 1}, {"hold": 10**12}, {"size": float("inf")}])
def test_no_stored_file_can_break_the_readers(change):
    *_, store = file(**change)
    with pytest.raises(BadLog, match="malformed"):
        Book([store])


@pytest.mark.parametrize("entry", [None, [], {}, {"block": 1}, {"block": "1", "ask": {"op": "store"}},
                                   {"block": 1, "ask": []}, {"block": 1, "ask": {"op": ["x"]}}])
def test_nonsense_entries(entry):
    with pytest.raises(BadLog):
        Book([entry])
