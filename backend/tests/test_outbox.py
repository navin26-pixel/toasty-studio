import pytest


@pytest.fixture()
def studio_db(tmp_path):
    from backend import store
    orig_path = store.DB_PATH
    if store._db is not None:
        store._db.close()
    store._db = None
    store.DB_PATH = tmp_path / "studio.db"
    store.init()
    yield store
    if store._db is not None:
        store._db.close()
    store._db = None
    store.DB_PATH = orig_path


def test_outbox_enqueue_and_mark_sent(studio_db):
    rid = studio_db.outbox_enqueue("studio.session.sync", {"room_id": "r1"})
    assert len(studio_db.outbox_pending()) == 1
    studio_db.outbox_mark_sent(rid, None)
    assert studio_db.outbox_pending() == []


def test_outbox_mark_failed_keeps_pending(studio_db):
    rid = studio_db.outbox_enqueue("studio.session.sync", {"room_id": "r1"})
    studio_db.outbox_mark_failed(rid, "network error")
    assert len(studio_db.outbox_pending()) == 1