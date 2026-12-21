"""Local CTC alignment of existing English subtitles. Never send media to a service."""
from pathlib import Path
import re,json,subprocess,functools
import library as lib
import numpy as np

MODEL=lib.HERE/'models/wav2vec2'

@functools.lru_cache(maxsize=1)
def engine():
    import onnxruntime as ort
    opt=ort.SessionOptions()
    opt.intra_op_num_threads=4
    opt.inter_op_num_threads=1
    session=ort.InferenceSession(str(MODEL/'model_quantized.onnx'),opt,providers=['CPUExecutionProvider'])
    return session,json.loads((MODEL/'vocab.json').read_text())

def align_chunk(audio,offset,words):
    session,vocab=engine()
    data=(audio-audio.mean())/(audio.std()+1e-6)
    feed={'input_values':data[None,:]}
    if any(x.name=='attention_mask' for x in session.get_inputs()):
        feed['attention_mask']=np.ones((1,len(audio)),dtype=np.int64)
    logits=session.run(None,feed)[0][0]
    labels,owners=[],[]
    for idx,(_,_,word) in enumerate(words):
        token=re.sub("[^A-Z']","",word.upper().replace("’","'"))
        if not token:continue
        if labels:labels.append(vocab['|']);owners.append(-1)
        labels.extend(vocab[c] for c in token)
        owners.extend([idx]*len(token))
    # Viterbi alignment, with free leading and trailing context outside these captions.
    n=len(labels)
    if not n or n>=len(logits):return {}
    delta=logits[:,labels]-logits[:,[0]]
    scores=np.full(n+1,-np.inf,dtype=np.float32)
    scores[0]=0
    trace=np.zeros(delta.shape,dtype=bool)
    for j,row in enumerate(delta):
        take=scores[:-1]+row
        trace[j]=take>scores[1:]
        scores[1:]=np.maximum(take,scores[1:])
    result={}
    for j in range(len(delta)-1,-1,-1):
        if not n:break
        if trace[j,n-1]:
            n-=1
            i=owners[n]
            if i>=0:
                moment=offset+.02*j+.0125
                result.setdefault(i,[moment,moment])[0]=moment
    return result

def align(media,words):
    if not media or not Path(media).is_file() or words[-1][1]>1200:return False
    raw=subprocess.run([str(lib.FF),'-v','error','-i',str(media),'-t','1202','-ac','1','-ar','16000',
                        '-f','s16le','-'],capture_output=True,check=True,timeout=90,creationflags=subprocess.CREATE_NO_WINDOW)
    samples=np.frombuffer(raw.stdout,dtype='<i2').astype(np.float32)
    a=0
    while a<len(words):
        b=a+1
        while b<len(words) and words[b][1]-words[a][0]<22:b+=1
        left=max(0,words[a][0]-1.25)
        x=samples[int(left*16000):int((words[b-1][1]+1.25)*16000)]
        if len(x)>6400:
            result=align_chunk(x,left,words[a:b])
            for idx,(start,end) in result.items():
                w=words[a+idx]
                if w[0]-1.4<start<w[1]+1.4 and end-start<2.5:w[0],w[1]=start,end
        a=b
    return True
