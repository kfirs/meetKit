#!/usr/bin/env python3
"""Pin and stage only reviewed synthetic lab assets. Never download."""
import argparse,hashlib,json,pathlib,shutil
ROOT=pathlib.Path(__file__).resolve().parent
STATIC_HASHES = {'NOTICES.txt': '5bfc0fd785170147eeac0105709be4ed963cee92aa6d2e526091dc3ea47fdcde', 'benchmark.json': '81f633977db9caca0e27aeac5502fdfa5e501d49c75e16e062ef5daf7ecfcf7d', 'licenses/CC-BY-4.0.txt': 'd557539df68e771cc1eedcc91d13f70fca930e508d11eedcafa4b15db49e3744', 'licenses/icefall-Apache-2.0.txt': 'cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30', 'licenses/kotlin-Apache-2.0.txt': 'cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30', 'licenses/onnxruntime-MIT.txt': '2f07c72751aed99790b8a4869cf2311df85a860b22ded05fa22803587a48922c', 'licenses/onnxruntime-third-party.txt': '0e07b95f3a8d6230037707c5c4a2b554d12c4cb67369669ac255635528ffcee2', 'licenses/piper-voice-model-card.md': '6ac05d8d71625dd19b6fd80d8df9b80ef0ad2d93add1460a8d784dcc23a406b9', 'licenses/sherpa-Apache-2.0.txt': 'cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30', 'licenses/zipformer-model-card.md': '22682db4469f60a4da510fc6ee552696890f8dc8ef11c8b408df6f2813a8a9fa'}
MODEL_NAMES={"encoder.int8.onnx","decoder.int8.onnx","joiner.int8.onnx","tokens.txt"}
FIXTURE_NAMES={"fixtures/hebrew.wav","fixtures/english.wav","fixtures/mixed.wav"}

def file_hash(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def expected_assets(asset_dir):
    metadata_path=asset_dir/"benchmark.json"
    if asset_dir.is_symlink() or metadata_path.is_symlink() or not metadata_path.is_file():
        raise ValueError("missing/mismatched pinned manifest")
    data=metadata_path.read_bytes()
    if hashlib.sha256(data).hexdigest()!=STATIC_HASHES["benchmark.json"]:raise ValueError("missing/mismatched pinned manifest")
    metadata=json.loads(data)
    if set(metadata["models"])!=MODEL_NAMES or {row["path"] for row in metadata["fixtures"]}!=FIXTURE_NAMES or len(metadata["fixtures"])!=3:
        raise ValueError("unexpected manifest entries")
    expected={path:(sha,None) for path,sha in STATIC_HASHES.items()}
    expected.update({"models/"+name:(obj["sha256"],obj["bytes"]) for name,obj in metadata["models"].items()})
    expected.update({row["path"]:(row["sha256"],None) for row in metadata["fixtures"]})
    return expected

def verify_tree(asset_dir,expected):
    if asset_dir.is_symlink() or not asset_dir.is_dir():raise ValueError("asset root must be a real directory")
    expected_dirs={str(parent) for path in expected for parent in pathlib.PurePosixPath(path).parents if str(parent)!="."}
    found=set()
    for p in asset_dir.rglob("*"):
        rel=p.relative_to(asset_dir).as_posix()
        if p.is_symlink():raise ValueError("symlink asset not allowed: "+rel)
        if p.is_dir():
            if rel not in expected_dirs:raise ValueError("unexpected asset directory: "+rel)
            continue
        if not p.is_file() or rel not in expected:raise ValueError("unexpected asset file: "+rel)
        found.add(rel)
        digest,size=expected[rel]
        if size is not None and p.stat().st_size!=size:raise ValueError("asset size mismatch: "+rel)
        if file_hash(p)!=digest:raise ValueError("asset hash mismatch: "+rel)
    missing=set(expected)-found
    if missing:raise ValueError("missing asset: "+sorted(missing)[0])

def stage_exact(asset_dir,stage,expected):
    # The packager never sees the original tree. Copy only fixed names into a
    # fresh caller-owned empty directory and re-verify every staged byte.
    verify_tree(asset_dir,expected)
    if stage.is_symlink() or not stage.is_dir() or any(stage.iterdir()):
        raise ValueError("stage must be a fresh empty directory")
    for rel in sorted(expected):
        source=asset_dir/rel;target=stage/rel
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(source,target)
    verify_tree(stage,expected)

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--assets-dir",type=pathlib.Path,default=ROOT/"assets");p.add_argument("--stage",type=pathlib.Path);a=p.parse_args()
    try:
        expected=expected_assets(a.assets_dir)
        if a.stage is None:verify_tree(a.assets_dir,expected)
        else:stage_exact(a.assets_dir,a.stage,expected)
    except (OSError,ValueError,KeyError,TypeError) as e:raise SystemExit("Asset verification refused: "+str(e))
    print("Verified exact pinned synthetic asset allowlist ("+str(len(expected))+" files).")
