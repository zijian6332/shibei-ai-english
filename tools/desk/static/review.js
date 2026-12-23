'use strict'
;(()=>{
const memory=(op,data={})=>api('memory',{op,...data,scope:'personal'})
const grammar=(op,data={})=>api('grammarReview',{op,...data,scope:'personal'})
const channel=typeof BroadcastChannel==='function'?new BroadcastChannel('shibei-cards-v3'):null
const act=(cmd,label,cls='',image='',tip='')=>`<button type="button" data-r="${cmd}" class="${cls}" title="${esc(tip||label)}" aria-label="${esc(tip||label)}">${icon(image)}${esc(label)}</button>`
function wordHead(c){
 const ipa=c.ipa||''
 return '<div class="rvWord" lang="en">'+esc(c.word)+'</div><div class="rvIPA">'+esc(ipa)+'</div>'
}
function cueLine(cue){
 if(!cue)return ''
 let occurrence=cue.occurrence
 const marked=cue.text.split(/([a-zA-Z]+(?:['’-][a-zA-Z]+)*)/g).map((t,n)=>
  n%2&&t.toLowerCase()===cue.raw.toLowerCase()&&!--occurrence?'<mark>'+esc(t)+'</mark>':esc(t)
 ).join('')
 return '<div class="rvCue" lang="en">'+marked+'</div>'
}
// This optional practice never takes over the scheduled card in the desktop window.
window.sourceWordCount=async id=>(await memory('sourceWords',{id,count_only:true})).total
window.practiceSourceWords=async function(id){
 if(document.querySelector('.rvPractice[open]'))return
 document.querySelector('#player')?.pause()
 const box=document.createElement('dialog')
 box.className='rv rvPractice'
 box.setAttribute('aria-label','本篇生词练习')
 box.onclose=()=>box.remove()
 box.innerHTML='<small>正在准备本篇生词…</small>'
 document.body.append(box)
 box.showModal()
 let rows=[],turn=0,index=0,missed=[],shown=false
 function draw(){
  const c=rows[index]
  const status=c?(index+1)+' / '+rows.length:''
  const title='<div class="rvPracticeBar"><b>本篇生词　'+status+'</b><small>加练不改排期</small>'+act('dismiss','','tiny','x','关闭练习')+'</div>'
  let body,buttons
  if(c){
   body=wordHead(c)+cueLine(c.cue)+(shown?'<div class="rvMeaning">'+esc(c.meaning)+'</div>':'')
   buttons=shown?act('miss','再练一次','outline')+act('known','记得','primary'):act('show','看本句意思','primary')
  }else{
   body='<h3>'+(rows.length?'本轮完成':'本篇还没有可练的生词')+'</h3>'
   buttons=(missed.length?act('repeat','再练 '+missed.length+' 个词','soft'):'')+
    (rows.length?act('restart','全部重练','outline'):'')+act('dismiss','回到原文','primary')
  }
  box.innerHTML=title+'<div aria-live="polite">'+body+'</div><div class="rvControls">'+buttons+'</div>'
  icons()
  box.querySelector('.primary').focus({preventScroll:true})
 }
 async function start(){
  try{
   rows=(await memory('sourceWords',{id,turn:turn++})).rows
   if(!box.open)return
   index=0;missed=[];shown=false
   draw()
  }catch(err){box.innerHTML=esc(err.message)+act('dismiss','关闭','link')}
 }
 box.onclick=e=>{
  const button=e.target.closest('button[data-r]')
  if(!button)return
  switch(button.dataset.r){
   case 'dismiss':box.close();return
   case 'show':shown=true;break
   case 'miss':case 'known':
    if(button.dataset.r==='miss')missed.push(rows[index])
    index++;shown=false;break
   case 'repeat':rows=missed;missed=[];index=0;break
   case 'restart':button.disabled=true;return start()
   default:return
  }
  draw()
 }
 await start()
}
const when=t=>{
 if(!t)return '暂无排期'
 const sec=Math.ceil(t-Date.now()/1000)
 if(sec<=0)return '已到期'
 if(sec<3600)return Math.ceil(sec/60)+' 分钟后'
 const date=new Date(t*1000),time=date.toLocaleTimeString('zh-CN',{hour:'2-digit',minute:'2-digit',hour12:false})
 return (date.toDateString()===new Date().toDateString()?'今天':date.toLocaleDateString('zh-CN',{month:'short',day:'numeric'}))+' '+time
}
function contextTools(){
 let sourceList=[],texts=[]
 function source(origin){
  if(!origin)return ''
  const suffix=origin.page?' · 第 '+origin.page+' 页':origin.start?' · '+fmt(origin.start):''
  if(!origin.id||origin.id==='practice')return origin.title?'<small class="savedSource">'+esc(origin.title+suffix)+'</small>':''
  const i=sourceList.push(origin)-1
  return act('locate:'+i,(origin.title||'回到出处')+suffix,'rvSource','arrow-up-right')
 }
 function learn(text,origin,target='',occurrence=0){
  if(!text)return ''
  const n=texts.push({origin,target,occurrence})-1
  return `<div class="rvText" data-learn="${n}" lang="en">${esc(text)}</div>`
 }
 function setupTexts(root){
  const normalized=text=>text.toLowerCase().normalize('NFKC').replace(/[‐‑]/g,'-').replace(/’/g,"'")
  for(const node of root.querySelectorAll('[data-learn]')){
   const {origin,target,occurrence}=texts[+node.dataset.learn]
   shibeiStudyText(node,origin)
   if(!target)continue
   const wanted=normalized(target).split(/\s+/)
   const words=[...node.querySelectorAll('.readWord')]
   let found=0
   for(let i=0;i<=words.length-wanted.length;i++){
    const phrase=words.slice(i,i+wanted.length)
    if(!phrase.every((word,j)=>normalized(word.textContent)===wanted[j]))continue
    if(occurrence&&++found!==occurrence)continue
    for(const word of phrase)word.classList.add('savedTarget')
   }
  }
 }
 function context(c){
  let rows=[],chosen=''
  const f=c.focus
  for(const [i,sense] of (c.senses||[]).entries()){
   let examples=0
   for(const [j,row] of (sense.contexts||[]).entries()){
    const current=f&&f.sense===i&&f.example===j
    const text=current?f.cue.text:row.text||row.example
    if(!text)continue
    const legacy=db.words.find(w=>w.word.toLowerCase()===c.word.toLowerCase()&&w.video===row.video)
    const id=row.media_id||legacy?.media_id
    const title=row.video||''
    // Older PDF vocabulary entries stored the page in the source caption.
    const pageSuffix=id?.startsWith('pdf-')?title.match(/\s*·\s*第\s*(\d+)\s*页$/):null
    const page=row.page||(pageSuffix?Number(pageSuffix[1]):null)
    const origin={id,title:pageSuffix?title.slice(0,pageSuffix.index):byId(id)?.title||title,text,start:row.start,page,locator:row.locator}
    const label=!current&&c.senses.length>1?'<small>'+esc(sense.meaning)+'</small>':''
    const block=`<div class="rvContext${current?' rvCurrent':''}">${label}${learn(text,origin,row.raw||c.word,row.occurrence)}${source(origin)}</div>`
    if(current)chosen=block
    else rows.push(block)
    examples++
   }
   if(f&&!examples)rows.push('<p>'+esc(sense.meaning)+'</p>')
  }
  if(chosen)return chosen+(rows.length?'<details class="rvOther"><summary>'+(c.senses.length>1?'其他释义与例句':'更多例句')+'</summary>'+rows.join('')+'</details>':'')
  if(!rows.length&&c.context)rows.push(learn(c.context,{},c.word))
  return rows.length>1?rows[0]+'<details><summary>另有 '+(rows.length-1)+' 处语境</summary>'+rows.slice(1).join('')+'</details>':rows.join('')
 }
 return {source,context,setupTexts,locate:index=>locateSource(sourceList[index])}
}
window.openReviewSettings=async function(){
 const {preferences}=await memory('status')
 function choices(name,title,items){
  const radios=items.map(([value,label])=>`<label>
   <input type="radio" name="${name}" value="${value}" ${preferences[name]===value?'checked':''}>
   <span>${label}</span></label>`).join('')
  return `<fieldset><legend>${title}</legend><div>${radios}</div></fieldset>`
 }
 const memoryModes=[['fsrs','FSRS 自适应'],['simple','简单等级']]
 const orders=[['mixed','新旧交替'],['review_first','复习优先'],['new_first','新词优先']]
 modal('单词卡设置',`<div class="rvSettings">
  ${choices('memory_mode','复习方式',memoryModes)}
  <small id="rvModeHelp"></small>
  ${choices('study_order','出题顺序',orders)}
  <label class="rvAutoHide"><input type="checkbox" name="auto_hide" ${preferences.auto_hide?'checked':''}>
   贴边后，鼠标移开时自动收起</label>
 </div>`,'保存',async values=>{
  await memory('preferences',{version:preferences.version,memory_mode:values.memory_mode,
   study_order:values.study_order,auto_hide:values.auto_hide==='on'})
  changed('preferences')
 })
 const form=dialog.querySelector('form')
 const describe=()=>{
  $('#rvModeHelp').textContent=form.elements.memory_mode.value==='fsrs'?
   '根据每次回答调整复习间隔，已有的到期时间保留。':
   '认识升一级，模糊保持原级，不认识降两级并在 1 分钟后重考。'
 }
 form.onchange=describe
 describe()
}

function savedWord(row,tools){
 const examples=tools.context(row)
 return `<section class="savedWord" data-key="${esc(row.key)}">
  <div class="savedWordHead"><strong lang="en">${esc(row.word)}</strong>${row.ipa?'<small>'+esc(row.ipa)+'</small>':''}</div>
  <div class="savedMeaning">${esc(row.meaning)}</div>
  ${examples?'<div class="savedExamples">'+examples+'</div>':''}
 </section>`
}
function savedSentence(row,index,tools){
 return `<div class="savedSentence">
  <div class="savedText" lang="en" data-sentence="${index}">${esc(row.text)}</div>
  <div>${tools.source({...row.src,text:row.text})}
   ${act('analyze:'+index,'语法分析','link','braces')}</div>
 </div>`
}
function analyzeSaved(button,row){
 const {src,text,key}=row
 StudyCards.popup(button,{...src,text,kind:'sentence',saved:true,autoAnalyze:true,
  async analyze(mode,cache_only,upgrade){
   if(mode==='grammar'&&!upgrade){
    const cached=await grammar('lesson',{key})
    if(cached.result)return cached
   }
   return api('lesson',{id:src.id,unit:'excerpt',text,mode,cache_only,upgrade})
  }})
}
window.addEventListener('patterns:changed',()=>document.querySelector('.savedShelf')?.refreshPatterns())
window.mountSaved=function(host){
 const root=document.createElement('section')
 root.className='rv savedShelf'
 root.innerHTML=bar('<h1>词句收录</h1>','<div class="savedAction"></div>')+
  `<div class="savedTabs">
   <button data-r="words">单词 <span></span></button>
   <button data-r="sentences">句子 <span></span></button>
   <button data-r="patterns" title="按写作用途或关键词找句型 · Alt+J" aria-keyshortcuts="Alt+J">句型 <span></span></button>
  </div>
  <div class="savedRows" aria-live="polite"></div><div class="savedPages"></div>`
 host.replaceChildren(root)
 const list=root.querySelector('.savedRows')
 const pages=root.querySelector('.savedPages')
 const tabs=root.querySelector('.savedTabs')
 const action=root.querySelector('.savedAction')
 const patternCount=tabs.querySelector('[data-r=patterns] span')
 const limit=30
 let section=filters.section||'words',offset=0,request=0,tools,rows=[],patterns,countRequest=0
 root.refreshPatterns=async()=>{
  if(patterns)return patterns.refresh()
  const ticket=++countRequest
  try{
   const total=await PatternShelf.count()
   if(ticket===countRequest&&!patterns)patternCount.textContent=total
  }catch{if(ticket===countRequest&&!patterns)patternCount.textContent=''}
 }
 function switchSection(){
  patterns=null
  pages.replaceChildren()
  list.replaceChildren()
  list.classList.toggle('savedWordGrid',section==='words')
  for(const tab of tabs.querySelectorAll('button'))tab.setAttribute('aria-pressed',tab.dataset.r===section)
  search.placeholder={words:'搜索单词或释义',sentences:'搜索原句或来源',patterns:'搜索句型或写作用途，如「对比两种方法」'}[section]
  if(section==='patterns'){
   action.innerHTML=act('newPattern','手动收藏','outline','plus')
   patterns=PatternShelf.mount(list,total=>{patternCount.textContent=total})
  }else{
   action.replaceChildren()
  }
  icons()
  refresh()
 }
 async function refresh(reset=false){
  if(!root.isConnected)return
  if(patterns&&reset)return patterns.searchNow()
  const ticket=++request
  const words=section==='words'
  if(reset)offset=0
  const q=search.value.trim()
  try{
   const [stats,sentences,book]=await Promise.all([
    memory('status'),
    grammar('browse',section==='sentences'?{q,limit,offset}:{limit:1}),
    words?memory('browse',{q,limit,offset,newest:true}):null
   ])
   if(ticket!==request||!root.isConnected)return
   tabs.querySelector('[data-r=words] span').textContent=stats.total
   tabs.querySelector('[data-r=sentences] span').textContent=sentences.total
   if(patterns)return
   const expanded=new Set([...list.querySelectorAll('.savedWord details[open]')].map(el=>el.closest('.savedWord').dataset.key))
   tools=contextTools()
   rows=words?book.rows:sentences.rows
   const total=words?book.total:sentences.matched
   list.innerHTML=rows.map((row,i)=>words?savedWord(row,tools):savedSentence(row,i,tools)).join('')
   for(const card of list.querySelectorAll('.savedWord'))if(expanded.has(card.dataset.key))card.querySelector('details')?.setAttribute('open','')
   if(!rows.length){
    const tip=words?'在字幕、文章或论文里点一个单词，选择「加入生词本」。':'选中原句，在句子工具里点「加入句子本」。'
    list.innerHTML='<div class="savedEmpty">'+icon(q?'search':'bookmark')+(q?'没有找到匹配的内容':tip)+'</div>'
   }
   tools.setupTexts(list)
   for(const node of list.querySelectorAll('[data-sentence]'))shibeiStudyText(node,rows[+node.dataset.sentence].src)
   pages.innerHTML=total>limit?
    (offset?act('prev','上一页','link'):'')+`<small>${1+offset/limit} / ${Math.ceil(total/limit)}</small>`+
    (offset+limit<total?act('more','下一页','link'):''):''
   icons()
  }catch(error){
   if(ticket!==request||!root.isConnected||patterns)return
   pages.innerHTML=''
   list.innerHTML='<div class="savedEmpty">'+esc(error.message)+act('retry','重试','link')+'</div>'
  }
 }
 window.refreshSaved=refresh
 root.onclick=e=>{
  const button=e.target.closest('[data-r]')
  if(!button)return
  const [cmd,num]=button.dataset.r.split(':')
  if(cmd==='locate')return tools.locate(+num).catch(error=>toast(error.message))
  if(cmd==='analyze')return analyzeSaved(button,rows[+num])
  if(cmd==='newPattern')return PatternShelf.add()
  if(cmd==='words'||cmd==='sentences'||cmd==='patterns'){
   if(section===cmd)return
   filters.section=section=cmd
   offset=0
   search.value=''
   return switchSection()
  }
  if(cmd==='prev'||cmd==='more'){
   offset+=cmd==='prev'?-limit:limit
   window.scrollTo(0,0)
  }
  refresh()
 }
 switchSection()
 if(!patterns)root.refreshPatterns()
}
let active
const changed=kind=>channel?.postMessage(kind)
let refreshId=0
async function dueCount(){
 const badge=$('#reviewDue')
 if(!badge||['#mini','#review'].includes(location.hash))return
 const id=++refreshId
 try{
  const words=await memory('status')
  if(id!==refreshId)return
  badge.textContent=words.due
  badge.hidden=!words.due
  $('#reviewEntry').title=`到期 ${words.due} 词 · Ctrl+Alt+R`
 }catch{badge.hidden=true}
}
window.reviewChanged=kind=>{
 changed(kind==='word'?'content':kind)
 if(active?.mounted())active.sync()
 else{
  if(kind==='word')dueCount()
  if(view==='saved'&&!current)window.refreshSaved?.()
 }
}
if(channel)channel.onmessage=e=>{
 if(active?.mounted())active.refresh(e.data)
 else{
  if(e.data!=='sentence')dueCount()
  if(view==='saved'&&!current)window.refreshSaved?.()
 }
}
window.addEventListener('DOMContentLoaded',dueCount)
window.addEventListener('focus',()=>{if(active?.mounted())active.sync();else dueCount()})
document.addEventListener('keydown',e=>{
 if(active?.mounted())active.key(e)
},true)
window.mountReview=function(host){
 const root=document.createElement('section')
 root.className='rv rv-mini'
 host.replaceChildren(root)
 let w,got=null,lastWord=null
 const native=!!window.chrome?.webview
 const mounted=()=>root.isConnected
 const self=active={mounted,busy:false,sync,key,refresh}
 const pending=new Set()
 async function refresh(which){
  if(which==='sentence')return
  if(which==='content'){await load().catch(()=>{});which='word'}
  if(!mounted())return
  if(self.busy){pending.add(which);return}
  if(which==='preferences')return sync()
  guard(update)
 }
 const controls=html=>'<div class="rvControls">'+html+'</div>'
 function empty(){
  const hint=w.next_due?'下次复习 · '+when(w.next_due)+'\n到期会自动出现':
   w.total?'当前没有新词和到期词':'在字幕、文章或论文中加入生词'
  return '<div class="miniFace emptyFace"><div class="rvWord">拾贝生词本</div><div class="rvIPA"></div>'+
   '<div class="rvMeaningSlot"><div class="rvMeaning">'+esc(hint)+'</div></div></div>'+
   controls(act('next','再看看 [空格/enter]'))
 }
 function quickWord(){
  const c=got||w.card
  if(!c)return empty()
  const head=wordHead(c)
  const action=(cmd,label,tip,cls='')=>act(cmd,label,cls,'',tip)
  if(got){
   const detail=`<div class="rvMeaningSlot"><div class="rvMeaning reveal">${esc(c.meaning)}</div></div>`
   return '<div class="miniFace back">'+head+detail+'</div>'+controls(
    (got.can_correct?action('correct','选错了  [空格]','选错了 · 空格 / Z','wrong'):'')+
    action('next',got.can_correct?'下一个 [enter]':'下一个 [空格/enter]','下一个'))
  }
  return '<div class="miniFace">'+head+'<div class="rvMeaningSlot" aria-hidden="true"></div></div>'+controls(
   action('answer:unknown','不认识','不认识 · 空格','no')+
   action('answer:fuzzy','模糊','费劲但成功想起意思 · M')+
   action('answer:known','认识','认识 · Enter','yes'))
 }
 function fitWord(){
  const face=root.querySelector('.miniFace')
  const word=face.querySelector('.rvWord')
  // The compact VocabApp card uses 26px Georgia and reduces oversized words.
  if(face.classList.contains('emptyFace'))return
  for(let size=26;size>14&&face.scrollHeight>face.clientHeight;size--){
   word.style.fontSize=(size-1)+'px'
  }
 }
 function applyWindowPreference(){
  if(native)desktopAction(w.preferences.auto_hide?'mini:compact':'mini:compact:pin')
 }
 function studyStatus(){
  const card=got||w?.card
  if(!card)return ''
  const label=card.study_label
  if(!got||!Number.isFinite(got.due))return label
  const seconds=got.due-Date.now()/1000
  if(seconds<=0)return label+' · 已到期'
  const [unit,name]=seconds>=86400?[86400,'天']:seconds>=3600?[3600,'小时']:[60,'分钟']
  return label+' · '+Math.ceil(seconds/unit)+' '+name+'后'
 }
 function draw(){
  if(!mounted()||!w)return
  root.classList.add('brush')
  root.innerHTML=`<div class="miniBar"><span class="rvMiniStatus" aria-live="polite">${esc(studyStatus())}</span>${act('close','','','','关闭小窗和贴边条')}</div>
   <div class="rvQuestion">${quickWord()}</div><div class="rvError" role="status"></div>`
  fitWord()
  icons()
  applyWindowPreference()
 }
 const statusTimer=setInterval(()=>{
  if(!mounted()){clearInterval(statusTimer);return}
  const badge=root.querySelector('.rvMiniStatus')
  if(badge&&got){
   const text=studyStatus()
   if(badge.textContent!==text)badge.textContent=text
  }
 },1000)
 function key(e){
  if(e.isComposing||e.altKey||e.metaKey||e.shiftKey||e.target.closest('input,textarea,select,[contenteditable=true]')||
    document.querySelector('dialog[open],.scPopup'))return
  if(e.key==='Escape'&&!e.ctrlKey){
   e.preventDefault()
   if(e.repeat)return
   if(native)desktopAction('mini:fold')
   return
  }
  if(!w)return
  const k=e.key.toLowerCase()
  let cmd
  if(e.ctrlKey){
   if(k==='z'&&lastWord)cmd='undo'
  }else if(got){
   if(k==='enter'||k===' '&&!got.can_correct)cmd='next'
   if(got.can_correct&&(k==='z'||k===' '))cmd='correct'
  }else if(w.card){
   cmd=({enter:'answer:known',m:'answer:fuzzy',' ':'answer:unknown'})[k]
  }else if(k==='enter'||k===' ')cmd='next'
  if(!cmd)return
  e.preventDefault();e.stopImmediatePropagation()
  if(e.repeat||self.busy)return
  if(native)desktopAction('mini:key')
  guard(()=>click({dataset:{r:cmd}}))
 }
 async function update(){
  const next=await memory('next')
  if(!mounted())return
  w=next
  if(lastWord?.revision!==w.revision)lastWord=null
  got=null
  draw()
 }
 async function sync(){
  if(!mounted()||self.busy||!w)return
  try{
   const state=await memory('status')
   if(!mounted()||self.busy||state.preferences.version<w.preferences.version)return
   if(w.preferences.version!==state.preferences.version){
    w.preferences=state.preferences
    applyWindowPreference()
   }
   if(!got&&(w.revision!==state.revision||w.due!==state.due))guard(update)
  }catch{}
 }
 async function click(button){
  const [cmd,value]=button.dataset.r.split(':')
  switch(cmd){
   case 'close':if(native)desktopAction('mini:close');else window.close();return
   case 'next':return update()
   case 'answer':{
    w=await memory('answer',{token:w.card.token,feedback:value});got=w.result
    lastWord={review_id:got.review_id,revision:w.revision}
    changed('word');break
   }
   case 'undo':case 'correct':{
    w=await memory(cmd,{review_id:got?.review_id||lastWord?.review_id,revision:w.revision})
    got=w.result
    changed('word')
    lastWord=got?{review_id:got.review_id,revision:w.revision}:null
    if(cmd==='correct')return update()
    break
   }
   default:return
  }
  draw()
 }
 async function guard(fn){
  if(self.busy)return
  self.busy=true
  const timer=setTimeout(()=>{if(mounted()){const msg=root.querySelector('.rvError');if(msg)msg.textContent='正在准备…'}},260)
  try{await fn()}
  catch(e){
   if(mounted()){
    if(dialog.open)toast(e.message)
    else{
     const msg=root.querySelector('.rvError')||root
     msg.innerHTML=esc(e.message)+act('next','重新取题','link')
    }
   }
  }finally{
   clearTimeout(timer);self.busy=false
   const msg=root.querySelector('.rvError')
   if(msg?.textContent==='正在准备…')msg.textContent=''
   if(pending.size){
    const todo=[...pending];pending.clear()
    for(const which of todo)refresh(which)
   }
  }
 }
 root.onclick=e=>{
  const b=e.target.closest('[data-r]')
  if(b)guard(()=>click(b))
 }
 root.innerHTML='<small>正在读取复习进度…</small>'
 root.onpointerdown=e=>{
  if(native&&!e.button&&e.target.closest('.miniBar')&&!e.target.closest('button')){
   e.preventDefault();desktopAction('mini:drag')
  }
 }
 guard(update)
}
})()
