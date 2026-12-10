from app.errors import Conflict, Missing
from app.inventory import change_number, rows_at_head, snapshot_digest
from app.jsoncodec import dump, integer, load
from app.policies import get
from app.postings import build


def active(db):
    row = db.execute("SELECT releases.* FROM releases JOIN live USING(generation)").fetchone()
    return dict(row) if row else None


def require_generation(db, expected):
    integer(expected, "expected_generation")
    current = active(db)
    observed = current["generation"] if current else 0
    if observed != expected:
        raise Conflict("Publication changed", details={"generation": observed})
    return current


def get_release(db, generation):
    integer(generation, "generation", 1)
    row = db.execute("SELECT * FROM releases WHERE generation=?", (generation,)).fetchone()
    if row is None:
        raise Missing("Release does not exist")
    return dict(row)


def all_releases(db):
    return [dict(row) for row in db.execute("SELECT * FROM releases ORDER BY generation DESC LIMIT 100")]


def materialized(db, generation):
    return [(row["document_id"], row["sequence"], load(row["body"])) for row in db.execute(
        "SELECT * FROM release_documents WHERE generation=? ORDER BY document_id", (generation,))]


def checked_snapshot(db, release):
    rows = materialized(db, release["generation"])
    if snapshot_digest(rows) != release["checksum"]:
        raise Conflict("Published snapshot does not match its checksum")
    return rows


def publish(db, revision, expected, actor, reason="publish", target=None):
    previous = require_generation(db, expected)
    get(db, revision)
    if target is not None:
        # Switching back anchors on an intact historical roster, but the live record
        # state supersedes it: current values, records added after the target (such as
        # renumbered tickets) and withdrawals are all kept in the new snapshot.
        checked_snapshot(db, get_release(db, target))
    records = rows_at_head(db)
    signature = snapshot_digest(records)
    high_water = change_number(db)
    if previous and reason == "publish" and all(
        previous[key] == value for key, value in
        (("checksum", signature), ("revision", revision), ("high_water", high_water))
    ):
        return previous
    generation = db.execute(
        "INSERT INTO releases(revision,parent,high_water,checksum,reason,actor) VALUES (?,?,?,?,?,?)",
        (revision, previous["generation"] if previous else None, high_water, signature, reason, actor)
    ).lastrowid
    db.executemany("INSERT INTO release_documents VALUES (?,?,?,?)",
                   [(generation, key, sequence, dump(body)) for key, sequence, body in records])
    build(db, generation, previous["generation"] if previous else None, records)
    db.execute("INSERT INTO live VALUES (1,?) ON CONFLICT(singleton) DO UPDATE SET generation=excluded.generation",
               (generation,))
    return get_release(db, generation)
