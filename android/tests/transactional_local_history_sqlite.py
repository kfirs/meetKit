"""Host-only persisted SQLite bridge for exact Java local-history transactions."""
import json,pathlib,sqlite3,sys
path=pathlib.Path(sys.argv[1]);mode=sys.argv[2]
if mode=="provision":
    req=json.loads(sys.stdin.readline());exists=path.exists()
    with sqlite3.connect(path) as c:
        c.execute("PRAGMA foreign_keys=ON")
        if not exists:
            c.execute("BEGIN IMMEDIATE")
            for stmt in req["schema"]: c.execute(stmt)
            c.execute("PRAGMA user_version=1")
        assert c.execute("PRAGMA user_version").fetchone()==(1,)
    print("[]",flush=True)
elif mode=="tamper":
    req=json.loads(sys.stdin.readline())
    with sqlite3.connect(path) as c:c.execute(req["sql"],req["args"])
    print("[]",flush=True)
else:
    assert path.is_file()
    write=mode=="write";c=sqlite3.connect(f"{path.resolve().as_uri()}?mode={'rw' if write else 'ro'}",uri=True)
    c.row_factory=sqlite3.Row;c.execute("PRAGMA foreign_keys=ON")
    if not write:c.execute("PRAGMA query_only=ON")
    assert c.execute("PRAGMA user_version").fetchone()[0]==1
    c.execute("BEGIN IMMEDIATE" if write else "BEGIN")
    try:
        for line in sys.stdin:
            q=json.loads(line)
            try:
                if q["mode"]=="commit": c.commit();print(json.dumps({"ok":True}),flush=True);break
                if q["mode"]=="rollback": c.rollback();print(json.dumps({"ok":True}),flush=True);break
                if q["mode"]=="query":
                    assert q["sql"].startswith("SELECT ")
                    if "m.stage='SEALED'" in q["sql"]:
                        plan=c.execute("EXPLAIN QUERY PLAN "+q["sql"],q["args"]).fetchall()
                        assert all("SCAN m" not in r[3] and "SCAN j" not in r[3] and "TEMP B-TREE" not in r[3] for r in plan),plan
                        assert any("local_capture_visible_page" in r[3] for r in plan) and any("COVERING INDEX local_capture_journal_proof" in r[3] for r in plan),plan
                    print(json.dumps({"ok":True,"rows":[dict(r) for r in c.execute(q["sql"],q["args"])]}),flush=True)
                else:
                    assert write and (q["sql"].startswith("INSERT INTO ") or q["sql"].startswith("UPDATE "))
                    cur=c.execute(q["sql"],q["args"]);print(json.dumps({"ok":True,"count":cur.rowcount}),flush=True)
            except (sqlite3.Error,AssertionError) as e:print(json.dumps({"ok":False,"error":type(e).__name__}),flush=True)
    finally:c.rollback();c.close()
