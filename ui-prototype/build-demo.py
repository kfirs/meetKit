"""Bundle the synthetic offline demo into one self-contained HTML file.
No network dependencies; inline scripts/styles are pinned by content hashes.
"""
import argparse, base64, hashlib
from pathlib import Path

root=Path(__file__).resolve().parent
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("output",type=Path)
args=parser.parse_args()
html=(root/"index.html").read_text()
css=(root/"style.css").read_text()
state=(root/"state.js").read_text()
app=(root/"app.js").read_text().replace("assets/whiteboard.svg","data:image/svg+xml;base64,"+base64.b64encode((root/"assets/whiteboard.svg").read_bytes()).decode("ascii"))
def source_hash(text):
    return "'sha256-"+base64.b64encode(hashlib.sha256(text.encode("utf-8")).digest()).decode("ascii")+"'"
assert "</script" not in state.lower() and "</script" not in app.lower() and "</style" not in css.lower()
html=html.replace("style-src 'self'; script-src 'self'; img-src 'self';",
                  "style-src "+source_hash(css)+"; script-src "+source_hash(state)+" "+source_hash(app)+"; img-src data:;")
html=html.replace('<link rel="stylesheet" href="style.css">','<style>'+css+'</style>')
# Preserve defer semantics by moving scripts to after the DOM. Hashes include exact source.
html=html.replace('<script src="state.js" defer></script>','').replace('<script src="app.js" defer></script>','')
html=html.replace('</body>','<script>'+state+'</script><script>'+app+'</script></body>')
args.output.write_text(html,encoding="utf-8")
