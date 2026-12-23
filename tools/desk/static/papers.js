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
  '<strong title="'+esc(info.title)+'">'+esc(info.title)+'</strong><div class="pages">'+
  '<input aria-label="页码" title="输入页码，按回车跳转" inputmode="numeric"> / '+info.pages+'</div>'+
  tool('minus','minus','','缩小')+tool('fit','','适宽')+tool('plus','plus','','放大')+
  tool('quiz','list-checks','阅读理解')+'</div>'+
  '<div class="paperDesk"><div class="pdfViewport" tabindex="0" aria-label="论文正文，上下滚动连续阅读"><div class="pdfCanvas"></div></div>'+
  '<section class="paperSide"><div class="paperTabs">'+tool('outline','list-tree','阅读路线')+tool('chat','messages-square','论文问答')+'</div>'+
  '<div class="paperScroll"><div id="paperOutline">正在识别章节…</div><div id="paperTurns" hidden></div></div>'+
  '<div id="paperCompose">'+
  '<div class="pdfTip"><span></span>'+tool('paste','','选词有误？','手动输入或识别本页英文')+'</div><form><textarea maxlength="600" aria-label="论文问题" placeholder="针对这篇论文提问…" rows="2"></textarea>'+
  '<div class="row"><small>点击发送后，AI 会读取相关片段</small><button class="primary" type="submit">'+icon('arrow-up')+'提问</button></div></form>'+
  '<small class="paperError" role="status"></small></div></section></div>'+
  '<aside id="pdfSelection" class="paperPopup" role="dialog" aria-label="选区工具" hidden>'+
  '<div class="studyCardHost"></div>'+
  '<div class="paperToolPane" hidden><div class="row">'+tool('returnSelection','arrow-left','','返回卡片')+
  '<strong class="popupLabel"></strong><div class="space"></div>'+tool('clear','x','','关闭')+'</div>'+
  '<form class="manualText" hidden><textarea rows="3" maxlength="2400" aria-label="手动输入原文" placeholder="输入或粘贴英文单词、句子" required></textarea>'+
  '<div class="row"><small>仅用于本次学习，不会修改 PDF</small><div class="space"></div><button type="submit" class="primary">确认</button></div>'+
  '<div class="pdfOcr"><small>文字选不中或位置不对时，可在本机识别本页英文。</small>'+tool('ocr','scan-text','识别本页')+'</div></form>'+
  '<form class="quoteAsk" hidden><blockquote></blockquote>'+
  '<section class="formulaCard" hidden><div class="formulaPreview"></div>'+
  '<div class="formulaDefinition" hidden></div>'+
  '<details><summary>核对 LaTeX</summary><textarea aria-label="公式转写" maxlength="2400" spellcheck="false" rows="3"></textarea>'+
  '<small>修改只用于本次复制和提问</small></details></section>'+
  '<div class="reply" aria-live="polite"></div>'+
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
 let page=origin?.page||info.page,zoom=1,sections=[],currentTab='outline',loadSeq=0,drag=null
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
 function mathRun(src){
  try{
   return katex.renderToString(src,{output:'mathml',trust:false,throwOnError:true,maxExpand:150,maxSize:4,strict:'error'})
  }catch{return esc(src)}
 }
 function mathProse(text){
  // Render only delimited math. Escape prose and tolerate old plain-text subscripts.
  return text.split(/\$([^$\n]+)\$/g).map((s,i)=>i%2?mathRun(s):formulaText(s)).join('')
 }
 function answerHtml(turn){
  if(!turn.formula)return '<p>'+esc(turn.answer)+'</p>'
  const table=turn.table?'<div class="mathTable"><table>'+turn.table.map((row,i)=>{
   const tag=i?'td':'th'
   return '<tr>'+row.map(t=>'<'+tag+'>'+mathProse(t)+'</'+tag+'>').join('')+'</tr>'
  }).join('')+'</table></div>':''
  return '<div class="mathLesson"><p>'+mathProse(turn.answer)+'</p>'+
   (turn.example?.length?'<section><strong>举个例子</strong>'+turn.example.map((t,i)=>'<p>'+mathProse(t)+'</p>'+(i?'':table)).join('')+'</section>':'')+
   (turn.symbols?'<p><strong>对照符号</strong> '+mathProse(turn.symbols)+'</p>':'')+'</div>'
 }
 function showHistory(){
  turns.innerHTML=history.length?'<div class="bar"><small>本机保留最近 20 轮</small>'+tool('forget','trash-2','清空')+'</div>'+history.map((turn,i)=>
    '<div class="turn">'+(turn.selection?'<blockquote>'+(turn.formula?mathRun(turn.selection):esc(turn.selection))+'</blockquote>':'')+
    '<b>'+esc(turn.question)+'</b>'+answerHtml(turn)+'<div class="row">'+
    (turn.evidence||[]).map((ev,j)=>'<button data-turn="'+i+'" data-source="'+j+'" title="'+esc(ev.quote)+'">'+icon('file-text')+'第 '+ev.page+' 页'+(turn.evidence.filter(r=>r.page===ev.page).length>1?' · '+(turn.evidence.slice(0,j).filter(r=>r.page===ev.page).length+1):'')+(ev.selection?' · 选区':'')+'</button>').join('')+
    '</div></div>').join(''):'<p class="muted">问整篇论文，或在左侧点选单词、划选句子。回答下方的页码可以带你回到原文。</p>'
  icons()
  if(currentTab==='chat')sideScroll.scrollTop=sideScroll.scrollHeight
 }
 let picked=null,controller=null,revision=0
 const host=selection.querySelector('.studyCardHost')
 const pane=selection.querySelector('.paperToolPane'),floatingForm=pane.querySelector('.quoteAsk')
 const manualForm=pane.querySelector('.manualText'),manualText=manualForm.querySelector('textarea')
 const floatingQuery=floatingForm.querySelector(':scope > textarea'),output=floatingForm.querySelector('.reply')
 const send=floatingForm.querySelector('[type=submit]'),quote=floatingForm.querySelector('blockquote')
 const mathCard=find('.formulaCard'),tex=mathCard.querySelector('textarea'),details=mathCard.querySelector('details')
 const copyMath=document.createElement('button')
 copyMath.type='button'
 copyMath.className='soft copyMath'
 copyMath.hidden=true
 pane.querySelector('.row').insertBefore(copyMath,button('clear'))
 copyMath.onclick=async()=>{
  const choice=picked
  try{
   await navigator.clipboard.writeText(tex.value.trim())
   if(choice===picked)copyMath.textContent='已复制'
  }catch{
   if(choice!==picked)return
   details.open=true;tex.focus();tex.select()
   copyMath.textContent='按 Ctrl+C 复制'
  }
 }
 tex.oninput=()=>{
  if(!picked?.formula)return
  picked.text=tex.value.trim()
  copyMath.textContent='复制 LaTeX'
  copyMath.disabled=!picked.text
 }
 function unmount(){
  ++revision
  controller?.destroy()
  controller=null
  host.replaceChildren()
  manualText.value=''
  floatingQuery.value=''
  mathCard.hidden=copyMath.hidden=true
  quote.hidden=details.open=false
  floatingQuery.required=true
  floatingQuery.rows=2
  send.disabled=false
  send.textContent='提问'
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
  viewport.focus({preventScroll:true})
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
  const width=Math.min(bounds.right-bounds.left,picked?.formula?.display?650:host.hidden?436:picked?.word?396:664)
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
 book.onpointerdown=e=>{
  if(selection.hidden)++revision // invalidate a selection still waiting for adjacent text
  if(!selection.hidden&&!selection.contains(e.target)&&!e.target.closest('[data-tool=plus],[data-tool=minus],[data-tool=fit]'))clearQuote(e.target.hasAttribute('data-w'))
 }
 function panel(mode){
  selection.hidden=false
  host.hidden=!!mode;pane.hidden=!mode
  manualForm.hidden=mode!=='manual';floatingForm.hidden=mode!=='ask'
  pane.querySelector('.popupLabel').textContent=mode==='manual'?'手动输入 · 第 '+page+' 页':
   picked?.formula?'公式 · 第 '+picked.sheet.n+' 页':'问 AI'
  button('returnSelection').hidden=!picked||!!picked.formula
  if(mode)pane.scrollTop=0
  place()
 }
 manualForm.onsubmit=e=>{
  e.preventDefault()
  const text=manualText.value.trim()
  if(!text)return manualText.focus()
  const word=isWord(text)
  showSelection({sheet:sheets[+manualForm.dataset.page-1],text:word?cleanWord(text):text,word,context:text})
 }
 function showSelection(choice,autoAnalyze=false){
  unmount()
  choice.sheet??=sheets[page-1]
  picked=choice
  if(choice.anchor){
   for(const hit of canvas.querySelectorAll('.marked'))hit.classList.remove('marked')
   for(const hit of choice.anchor)hit.classList.add('marked')
   if(choice.endSheet&&!choice.word)revealSentence(choice)
  }
  panel()
  if(picked!==choice)return
  const {text,word,context,whole,back,occurrence}=choice
  const n=choice.sheet.n
  controller=StudyCards.mount(host,{
   kind:word?'word':'sentence',id,page:n,raw:word?text:'',text:word?context:text,occurrence:occurrence||1,
   formatText:choice.anchor?.some(node=>node.hasAttribute('data-formula'))?formulaText:undefined,
   locator:{unit:'paper',from:choice.anchor?.[0]?.dataset.w,to:choice.anchor?.at(-1)?.dataset.w,
    endPage:choice.endSheet?.n,bridge:choice.bridge,quote:text,ocr:!!choice.sheet.ocr},
   onClose:closeSelection,onAsk:openQuery,onResize:place,autoAnalyze,
   onSentence:whole?()=>showSelection({...whole,back:choice},true):undefined,
   onBack:back?()=>showSelection(back):undefined,
   analyze:(mode,cacheOnly,upgrade)=>paperAPI(mode,{id,page:n,selection:text,cache_only:!!cacheOnly,upgrade})
  })
  place()
 }
 // Show the actual typeset glyphs. A linear transcription can't reproduce
 // every fraction, matrix or stacked limit, and must never replace the source.
 function previewFormula({sheet,formula}){
  const [x,y,r,b]=formula.box,preview=find('.formulaPreview'),img=new Image()
  img.alt='PDF 原式'
  img.style.width=Math.round((r-x+2)*(formula.display?2.4:3))+'px'
  img.style.aspectRatio=(r-x+2)+' / '+(b-y+2)
  img.onload=()=>{img.style.aspectRatio='auto';place()}
  img.onerror=()=>{if(img.isConnected)preview.textContent='未能放大原式，请对照论文核对转写。'}
  img.src='/paper-page/'+id+'/'+sheet.n+'?formula='+formula.from
  preview.replaceChildren(img)
 }
 function formulaText(text){
  // Escape the original text before inserting our own sub/sup tags.
  return esc(text).replace(/([_^])(?:\{([^{}]{1,24})\}|([a-z0-9α-ω]))/ig,(_,op,a,b)=>
   op==='_'?'<sub>'+(a||b)+'</sub>':'<sup>'+(a||b)+'</sup>')
 }
 async function showDefinition(choice){
  const box=find('.formulaDefinition')
  box.hidden=true
  const {sheet,formula}=choice
  if(!formula.display)return
  let source=sheet,i=formula.to+1
  if(i>sheet.tail&&sheets[sheet.n]){
   source=sheets[sheet.n]
   await loadText(source)
   i=source.head
  }
  if(picked!==choice||!source.words[i]||!/^(where|here|with|let|denote|in which)\b/i.test(joined(source.words,i,Math.min(i+1,source.words.length-1))))return
  const {last}=sentenceBounds(source.words,i)
  const text=joined(source.words,i,last)
  if(text.length>680)return
  box.innerHTML='<small>符号说明 · 第 '+source.n+' 页</small><div>'+formulaText(text)+'</div>'
  box.hidden=false
  place()
 }
 function showFormula(sheet,formula){
  unmount()
  const {words}=sheet,{from,to}=formula
  const {start,last}=sentenceBounds(words,from,to)
  const context=formula.display?joined(words,from,to):joined(words,Math.max(start,from-32),Math.min(last,to+32))
  picked={sheet,formula,context,text:formula.tex,anchor:words.slice(from,to+1).map(w=>w.node)}
  mark(words,from,to)
  quote.hidden=true
  mathCard.hidden=copyMath.hidden=false
  copyMath.disabled=false
  copyMath.textContent='复制 LaTeX'
  tex.value=formula.tex
  details.querySelector('summary').textContent=formula.uncertain?'转写可能不完整，点击核对 LaTeX':'核对 LaTeX'
  floatingQuery.required=false
  floatingQuery.rows=1
  floatingQuery.placeholder='想问哪个符号？也可以直接点「AI 讲解」'
  send.textContent='AI 讲解'
  previewFormula(picked)
  showDefinition(picked)
  panel('ask')
 }
 details.ontoggle=place
 function openQuery(){
  quote.textContent=picked.text
  floatingQuery.placeholder=picked.word?'这个词在这里是什么意思？':'针对选中内容提问…'
  panel('ask')
  floatingQuery.focus({preventScroll:true})
 }
 floatingForm.onsubmit=async e=>{
  e.preventDefault()
  const choice=picked,seq=revision
  const custom=floatingQuery.value.trim()
  const q=custom||(choice?.formula?'结合论文解释这条公式的作用和关键符号。':'')
  if(!q||!choice)return
  if(!choice.text){details.open=true;tex.focus();return}
  send.disabled=true
  output.textContent='正在核对原文…'
  try{
   const reply=await paperAPI('ask',{id,page:choice.sheet.n,question:q,selection:choice.text,context:choice.context,formula:!!choice.formula})
   if(!book.isConnected)return
   history.push(reply);if(history.length>20)history.shift()
   showHistory()
   if(seq!==revision)return
   if(floatingQuery.value.trim()===q)floatingQuery.value=''
   const refs=reply.evidence||[]
   output.innerHTML='<div class="turn">'+(custom?'<b>'+esc(q)+'</b>':'')+answerHtml(reply)+'<div class="row">'+
    refs.map((ev,j)=>'<button type="button" class="soft" data-cite="'+j+'" title="'+esc(ev.quote)+'">第 '+ev.page+' 页'+
     (refs.filter(r=>r.page===ev.page).length>1?' · '+refs.slice(0,j+1).filter(r=>r.page===ev.page).length:'')+'</button>').join('')+'</div></div>'
   for(const b of output.querySelectorAll('[data-cite]'))b.onclick=()=>{const ev=reply.evidence[b.dataset.cite];goto(ev.page,{ev})}
   if(choice.formula){
    place()
    if(pane.scrollHeight>pane.clientHeight)pane.scrollTop=output.offsetTop-12
   }
  }catch(e){if(seq===revision)output.textContent=e.message}
  finally{if(seq===revision){send.disabled=false;place()}}
 }
 floatingQuery.onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();if(!send.disabled)floatingForm.requestSubmit()}}
 function mark(words,lo,hi){
  for(const hit of canvas.querySelectorAll('.marked'))hit.classList.remove('marked')
  for(let i=lo;i<=hi;i++)words[i].node.classList.add('marked')
 }
 function joined(words,a,b){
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
 const end=t=>/[.?!]["”’)\]]*$/.test(t)&&!/^([A-Z]|e\.g|i\.e|vs|Dr|al|Eq|Fig|No)\.$/i.test(t)
 const splitWord=(a,b)=>/[a-zA-Z][-‐\u00ad]$/.test(a)&&/^[a-z]/.test(b)
 function sentenceBounds(words,lo,hi=lo){
  let start=lo,last=hi
  while(start>0&&words[start-1].block===words[lo].block&&!end(words[start-1].text))start--
  while(last+1<words.length&&words[last+1].block===words[hi].block&&!end(words[last].text))last++
  return {start,last}
 }
 function revealSentence(span){
  const view=viewport.getBoundingClientRect()
  const first=span.anchor[0].getBoundingClientRect(),last=span.anchor.at(-1).getBoundingClientRect()
  const height=last.bottom-first.top
  if(height>view.height-160)return
  const above=first.top-view.top,below=view.bottom-last.bottom
  if(above<12||below<12||Math.max(above,below)<230){
   // Keep both highlighted fragments in sight with room for the card on one side.
   const gap=Math.max(12,Math.min(48,view.height-height-230))
   viewport.scrollTop+=above<below?above-gap:gap-below
  }
 }
 function continuation(first,second){
  const a=first.words[first.tail],b=second.words[second.head]
  if(!a||!b||end(a.text)||!first.el.isConnected||!second.el.isConnected)return false
  if(a.formula?.display||b.formula?.display)return false
  const height=w=>w.box[3]-w.box[1]
  if(Math.abs(height(a)-height(b))>Math.max(height(a),height(b))*.24)return false
  // Do not bridge a title, table or footnote to the next paragraph.
  if(a.box[1]<first.height*.55||b.box[1]>second.height*.55)return false
  if(!/^[a-z(“"‘'\d]/.test(b.text)&&!/(?:[,;]|^(?:the|an?|of|to|by|in|and|for|with|that|on|from))$/i.test(a.text))return false
  const {start}=sentenceBounds(first.words,first.tail)
  const {last}=sentenceBounds(second.words,second.head)
  if(!end(second.words[last].text))return false
  const left=joined(first.words,start,first.tail)
  return /[a-z]{2}/i.test(left)&&!/[=:]$/.test(left)&&!/^(\d+[.)]?\s+)?(?:figure|table|appendix)\s+\d/i.test(left)
 }
 async function neighboringSentence(sheet,start,last){
  if(last===sheet.tail&&sheet.n<sheets.length&&!end(sheet.words[last].text)){
   const next=sheets[sheet.n]
   await loadText(next)
   if(continuation(sheet,next))return across(sheet,start,next,sentenceBounds(next.words,next.head).last,
    [sheet.tail,next.head])
  }
  if(start===sheet.head&&sheet.n>1){
   const prev=sheets[sheet.n-2]
   await loadText(prev)
   if(continuation(prev,sheet))return across(prev,sentenceBounds(prev.words,prev.tail).start,sheet,last,
    [prev.tail,sheet.head])
  }
  return null
 }
 async function select(sheet,a,b,whole=false){
  const {words}=sheet,seq=revision
  if(!words[a]||!words[b])return
  let lo=Math.min(a,b),hi=Math.max(a,b)
  if(words[lo].join)lo--
  if(words[hi+1]?.join)hi++
  const {start,last}=sentenceBounds(words,lo,hi)
  const nodes=(from,to)=>words.slice(from,to+1).map(w=>w.node)
  let text=joined(words,lo,hi)
  // A percentage or number has no dictionary entry. Use its sentence directly.
  if(a===b&&!isWord(text))whole=true
  // Manual drags keep their exact endpoints. Word lookup, double-click and
  // "看整句" share the same complete text, even if only one page is mounted.
  let span=null
  if((whole||isWord(text))&&(start===sheet.head||last===sheet.tail)){
   span=await neighboringSentence(sheet,start,last)
   if(seq!==revision||sheet.words!==words||!book.isConnected)return
  }
  const full=span?.text||joined(words,start,last)
  const sentence=full.length<=1800?full:''
  const ctxStart=sentence?start:Math.max(lo-16,start)
  const context=sentence||joined(words,ctxStart,Math.min(hi+16,last)).slice(0,1800)
  const range=span||{sheet,text:sentence,context:sentence,anchor:nodes(start,last)}
  let exact={sheet,anchor:nodes(lo,hi)}
  if(span&&lo===hi){
   const [leftEnd,rightStart]=span.bridge
   const left=span.sheet.words[leftEnd],right=span.endSheet.words[rightStart]
   if((words[lo]===left||words[lo]===right)&&splitWord(left.text,right.text)){
    text=left.text.slice(0,-1)+right.text
    exact={sheet:span.sheet,endSheet:span.endSheet,bridge:span.bridge,anchor:[left.node,right.node]}
   }
  }
  const word=isWord(text)
  const choice={...exact,text:word?cleanWord(text):text,context,word}
  if(word){
   let prefix=lo>ctxStart?joined(words,ctxStart,lo-1):''
   if(sentence&&span&&exact.sheet===span.endSheet){
    const [leftEnd]=span.bridge
    prefix=joined(span.sheet.words,+span.anchor[0].dataset.w,leftEnd)+' '+prefix
   }
   const before=prefix.match(/[a-z]+(?:['’-][a-z]+)*/ig)||[]
   choice.occurrence=1+before.filter(w=>w.toLowerCase()===choice.text.toLowerCase()).length
  }
  if(sentence&&word&&sentence!==choice.text){
   choice.whole=range
  }
  status.textContent=text.length>2400?'选区较长，请缩短到 2400 个字符以内。':''
  if(whole&&sentence)showSelection({...range,back:word?choice:undefined})
  else showSelection(choice)
 }
 // A selection may straddle one page break. Keep the indices local to each page.
 function across(first,a,second,b,bridge){
  if(first.n>second.n)return across(second,b,first,a)
  if(second.n!==first.n+1||!first.words[a]||!second.words[b])return null
  if(first.words[a].join)a--
  if(second.words[b+1]?.join)b++
  if(!bridge&&a<=first.tail&&b>=second.head&&continuation(first,second))bridge=[first.tail,second.head]
  const [leftEnd,rightStart]=bridge||[first.words.length-1,0]
  if(!first.words[leftEnd]||!second.words[rightStart]||leftEnd<a||rightStart>b)return null
  const left=first.words.slice(a,leftEnd+1),right=second.words.slice(rightStart,b+1)
  // Skip only an isolated page number in the outer margin, never numbers in prose.
  const folio=(w,s)=>/^\d{1,4}$/.test(w.text)&&
   (w.box[1]/s.height>.92||w.box[3]/s.height<.08)&&s.singletons.has(w.block)
  if(left.length>1&&folio(left.at(-1),first))left.pop()
  if(right.length>1&&folio(right[0],second))right.shift()
  const split=splitWord(left.at(-1).text,right[0].text)
  const start=joined(left,0,left.length-1)
  const text=(split?start.slice(0,-1):start+' ')+joined(right,0,right.length-1)
  return {sheet:first,endSheet:second,bridge,text,context:text,anchor:[...left,...right].map(w=>w.node)}
 }
 function highlightEvidence(sheet,ev){
  const {words}=sheet
  const norm=t=>t.normalize('NFKC').toLowerCase().replace(/[\s\u00ad‐‑-]/g,'')
  const target=norm(ev.quote)
  if(ev.selection&&target){
   const matches=sheet.formulas.filter(f=>norm(f.tex).includes(target))
   if(matches.length===1){
    const {from,to}=matches[0]
    mark(words,from,to)
    words[from].node.scrollIntoView({block:'center',inline:'nearest'})
    return
   }
  }
  if(ev.endPage===sheet.n+1&&sheets[sheet.n]){
   const span=across(sheet,+ev.from,sheets[sheet.n],+ev.to,Array.isArray(ev.bridge)?ev.bridge:null)
   if(span&&norm(span.text)===target){
    for(const node of span.anchor)node.classList.add('marked')
    span.anchor[0].scrollIntoView({block:'center',inline:'nearest'})
    revealSentence(span)
    return
   }
  }
  if(ev.from!=null&&words[ev.from]&&words[ev.to]&&norm(joined(words,+ev.from,+ev.to))===target){
   mark(words,+ev.from,+ev.to)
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
  mark(words,indices[at],indices[at+target.length-1])
  words[indices[at]].node.scrollIntoView({block:'center',inline:'nearest'})
 }
 function paint(sheet,data){
  const words=sheet.words=[]
  sheet.height=data.height
  sheet.formulas=data.formulas||[]
  sheet.singletons=new Set()
  const layer=document.createElement('div')
  layer.className='pdfWords'
  const runs=[]
  for(const [block,part] of data.blocks.entries()){
   const start=words.length
   const first=part.lines[0]?.words[0],prior=words.at(-1)
   if(!first)continue
   // Some extractors split off a short final line (e.g. "imple-" / "mented.").
   // Rejoin only close, aligned lines in the same paragraph.
   const run=runs.at(-1)
   const lineH=first.box[3]-first.box[1]
   const dy=prior?first.box[1]-prior.box[1]:0
   const wrap=run&&dy>.7*lineH&&dy<1.45*lineH&&
    Math.abs(first.box[0]-words[run.start].box[0])<1.6*lineH&&
    prior.box[2]-first.box[0]>10*lineH&&!end(prior.text)&&/^[a-z0-9]/.test(first.text)
   const group=wrap?prior.block:block
   for(const line of part.lines){
    for(const [i,w] of line.words.entries()){
     const [x,y,r,b]=w.box
     const node=document.createElement('span')
     node.dataset.w=words.length
     node.style.cssText='left:'+x*100/data.width+'%;top:'+y*100/data.height+'%;width:'+(r-x)*100/data.width+'%;height:'+(b-y)*100/data.height+'%'
     const prev=words.at(-1)
     const join=i===0&&prev?.block===group&&splitWord(prev.text,w.text)
     words.push({...w,block:group,node,join})
     node.textContent=w.text
     layer.append(node)
    }
   }
   if(wrap)run.last=words.length-1
   else runs.push({start,last:words.length-1,text:part.text||'',y:first.box[1]/data.height})
  }
  for(const f of sheet.formulas){
   for(const w of words.slice(f.from,f.to+1)){
    w.formula=f
    w.node.dataset.formula=f.display?'display':'inline'
    w.node.title='点击查看公式'
   }
   if(!f.display)continue
   // Leave the word spans on top for drag selection and cover the gaps.
   const [x,y,r,b]=f.box,hit=document.createElement('div')
   hit.className='pdfFormulaHit'
   hit.dataset.mathIndex=f.from
   hit.style.cssText='left:'+x*100/data.width+'%;top:'+y*100/data.height+'%;width:'+(r-x)*100/data.width+'%;height:'+(b-y)*100/data.height+'%'
   layer.prepend(hit)
  }
  for(const run of runs)if(run.start===run.last)sheet.singletons.add(words[run.start].block)
  const body=runs.filter(r=>{
   if(r.start===r.last&&/^\d{1,4}$/.test(r.text)&&(r.y<.08||r.y>.92))return false
   if(r.y>.78&&/^(?:[∗*†‡`]|https?:\/\/|correspondence:)/i.test(r.text))return false
   if(r.y<.065&&r.last-r.start<18&&!end(words[r.last].text))return false
   return true
  })
  // A figure at the top can sit between two halves of a sentence. Skip
  // the figure labels and caption, leaving their own text selectable.
  let head=0
  for(let i=0;i<body.length-1;i++){
   const r=body[i]
   if(r.y>.43)break
   if(/^(?:fig(?:ure)?\.?|table)\s+[A-Z]?\d+[.:]/i.test(r.text)&&
      !body.slice(0,i).some(p=>p.last-p.start>14&&/[a-z]{3,}[.?!]\s*$/i.test(p.text)))head=i+1
  }
  sheet.head=body[head]?.start
  sheet.tail=body.at(-1)?.last
  sheet.el.append(layer)
  markCollected(sheet.el)
 }
 function locateHeading({el,words},part){
  const {x=0,y=0,title}=part
  const normalize=t=>t.normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]/gu,'')
  const target=normalize(title.replace(/^(?:[0-9]+|[IVX]+)[.)]?\s+/,''))
  const W=el.clientWidth,H=el.clientHeight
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
  viewport.scrollTop=pageTop(el)+(start?start.offsetTop:H*y)-48
  viewport.scrollLeft=Math.max(0,(start?start.offsetLeft:W*x)-68)
  if(best){
   for(let k=best.i;k<=best.j;k++)words[k].node.classList.add('paperHeading')
  }
  for(const b of outline.querySelectorAll('[data-part]')){
   b.classList.toggle('atPart',sections[Number(b.dataset.part)]===part)
  }
 }
 // Size every page up front. Images and selectable text stay local to the viewport.
 const sheets=info.sizes.map(([w,h],i)=>{
  const el=document.createElement('div')
  el.className='pdfPage'
  el.dataset.page=i+1
  el.style.aspectRatio=w>0&&h>0?w+' / '+h:'1 / 1.414'
  canvas.append(el)
  return {n:i+1,el,words:[],version:0}
 })
 const resident=new Set()
 const pageTop=el=>el.getBoundingClientRect().top-viewport.getBoundingClientRect().top+viewport.scrollTop
 function pageAt(y){
  let low=0,high=sheets.length
  while(low+1<high){
   const mid=(low+high)>>1
   if(pageTop(sheets[mid].el)<=y)low=mid
   else high=mid
  }
  return sheets[low]
 }
 let saving=null,pendingPage=null
 function remember(n){
  pendingPage=n
  if(!saving)saving=(async()=>{
   while(pendingPage!==null){
    const next=pendingPage
    pendingPage=null
    try{await paperAPI('position',{id,page:next})}
    catch{if(book.isConnected)status.textContent='阅读进度未保存。'}
   }
   saving=null
  })()
 }
 function showTip(sheet){
  if(sheet.n!==page)return
  tip.textContent=sheet.notice||(sheet.loading?'正在定位文字…':sheet.ocr?'本页为扫描识别结果，请核对选词。':
   sheet.formulas?.length?'点词查义，双击选句，点击公式看原式。':'点词查义，双击选整句，也可以拖动划选。')
  if(manualForm.hidden||selection.hidden||+manualForm.dataset.page===page){
   button('ocr').disabled=!!sheet.loading
   button('ocr').textContent=sheet.ocr?'恢复原文字层':'识别本页英文'
   button('ocr').title=sheet.ocr?'恢复 PDF 自带文字':'在本机识别本页英文'
  }
 }
 function setPage(n){
  if(n!==page||!pageInput.value){
   page=n
   remember(n)
   showTip(sheets[n-1])
  }
  if(document.activeElement!==pageInput)pageInput.value=n
 }
 function displayImage(sheet){
  if(resident.has(sheet))return
  resident.add(sheet)
  const img=new Image()
  img.draggable=false
  img.alt='PDF 第 '+sheet.n+' 页'
  img.onerror=()=>{
   if(!img.isConnected)return
   const retry=document.createElement('button')
   retry.textContent='第 '+sheet.n+' 页加载失败，点击重试'
   retry.onclick=()=>{retry.replaceWith(img);img.src='/paper-page/'+id+'/'+sheet.n}
   img.replaceWith(retry)
  }
  img.src='/paper-page/'+id+'/'+sheet.n
  sheet.el.append(img)
 }
 function release(sheet){
  ++sheet.version
  sheet.el.querySelector('img')?.removeAttribute('src')
  sheet.el.replaceChildren()
  sheet.words=[]
  sheet.formulas=[]
  sheet.job=null
  sheet.notice=''
  sheet.ocr=false
  resident.delete(sheet)
 }
 function loadText(sheet,mode='auto'){
  displayImage(sheet)
  if(mode==='auto'&&sheet.job)return sheet.job
  const version=++sheet.version
  sheet.el.querySelector('.pdfWords')?.remove()
  sheet.words=[]
  sheet.loading=true
  sheet.notice=mode==='ocr'?'正在本机识别本页英文…':''
  showTip(sheet)
  sheet.job=paperAPI('page',{id,page:sheet.n,mode,preview:true}).then(data=>{
   if(version!==sheet.version||!book.isConnected)return
   paint(sheet,data)
   sheet.ocr=!!data.ocr
   sheet.notice=data.notice||''
  }).catch(e=>{
   if(version===sheet.version)sheet.notice=e.message||'暂时无法读取本页文字。'
  }).finally(()=>{
   if(version===sheet.version){
    sheet.loading=false
    showTip(sheet)
   }
  })
  return sheet.job
 }
 let frame=0,nearbyTimer
 function updatePages(){
  frame=0
  if(!book.isConnected)return
  const top=viewport.scrollTop,height=viewport.clientHeight
  const start=pageAt(top),last=pageAt(top+height-1).n
  const first=start.n<last&&pageTop(start.el)+start.el.clientHeight<=top?start.n+1:start.n
  setPage(pageAt(top+height*.4).n)
  for(const sheet of resident){
   if((sheet.n<first-1||sheet.n>last+1)&&drag?.sheet!==sheet&&drag?.endSheet!==sheet&&
      picked?.sheet!==sheet&&picked?.endSheet!==sheet&&picked?.whole?.sheet!==sheet&&picked?.whole?.endSheet!==sheet)release(sheet)
  }
  for(let i=first-1;i<last;i++)loadText(sheets[i])
  clearTimeout(nearbyTimer)
  nearbyTimer=setTimeout(()=>{
   if(!book.isConnected)return
   if(first>1)displayImage(sheets[first-2])
   if(last<sheets.length)displayImage(sheets[last])
  },100)
 }
 viewport.addEventListener('scroll',()=>{
  place()
  if(!frame)frame=requestAnimationFrame(updatePages)
 },{passive:true})
 viewport.addEventListener('wheel',()=>{++loadSeq},{passive:true})
 async function goto(n,{mode='auto',part=null,ev=null}={}){
  if(!Number.isInteger(n)||n<1||n>info.pages){pageInput.value=page;return}
  const seq=++loadSeq,sheet=sheets[n-1]
  clearQuote();drag=null
  status.textContent=''
  for(const b of outline.querySelectorAll('.atPart'))b.classList.remove('atPart')
  for(const b of canvas.querySelectorAll('.paperHeading'))b.classList.remove('paperHeading')
  if(mode==='auto'||n!==page||ev){
   viewport.scrollTop=pageTop(sheet.el)-16
   viewport.scrollLeft=0
  }
  setPage(n)
  await loadText(sheet,mode)
  if(ev?.endPage===n+1&&sheets[n]&&seq===loadSeq)await loadText(sheets[n])
  if(seq!==loadSeq||!book.isConnected||!resident.has(sheet))return
  if(part)locateHeading(sheet,part)
  if(ev)highlightEvidence(sheet,ev)
 }
 function resize(z){
  const center=viewport.scrollTop+viewport.clientHeight/2
  const {el}=pageAt(center)
  const ratio=(center-pageTop(el))/el.clientHeight
  zoom=Math.max(.65,Math.min(2.6,z))
  const style=getComputedStyle(viewport)
  const width=viewport.clientWidth-parseFloat(style.paddingLeft)-parseFloat(style.paddingRight)
  canvas.style.width=width*zoom+'px'
  viewport.scrollTop=pageTop(el)+ratio*el.clientHeight-viewport.clientHeight/2
  button('fit').textContent=zoom===1?'适宽':Math.round(zoom*100)+'%'
  if(!frame)frame=requestAnimationFrame(updatePages)
 }
 const sizing=new ResizeObserver(()=>resize(zoom))
 sizing.observe(viewport)
 resize(zoom)
 viewport.oncopy=e=>{
  if(picked?.text){e.preventDefault();e.clipboardData.setData('text/plain',picked.text)}
 }
 canvas.onpointerdown=e=>{
  const index=e.target.dataset.w??e.target.dataset.mathIndex
  if(e.button!==0||index==null)return
  e.preventDefault();viewport.focus({preventScroll:true})
  const i=Number(index)
  const sheet=sheets[+e.target.closest('.pdfPage').dataset.page-1]
  drag={a:i,b:i,sheet,endSheet:sheet}
  canvas.setPointerCapture(e.pointerId)
  mark(sheet.words,i,i)
 }
 canvas.onpointermove=e=>{
  if(!drag)return
  const {top,bottom}=viewport.getBoundingClientRect()
  if(e.clientY<top+24)viewport.scrollTop-=18
  if(e.clientY>bottom-24)viewport.scrollTop+=18
  const target=document.elementFromPoint(e.clientX,e.clientY)
  if(!target?.hasAttribute('data-w')||!canvas.contains(target))return
  const sheet=sheets[+target.closest('.pdfPage').dataset.page-1]
  if(Math.abs(sheet.n-drag.sheet.n)>1)return
  const i=Number(target.dataset.w)
  if(i===drag.b&&drag.endSheet===sheet)return
  drag.b=i;drag.endSheet=sheet
  if(sheet===drag.sheet){
   mark(sheet.words,Math.min(i,drag.a),Math.max(i,drag.a))
  }else{
   const span=across(drag.sheet,drag.a,sheet,i)
   for(const hit of canvas.querySelectorAll('.marked'))hit.classList.remove('marked')
   for(const node of span.anchor)node.classList.add('marked')
  }
 }
 let lastHit=-1,lastTime=0
 canvas.onpointerup=e=>{
  if(!drag){clearQuote();return}
  const {a,b,sheet,endSheet}=drag;drag=null
  if(sheet!==endSheet){
   lastHit=-1
   const span=across(sheet,a,endSheet,b)
   if(span)showSelection(span)
   return
  }
  const double=a===b&&lastHit===sheet.words[a]&&e.timeStamp-lastTime<420
  const formula=sheet.words[a]?.formula
  if(formula&&formula===sheet.words[b]?.formula&&(formula.display||!double))showFormula(sheet,formula)
  else select(sheet,a,b,double)
  lastHit=double?-1:sheet.words[b];lastTime=e.timeStamp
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
 pageInput.onfocus=()=>pageInput.select()
 pageInput.onchange=()=>goto(Number(pageInput.value))
 pageInput.onkeydown=e=>{
  if(e.key==='Enter'){pageInput.blur();viewport.focus({preventScroll:true})}
  if(e.key==='Escape'){pageInput.value=page;pageInput.blur()}
 }
 book.onclick=async e=>{
  const t=e.target.closest('button')
  if(!t)return
  if(host.contains(t))return
  const {part,turn,source,prompt,tool:act}=t.dataset
  if(part!==undefined){const p=sections[Number(part)];goto(p.page,{part:p});return}
  if(turn!==undefined){const ev=history[turn].evidence[source];goto(ev.page,{ev});return}
  if(prompt){ask(prompt,true);return}
  switch(act){
   case 'back':
    clearQuote();placement.disconnect();sizing.disconnect()
    if(frame){cancelAnimationFrame(frame);updatePages()}
    clearTimeout(nearbyTimer)
    if(saving)await saving
    if(book.isConnected)go('papers')
    break
   case 'outline':case 'chat':tab(act);break
   case 'quiz':window.openQuiz({id,title:info.title,kind:'论文',page});break
   case 'minus':resize(zoom-.15);break
   case 'plus':resize(zoom+.15);break
   case 'fit':resize(1);break
   case 'ocr':{
    const sheet=sheets[+manualForm.dataset.page-1]
    goto(sheet.n,{mode:sheet.ocr?'native':'ocr'})
    break
   }
   case 'paste':
    clearQuote();manualForm.dataset.page=page;showTip(sheets[page-1])
    panel('manual');manualText.focus({preventScroll:true})
    break
   case 'returnSelection':panel();break
   case 'clear':closeSelection();break
   case 'forget':modal('清空这篇论文的问答记录？','<small>保留论文、阅读进度和生词。</small>','清空',async()=>{
    await paperAPI('clear',{id});history.length=0;showHistory()
   });break
  }
 }
 book.onkeydown=e=>{
  if(selection.contains(e.target)||e.target.matches('textarea,input')||e.altKey||e.ctrlKey||e.metaKey)return
  if(e.key==='PageDown'||e.key==='PageUp'){
   e.preventDefault()
   viewport.scrollBy(0,viewport.clientHeight*(e.key==='PageDown' ? .9 : -.9))
  }
 }
 showHistory();tab('outline')
 viewport.focus({preventScroll:true})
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
