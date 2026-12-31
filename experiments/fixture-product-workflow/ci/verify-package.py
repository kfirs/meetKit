import re,sys,pathlib
s=pathlib.Path(sys.argv[1]).read_text()
def need(v):
 if not v:raise SystemExit('FIXTURE_MANIFEST_HOLD')
need(len(s)<=65536)
names=re.findall(r'^\s*E: ([A-Za-z0-9_-]+) \(line=\d+\)',s,re.M)
need(names==['manifest','uses-sdk','application','activity','intent-filter','action','category'])
need('com.inpersonmeetkit.fixtureproductjourneylab' in s and 'com.inpersonmeetkit.app.SyntheticJourneyActivity' in s)
# Exact flags from source plus no runtime permission rows; aapt dump permissions separately.
need(re.search(r'android:allowBackup[^\n]*\(type 0x12\)0x0',s) and re.search(r'android:usesCleartextTraffic[^\n]*\(type 0x12\)0x0',s))
