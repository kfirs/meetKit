"""Host-only real SQLite driver for the exact Java index SQL. No app data, no network."""
import json,pathlib,sqlite3,sys
p=pathlib.Path(sys.argv[1]); req=json.loads(sys.stdin.read()); mode=req["mode"]
if mode=="provision":
    existed=p.exists()
    with sqlite3.connect(p) as db:
        if not existed:
            db.execute(req["table"]);db.execute(req["index"]);db.execute("PRAGMA user_version=1")
        assert db.execute("PRAGMA user_version").fetchone()==(1,)
    print("[]")
elif mode=="write":
    assert p.is_file()
    with sqlite3.connect(p) as db:
        assert db.execute("PRAGMA user_version").fetchone()==(1,)
        assert req["sql"].startswith("INSERT OR REPLACE INTO native_owner_history_discovery ")
        db.execute(req["sql"],req["args"])
    print("[]")
else:
    assert p.is_file()
    with sqlite3.connect(f"{p.resolve().as_uri()}?mode=ro",uri=True) as db:
        db.row_factory=sqlite3.Row;db.execute("PRAGMA query_only=ON")
        assert db.execute("PRAGMA user_version").fetchone()[0]==1
        assert req["sql"].startswith("SELECT ")
        plan=db.execute("EXPLAIN QUERY PLAN "+req["sql"],req["args"]).fetchall()
        assert all("SCAN native_owner_history_discovery" not in x[3] and "TEMP B-TREE" not in x[3] for x in plan),plan
        print(json.dumps([dict(r) for r in db.execute(req["sql"],req["args"])]))
