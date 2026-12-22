"""Install only the English Tesseract language file for the embedded OCR engine."""
import hashlib
from pathlib import Path
import os
import requests

if __name__ == '__main__':
    dest=Path(os.environ['LOCALAPPDATA'])/'Shiting'/'tessdata'/'eng.traineddata'
    url='https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main/eng.traineddata'
    response=requests.get(url,timeout=45)
    response.raise_for_status()
    if hashlib.sha256(response.content).hexdigest()!='7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2':
        raise SystemExit('语言文件版本变化，未安装。请检查官方数据。')
    dest.parent.mkdir(exist_ok=True,parents=True)
    dest.write_bytes(response.content)
    print(dest)
