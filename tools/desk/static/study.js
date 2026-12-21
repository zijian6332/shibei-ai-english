'use strict'
let chinese=[],dual=false,turn=0,single=-1,readTimer,stream,recorder,recordURL='',drill=-1
function resetLesson(){
 captionMode='en'
 turn++;chinese=[];dual=false;drill=single=-1;clearInterval(readTimer)
 stopVoice();if(recordURL)URL.revokeObjectURL(recordURL);recordURL=''
}
function stopVoice(){
 if(recorder&&recorder.state!=='inactive')recorder.stop()
 if(stream)stream.getTracks().forEach(t=>t.stop())
 recorder=stream=null
}
function studyBar(){
 return '<div class="row studybar">'+btn('step','skip-back','','-1','','上一句')+btn('replay','rotate-ccw','重听')+btn('step','skip-forward','','1','','下一句')+
 btn('loop','repeat-1','循环')+btn('shadow','mic','跟读')+btn('quote','bookmark','','','','摘录到笔记草稿')+
 '<select id="speed" aria-label="播放速度">'+opts(['0.6×','0.75×','0.9×','1×','1.25×','1.5×'],'1×')+'</select></div>'+
 '<div class="row studybar">'+btn('translate','languages','译当前句','','outline','发送当前句、标题和相邻字幕到 DeepSeek')+
 btn('grammar','book-open','语法分析','','soft')+btn('explain','sparkles','AI 讲解','','soft')+'</div><div id="shadow"></div>'
}
function paintChinese(){
 if(!$('#translation'))return
 const heading=$('#cues')?.parentElement.querySelector('h2')
 if(heading)heading.textContent=dual?'双语字幕':'英文字幕'
 $('#translation').textContent=chinese[active]||''
 for(let i=0;i<lines.length;i++){
  const cell=$('#c'+i+' div');if(!cell)continue
  let small=cell.querySelector('.zh')
  if(!dual||!chinese[i]){small?.remove();continue}
  if(!small){small=document.createElement('small');small.className='zh';cell.appendChild(small)}
  small.textContent=chinese[i]
 }
}
async function dualMode(button){
 if(dual){
  turn++;dual=false;button.classList.remove('soft');$('#dualState').textContent=''
  paintChinese();$('#translation').textContent='';return
 }
 if(!lines.length)return toast('字幕尚未加载')
 const id=current,ver=++turn
 dual=true
 if(chinese.filter(Boolean).length===lines.length){
  paintChinese();$('#dualState').textContent='已离线 · '+lines.length+' 条';return
 }
 const offsets=Array.from({length:Math.ceil(lines.length/12)},(_,j)=>j*12)
 const order=Math.max(0,Math.floor(active/12))
 for(const n of [...offsets.slice(order),...offsets.slice(0,order)]){
  if(!dual||turn!==ver||id!==current)return
  $('#dualState').textContent='翻译中 '+chinese.filter(Boolean).length+'/'+lines.length
  try{
   const {result}=await api('lesson',{id,index:n,mode:'bilingual',unit:'sentence'})
   if(!dual||turn!==ver||id!==current)return
   result.forEach((t,j)=>chinese[n+j]=t);paintChinese()
  }catch(e){
   if(ver!==turn)return
   $('#dualState').textContent='部分翻译失败，重新开启可重试';toast(e.message);return
  }
 }
 $('#dualState').textContent='已就绪 '+lines.length+' 条'
}
function focusIndex(p){
 if(drill>=0)return drill
 if(active>=0)return active
 const next=lines.findIndex(c=>c[0]>p.currentTime)
 return next<0?lines.length-1:next
}
function stopLoop(){
 loop=-1;single=-1;$('[data-act=loop]')?.classList.remove('soft')
}
function advance(p,i,once=false){
 if(!lines[i])return
 if(drill>=0&&drill!==i)drillLine(p,i)
 stopLoop()
 if(once&&drill<0)single=i
 p.currentTime=lines[i][0]+.005
 return startMedia(p)
}
function prepareDrillPlay(p){
 if(drill<0||!lines[drill])return
 const [start,end]=lines[drill]
 if(p.currentTime<start||p.currentTime>=end-.055)p.currentTime=start+.005
 $('#shadowHint').textContent='正在播放本句，句末自动暂停。'
}
async function startMedia(p){
 prepareDrillPlay(p)
 try{await p.play()}catch(e){if(e.name!=='AbortError')throw e}
}
function cutoff(p){
 // A drill stays selected across pauses, native controls and repeated plays.
 const i=drill>=0?drill:single
 if(i>=0&&lines[i]&&p.currentTime>=lines[i][1]-.02){
  single=-1;p.pause()
  const hold=Math.max(lines[i][0],lines[i][1]-.045)
  if(Math.abs(p.currentTime-hold)>.001)p.currentTime=hold
  if($('#shadowHint'))$('#shadowHint').textContent='本句已暂停。按空格重听，或点击录音跟读。'
  return true
 }
 if(loop>=0&&lines[loop]&&p.currentTime>=lines[loop][1]){
  p.currentTime=lines[loop][0]+.005;return true
 }
 return false
}
function drillLine(p,i){
 if(!lines[i])return
 p.pause();stopVoice();stopLoop();drill=i
 p.currentTime=lines[i][0]+.005
 $('[data-act=loop]').disabled=true
 if(recordURL)URL.revokeObjectURL(recordURL);recordURL=''
 $('#shadow').innerHTML='<div class="practice"><div class="row"><b>跟读练习 · '+fmt(lines[i][0])+'</b><span class="badge">句末自动暂停</span><div class="space"></div>'+btn('endShadow','x','','','tiny','结束跟读')+'</div><p>'+esc(lines[i][2])+'</p><div class="row">'+btn('listenOne','play','听原声','','outline')+btn('record','mic','录音','','primary')+btn('takeNext','skip-forward','下一句')+'</div><small id="shadowHint">按空格播放本句。点击录音时才申请麦克风，录音仅在本页临时回放。</small><div id="recording"></div></div>'
 $('#shadow [data-act=takeNext]').insertAdjacentHTML('afterend',btn('grammar','book-open','语法分析',i,'outline'))
 icons()
}
function sentenceMenu(p,i){
 if(!lines[i])return
 p.pause()
 modal('整句练习 · '+fmt(lines[i][0]),'<p class="sentenceExample">'+esc(lines[i][2])+'</p><div class="row">'+
  btn('hearHere','play','听整句',i,'outline')+btn('practiceHere','mic','跟读',i,'outline')+
  btn('grammar','book-open','语法分析',i,'soft')+'</div>')
}
async function analyzeGrammar(p,i){
 const line=lines[i]
 if(!line)return toast('请先选择一句字幕')
 p.pause()
 const id=current
 modal('语法分析 · '+fmt(line[0]),'<p class="sentenceExample">'+esc(line[2])+'</p><div id="grammarResult">正在找句子主干…</div>')
 const box=$('#grammarResult')
 try{
  const {result,cached}=await api('lesson',{id,index:i,unit:'sentence',mode:'grammar'})
  if(!box.isConnected||current!==id||!dialog.open)return
  box.innerHTML='<dl class="syntax">'+[['主干',result.core],['难点',result.point],['句意',result.meaning]].map(([name,value])=>
   '<dt>'+name+'</dt><dd>'+esc(value)+'</dd>').join('')+'</dl><div class="row"><small>'+(cached?'本地缓存':'AI 生成 · 已缓存')+'</small><div class="space"></div>'+
   btn('hearHere','play','听整句',i,'outline')+btn('practiceHere','mic','跟读',i,'soft')+'</div>'
  icons()
 }catch(e){
  if(box.isConnected)box.innerHTML='<div class="error">分析暂不可用，未缓存的句子需要联网。</div>'+btn('grammar','','重试',i,'outline')
 }
}
async function recordVoice(p,el){
 if(recorder){stopVoice();return}
 if(!navigator.mediaDevices?.getUserMedia||!window.MediaRecorder)return toast('当前环境不支持录音')
 p.pause();stopLoop();$('#recording audio')?.pause()
 const key=current,index=drill
 el.disabled=true
 let mic
 try{
  mic=await navigator.mediaDevices.getUserMedia({audio:true})
  if(!el.isConnected||key!==current||index!==drill){mic.getTracks().forEach(t=>t.stop());return}
  stream=mic;const rec=recorder=new MediaRecorder(mic),chunks=[]
  rec.ondataavailable=e=>{if(e.data.size)chunks.push(e.data)}
  rec.onstop=()=>{
   mic.getTracks().forEach(t=>t.stop())
   if(!el.isConnected)return
   el.innerHTML=icon('mic')+'重新录音';icons()
   if(!chunks.length)return toast('未录到声音')
   if(recordURL)URL.revokeObjectURL(recordURL)
   recordURL=URL.createObjectURL(new Blob(chunks,{type:rec.mimeType}))
   $('#recording').innerHTML='<audio controls></audio>';$('#recording audio').src=recordURL
   $('#recording audio').onplay=()=>p.pause()
   $('#shadowHint').textContent='听自己的录音，再与原声对照。离开或换句即清除。'
  }
  rec.start();el.innerHTML=icon('square')+'停止录音';icons()
  $('#shadowHint').textContent='录音中，最长 45 秒'
  setTimeout(()=>{if(recorder===rec)stopVoice()},45000)
 }catch(e){stopVoice();if(el.isConnected)toast('录音未启动，请检查麦克风权限或设备')}
 finally{el.disabled=false}
}
function appendNote(text){
 const n=$('#note');n.closest('details').open=true
 n.value=(n.value.trim()?n.value.trim()+'\n\n':'')+text
 n.dispatchEvent(new Event('input'));n.scrollIntoView({block:'center'});n.focus()
}
function askAI(x,p){
 p?.pause()
 const index=lines.length?focusIndex(p):0
 const excerpt=lines[index]?.[2]||x.summary||x.intro
 if(!excerpt)return toast('没有可供讲解的字幕或摘要')
 modal('AI 讲解','<p class="muted">'+esc(excerpt.slice(0,300))+'</p><textarea name="question" maxlength="260" placeholder="想弄懂哪个概念？">'+(lines.length?'结合上下文解释这里的核心概念。':'研究问题是什么？作者给出了哪些证据，还有什么需要核查？')+'</textarea><small>向 DeepSeek 发送问题、标题，以及相邻字幕或摘要。讲解可能出错，请核对原文。</small><div id="answer"></div>')
 const form=dialog.querySelector('form')
 const footer=document.createElement('div');footer.className='row';footer.innerHTML=btn('ask','sparkles','生成讲解',index,'primary')
 form.append(footer);icons()
}
async function explain(el){
 const node=$('#answer'),index=+el.dataset.id,q=dialog.querySelector('textarea').value
 el.disabled=true;node.textContent='正在生成…'
 try{
  const {result}=await api('lesson',{id:current,index,mode:'explain',unit:'sentence',question:q})
  if(!node.isConnected)return
  node.innerHTML='<div class="analysisText">'+esc(result)+'</div>'+btn('saveAnswer','notebook-pen','加入笔记草稿','','soft')
  node.dataset.note='**AI 讲解 · 待核对**'+(lines[index]?' '+fmt(lines[index][0]):'')+'\n\n'+q+'\n\n'+result
  icons()
 }catch(e){node.textContent=e.message}finally{el.disabled=false}
}
window.addEventListener('pagehide',stopVoice)
