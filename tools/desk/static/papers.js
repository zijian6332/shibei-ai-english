'use strict'
const paperAPI=(op,data={})=>api('paper',{op,...data})
let shelfRequest=0

async function paperShelf(){
 const seq=++shelfRequest
 content.innerHTML=bar('<h1>论文精读</h1>',btn('paperAdd','plus','导入论文','','primary'))+
 '<div id="papersList">正在读取…</div>'
 icons()
 const list=$('#papersList')
 try{
  const {items}=await paperAPI('list')
  if(seq!==shelfRequest||!list.isConnected)return
  const query=search.value.trim().toLowerCase()
  const rows=items.filter(x=>x.title.toLowerCase().includes(query))
  if(!rows.length){
   list.innerHTML='<div class="panel emptyPaper"><img width="56" src="/static/shibei.svg"><h2>'+
    (query?'没有找到这篇论文':'从一篇想读的论文开始')+'</h2><p class="muted">可从 Zotero 选择附件，或导入电脑上的 PDF。原文保留版式，点词查义，划句提问。</p>'+
    btn('paperAdd','file-plus-2','选择论文','','soft')+'</div>'
  }else{
   list.className='shelf'
   list.innerHTML=rows.map((x,i)=>'<div class="paperRow"><button data-open="'+i+'">'+icon('file-text')+
    '<span>'+esc(x.title)+'<small>'+(x.zkey?'Zotero':'本地 PDF')+'　·　第 '+x.page+' / '+x.pages+' 页</small></span></button>'+
    '<button data-remove="'+i+'" title="从精读列表移除" aria-label="从精读列表移除">'+icon('trash-2')+'</button></div>').join('')
   list.onclick=e=>{
    const open=e.target.closest('[data-open]'),del=e.target.closest('[data-remove]')
    if(open)openPaper(rows[+open.dataset.open].id).catch(err=>toast(err.message))
    if(del){
     const x=rows[+del.dataset.remove]
     modal('移除这篇论文？','<p>'+esc(x.title)+'</p><small>将清除这篇论文的阅读进度、问答记录、识别结果'+(x.zkey?'':'和拾贝中的 PDF 副本')+'。保留原文件和已收录的生词。</small>','移除',async()=>{
      await paperAPI('remove',{id:x.id});paperShelf()
     })
    }
   }
  }
  icons()
 }catch(e){list.textContent=e.message}
}

function pickPaper(){
 modal('导入论文','<div class="row"><button type="button" id="localPdf" class="outline">'+icon('folder-open')+
  '选择本地 PDF</button><small>单个文件不超过 100 MB</small><input type="file" accept=".pdf,application/pdf" hidden id="pdfFile"></div>'+
  '<label>从 Zotero 选择<input id="zoteroQuery" type="text" autocomplete="off" placeholder="搜索论文标题、文件名或年份"></label>'+
  '<div id="zoteroResults"></div><small>只读本机附件，不修改 Zotero。本地文件会在拾贝中保存一份副本。</small>')
 const input=$('#pdfFile'),local=$('#localPdf'),query=$('#zoteroQuery'),out=$('#zoteroResults')
 let seq=0,timer,busy=false
 async function choose(action){
  if(busy)return
  clearTimeout(timer)
  busy=local.disabled=query.disabled=true
  $('#err').textContent=''
  out.textContent='正在读取 PDF…'
  try{
   const saved=await action()
   if(!dialog.open||!out.isConnected)return
   dialog.close();await openPaper(saved.id)
   if(saved.existing)toast('已打开这篇论文上次读到的位置')
  }catch(e){
   if(!out.isConnected||!dialog.open)return toast(e.message)
   $('#err').textContent=e.message
   busy=local.disabled=query.disabled=false;input.value='';refresh()
  }
 }
 async function refresh(){
  const index=++seq
  out.textContent='正在读取 Zotero…'
  try{
   const {items}=await paperAPI('search',{query:query.value})
   if(index!==seq||!out.isConnected||busy)return
   out.innerHTML=items.map((x,i)=>'<button type="button" data-z="'+i+'" '+(x.available?'':'disabled')+' title="'+esc(x.filename)+'"><span>'+esc(x.title)+'</span><small>'+esc(x.year)+(x.available?'':' · 本机无附件')+'</small></button>').join('')||'没有找到匹配的 PDF'
   out.onclick=e=>{
    const hit=e.target.closest('[data-z]')
    if(hit&&!hit.disabled)choose(()=>paperAPI('zotero',{key:items[+hit.dataset.z].key}))
   }
  }catch(e){if(!busy&&index===seq)out.textContent=e.message}
 }
 query.oninput=()=>{clearTimeout(timer);++seq;timer=setTimeout(refresh,240)}
 local.onclick=()=>input.click()
 input.onchange=()=>{
  const f=input.files[0];if(!f)return
  choose(async()=>{
   if(f.size>100*1024*1024)throw Error('请选择 100 MB 以内的 PDF')
   const r=await fetch('/api/paperFile?name='+encodeURIComponent(f.name),{method:'POST',headers:{'Content-Type':'application/pdf','X-Study':'1'},body:f})
   if(!r.headers.get('content-type')?.includes('application/json'))throw Error('导入失败，请检查文件格式或大小。')
   const saved=await r.json()
   if(!r.ok)throw Error(saved.error)
   return saved
  })
 }
 query.focus();refresh()
}

