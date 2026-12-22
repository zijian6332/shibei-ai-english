'use strict'
;(()=>{
const memory=(op,data={})=>api('memory',{op,...data})
const grammar=(op,data={})=>api('grammarReview',{op,...data})
const channel=typeof BroadcastChannel==='function'?new BroadcastChannel('shibei-cards-v3'):null
const act=(cmd,label,cls='',image='',tip='')=>`<button type="button" data-r="${cmd}" class="${cls}" title="${esc(tip||label)}" aria-label="${esc(tip||label)}">${icon(image)}${esc(label)}</button>`
const select=(k,label,rows,current)=>`<select data-setting="${k}" aria-label="${label}">${rows.map(([key,v])=>`<option value="${esc(key)}" ${key===current?'selected':''}>${esc(v)}</option>`).join('')}</select>`
const when=t=>{
 if(!t)return '暂无排期'
 const sec=Math.ceil(t-Date.now()/1000)
 if(sec<=0)return '已到期'
 if(sec<3600)return Math.ceil(sec/60)+' 分钟后'
 const date=new Date(t*1000),time=date.toLocaleTimeString('zh-CN',{hour:'2-digit',minute:'2-digit',hour12:false})
 return (date.toDateString()===new Date().toDateString()?'今天':date.toLocaleDateString('zh-CN',{month:'short',day:'numeric'}))+' '+time
}
let active
const tab=()=>localStorage.getItem('review:tab')==='sentence'?'sentence':'word'
const changed=kind=>channel?.postMessage(kind)
window.reviewChanged=kind=>{
 changed(kind==='word'?'content':kind)
 if(active?.mounted()&&!active.busy)active.sync()
}
if(channel)channel.onmessage=e=>{
 if(active?.mounted())active.refresh(e.data)
}
window.addEventListener('storage',e=>{
 if(!active?.mounted())return
 if(e.key==='review:tab'&&!active.mini)active.update()
 if(e.key==='review:miniRequest'&&active.mini&&e.newValue)active.requestTab()
})
window.addEventListener('focus',()=>{if(active?.mounted())active.sync()})
document.addEventListener('keydown',e=>{
 if(active?.mini&&active.mounted())active.key(e)
},true)
window.mountReview=function(host,layout){
 const mini=layout==='mini',home=layout==='home',main=layout==='main'
 const root=document.createElement('section')
 root.className='rv rv-'+layout
 host.replaceChildren(root)
 let w,g,kind=mini?'word':tab(),open=false,got=null,seq=0,round=[],trial=null,guess=null,hinted=false,hint=false,showCN=false,plain=false,retry=null
 let pinned=localStorage.getItem('review:pin')==='1',wide=false,lastWord=null
 const native=!!window.chrome?.webview
 const mounted=()=>root.isConnected
 const self=active={mounted,busy:false,update,sync,mini,key,requestTab,refresh}
 function requestTab(){
  const wanted=localStorage.getItem('review:miniRequest')
  localStorage.removeItem('review:miniRequest')
  if(wanted&&wanted!==kind&&!self.busy){kind=wanted;guard(update)}
 }
 const pending=new Set()
 async function refresh(which){
  if(which==='content'){await load().catch(()=>{});which='word'}
  if(!mounted())return
  if(self.busy){pending.add(which);return}
  if(which===kind)guard(update)
  else if(which==='sentence'&&!mini)guard(async()=>{
   const summary=await grammar('status')
   if(mounted()&&kind==='word'){g=summary;draw()}
  })
 }
 let sourceList=[],texts=[]
 function source(origin){
  if(!origin?.id||origin.id==='practice')return ''
  const i=sourceList.push(origin)-1
  const suffix=origin.page?' · 第 '+origin.page+' 页':origin.start?' · '+fmt(origin.start):''
  return act('locate:'+i,(origin.title||'回到出处')+suffix,'rvSource','corner-up-left')
 }
 function learn(text,origin){
  if(!text)return ''
  const n=texts.push(origin)-1
  return `<div class="rvText" data-learn="${n}" lang="en">${esc(text)}</div>`
 }
 function setupTexts(){
  for(const node of root.querySelectorAll('[data-learn]'))shibeiStudyText(node,texts[+node.dataset.learn])
  const answer=root.querySelector('.rvSentence')
  if(answer){
   const c=trial||g.card
   if(guess!==null)for(const phrase of answer.children)shibeiStudyText(phrase,{...c.src,context:c.text})
   answer.onmouseup=e=>{
    const sel=getSelection()
    if(sel.isCollapsed||!answer.contains(sel.anchorNode)||!answer.contains(sel.focusNode))return
    const text=sel.toString().trim()
    if(!text)return
    e.stopPropagation()
    const raw=/^[a-zA-Z]+(?:['’-][a-zA-Z]+)*$/.test(text)?text:null
    StudyCards.popup(e.target,{...c.src,text:raw?c.text:text,kind:raw?'word':'sentence',raw,
     analyze:(mode,cache_only,upgrade)=>api('lesson',{id:c.src.id,unit:'excerpt',text:raw?c.text:text,mode,cache_only,upgrade})})
   }
  }
  icons()
 }
 function context(c){
  let rows=[]
  for(const sense of c.senses||[])for(const row of sense.contexts||[]){
   const text=row.text||row.example
   if(!text)continue
   const legacy=db.words.find(w=>w.word.toLowerCase()===c.word.toLowerCase()&&w.video===row.video)
   const origin={id:row.media_id||legacy?.media_id,title:row.video,text,start:row.start,page:row.page,locator:row.locator}
   rows.push(`<div class="rvContext">${c.senses.length>1?'<small>'+esc(sense.meaning)+'</small>':''}${learn(text,origin)}${source(origin)}</div>`)
  }
  if(!rows.length&&c.context)rows.push(learn(c.context,{}))
  return rows.length>1?rows[0]+'<details><summary>另有 '+(rows.length-1)+' 处语境</summary>'+rows.slice(1).join('')+'</details>':rows.join('')
 }
 function wordPanel(){
  const c=got||w.card
  if(!c)return empty('这本书暂时没有待练单词',w.next_due)
  const head=`<div class="rvWord" lang="en">${esc(c.word)}</div><div class="rvIPA">${esc(c.ipa)}</div>`
  if(!got&&c.mode==='choice')return head+choices(c.options,'answer')
  const answer=`<div class="rvMeaning">${esc(c.meaning)}</div>${context(c)}`
  if(got)return head+answer+'<div class="rvResult">'+({known:'认识',unknown:'再练一次',fuzzy:'模糊'})[got.feedback]+' · '+when(got.due)+'</div>'+
   controls(act('undo','撤销','','undo-2')+(got.can_correct?act('correct','改为不认识'):'')+act('next','下一个','primary','arrow-right'))
  if(!open)return head+act('flip','看释义','soft rvWide')
  return head+answer+controls(act('answer:unknown','不认识','rvAgain')+act('answer:fuzzy','模糊','outline')+act('answer:known','认识','primary'))
 }
 const controls=html=>'<div class="rvControls">'+html+'</div>'
 function choices(opts,prefix){
  return '<div class="rvChoices">'+opts.map((o,i)=>act(prefix+':'+i,'ABCD'[i]+'　'+o,'outline')).join('')+act(prefix+':skip','不认识','link')+'</div>'
 }
 function empty(label,due){
  return `<div class="rvEmpty">${icon('circle-check')}<h3>${esc(label)}</h3><small>${due?'下次复习 · '+when(due):kind==='sentence'?'在字幕、文章或论文里划一句，点「收录整句」。':'可以切换词书继续学习。'}</small></div>`
 }
 function sentencePanel(){
  const c=trial||g.card
  if(!c){
   const missed=round.filter(x=>x.rating!=='Good')
   let summary=empty(round.length?'本轮完成':'暂时没有到期的句子',g.next_due)
   if(round.length)summary+=`<div class="rvResult">独立答对 ${round.filter(x=>x.rating==='Good').length}　用过提示 ${round.filter(x=>x.rating==='Hard').length}　再练 ${round.filter(x=>x.rating==='Again').length}</div>`+
    controls((missed.length?act('retry:miss','再练没把握的','soft'):'')+act('retry:all','再练一轮','outline'))
   return summary
  }
  const t=c.task,answered=guess!==null,lesson=c.lesson
  const badge=trial?'同结构例句 · 不改排期':retry?'加练 · 不改排期':''
  let html=badge?'<small>'+badge+'</small>':''
  if(!lesson)return html+learn(c.text,c.src)+act('prepare','生成语法练习','soft','sparkles')+
    '<small class="rvHelp">仅发送这句英文。生成一次，之后可离线练。</small>'+source({...c.src,text:c.text})+
    controls(act('manual','先自己分析','link'))
  if(!t)return html+learn(c.text,c.src)+manualPanel(c)
  html+=`<h2>${esc(t.question)}</h2><div class="rvSentence" lang="en">${lesson.units.map((u,i)=>{
   const cls=[i>=t.focus&&i<=t.end?'focus':'',answered&&t.answer===i?'correct':'',guess===i&&i!==t.answer?'incorrect':'',plain&&!u.main?'faded':''].join(' ')
   return act('pick:'+i,u.t,cls)
  }).join(' ')}</div>`
  if(!answered){
   html+='<small>点原句里的词组作答</small>'
   if(hint)html+='<div class="rvHint">'+esc(t.hint)+'</div>'
   html+=controls(act('hint',hint?'收起提示':'给点提示','link','lightbulb')+act('reveal','看拆解','outline'))
  }else{
   const ok=guess===t.answer
   html+=`<div class="rvWhy"><strong>${ok?(hinted?'借助提示找到了':'答对了'):guess<0?'一起看这句话':'再看一下这层关系'}</strong>　${esc(t.why)}</div>`
   html+=controls(act('plain',plain?'看完整句':'只看主干','link')+act('cn',showCN?'收起中文':'整句中文','link')+act('analysis','拆开读','link'))
   if(showCN)html+='<div class="rvMeaning">'+esc(lesson.meaning)+'</div>'
   if(!trial&&!retry&&got){
    html+='<small>下次复习 · '+when(got.due)+'</small>'+controls(act('undo','撤销','','undo-2')+
     (ok?act('correct',got.rating==='Again'?'改回答对':'我是猜的','link'):'')+
     act('pattern','换句试试','soft','sparkles')+act('next','下一句','primary','arrow-right'))
   }else if(!trial)html+=controls(act('next','下一句','primary'))
  }
  if(trial)html+=controls(act('backTrial','回到原句','outline'))
  else html+=source({...c.src,text:c.text})
  return html
 }
 function manualPanel(c){
  return (c.lesson?.units?act('analysis','看拆解','link'):'')+(got?controls(act('undo','撤销')+act('next','下一句','primary')):
   controls(act('rate:Again','没读懂','rvAgain')+act('rate:Hard','模糊','outline')+act('rate:Good','读懂了','primary')))+source({...c.src,text:c.text})
 }
 function quickWord(){
  const c=got||w.card
  if(!c)return empty('暂时没有待练单词',w.next_due)+act('manageWord','去选词书','link')
  const head=`<div class="rvWord" lang="en">${esc(c.word)}</div><div class="rvIPA">${esc(c.ipa)}</div>`
  const action=(cmd,label,key,cls='')=>`<button data-r="${cmd}" type="button" class="${cls}">${label}<kbd>${key}</kbd></button>`
  if(got){
   const detail=`<div class="rvMeaning">${esc(c.meaning)}</div>${context(c)}`
   return '<div class="miniFace back">'+head+detail+'</div>'+controls(
    act('undo','','','undo-2','撤销 · Ctrl+Z')+(got.can_correct?action('correct','选错了','Z'):'')+action('next','下一词','Enter','yes'))
  }
  if(c.mode==='choice')return head+'<div class="rvChoices">'+c.options.map((o,i)=>act('answer:'+i,(i+1)+'　'+o,'outline')).join('')+action('answer:skip','不认识','空格')+'</div>'
  return '<div class="miniFace">'+head+'</div>'+controls(
   action('answer:unknown','不认识','空格','no')+action('answer:fuzzy','模糊','M')+action('answer:known','认识','Enter','yes'))
 }
 function drawMini(word){
  const choice=word&&w.card?.mode==='choice',big=!word||wide||choice||word&&got&&w.mode==='choice'
  const state=word?got?({known:'认识',unknown:'再练一次',fuzzy:'模糊'})[got.feedback]:
   !w.card?'刷词':w.card.kind==='new'?'新词':'复习':'句子'
  const title=word?w.book.name+' · 已学 '+w.learned+' / '+w.total:'语法复习'
  const resize=word&&!choice&&w.mode!=='choice'?act('wide','','',wide?'minus':'plus',wide?'缩小':'展开看语境'):''
  const tools=(native?act('pin','',pinned?'pinned':'',pinned?'pin-off':'pin',pinned?'取消固定，贴边自动收起':'固定小窗，移开鼠标也不收起'):'')+
   act('main','','','panel-left-open','打开主窗口')+act('close','','','x','关闭小窗')
  const type=act(word?'sentence':'word',word?'句':'词','miniType','',word?'切换到句子复习':'切换到刷词')
  root.classList.toggle('compact',!big)
  root.classList.toggle('brush',word&&!choice&&!!(got||w.card))
  root.innerHTML=`<div class="miniBar">${resize}<span class="${got?'rvResult':''}">${state}</span><span class="rvInfo" title="${esc(title)}">${esc(title)}</span>${type}${tools}</div>
   <div class="rvQuestion">${word?quickWord():sentencePanel()}</div><div class="rvError" role="status"></div>`
  if(native)desktopAction('mini:'+(big?'large':'compact')+(pinned?':pin':''))
 }
 function key(e){
  if(e.isComposing||e.altKey||e.metaKey||e.shiftKey||e.target.closest('input,textarea,select,[contenteditable=true]')||
    document.querySelector('dialog[open],.scPopup'))return
  if(e.key==='Escape'&&!e.ctrlKey){e.preventDefault();if(native&&!e.repeat)desktopAction('mini:fold');return}
  if(kind!=='word'||!w)return
  const k=e.key.toLowerCase()
  let cmd
  if(e.ctrlKey){
   if(k==='z'&&lastWord)cmd='undo'
  }else if(got){
   if(k==='enter')cmd='next'
   if(got.can_correct&&(k==='z'||k===' '))cmd='correct'
  }else if(w.card?.mode==='choice'){
   if(/^[1-4]$/.test(k))cmd='answer:'+(Number(k)-1)
   if(k===' ')cmd='answer:skip'
  }else if(w.card){
   cmd=({enter:'answer:known',m:'answer:fuzzy',' ':'answer:unknown'})[k]
  }else if(k==='enter')cmd='next'
  if(!cmd)return
  e.preventDefault();e.stopImmediatePropagation()
  if(e.repeat||self.busy)return
  if(native)desktopAction('mini:key')
  guard(()=>click({dataset:{r:cmd}}))
 }
 function draw(){
  if(!mounted()||!w||!g)return
  sourceList=[];texts=[]
  const word=kind==='word'
  if(mini){drawMini(word);setupTexts();return}
  const tabs=`<div class="rvTabs">${act('word','单词',word?'on':'')}${act('sentence','句子'+(g.due?' '+g.due:''),word?'':'on')}</div>`
  const switcher=act('mini','','','panel-right-open','小窗复习')
  const title=home?bar('<h2>今日复习</h2>',act('manage','全部','link','arrow-up-right')):bar('<h1>词句复习</h1>',act('assessment','词汇量测评','outline','chart-no-axes-column'))
  const settings=main?`<div class="rvSettings">${word?act('books',w.book.name,'outline','book-open')+select('mode','答题方式',[['brush','刷词'],['choice','四选一']],w.mode):''}${select('memory_mode','复习排期',[['fsrs','FSRS'],['simple','固定间隔']],w.memory_mode)}${act('browse',word?'浏览单词':'已收句子','link','list')}</div>`:''
  const info=word?`${esc(w.book.name)} · 到期 ${w.due}　已学 ${w.learned} / ${w.total}`:`已收录 ${g.total} 句 · 待练 ${g.due} 句`
  const mainCard=word?wordPanel():sentencePanel()
  root.innerHTML=title+`<div class="rvCard"><div class="rvTop">${tabs}${settings}${switcher}</div><div class="rvInfo">${info}</div><div class="rvQuestion">${mainCard}</div><div class="rvError" role="status"></div></div>`
  setupTexts()
 }
 function reset(){
  got=null;open=false;trial=null;guess=null;hinted=hint=showCN=plain=false;retry=null
 }
 async function update(key=null){
  if(!mini)kind=tab()
  const n=++seq
  const result=await Promise.all([
   kind==='word'?memory('next'):mini?w||{}:memory('status'),
   kind==='sentence'?grammar('next',key?{key}:{}):mini?{}:grammar('status')
  ])
  if(!mounted()||n!==seq)return
  ;[w,g]=result
  if(lastWord?.revision!==w.revision)lastWord=null
  reset();draw()
 }
 async function sync(){
  if(self.busy||!w||got||trial||retry)return
  try{
   const state=kind==='word'?await memory('status'):await grammar('next')
   if(mounted()&&!self.busy&&!got&&((!mini&&kind!==tab())||(kind==='word'?w.revision!==state.revision||w.due!==state.due:g.card?.token!==state.card?.token)))await update()
  }catch{}
 }
 async function settings(params){
  await memory('settings',{...params,revision:w.revision})
  changed('word');await update()
 }
 async function books(){
  const data=await memory('books')
  modal('选择词书','<input id="rvFilter" autocomplete="off" placeholder="搜索词书或教材"><div id="rvList"></div>')
  const filter=$('#rvFilter'),list=$('#rvList')
  function paint(){
   const q=filter.value.trim().toLowerCase()
   list.innerHTML=data.books.map((b,i)=>{
    const title=b.id===w.personal.id?'个人词书 · 拾贝生词本':[...(b.path||[]),b.name].filter(Boolean).join(' / ')
    return (title+b.name).toLowerCase().includes(q)?act('book:'+i,title+'　'+b.count,b.id===w.book.id?'soft':''):''
   }).join('')
  }
  list.onclick=e=>guard(async()=>{
   const cmd=e.target.closest('[data-r]')?.dataset.r
   if(!cmd)return
   await settings({book:data.books[+cmd.split(':')[1]].id})
   dialog.close()
  })
  filter.oninput=paint;paint();filter.focus()
 }
 async function browse(){
  const words=kind==='word'
  modal(words?w.book.name:'已收句子','<div class="row"><input id="rvFilter" placeholder="搜索">'+(words?select('filter','状态',[['all','全部'],['new','新词'],['learned','已学'],['due','到期']],'all'):'')+'</div><div id="rvList"></div>')
  const filter=$('#rvFilter'),list=$('#rvList'),status=dialog.querySelector('select')
  const all=words?null:(await grammar('browse')).rows
  let ticket=0,offset=0,rows=[]
  async function paint(){
   const n=++ticket,q=filter.value.trim().toLowerCase()
   const filtered=all?.filter(x=>x.text.toLowerCase().includes(q))
   const out=words?await memory('browse',{q,filter:status.value,limit:30,offset}):{total:filtered.length,rows:filtered.slice(offset,offset+30)}
   if(!list.isConnected||ticket!==n)return
   rows=out.rows
   list.innerHTML=rows.map((r,i)=>words?`<details><summary>${esc(r.word)}　<small>${esc(r.status)}</small></summary><div>${esc(r.meaning)}</div>${context(r)}</details>`:
    act('review:'+i,r.text)+`<small>${r.due?when(r.due):'新句'} · ${esc(r.src.title)}</small>`).join('')+
    controls((offset?act('prev','上一页'):'')+'<small>共 '+out.total+' 条</small>'+(offset+30<out.total?act('more','下一页'):''))
   for(const el of list.querySelectorAll('[data-learn]'))shibeiStudyText(el,texts[+el.dataset.learn])
   icons()
  }
  list.onclick=e=>guard(async()=>{
   const button=e.target.closest('[data-r]')
   if(!button)return
   const [cmd,num]=button.dataset.r.split(':')
   if(cmd==='locate'){dialog.close();return locateSource(sourceList[+num])}
   if(cmd==='review'){dialog.close();await update(rows[+num].key);if(g.card?.due>Date.now()/1000){retry=[];draw()}return}
   offset+=cmd==='more'?30:-30;await paint()
  })
  filter.oninput=()=>{offset=0;paint().catch(e=>toast(e.message))}
  if(status)status.onchange=filter.oninput
  await paint();filter.focus()
 }
 async function assessment(){
  const {history,active}=await memory('quiz_history')
  modal('词汇量测评','<section id="rvExam"><p>40–80 道四选一，随时退出，下次接着答。测评不改复习时间。</p>'+act('start',active?'继续测评':'开始测评','primary')+
   history.slice(0,8).map(h=>'<p>'+esc(h.date)+'　约 '+h.estimate+' 词</p>').join('')+'</section>')
  const box=$('#rvExam')
  let quiz
  box.onclick=e=>guard(async()=>{
   const cmd=e.target.closest('[data-r]')?.dataset.r
   if(!cmd)return
   const v=cmd.split(':')[1]
   box.textContent='正在准备…'
   quiz=await memory('quiz',quiz?{token:quiz.token,choice:v==='skip'?null:+v}:{})
   if(!box.isConnected)return
   box.innerHTML=quiz.done?`<h2>约 ${quiz.estimate} 词</h2><p>估计范围 ${quiz.low} – ${quiz.high} · 答对 ${quiz.correct} / ${quiz.answered}</p><small>结果为粗略估计，仅作参考。</small>`:
     `<small>已答 ${quiz.answered} 题</small><div class="rvWord">${esc(quiz.word)}</div>${choices(quiz.options,'exam')}`
  })
 }
 async function sentenceGrade(rating){
  if(trial||retry){if(!trial&&g.card&&!g.card.task)await next();else draw();return}
  got=await grammar('answer',{token:g.card.token,rating})
  Object.assign(g,await grammar('status'))
  round.push({key:g.card.key,rating})
  changed('sentence');draw()
 }
 let trialBefore
 async function next(){
  if(retry){
   const rest=retry.slice()
   if(rest.length){
    await update(rest.shift())
    retry=rest;draw();return
   }
  }
  await update()
 }
 async function click(button){
  const [cmd,value]=button.dataset.r.split(':')
  const isWord=kind==='word'
  switch(cmd){
   case 'word':case 'sentence':
    if(mini){kind=cmd;return update()}
    localStorage.setItem('review:tab',cmd);return update()
   case 'manage':go('review');return
   case 'manageWord':localStorage.setItem('review:tab','word');desktopAction('review');return
   case 'mini':localStorage.setItem('review:miniRequest',kind);desktopAction(cmd);return
   case 'main':desktopAction(cmd);return
   case 'pin':pinned=!pinned;localStorage.setItem('review:pin',pinned?'1':'0');break
   case 'wide':wide=!wide;break
   case 'close':if(native)desktopAction('mini:close');else window.close();return
   case 'locate':return locateSource(sourceList[+value])
   case 'books':return books()
   case 'browse':return browse()
   case 'assessment':return assessment()
   case 'next':return next()
   case 'flip':open=true;break
   case 'answer':{
    const params=w.card.mode==='choice'?{choice:value==='skip'?null:+value}:{feedback:value}
    w=await memory('answer',{token:w.card.token,...params});got=w.result
    lastWord={review_id:got.review_id,revision:w.revision}
    changed('word');break
   }
   case 'undo':case 'correct':{
    if(isWord){
     w=await memory(cmd,{review_id:got?.review_id||lastWord?.review_id,revision:w.revision})
     got=w.result;open=false;changed(kind)
     lastWord=got?{review_id:got.review_id,revision:w.revision}:null
     if(mini&&cmd==='correct')return next()
    }else{
     const rating=got.rating==='Again'?(hinted?'Hard':'Good'):'Again'
     const res=await grammar(cmd,{token:g.card.token,rating})
     changed(kind)
     if(cmd==='undo'){round.pop();return update(g.card.key)}
     got=res;round.at(-1).rating=rating
    }
    break
   }
   case 'prepare':g.card=await grammar('prepare',{key:g.card.key});changed('sentence');break
   case 'manual':g.card.lesson={};g.card.task=null;break
   case 'rate':return sentenceGrade(value)
   case 'hint':hint=!hint;hinted=true;break
   case 'plain':plain=!plain;break
   case 'cn':showCN=!showCN;break
   case 'pick':case 'reveal':
    if(guess!==null)return
    guess=cmd==='reveal'?-1:+value
    try{await sentenceGrade(guess===(trial||g.card).task.answer?(hinted?'Hard':'Good'):'Again')}
    catch(e){guess=null;throw e}
    return
   case 'pattern':
    trial=await grammar('pattern',{key:g.card.key})
    trialBefore={guess,hinted,showCN,plain}
    guess=null;hinted=showCN=plain=hint=false;break
   case 'backTrial':trial=null;({guess,hinted,showCN,plain}=trialBefore);break
   case 'analysis':{
    const c=trial||g.card
    StudyCards.popup(button,{...c.src,kind:'sentence',text:c.text,
     analyze:(mode,cache_only,upgrade)=>mode==='grammar'&&c.lesson?.units?Promise.resolve({result:c.lesson}):
      api('lesson',{id:c.src.id,unit:'excerpt',text:c.text,mode,cache_only,upgrade})})
    return
   }
   case 'retry':retry=round.filter(x=>value==='all'||x.rating!=='Good').map(x=>x.key);return next()
   default:return
  }
  draw()
 }
 async function guard(fn){
  if(self.busy)return
  self.busy=true
  root.querySelectorAll('select').forEach(el=>el.disabled=true)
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
   root.querySelectorAll('select').forEach(el=>el.disabled=false)
   const msg=root.querySelector('.rvError')
   if(msg?.textContent==='正在准备…')msg.textContent=''
   if(pending.size){
    const todo=[...pending];pending.clear()
    for(const which of todo)refresh(which)
   }
  }
 }
 root.onclick=e=>{
  if(e.target.closest('.rvSentence')&&!getSelection().isCollapsed)return
  const b=e.target.closest('button[data-r]')
  if(b)guard(()=>click(b))
 }
 root.onchange=e=>{if(e.target.dataset.setting)guard(()=>settings({[e.target.dataset.setting]:e.target.value}))}
 root.innerHTML='<small>正在读取复习进度…</small>'
 if(mini){
  kind=localStorage.getItem('review:miniRequest')==='sentence'?'sentence':'word'
  localStorage.removeItem('review:miniRequest')
  root.onpointerdown=e=>{
   if(native&&!e.button&&e.target.closest('.miniBar')&&!e.target.closest('button')){
    e.preventDefault();desktopAction('mini:drag')
   }
  }
 }
 guard(update)
}
})()
