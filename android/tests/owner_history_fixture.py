"""Synthetic persisted SQLite fixture and read-only bridge for actual Java queries. Not a native app writer."""
import argparse,json,pathlib,sqlite3,sys
p=argparse.ArgumentParser()
p.add_argument("mode",choices=["init","read","tombstone","advance","partial_failure","contradictory","transcript_advance"])
p.add_argument("db")
a=p.parse_args()
db=pathlib.Path(a.db)
owner=lambda n:f"10000000-0000-0000-0000-{n:012d}"
room=lambda n:f"20000000-0000-0000-0000-{n:012d}"
meeting=lambda n:f"30000000-0000-0000-0000-{n:012d}"
if a.mode=="init":
    with sqlite3.connect(db) as c:
        c.executescript("""
        CREATE TABLE owner_meeting_summary(
          owner_id TEXT NOT NULL,room_id TEXT NOT NULL,meeting_id TEXT NOT NULL,
          journal_revision INTEGER NOT NULL,sealed_digest TEXT NOT NULL,result_revision INTEGER NOT NULL,content_snapshot TEXT NOT NULL,
          title TEXT NOT NULL,created_ms INTEGER NOT NULL,duration_ms INTEGER NOT NULL,
          audio_count INTEGER NOT NULL,photo_count INTEGER NOT NULL,capture_state TEXT NOT NULL,
          transcript_state TEXT NOT NULL,transcript_source TEXT NOT NULL,return_state TEXT NOT NULL,result_kind TEXT NOT NULL,
          owner_reviewed INTEGER NOT NULL,deleted INTEGER NOT NULL,
          PRIMARY KEY(owner_id,room_id,meeting_id));
        CREATE INDEX history_visible_page ON owner_meeting_summary(owner_id,room_id,deleted,created_ms DESC,meeting_id DESC);
        CREATE TABLE owner_meeting_lines(
          owner_id TEXT NOT NULL,room_id TEXT NOT NULL,meeting_id TEXT NOT NULL,journal_revision INTEGER NOT NULL,
          sealed_digest TEXT NOT NULL,result_revision INTEGER NOT NULL,content_snapshot TEXT NOT NULL,section TEXT NOT NULL,ordinal INTEGER NOT NULL,
          kind TEXT NOT NULL,body TEXT NOT NULL,start_ms INTEGER NOT NULL,end_ms INTEGER NOT NULL,uncertain INTEGER NOT NULL,evidence TEXT NOT NULL,
          PRIMARY KEY(owner_id,room_id,meeting_id,journal_revision,sealed_digest,result_revision,content_snapshot,section,ordinal));
        """)
        for o,r,count in [(1,1,402),(1,2,8),(2,1,8)]:
            for n in range(1,count+1):
                if n%2:
                    vals=(5,"a"*64,2,"SEALED","READY","COMPLETE","COMPLETE",0)
                else:
                    vals=(3,"",0,"LOCAL_UNSEALED","NOT_AVAILABLE","NOT_REQUESTED","NONE",0)
                rev,digest,result,capture,transcript,ret,kind,reviewed=vals
                c.execute("INSERT INTO owner_meeting_summary VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                          (owner(o),room(r),meeting(n),rev,digest,result,"a"*64,f"Fictional {o}/{r}/{n}",n//4,60000,1,1,capture,transcript,"ON_DEVICE" if n%2 else "NONE",ret,kind,reviewed,int(n==402)))
                for section,line_kind,num in [("ORIGINAL","NOTE",2),("TRANSCRIPT","TRANSCRIPT",55),("INSIGHTS","ACTION_DRAFT",3)]:
                    # Also plant unconfirmed/stale rows to ensure filtering is fail-closed.
                    for i in range(1,num+1):
                        c.execute("INSERT INTO owner_meeting_lines VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                                  (owner(o),room(r),meeting(n),rev,digest,result,"a"*64,section,i,line_kind,
                                   f"Synthetic {o}/{r}/{n} {section} {i}",i*100,i*100+50,int(i==2),"ref-fixture" if section=="INSIGHTS" else ""))
                c.execute("INSERT INTO owner_meeting_lines VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                          (owner(o),room(r),meeting(n),rev,digest,result+1,"a"*64,"INSIGHTS",1,"ACTION_DRAFT","UNCONFIRMED DO NOT SHOW",0,1,1,"ref-unknown"))
elif a.mode=="read":
    c=sqlite3.connect(f"{db.resolve().as_uri()}?mode=ro",uri=True)
    c.row_factory=sqlite3.Row
    c.execute("PRAGMA query_only=ON")
    c.execute("BEGIN")
    for l in sys.stdin:
        q=json.loads(l)
        assert q["sql"].upper().startswith("SELECT ")
        plan=c.execute("EXPLAIN QUERY PLAN "+q["sql"],q["args"]).fetchall()
        assert all("SCAN owner_meeting" not in row[3] and "TEMP B-TREE" not in row[3] for row in plan), plan
        rows=c.execute(q["sql"],q["args"]).fetchall()
        print(json.dumps([dict(r) for r in rows]),flush=True)
    c.rollback();c.close()
elif a.mode=="transcript_advance":
    # Independent projection snapshot replacement without changing either older version.
    with sqlite3.connect(db) as c:
        args=(owner(1),room(1),meeting(401))
        c.execute("UPDATE owner_meeting_summary SET content_snapshot=? WHERE owner_id=? AND room_id=? AND meeting_id=?",("b"*64,*args))
        c.execute("UPDATE owner_meeting_lines SET content_snapshot=? WHERE owner_id=? AND room_id=? AND meeting_id=? AND result_revision=2",("b"*64,*args))
        c.execute("UPDATE owner_meeting_lines SET body='New exact transcript' WHERE owner_id=? AND room_id=? AND meeting_id=? AND section='TRANSCRIPT' AND ordinal=1",args)
elif a.mode in ("partial_failure","contradictory"):
    # Same confirmed result revision remains visible when latest handoff fails.
    # The impossible not-requested + confirmed result case must be rejected.
    with sqlite3.connect(db) as c:
        state="FAILED" if a.mode=="partial_failure" else "NOT_REQUESTED"
        c.execute("UPDATE owner_meeting_summary SET return_state=?,result_kind='PARTIAL',content_snapshot=? WHERE owner_id=? AND room_id=? AND meeting_id=?",
                  (state,("c" if a.mode=="partial_failure" else "d")*64,owner(1),room(1),meeting(399)))
        c.execute("UPDATE owner_meeting_lines SET content_snapshot=? WHERE owner_id=? AND room_id=? AND meeting_id=? AND result_revision=2",(("c" if a.mode=="partial_failure" else "d")*64,owner(1),room(1),meeting(399)))
elif a.mode in ("tombstone","advance"):
    with sqlite3.connect(db) as c:
        field="deleted=1" if a.mode=="tombstone" else "journal_revision=journal_revision+1"
        c.execute(f"UPDATE owner_meeting_summary SET {field} WHERE owner_id=? AND room_id=? AND meeting_id=?",(owner(1),room(1),meeting(401)))