async function openPaper(id,origin=null){
 const ticket=++shelfRequest
 const info=await paperAPI('info',{id})
 if(ticket!==shelfRequest||view!=='papers')return
 const book=document.createElement('section')
 book.id='paperReader'
 content.replaceChildren(book)
 const tool=(name,symbol,text,desc=text)=>'<button type="button" data-tool="'+name+'" title="'+esc(desc)+'" aria-label="'+esc(desc)+'">'+icon(symbol)+esc(text)+'</button>'
 book.innerHTML='<div class="paperToolbar">'+tool('back','arrow-left','精读列表')+
  '<strong title="'+esc(info.title)+'">'+esc(info.title)+'</strong><div class="pages">'+tool('prev','chevron-left','','上一页')+
  '<input aria-label="页码" inputmode="numeric"> / '+info.pages+tool('next','chevron-right','','下一页')+'</div>'+
  tool('minus','minus','','缩小')+tool('fit','','适宽')+tool('plus','plus','','放大')+
  tool('ocr','scan-text','识别文字','英文 OCR · 文字缺失或选词错位时使用')+tool('quiz','list-checks','阅读理解')+'</div>'+
  '<div class="paperDesk"><div class="pdfViewport"><div class="pdfCanvas"></div></div>'+
  '<section class="paperSide"><div class="paperTabs">'+tool('outline','list-tree','阅读路线')+tool('chat','messages-square','论文问答')+'</div>'+
  '<div class="paperScroll"><div id="paperOutline">正在识别章节…</div><div id="paperTurns" hidden></div></div>'+
  '<div id="paperCompose">'+
  '<div class="pdfTip"><span></span>'+tool('paste','','手动输入')+'</div><form><textarea maxlength="600" aria-label="论文问题" placeholder="针对这篇论文提问…" rows="2"></textarea>'+
  '<div class="row"><small>点击发送后，AI 会读取相关片段</small><button class="primary" type="submit">'+icon('arrow-up')+'提问</button></div></form>'+
  '<small class="paperError" role="status"></small></div></section></div>'+
  '<aside id="pdfSelection" class="paperPopup" role="dialog" aria-label="选区工具" hidden>'+
  '<div class="studyCardHost"></div>'+
  '<div class="paperToolPane" hidden><div class="row">'+tool('returnSelection','arrow-left','','返回卡片')+
  '<strong class="popupLabel"></strong><div class="space"></div>'+tool('clear','x','','关闭')+'</div>'+
  '<form class="manualText" hidden><textarea rows="3" maxlength="2400" aria-label="手动输入原文" placeholder="输入或粘贴英文单词、句子" required></textarea>'+
  '<div class="row"><small>仅用于本次学习，不会修改 PDF</small><div class="space"></div><button type="submit" class="primary">确认</button></div></form>'+
  '<form class="quoteAsk" hidden><blockquote></blockquote><div class="reply" aria-live="polite"></div>'+
  '<textarea maxlength="600" rows="2" aria-label="针对选区提问" required></textarea>'+
  '<div class="row"><small>发送选区与相关片段</small><div class="space"></div><button class="primary" type="submit">提问</button></div></form></div></aside>'
 icons()
 window.scrollTo(0,0)
 const find=q=>book.querySelector(q),button=name=>find('[data-tool="'+name+'"]')
 const viewport=find('.pdfViewport'),canvas=find('.pdfCanvas'),pageInput=find('.pages input')
 const sideScroll=find('.paperScroll'),outline=find('#paperOutline'),turns=find('#paperTurns'),selection=find('#pdfSelection')
 const form=find('#paperCompose form'),question=form.querySelector('textarea')
 const tip=find('.pdfTip span'),status=find('.paperError')
 const history=info.history
 let page=origin?.page||info.page,zoom=1,words=[],sections=[],currentTab='outline',loadSeq=0,drag=null,isOCR=false
 function tab(name){
  currentTab=name
  outline.hidden=name!=='outline';turns.hidden=!outline.hidden
  for(const t of ['outline','chat'])button(t).classList.toggle('on',t===name)
  sideScroll.scrollTop=turns.hidden?0:sideScroll.scrollHeight
 }
 function showOutline(){
  const preferred={abstract:'摘要',intro:'引言',method:'方法'}
  const secondary={related:'相关工作',future:'未来工作',limitations:'局限',experiments:'实验',conclusion:'结论'}
  const links=main=>sections.map(({kind,title,page:n},i)=>{
   const first=Object.hasOwn(preferred,kind)
   if(first!==main)return ''
   const tag=(first?preferred:secondary)[kind]
   return '<button data-part="'+i+'" class="'+(first?'focusPart':'')+'">'+(tag?'<b>'+esc(tag)+'</b>':'')+'<span>'+esc(title)+'</span><small>'+n+'</small></button>'
  }).join('')
  const first=links(true),others=links(false)
  outline.innerHTML='<div class="paperGuide"><h3>带着问题读</h3><p>点一个问题，让 AI 从原文找依据。</p>'+
   ['这项研究的背景和动机是什么？','作者想解决什么问题？','方法怎么做，和已有方法有什么不同？'].map(q=>'<button data-prompt="'+q+'">'+q+icon('arrow-up-right')+'</button>').join('')+'</div>'+
   (first?'<h3>先读这几节</h3>'+first:'')+
   (others?'<h3>'+(first?'按需选读':'原文章节')+'</h3>'+others:'')+
   (!sections.length?'<p class="muted">没有识别到可靠的章节标题，可用顶部页码跳转。</p>':'')
  icons()
 }
 function showHistory(){
  turns.innerHTML=history.length?'<div class="bar"><small>本机保留最近 20 轮</small>'+tool('forget','trash-2','清空')+'</div>'+history.map((turn,i)=>
    '<div class="turn">'+(turn.selection?'<blockquote>'+esc(turn.selection)+'</blockquote>':'')+
    '<b>'+esc(turn.question)+'</b><p>'+esc(turn.answer)+'</p><div class="row">'+
    (turn.evidence||[]).map((ev,j)=>'<button data-turn="'+i+'" data-source="'+j+'" title="'+esc(ev.quote)+'">'+icon('file-text')+'第 '+ev.page+' 页'+(turn.evidence.filter(r=>r.page===ev.page).length>1?' · '+(turn.evidence.slice(0,j).filter(r=>r.page===ev.page).length+1):'')+(ev.selection?' · 选区':'')+'</button>').join('')+
    '</div></div>').join(''):'<p class="muted">问整篇论文，或在左侧点选单词、划选句子。回答下方的页码可以带你回到原文。</p>'
  icons()
  if(currentTab==='chat')sideScroll.scrollTop=sideScroll.scrollHeight
 }
 let picked=null,controller=null,revision=0
 const host=selection.querySelector('.studyCardHost')
 const pane=selection.querySelector('.paperToolPane'),floatingForm=pane.querySelector('.quoteAsk')
 const manualForm=pane.querySelector('.manualText'),manualText=manualForm.querySelector('textarea')
 const floatingQuery=floatingForm.querySelector('textarea'),output=floatingForm.querySelector('.reply')
 function unmount(){
  ++revision
  controller?.destroy()
  controller=null
  host.replaceChildren()
  manualText.value=''
  floatingQuery.value=''
  floatingForm.querySelector('button').disabled=false
  output.replaceChildren()
 }
 function clearQuote(keepDouble=false){
  if(!keepDouble)lastHit=-1
  selection.hidden=true
  unmount()
  picked=null
  for(const hit of canvas.querySelectorAll('.marked'))hit.classList.remove('marked')
 }
 function closeSelection(){
  clearQuote()
  canvas.focus({preventScroll:true})
 }
 book.dismiss=closeSelection
 // The page and the word boxes scale together. Measure only visible anchors.
 function place(){
  if(selection.hidden||!book.isConnected)return
  const view=viewport.getBoundingClientRect()
  const narrow=view.width<520||view.height<360
  const bounds={left:view.left+8,right:(narrow?innerWidth:view.right)-8,top:view.top+6,bottom:(narrow?innerHeight:view.bottom)-8}
  const anchor=picked?.anchor
  const rects=anchor?anchor.map(el=>el.getBoundingClientRect()).filter(r=>r.bottom>=view.top&&r.top<=view.bottom&&r.right>=view.left&&r.left<=view.right):[]
  if(anchor&&!rects.length){clearQuote();return}
  let top=rects.length?Math.min(...rects.map(r=>r.top)):view.top+12
  let bottom=rects.length?Math.max(...rects.map(r=>r.bottom)):top
  // Keep the surrounding sentence readable when the word is near a line break.
  if(picked?.whole){
   const maxGap=Math.min(78,view.height*.14)
   for(const span of picked.whole.anchor){
    const r=span.getBoundingClientRect()
    if(r.top<top&&rects[0].top-r.top<=maxGap)top=r.top
    if(r.bottom>bottom&&r.bottom-rects.at(-1).bottom<=maxGap)bottom=r.bottom
   }
  }
  const left=rects.length?Math.min(...rects.map(r=>r.left)):view.left+20
  const right=rects.length?Math.max(...rects.map(r=>r.right)):left
  const center=(left+right)/2
  const width=Math.min(bounds.right-bounds.left,host.hidden?436:picked?.word?396:664)
  selection.style.width=width+'px'
  const above=top-bounds.top-13,below=bounds.bottom-bottom-13
  const max=bounds.bottom-bounds.top
  const scroller=host.hidden?pane:host
  const h=Math.min(max,scroller.scrollHeight+2)
  let x=center-width/2,y,room,edge
  if(h>Math.max(above,below)&&Math.max(above,below)<265&&(right+12+width<=bounds.right||left-12-width>=bounds.left)){
   x=right+12+width<=bounds.right?right+12:left-12-width
   y=top-20;room=max
  }else{
   const down=h<=below||below>=above
   room=Math.min(max,Math.max(160,down?below:above))
   y=down?bottom+13:top-13-Math.min(room,h)
   edge=down?'below':'above'
  }
  x=Math.max(bounds.left,Math.min(bounds.right-width,x))
  selection.dataset.edge=anchor&&edge?edge:''
  selection.style.setProperty('--pdf-arrow',Math.max(22,Math.min(width-22,center-x))+'px')
  scroller.style.maxHeight=Math.max(1,room-2)+'px'
  selection.style.left=x+'px'
  selection.style.top=Math.max(bounds.top,Math.min(bounds.bottom-Math.min(room,h),y))+'px'
 }
 const placement=new ResizeObserver(place)
 placement.observe(viewport);placement.observe(selection)
 viewport.addEventListener('scroll',place,{passive:true})
 book.onpointerdown=e=>{
  if(!selection.hidden&&!selection.contains(e.target)&&!e.target.closest('[data-tool=plus],[data-tool=minus],[data-tool=fit]'))clearQuote(e.target.hasAttribute('data-w'))
 }
 function panel(mode){
  selection.hidden=false
  host.hidden=!!mode;pane.hidden=!mode
  manualForm.hidden=mode!=='manual';floatingForm.hidden=mode!=='ask'
  pane.querySelector('.popupLabel').textContent=mode==='manual'?'手动输入':'问 AI'
  button('returnSelection').hidden=!picked
  if(mode)pane.scrollTop=0
  place()
 }
 manualForm.onsubmit=e=>{
  e.preventDefault()
  const text=manualText.value.trim()
  if(!text)return manualText.focus()
  const word=isWord(text)
  showSelection({text:word?cleanWord(text):text,word,context:text})
 }
 function showSelection(choice,autoAnalyze=false){
  unmount()
  picked=choice
  if(choice.anchor){
   for(const hit of canvas.querySelectorAll('.marked'))hit.classList.remove('marked')
   for(const hit of choice.anchor)hit.classList.add('marked')
  }
  panel()
  if(picked!==choice)return
  const {text,word,context,whole,back,occurrence}=choice
  const n=page
  controller=StudyCards.mount(host,{
   kind:word?'word':'sentence',id,page:n,raw:word?text:'',text:word?context:text,occurrence:occurrence||1,
   locator:{unit:'paper',from:choice.anchor?.[0]?.dataset.w,to:choice.anchor?.at(-1)?.dataset.w,quote:text,ocr:isOCR},
   onClose:closeSelection,onAsk:openQuery,onResize:place,autoAnalyze,
   onSentence:whole?()=>showSelection({...whole,back:choice},true):undefined,
   onBack:back?()=>showSelection(back):undefined,
   analyze:(mode,cacheOnly,upgrade)=>paperAPI(mode,{id,page:n,selection:text,cache_only:!!cacheOnly,upgrade})
  })
  place()
 }
 function openQuery(){
  floatingForm.querySelector('blockquote').textContent=picked.text
  floatingQuery.placeholder=picked.word?'这个词在这里是什么意思？':'针对选中内容提问…'
  panel('ask')
  floatingQuery.focus({preventScroll:true})
 }
 floatingForm.onsubmit=async e=>{
  e.preventDefault()
  const q=floatingQuery.value.trim(),choice=picked,seq=revision
  if(!q||!choice)return
  const send=floatingForm.querySelector('button')
  send.disabled=true
  output.textContent='正在核对原文…'
  try{
   const reply=await paperAPI('ask',{id,page,question:q,selection:choice.text,context:choice.context})
   if(!book.isConnected)return
   history.push(reply);if(history.length>20)history.shift()
   showHistory()
   if(seq!==revision)return
   if(floatingQuery.value.trim()===q)floatingQuery.value=''
   output.innerHTML='<div class="turn"><b>'+esc(q)+'</b><p>'+esc(reply.answer)+'</p><div class="row">'+
    (reply.evidence||[]).map((ev,j)=>'<button type="button" class="soft" data-cite="'+j+'" title="'+esc(ev.quote)+'">第 '+ev.page+' 页</button>').join('')+'</div></div>'
   for(const b of output.querySelectorAll('[data-cite]'))b.onclick=()=>{const ev=reply.evidence[b.dataset.cite];goto(ev.page,{ev})}
  }catch(e){if(seq===revision)output.textContent=e.message}
  finally{if(seq===revision){send.disabled=false;place()}}
 }
 floatingQuery.onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();if(!floatingForm.querySelector('button').disabled)floatingForm.requestSubmit()}}
 function mark(lo,hi){
  for(const hit of canvas.querySelectorAll('.marked'))hit.classList.remove('marked')
  for(let i=lo;i<=hi;i++)words[i].node.classList.add('marked')
 }
 function joined(a,b){
  let t=words[a].text
  for(let i=a+1;i<=b;i++){
   const w=words[i]
   if(w.join)t=t.slice(0,-1)
   else if(!w.tight)t+=' '
   t+=w.text
  }
  return t
 }
 const cleanWord=t=>t.trim().replace(/^[^a-zA-Z]+|[^a-zA-Z]+$/g,'')
 const isWord=t=>/^[a-zA-Z][a-zA-Z'’-]{0,69}$/.test(cleanWord(t))
 function select(a,b,whole=false){
  if(!words[a]||!words[b])return
  let lo=Math.min(a,b),hi=Math.max(a,b)
  if(words[lo].join)lo--
  if(words[hi+1]?.join)hi++
  const end=t=>/[.?!]["”’)\]]*$/.test(t)&&!/^([A-Z]|e\.g|i\.e|vs|Dr|al|Eq|Fig|No)\.$/i.test(t)
  let start=lo,last=hi
  while(start>0&&words[start-1].block===words[lo].block&&!end(words[start-1].text))start--
  while(last+1<words.length&&words[last+1].block===words[hi].block&&!end(words[last].text))last++
  const full=joined(start,last)
  const sentence=full.length<=1800?full:''
  const ctxStart=sentence?start:Math.max(lo-16,start)
  const context=sentence||joined(ctxStart,Math.min(hi+16,last)).slice(0,1800)
  const nodes=(from,to)=>words.slice(from,to+1).map(w=>w.node)
  const text=joined(lo,hi)
  const word=isWord(text)
  const choice={text:word?cleanWord(text):text,context,word,anchor:nodes(lo,hi)}
  if(word&&lo>ctxStart){
   const before=joined(ctxStart,lo-1).match(/[a-z]+(?:['’-][a-z]+)*/ig)||[]
   choice.occurrence=1+before.filter(w=>w.toLowerCase()===choice.text.toLowerCase()).length
  }
  if(sentence&&word&&sentence!==choice.text){
   choice.whole={text:sentence,context:sentence,anchor:nodes(start,last)}
  }
  status.textContent=text.length>2400?'选区较长，请缩短到 2400 个字符以内。':''
  if(whole&&choice.whole)showSelection({...choice.whole,back:choice})
  else showSelection(choice)
 }
 function highlightEvidence(ev){
  const norm=t=>t.normalize('NFKC').toLowerCase().replace(/[\s\u00ad‐‑-]/g,'')
  const target=norm(ev.quote)
  if(ev.from!=null&&words[ev.from]&&words[ev.to]&&norm(joined(+ev.from,+ev.to))===target){
   mark(+ev.from,+ev.to)
   words[ev.from].node.scrollIntoView({block:'center',inline:'nearest'})
   return
  }
  let text='',indices=[]
  for(const [i,w] of words.entries()){
   const t=norm(w.text)
   text+=t
   for(let j=0;j<t.length;j++)indices.push(i)
  }
  const at=text.indexOf(target)
  if(at<0||!target||text.indexOf(target,at+1)>=0){status.textContent='已回到引用页，未精确定位。原文片段为 “'+ev.quote+'”';return}
  mark(indices[at],indices[at+target.length-1])
  words[indices[at]].node.scrollIntoView({block:'center',inline:'nearest'})
 }
 function paint(data){
  const layer=document.createElement('div')
  layer.className='pdfWords'
  for(const [block,part] of data.blocks.entries()){
   for(const line of part.lines){
    for(const [i,w] of line.words.entries()){
     const [x,y,r,b]=w.box
     const node=document.createElement('span')
     node.dataset.w=words.length
     node.style.cssText='left:'+x*100/data.width+'%;top:'+y*100/data.height+'%;width:'+(r-x)*100/data.width+'%;height:'+(b-y)*100/data.height+'%'
     const prev=words.at(-1)
     const join=i===0&&prev?.block===block&&/[A-Za-z][-‐\u00ad]$/.test(prev.text)&&/^[a-z]/.test(w.text)
     words.push({...w,block,node,join})
     node.textContent=w.text
     layer.append(node)
    }
   }
  }
  canvas.append(layer)
 }
 function locateHeading(part){
  const {x=0,y=0,title}=part
  const normalize=t=>t.normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]/gu,'')
  const target=normalize(title.replace(/^(?:[0-9]+|[IVX]+)[.)]?\s+/,''))
  const W=canvas.clientWidth,H=canvas.clientHeight
  let best=null
  for(const [i,w] of words.entries()){
   const dist=Math.abs(w.node.offsetTop/H-y)+(x?Math.abs(w.node.offsetLeft/W-x)*.15:0)
   if((y&&dist>.06)||!target.startsWith(normalize(w.text)))continue
   let t=''
   for(let j=i;j<Math.min(words.length,i+30);j++){
    t+=normalize(words[j].text)
    if(!target.startsWith(t))break
    if(t===target){
     if(!best||dist<best.dist)best={i,j,dist}
     break
    }
   }
  }
  const start=best&&words[best.i].node
  viewport.scrollTop=Math.max(0,(start?start.offsetTop:H*y)-48)
  viewport.scrollLeft=Math.max(0,(start?start.offsetLeft:W*x)-68)
  if(best){
   for(let k=best.i;k<=best.j;k++)words[k].node.classList.add('paperHeading')
  }
  for(const b of outline.querySelectorAll('[data-part]')){
   b.classList.toggle('atPart',sections[Number(b.dataset.part)]===part)
  }
 }
 async function goto(n,{mode='auto',part=null,ev=null}={}){
  if(!Number.isInteger(n)||n<1||n>info.pages){pageInput.value=page;return}
  const seq=++loadSeq
  const priorScroll=n===page&&mode!=='auto'?viewport.scrollTop:0
  clearQuote();words=[];drag=null;page=n;pageInput.value=n
  button('next').disabled=n===info.pages
  button('prev').disabled=n===1
  button('ocr').disabled=true
  status.textContent=''
  tip.textContent=mode==='ocr'?'正在本机识别本页英文…':'正在定位文字，扫描页会自动识别…'
  const img=new Image()
  img.draggable=false;img.alt='PDF 第 '+n+' 页'
  img.src='/paper-page/'+id+'/'+n
  canvas.replaceChildren(img)
  try{
   const [data]=await Promise.all([paperAPI('page',{id,page:n,mode}),img.decode()])
   if(seq!==loadSeq||!book.isConnected)return
   lastHit=-1;paint(data)
   isOCR=!!data.ocr
   button('ocr').innerHTML=icon('scan-text')+(isOCR?'恢复原文字层':'识别文字')
   button('ocr').title=isOCR?'清除本页 OCR，恢复 PDF 自带文字':'英文 OCR · 文字缺失或选词错位时使用'
   icons()
   tip.textContent=data.notice||(isOCR?'本页使用英文 OCR，请核对选区。':'点词查义，双击选整句，也可以拖动划选。')
   viewport.scrollTop=priorScroll
   if(part)locateHeading(part)
   else for(const b of outline.querySelectorAll('.atPart'))b.classList.remove('atPart')
   if(ev)highlightEvidence(ev)
  }catch(e){
   if(seq===loadSeq)tip.textContent=e.message||'暂时无法读取这一页。'
  }finally{if(seq===loadSeq)button('ocr').disabled=false}
 }
 function resize(z){
  const center=(viewport.scrollTop+viewport.clientHeight/2)/canvas.offsetHeight
  zoom=Math.max(.65,Math.min(2.6,z))
  canvas.style.width=zoom*100+'%'
  viewport.scrollTop=canvas.offsetHeight*center-viewport.clientHeight/2
  button('fit').textContent=zoom===1?'适宽':Math.round(zoom*100)+'%'
 }
 canvas.tabIndex=0
 canvas.setAttribute('aria-label','论文原页，可用左右键翻页')
 canvas.oncopy=e=>{
  if(picked?.text){e.preventDefault();e.clipboardData.setData('text/plain',picked.text)}
 }
 canvas.onpointerdown=e=>{
  if(e.button!==0||!e.target.hasAttribute('data-w'))return
  e.preventDefault();canvas.focus({preventScroll:true})
  const i=Number(e.target.dataset.w)
  drag={a:i,b:i}
  canvas.setPointerCapture(e.pointerId)
  mark(i,i)
 }
 canvas.onpointermove=e=>{
  if(!drag)return
  const {top,bottom}=viewport.getBoundingClientRect()
  if(e.clientY<top+24)viewport.scrollTop-=18
  if(e.clientY>bottom-24)viewport.scrollTop+=18
  const target=document.elementFromPoint(e.clientX,e.clientY)
  if(!target?.hasAttribute('data-w'))return
  const i=Number(target.dataset.w)
  if(i===drag.b)return
  drag.b=i;mark(Math.min(i,drag.a),Math.max(i,drag.a))
 }
 let lastHit=-1,lastTime=0
 canvas.onpointerup=e=>{
  if(!drag){clearQuote();return}
  const {a,b}=drag;drag=null
  const double=a===b&&lastHit===a&&e.timeStamp-lastTime<420
  select(a,b,double)
  lastHit=double?-1:b;lastTime=e.timeStamp
 }
 canvas.onpointercancel=()=>{drag=null;clearQuote()}
 async function ask(q,guide=false){
  if(form.querySelector('button').disabled)return
  if(!q.trim()){question.focus();return}
  if(guide)clearQuote()
  const params={id,page,question:q}
  tab('chat')
  form.querySelector('button').disabled=true
  const pending=document.createElement('p')
  pending.textContent='正在查找相关段落，核对原文出处…'
  if(!history.length)turns.replaceChildren()
  turns.append(pending)
  status.textContent=''
  sideScroll.scrollTop=sideScroll.scrollHeight
  try{
   const reply=await paperAPI('ask',params)
   if(!book.isConnected)return
   history.push(reply)
   if(history.length>20)history.shift()
   if(!guide&&question.value===q)question.value=''
   showHistory()
  }catch(e){pending.textContent=e.message}
  finally{form.querySelector('button').disabled=false}
 }
 form.onsubmit=e=>{e.preventDefault();ask(question.value)}
 question.onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();ask(question.value)}}
 pageInput.onchange=()=>goto(Number(pageInput.value))
 pageInput.onkeydown=e=>{if(e.key==='Enter')pageInput.blur()}
 book.onclick=e=>{
  const t=e.target.closest('button')
  if(!t)return
  if(host.contains(t))return
  const {part,turn,source,prompt,tool:act}=t.dataset
  if(part!==undefined){const p=sections[Number(part)];goto(p.page,{part:p});return}
  if(turn!==undefined){const ev=history[turn].evidence[source];goto(ev.page,{ev});return}
  if(prompt){ask(prompt,true);return}
  switch(act){
   case 'back':clearQuote();placement.disconnect();go('papers');break
   case 'outline':case 'chat':tab(act);break
   case 'prev':goto(page-1);break
   case 'quiz':window.openQuiz({id,title:info.title,kind:'论文',page});break
   case 'next':goto(page+1);break
   case 'minus':resize(zoom-.15);break
   case 'plus':resize(zoom+.15);break
   case 'fit':resize(1);break
   case 'ocr':goto(page,{mode:isOCR?'native':'ocr'});break
   case 'paste':clearQuote();panel('manual');manualText.focus({preventScroll:true});break
   case 'returnSelection':panel();break
   case 'clear':closeSelection();break
   case 'forget':modal('清空这篇论文的问答记录？','<small>保留论文、阅读进度和生词。</small>','清空',async()=>{
    await paperAPI('clear',{id});history.length=0;showHistory()
   });break
  }
 }
 book.onkeydown=e=>{
  if(selection.contains(e.target)||e.target.matches('textarea,input')||e.altKey||e.ctrlKey||e.metaKey)return
  if(e.key==='ArrowRight')goto(page+1)
  if(e.key==='ArrowLeft')goto(page-1)
 }
 showHistory();tab('outline')
 await goto(page,{mode:origin?.locator?.ocr?'ocr':'auto',ev:origin?.text&&origin.page?{quote:origin.text,...origin.locator}:null})
 try{
  sections=(await paperAPI('outline',{id})).items
  if(book.isConnected)showOutline()
 }catch(e){if(book.isConnected)showOutline()}
}
document.addEventListener('keydown',e=>{
 if(e.key==='Escape'&&!e.defaultPrevented&&!e.isComposing&&$('#pdfSelection:not([hidden])')){
  e.preventDefault()
  $('#paperReader').dismiss()
 }
})
