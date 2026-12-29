"""Validate and publish finite diagnostic receipt; not a media PASS gate."""
import re,sys
from pathlib import Path
PREFIX="PRODUCT_UI_INSETS_DIAG:"
HEAD="DISPLAY_ZERO|DISPLAY_OTHER|CONTROLLER|STATE|CONTROL_MAP|PROVIDERS|FRAME|SOURCE|BLANK|OTHER"
KIND="statusBars|navigationBars|displayCutout|ime|systemGestures|mandatorySystemGestures|tappableElement|captionBar|windowDecor|systemOverlays|UNKNOWN"
REASON="INSETS_BOUNDED|INSETS_DISPLAY|INSETS_SCREEN|INSETS_SCREEN_MISSING_OR_DUPLICATE|INSETS_SCREEN_FORMAT|INSETS_CONTROLLER|INSETS_STATE_HEADER|INSETS_STATE_END|INSETS_SOURCE_ROW|INSETS_FORMAT|INSETS_FRAME|INSETS_CONFLICT|INSETS_BARS_MISSING|INSETS_NONEDGE|INSETS_SAFE|OTHER"
N=r"(?:[0-9]{1,4}|10000)"
COORD=r"-?"+N
G=r"(?:UNKNOWN|(?:RECT|SHORT):"+COORD+r":"+COORD+r":"+COORD+r":"+COORD+r")"
ROW=re.compile(r"(?:VIEWPORT:"+N+r":"+N+r"|COUNT:(?:"+HEAD+r"):[0-9]{1,5}|HEADER:[0-9]{1,5}:[0-9]{1,2}:(?:"+HEAD+r")|FRAME:[0-9]{1,5}:[0-9]{1,2}:"+G+r"|SOURCE:[0-9]{1,5}:[0-9]{1,2}:(?:ID|BRACE):(?:"+KIND+r"):(?:VISIBLE|HIDDEN|UNKNOWN):"+G+r"|NEXT:[1-8]:[0-9]{1,2}:(?:"+HEAD+r")|PARSER_HOLD:(?:"+REASON+r")|PARSER_SAFE:"+N+r":"+N+r":"+N+r":"+N+r")")
def receipts(raw,*,child=False):
    if not isinstance(raw,str) or len(raw.encode())>1048576:raise ValueError("BOUND")
    lines=raw.splitlines();rows=[x for x in lines if x.startswith(PREFIX)]
    if not 10<=len(rows)<=96 or any(not ROW.fullmatch(x[len(PREFIX):]) for x in rows):raise ValueError("ROWS")
    if not rows[0].startswith(PREFIX+"VIEWPORT:") or sum(x.startswith(PREFIX+"VIEWPORT:") for x in rows)!=1:raise ValueError("VIEWPORT")
    if not rows[-1].startswith((PREFIX+"PARSER_SAFE:",PREFIX+"PARSER_HOLD:")) or sum(x.startswith((PREFIX+"PARSER_SAFE:",PREFIX+"PARSER_HOLD:")) for x in rows)!=1:raise ValueError("PARSER")
    if any(x.startswith(("PRODUCT_UI_OBSERVATION:","PRODUCT_UI_MEDIA_PROOF:")) or x in {"PRODUCT_UI_SCOPE:OBSERVED_HISTORY_MEDIA_PASS","PRODUCT_UI_SCOPE:OBSERVED_MEDIA_ONLY_PASS"} for x in lines):raise ValueError("SCOPE")
    if child:
        if lines.count("PRODUCT_UI_CHILD:INSETS_DIAGNOSTIC_ONLY_COMPLETE")!=1:raise ValueError("CHILD")
    else:
        if lines.count("PRODUCT_UI_SCOPE:INSETS_DIAGNOSTIC_ONLY")!=1 or lines.count("PRODUCT_UI_STAGE:CLEANUP:PASS")!=1:raise ValueError("SCOPE")
    return tuple(rows)

if __name__=="__main__":
    try:
        with Path(sys.argv[1]).open("rb") as f:data=f.read(1048577)
        for line in receipts(data.decode("utf-8"),child=len(sys.argv)==3 and sys.argv[2]=="--child"):print(line)
    except (ValueError,OSError,UnicodeError,TypeError):raise SystemExit(1)
