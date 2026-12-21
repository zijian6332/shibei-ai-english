"""Fetch the official Qwen3 8B Q4_K_M artifact, verify its published SHA256 before use."""
from pathlib import Path
import threading,concurrent.futures as cf,requests,hashlib,time
folder=Path(__file__).resolve().parents[1]/"models"
folder.mkdir(exist_ok=True)
name="Qwen3-8B-Q4_K_M.gguf"
dest=folder/name
url="https://modelscope.cn/models/Qwen/Qwen3-8B-GGUF/resolve/master/"+name
size=5027783488
digest="d98cdcbd03e17ce47681435b5150e34c1417f50b5c0019dd560e4882c5745785"
chunk=16*1024**2
local=threading.local()
def piece(i):
    start=i*chunk
    end=min(size,start+chunk)-1
    f=folder/(name+f".part{i:04d}")
    if f.is_file() and f.stat().st_size==end-start+1:return f
    if not hasattr(local,"s"):local.s=requests.Session()
    for n in range(4):
        try:
            with local.s.get(url,headers={"Range":f"bytes={start}-{end}"},stream=True,timeout=(12,35)) as r:
                r.raise_for_status()
                if r.status_code!=206 or r.headers.get("Content-Range")!=f"bytes {start}-{end}/{size}":raise ValueError("range")
                with f.open('wb') as stream:
                    for b in r.iter_content(256*1024):stream.write(b)
            if f.stat().st_size==end-start+1:return f
        except Exception as e:print(i,type(e).__name__,flush=True)
        time.sleep(n+1)
    raise ValueError(i)
def main():
    if dest.exists():return
    t=time.time()
    with cf.ThreadPoolExecutor(6) as pool:
        files=list(pool.map(piece,range((size+chunk-1)//chunk)))
    buf=folder/(name+".new")
    h=hashlib.sha256()
    with buf.open('wb') as out:
        for f in files:
            b=f.read_bytes()
            h.update(b)
            out.write(b)
    if h.hexdigest()!=digest:raise ValueError("SHA256 mismatch")
    buf.replace(dest)
    for f in files:f.unlink()
    print("Verified",dest,round(time.time()-t,2))
if __name__=="__main__":main()
