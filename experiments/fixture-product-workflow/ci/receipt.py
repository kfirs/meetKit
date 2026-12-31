import pathlib,sys
expected=['LAUNCH','JOURNAL_FINISHED','MODEL_VERIFIED','ASR_24_WORDS_8_TERMS','SCRIPTED_RESULT_STORED','SCRIPTED_RESULT_COLD','SIGNED_FIXTURE_RESPONSE','SIGNED_RESULT_STORED','SIGNED_RESULT_COLD','FINAL_STOP']
p=pathlib.Path(sys.argv[1]);assert p.is_file() and p.stat().st_size<=1048576
lines=p.read_text().splitlines()
assert [x for x in lines if x.startswith('FIXTURE_JOURNEY:')]==['FIXTURE_JOURNEY:'+x+':PASS' for x in expected]
assert lines.count('FIXTURE_CHILD:BOOT')==1 and lines.count('FIXTURE_CHILD:INSTALL')==1
