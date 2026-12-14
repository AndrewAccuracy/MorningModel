"""Read-only private edition server. Only published sections enter the index."""
import json
from pathlib import Path
from threading import Lock

from fastapi import FastAPI, Response
from fastapi.staticfiles import StaticFiles

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
lock = Lock()
if __package__:
    from .edition import read_issues
else:
    from edition import read_issues


@app.get('/api/issues')
def issues(response: Response):
    response.headers['Cache-Control']='no-store'
    with lock:
        result = read_issues(ROOT, visible_only=True)
    return result


@app.get('/api/archive')
def archive(response: Response):
    response.headers['Cache-Control']='no-store'
    result = {}
    for kind, pattern, limit in [('weekly','????-W??',8), ('monthly','????-??',12), ('yearly','????',None)]:
        files = sorted((ROOT/'outputs'/kind).glob(pattern+'.json'), reverse=True)
        result[kind] = {f.stem: json.loads(f.read_text()) for f in files[:limit] if not f.is_symlink()}
    return result


app.mount('/',StaticFiles(directory=HERE/'out',html=True,check_dir=False))
