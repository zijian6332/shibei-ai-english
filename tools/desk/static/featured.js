'use strict'
// A local illustration keeps the story cover available without fetching a remote image.
function storyArtwork(){
 const curves=[],dots=[]
 for(let row=0;row<42;row++){
  const u=row/41
  let d=''
  for(let i=0;i<=120;i++){
   const t=i/120
   const x=610*t,y=170+68*Math.sin(t*7.8+1+u*3.8)+Math.sin(t*13-1+u*1.2)*28+(u-.5)*145
   d+=(i?' L':'M')+x.toFixed(1)+' '+y.toFixed(1)
   if((row*73+i*23)%137===0&&i>18) dots.push('<circle cx="'+x+'" cy="'+y+'" r="'+(1.6+row%3)+'" fill="#c0f7ff"/>')
  }
  curves.push('<path d="'+d+'" stroke="url(#spectra)" stroke-opacity="'+(.38+u*.48)+'" stroke-width="1.25"/>')
 }
 return '<svg class="storyArt" aria-hidden="true" viewBox="0 0 610 350" preserveAspectRatio="xMidYMid slice" fill="none"><defs><linearGradient id="spectra"><stop stop-color="#adcaff" stop-opacity="0"/><stop offset=".45" stop-color="#749eff"/><stop offset=".78" stop-color="#7df2ff"/><stop offset="1" stop-color="#d3d8ff"/></linearGradient></defs>'+curves.join('')+dots.join('')+'</svg>'
}
const storyArt=storyArtwork()
let featuredId='',changingStory=false
function nextStoryButton(x){
 return btn('nextStory','arrow-right',x.done?'下一篇':'读完，下一篇',x.id,'primary',x.done?'打开下一篇':'标为已读并打开下一篇')
}
function syncNextButtons(x){
 document.querySelectorAll('[data-act=nextStory]').forEach(b=>{if(b.dataset.id===x.id)b.outerHTML=nextStoryButton(x)})
 icons()
}
async function advanceStory(x){
 if(changingStory||!x||x.id!==featuredId)return
 changingStory=true
 document.querySelectorAll('[data-act=nextStory]').forEach(b=>b.disabled=true)
 try{
  const pick=await api('nextStory',{id:x.id})
  await load()
  if(view!=='daily'||featuredId!==x.id)return
  if(!pick.item||pick.exhausted){
   toast('当前订阅里暂无新内容，稍后可以刷新订阅。')
   const done=$('[data-act=storyDone]')||$('[data-act=done]')
   if(done)done.innerHTML=icon('check')+'已完成'
   return
  }
  go('daily')
 }finally{
  changingStory=false
  if(featuredId===x.id)syncNextButtons(byId(x.id)||x)
 }
}
function storyButtons(x){
 const action=playable(x)?btn(x.local?'play':'listenNow','play',x.local?'开始播放':'下载并播放',x.id,'storyPrimary'):
   x.sourcefile?btn('startReading','book-open','开始阅读',x.id,'storyPrimary'):
   btn('archive','download',running(x.id)?'获取中…':'获取正文',x.id,'storyPrimary')
 return action+(x.url?btn('open','external-link','原文链接',x.id,'storyLink'):'')
}
async function dailyStory(){
 featuredId=''
 const host=document.createElement('section')
 host.id='frontStory'
 content.replaceChildren(host)
 host.innerHTML='<h1>AI 前沿</h1><p class="muted">正在准备今日精选，首次 AI 选稿可能需要稍候…</p>'
 try{
  const pick=await api('featured')
  if(!host.isConnected)return
  const x=byId(pick.item)
  if(!x){
   host.innerHTML='<h1>AI 前沿</h1><div class="panel blank">暂无可用的订阅内容。请刷新订阅后再试。</div>'
   return
  }
  featuredId=x.id
  host.dataset.day=pick.day
  const when=new Date(pick.day+'T12:00:00').toLocaleDateString('zh-CN',{month:'long',day:'numeric',weekday:'long'})
  host.innerHTML=bar('<div class="row"><h1>AI 前沿</h1><span class="date">'+esc(when)+'</span></div>',
   '<div class="row">'+star(x)+btn('storyDone','check',x.done?'已完成':'标为完成',x.id,'outline')+nextStoryButton(x)+'</div>')+
   '<section class="storyHero">'+storyArt+'<div class="storyLead"><div class="storyKicker">'+icon('sparkles')+(pick.number>1?'今日泛读 · 第 '+pick.number+' 篇':'今日精选')+'<span></span>'+esc(pick.topic)+'<span></span>'+esc(x.kind)+'</div>'+
   '<h2>'+esc(x.title)+'</h2><div class="storyByline">'+esc(x.source)+'　·　'+esc(x.date||'')+'　·　'+esc(x.offline)+'</div>'+
   '<div class="row">'+storyButtons(x)+'</div></div></section>'+
   '<div class="storyWhy">'+icon('lightbulb')+'<b>'+(pick.ai?'AI 选稿':'本地排序')+'</b><span>'+esc(pick.reason)+'</span></div>'+
   '<div class="error">'+esc(db.tasks[x.id]?.error||x.offline_error||'')+'</div><div id="storyReader"></div>'+
   '<div class="row storyFooter"><small>选稿参考订阅标题、摘要和发布日期。</small><div class="space"></div>'+nextStoryButton(x)+'</div>'
  icons()
  await storyReader(host.querySelector('#storyReader'),x)
 }catch(e){if(host.isConnected)host.innerHTML='<h1>AI 前沿</h1><p class="error">'+esc(e.message)+'</p>'}
}
function startReading(){
 const section=$('#storyReader')
 if(section) section.scrollIntoView({behavior:'smooth',block:'start'})
}
async function readArticle(x){
 modal('离线阅读','<h2>'+esc(x.title)+'</h2><small>'+esc(x.source)+' · '+esc(x.date)+'</small><div id="localStory"></div>')
 dialog.classList.add('reader','wideReader')
 dialog.addEventListener('close',()=>dialog.classList.remove('reader','wideReader'),{once:true})
 await storyReader($('#localStory'),x)
}
async function storyReader(host,x){
 if(!host)return
 host.innerHTML='<small>正在读取本地内容…</small>'
 const {rows,label,blocks}=await api('reading/'+x.id)
 if(!host.isConnected)return
 const words=rows.reduce((n,s)=>n+s.split(/\s+/).length,0)
 host.innerHTML='<section class="panel storyText">'+bar('<h2>'+esc(label)+'</h2>','<small>'+words+' 词　·　点词查义，划选句子或点句末标点看工具</small>')+
 '<div class="proseBody" lang="en"></div></section><aside class="readTools" hidden></aside>'
 const list=host.querySelector('.proseBody'),panel=host.querySelector('.readTools')
 const make=(tag,cls)=>{const n=document.createElement(tag);if(cls)n.className=cls;return n}
 function imageButton(run){
  const b=make('button','readerImage')
  b.type='button';b.textContent='查看原图'+(run.alt?' · '+run.alt:'')
  b.onclick=()=>{
   const img=make('img')
   img.referrerPolicy='no-referrer';img.alt=run.alt||'原文配图'
   b.disabled=true;b.textContent='正在加载原图…'
   img.onload=()=>b.replaceWith(img)
   img.onerror=()=>{b.disabled=false;b.textContent='原图暂不可用，点击重试'}
   img.src=run.image
  }
  return b
 }
 let group=null
 for(const block of blocks){
  const kind=block.kind,isList=['ul','ol'].includes(kind)
  const tag=isList?'li':/^h[1-6]$|^(blockquote|pre)$/.test(kind)?kind:'p'
  const line=make(tag,kind==='row'?'tableRow':'')
  if(isList){
   if(!group||group.localName!==kind){group=make(kind);list.append(group)}
   group.append(line)
  }else{group=null;list.append(line)}
  let pos=0,n=0
  for(const run of block.runs){
   if(run.image){line.append(imageButton(run));continue}
   const end=pos+run.text.length,origin=pos
   while(pos<end){
    while(n<block.spans.length&&pos>=block.spans[n][1])n++
    const span=block.spans[n]
    const inside=span&&pos>=span[0]
    const last=Math.min(end,span?(inside?span[1]:span[0]):end)
    const part=run.text.slice(pos-origin,last-origin)
    if(!inside)line.append(part)
    else{
     const frag=make(['em','strong','code'].includes(run.style)?run.style:'span','readLine')
     frag.dataset.i=span[2]
     for(const [j,v] of part.split(/(\b[a-zA-Z]+(?:['’-][a-zA-Z]+)*\b)/g).entries()){
      if(j%2){const t=make('span','readWord');t.textContent=v;frag.append(t)}
      else frag.append(v)
     }
     if(pos===span[0])frag.tabIndex=0
     line.append(frag)
    }
    pos=last
   }
   if(run.href){
    const a=make('a','readRef')
    a.href=run.href;a.target='_blank';a.rel='noopener noreferrer';a.title='打开文中链接';a.textContent='↗'
    line.append(a)
   }
  }
 }
 let version=0
 function dismiss(){
  version++
  panel.hidden=true;panel.replaceChildren()
  list.querySelectorAll('.chosenLine').forEach(el=>el.classList.remove('chosenLine'))
 }
 function sentence(index,text){
  dismiss()
  for(const el of list.querySelectorAll('[data-i="'+index+'"]'))el.classList.add('chosenLine')
  panel.hidden=false
  panel.innerHTML=bar('<b>句子工具</b>','<button type="button" class="tiny" aria-label="关闭句子工具">'+icon('x')+'</button>')+
   '<div class="syntaxSentence">'+esc(text)+'</div><div class="row">'+
   [['grammar','语法分析'],['bilingual','翻译'],['explain','AI 讲解']].map(([m,l])=>'<button class="soft" type="button" data-mode="'+m+'">'+l+'</button>').join('')+
   '</div><div class="grammarBody" aria-live="polite"></div>'
  panel.querySelector('button').onclick=dismiss
  const box=panel.querySelector('.grammarBody')
  for(const button of panel.querySelectorAll('[data-mode]'))button.onclick=async()=>{
   const mode=button.dataset.mode
   const seq=++version
   panel.querySelectorAll('[data-mode]').forEach(b=>b.disabled=b===button)
   box.innerHTML='<p>正在处理…</p>'
   try{
    const {result,cached}=await api('lesson',{id:x.id,unit:'reading',mode,index,text})
    if(seq!==version||!host.isConnected)return
    box.innerHTML=(mode==='grammar'?'<dl class="syntax">'+[['主干',result.core],['难点',result.point],['句意',result.meaning]].map(([k,v])=>'<dt>'+k+'</dt><dd>'+esc(v)+'</dd>').join('')+'</dl>':'<p>'+esc(mode==='bilingual'?result[0]:result)+'</p>')+
     '<small>'+(cached?'来自本地缓存':'AI 生成，仅供参考')+'</small>'
   }catch(e){if(seq===version)box.textContent='暂时无法分析，请联网后重试。'}
   finally{button.disabled=false}
  }
  icons()
 }
 function selectText(){
  const sel=window.getSelection()
  if(!sel?.rangeCount||sel.isCollapsed)return false
  const r=sel.getRangeAt(0)
  if(!list.contains(r.commonAncestorContainer))return false
  const a=r.startContainer.parentElement.closest('.readLine'),z=r.endContainer.parentElement.closest('.readLine')
  if(!a)return false
  const index=+a.dataset.i
  const chosen=sel.toString().trim().replaceAll('↗','')
  sentence(index,z&&a.dataset.i===z.dataset.i&&chosen&&rows[index].includes(chosen)?chosen:rows[index])
  return true
 }
 list.addEventListener('mouseup',selectText)
 list.addEventListener('touchend',()=>setTimeout(selectText,90))
 list.onclick=e=>{
  if(e.target.closest('a,button')||selectText())return
  const fragment=e.target.closest('.readLine')
  if(!fragment){dismiss();return}
  const index=+fragment.dataset.i
  const word=e.target.closest('.readWord')
  if(word){dismiss();lookupBox(x.id,word.textContent,rows[index]).catch(err=>toast(err.message))}
  else sentence(index,rows[index])
 }
 list.onkeydown=e=>{
  if(e.key==='Enter'&&e.target.matches('.readLine'))sentence(+e.target.dataset.i,rows[+e.target.dataset.i])
 }
 host.dismiss=dismiss
}
document.addEventListener('pointerdown',e=>{
 const panel=$('.readTools:not([hidden])')
 if(panel&&!panel.contains(e.target))panel.parentElement.dismiss()
},true)
document.addEventListener('keydown',e=>{
 const panel=$('.readTools:not([hidden])')
 if(panel&&e.key==='Escape'&&!$('#wordDialog')){
  e.preventDefault()
  panel.parentElement.dismiss()
 }
},true)
