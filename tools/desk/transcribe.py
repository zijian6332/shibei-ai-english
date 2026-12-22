"""Create English subtitles locally. Only the explicit --install command downloads files."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import threading
import wave

import library as lib


RUNTIME = lib.HERE.parent/'desktop/bin/asr'
CACHE = lib.ROOT/'config/asr-cache'
MODEL = 'ggml-base.en.bin'
VERSION = 'whisper.cpp-b5907-base.en-1'
_lock = threading.Lock()


def _clock(ms):
    seconds, ms = divmod(ms, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f'{hours:02d}:{minutes:02d}:{seconds:02d},{ms:03d}'


def _srt(segments, duration):
    blocks = []
    previous = 0
    for row in segments:
        if not isinstance(row, dict):
            continue
        times = row.get('offsets')
        text = row.get('text')
        if not isinstance(times, dict) or not isinstance(text, str):
            continue
        start, end = times.get('from'), times.get('to')
        if type(start) is not int or type(end) is not int:
            continue
        start, end = max(previous, start), min(duration, end)
        text = ' '.join(text.split())
        if (end <= start or not re.search('[a-zA-Z0-9]',text)
                or re.fullmatch(r'\[.*\]|\(.*\)|♪.*♪',text)):
            continue
        blocks.append(f'{len(blocks)+1}\n{_clock(start)} --> {_clock(end)}\n{text}\n')
        previous = end
    if not blocks:
        raise ValueError('这段音频未识别出英文，可试试整集或添加英文字幕。')
    return '\n'.join(blocks)


def _run(command, timeout):
    try:
        subprocess.run(command, cwd=RUNTIME, timeout=timeout, check=True,
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    except subprocess.TimeoutExpired as exc:
        raise ValueError('本地字幕生成超时，请稍后重试或先生成开头的字幕。') from exc
    except (OSError,subprocess.CalledProcessError) as exc:
        msg = '无法解码音频，请检查本地媒体。' if command[0]==str(lib.FF) else '本地英文识别失败，请检查语音模型。'
        raise ValueError(msg) from exc


def _cli_path(path):
    # Use ASCII relative names on Windows even if the project is under a Chinese folder.
    try:
        return os.path.relpath(path,RUNTIME)
    except ValueError:
        return str(path)


def generate(item: dict, minutes=5) -> Path:
    """Return a cached SRT path for the opening minutes, or the full recording for zero."""
    if type(minutes) is not int or minutes < 0:
        raise ValueError('请指定非负的整数分钟数。')
    path = Path(item.get('file') or '').resolve()
    if not item.get('id') or not path.is_file() or path.suffix.lower() not in lib.AUDIO | lib.VIDEO:
        raise ValueError('请先下载本地视频或播客。')
    info = path.stat()
    stamp = [VERSION,item['id'],str(path),info.st_size,info.st_mtime_ns,minutes]
    key = hashlib.sha256(lib.dump(stamp).encode()).hexdigest()
    target = CACHE/(key+'.en.srt')
    with _lock:
        if target.is_file() and target.stat().st_size:
            return target
        cli = RUNTIME/'whisper-cli.exe'
        if not (cli.is_file() and (RUNTIME/MODEL).is_file() and lib.FF.is_file()):
            raise ValueError('本地字幕组件不完整，请重新安装 Whisper 和 FFmpeg。')
        CACHE.mkdir(exist_ok=True,parents=True)
        with tempfile.TemporaryDirectory(prefix='audio-',dir=CACHE) as tmp:
            folder = Path(tmp)
            wav = folder/'input.wav'
            duration = ['-t',str(minutes*60)] if minutes else []
            _run([str(lib.FF),'-nostdin','-v','error','-protocol_whitelist','file',
                  '-i',str(path),*duration,'-map','0:a:0','-vn','-ac','1','-ar','16000',
                  '-c:a','pcm_s16le',str(wav)], 600)
            try:
                with wave.open(str(wav),'rb') as audio:
                    ms = int(1000*audio.getnframes()/audio.getframerate())
            except (OSError,wave.Error,EOFError) as exc:
                raise ValueError('本地媒体中没有可读取的音频。') from exc
            prefix = folder/'captions'
            _run([str(cli),'-m',MODEL,'-l','en','-t',str(min(6,os.cpu_count() or 4)),
                  '-bs','1','-bo','1','-nf','-np','-ng','-oj','-of',_cli_path(prefix),
                  '-f',_cli_path(wav)], max(120,ms//1000))
            try:
                data = json.loads(prefix.with_suffix('.json').read_text(encoding='utf-8-sig'))
                rows = data['transcription']
                if not isinstance(rows,list):
                    raise TypeError()
            except (OSError,ValueError,TypeError,KeyError) as exc:
                raise ValueError('本地识别未生成有效字幕，请重试。') from exc
            output = folder/'output.srt'
            output.write_text(_srt(rows,ms),encoding='utf8')
            current = path.stat()
            if (current.st_size,current.st_mtime_ns)!=(info.st_size,info.st_mtime_ns):
                raise ValueError('原始媒体已更新，请重新生成字幕。')
            output.replace(target)
    return target


def install():
    """Restore the official Windows CPU runtime and English model on a new machine."""
    import requests
    import zipfile

    def download(path,url,digest):
        with requests.get(url,stream=True,timeout=(12,60)) as response:
            response.raise_for_status()
            with path.open('wb') as file:
                for block in response.iter_content(1024*1024):
                    file.write(block)
        with path.open('rb') as file:
            if hashlib.file_digest(file,'sha256').hexdigest()!=digest:
                raise ValueError('下载组件校验失败，未安装。')

    RUNTIME.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=RUNTIME) as temp:
        folder = Path(temp)
        archive = folder/'whisper.zip'
        download(archive,'https://github.com/ggml-org/whisper.cpp/releases/download/b5907/whisper-bin-x64.zip',
                 'ecca07b277d943e9b9f4712856a144b857271a6b333104e511e1988e80db582b')
        download(folder/MODEL,'https://huggingface.co/ggerganov/whisper.cpp/resolve/main/'+MODEL,
                 'a03779c86df3323075f5e796cb2ce5029f00ec8869eee3fdfb897afe36c6d002')
        with zipfile.ZipFile(archive) as release:
            for name in release.namelist():
                if re.fullmatch(r'Release/(?:whisper-cli\.exe|whisper\.dll|ggml(?:-[\w-]+)?\.dll)', name):
                    (folder/Path(name).name).write_bytes(release.read(name))
        for repo,tag,name in [('ggml-org/whisper.cpp','b5907','whisper.cpp'),('openai/whisper','main','Whisper')]:
            license_url = f'https://raw.githubusercontent.com/{repo}/{tag}/LICENSE'
            response = requests.get(license_url,timeout=(12,30))
            response.raise_for_status()
            (folder/(name+'-LICENSE.txt')).write_bytes(response.content)
        for path in folder.iterdir():
            if path!=archive:
                path.replace(RUNTIME/path.name)


if __name__=='__main__':
    import sys
    if sys.argv[1:]!=['--install']:
        raise SystemExit('python transcribe.py --install')
    install()
