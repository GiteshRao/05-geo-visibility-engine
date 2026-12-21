"""Create local archives using explicit file lists. Never deploy or send them."""
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

from dotenv import dotenv_values
from scripts.assessment_check import check


def package():
    print(check())
    root = Path("output")
    out = Path("dist")
    out.mkdir(exist_ok=True)
    html = (root/"dashboard.html").read_bytes()
    pdf = (root/"Pilgrim-GEO-Assessment.pdf").read_bytes()
    snapshot = json.loads(html.decode().split("const data=",1)[1].split(", $=id",1)[0])
    if b'id="run"' in html or b'id="generate"' in html or b'id="studioKey"' in html:
        raise ValueError("Expected an offline dashboard")
    policy = ("<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; "
              "style-src 'unsafe-inline'; script-src 'unsafe-inline'; font-src data:; "
              "img-src data:; connect-src 'none'; base-uri 'none'; form-action 'none'\">"
              '<meta name="robots" content="noindex,nofollow"><meta name="referrer" content="no-referrer">')
    static = html.replace(b'<meta charset="utf-8">', b'<meta charset="utf-8">'+policy.encode(),1)
    site = {"index.html":static, "Pilgrim-GEO-Assessment.pdf":pdf}
    names = ["README.md","ASSESSMENT.md","pyproject.toml","uv.lock","render.yaml",
             ".gitignore",".env.example",".python-version","05-geo-visibility-engine/brief.md"]
    files = [Path(n) for n in names]
    for directory in ("app","scripts","tests"):
        files.extend(p for p in Path(directory).rglob("*") if p.is_file() and
                     p.suffix in {".py",".ps1",".js",".cjs",".html",".css",".jsonl",".json"} and "__pycache__" not in p.parts)
    files.extend(root/n for n in ("questions.csv","share_of_voice.csv","citations.csv",
                                  "competitors.csv","india_search.csv","opportunities.csv","citation_runs.json"))
    files.extend((root/"content").glob("*.md"))
    source = {p.as_posix():p.read_bytes() for p in files}
    source.update({"output/dashboard.html":html,"output/Pilgrim-GEO-Assessment.pdf":pdf,
                   "output/advanced.json":json.dumps(snapshot["advanced"]["rows"],ensure_ascii=False).encode()})
    secrets = [v.encode() for k,v in dotenv_values(".env").items() if v and len(v)>=8 and
               k.endswith(("_KEY","_SECRET","_PASSWORD","_TOKEN"))]
    for name,body in source.items():
        if any(secret in body for secret in secrets):
            raise ValueError("Credential in "+name)
    folder = out / "railway-site"
    folder.mkdir(exist_ok=True)
    if {p.name for p in folder.iterdir()} - set(site):
        raise ValueError("Unexpected files in Railway folder. Deployment stopped.")
    for name,body in site.items():
        (folder/name).write_bytes(body)
    for name,items in [("Pilgrim-Assessment",source),("Pilgrim-Review-Site",site)]:
        path=out/(name+".zip")
        with ZipFile(path,"w",ZIP_DEFLATED) as archive:
            for filename,content in sorted(items.items()):
                archive.writestr(filename,content)
        with ZipFile(path) as archive:
            if archive.testzip() or set(archive.namelist())!=set(items):
                raise ValueError("Archive integrity failure")
        print(path,len(items),"files")


if __name__=="__main__":
    package()
