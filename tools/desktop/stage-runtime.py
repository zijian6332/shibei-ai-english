"""Copy the project environment's official interpreter and installed wheel files only."""
from importlib.metadata import distributions
from pathlib import Path
import json
import shutil
import sys

dest, source = map(Path, sys.argv[1:])
data = dest.parent / dest.name.replace("runtime-", "data-", 1)
base = Path(sys.base_prefix)
packages = Path(sys.prefix) / "Lib/site-packages"
if sys.version_info[:2] != (3,12) or sys.maxsize < 2**32 or sys.prefix == sys.base_prefix:
    raise SystemExit("Build from the project's Windows x64 CPython 3.12 virtual environment.")
dest.mkdir()
data.mkdir()


def copy(f, out):
    if f.is_symlink() or f.is_junction():
        raise RuntimeError(f"Refusing a linked source: {f}")
    out.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(f, out)


for name in ("python.exe","pythonw.exe","python312.dll","python3.dll","vcruntime140.dll",
             "vcruntime140_1.dll","LICENSE.txt"):
    copy(base/name, dest/name)
for f in (base/"DLLs").iterdir():
    if f.suffix in (".pyd",".dll") and f.name not in {"_tkinter.pyd","tcl86t.dll","tk86t.dll"}:
        copy(f,dest/"DLLs"/f.name)
excluded = {"site-packages","idlelib","ensurepip","tkinter","turtle.py","turtledemo","venv",
            "__pycache__","test","tests","distutils","lib2to3"}
for parent, dirs, files in (base/"Lib").walk():
    dirs[:] = [d for d in dirs if d not in excluded]
    for name in files:
        if name not in excluded and name.endswith((".py",".txt",".pem",".json")):
            f=parent/name
            copy(f, dest/f.relative_to(base))

# Windows isolated path file ignores global installations, PYTHONPATH and the user site.
# Both the staging directory and bin/runtime are three levels below tools/.
(dest/"python312._pth").write_text(
    ".\nLib\nDLLs\nLib/site-packages\n../../../desk\n../../../\nimport site\n", encoding="ascii")
versions=[]
for dist in distributions(path=[str(packages)]):
    name = dist.metadata["Name"]
    if name.lower().replace("_","-").startswith(("pyqt","pyside","shiboken","pip","imageio-ffmpeg")):
        continue
    versions.append(name+"=="+dist.version)
    if not dist.files:
        raise RuntimeError("Missing wheel manifest for "+name)
    for item in dist.files:
        # Ignore the original environment's launchers, absolute download origins and caches.
        rel=Path(item)
        if (rel.is_absolute() or ".." in rel.parts or "__pycache__" in rel.parts or
                rel.name in {"direct_url.json","RECORD"} or rel.suffix in {".pth",".pyc",".pyo"}):
            continue
        if rel.parts[0] in {"numpy","networkx","nltk","Cryptodome","onnxruntime"} and \
                set(rel.parts) & {"test","tests","SelfTest"}:
            continue
        f = packages/rel
        if not f.resolve().is_relative_to(packages.resolve()):
            raise RuntimeError("Unexpected source: "+str(rel))
        copy(f,dest/"Lib/site-packages"/rel)
(dest/"packages.txt").write_text("\n".join(sorted(versions))+"\n",encoding="utf8")

# Only the static vocabulary catalogue is packaged. Never copy userdata, logs or profile data.
allowed={"bank.json","books.json","book_meanings.json","level_meanings.json","phrase_books.json",
         "phrases.json","school_meaning_reviews.json"}
for name in sorted(allowed):
    copy(source/name,data/name)
for f in (source/"school_gloss").glob("*.json"):
    copy(f,data/"school_gloss"/f.name)
files={f.relative_to(source) for f in source.rglob("*") if f.is_file()}
copied={f.relative_to(data) for f in data.rglob("*") if f.is_file()}
if files!=copied:
    raise RuntimeError("Review unexpected files before packaging the dictionary: "+str(files-copied))
bank=json.loads((data/"bank.json").read_text(encoding="utf8"))
print(f"Copied {len(versions)} packages, {len(copied)} catalogue files and {len(bank)} dictionary entries.")
