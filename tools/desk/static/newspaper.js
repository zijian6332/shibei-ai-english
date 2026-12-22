'use strict'
// The edition keeps the order and copy that were published. UI state is separate.
const newsAPI=(op,data={})=>api('press',{op,...data})
const newsTopics={Models:'模型发布',Research:'研究进展','Open source':'开源项目',Agents:'智能体',Robotics:'机器人',Multimodal:'多模态',Science:'科学应用',Products:'产品',Hardware:'硬件',Industry:'行业动态',Policy:'政策法规',Safety:'安全',Perspectives:'观点'}
const pressButton=(name,label,symbol='',style='',extra='')=>'<button type="button" data-news="'+name+'" class="'+style+'" '+extra+'>'+icon(symbol)+esc(label)+'</button>'
const pressDay=d=>new Date(d+'T12:00:00').toLocaleDateString('en-GB',{day:'numeric',month:'short',year:'numeric'}).toUpperCase()
const pressNumber=n=>n===1?'头版':'第 '+n+' 版'
function coverArt(story){
 const theme=story.topic
 const signal=['Multimodal','Models','Products','Perspectives'].includes(theme)
 const science=['Research','Science','Safety','Policy'].includes(theme)
 const base=signal?'#102d69':science?'#103d49':'#24285b'
 const mint=signal?'#6cf4df':science?'#97f7c3':'#a1afff'
 const gold=signal?'#ffbd76':science?'#ffc757':'#ffad87'
 let art=''
 for(let j=0;j<25;j++){
  let d=''
  for(let i=0;i<=110;i++){
   const x=i*6,dx=x-330,amp=Math.exp(-Math.pow((Math.abs(dx)-165)/70,2))
   const y=92+(j-12)*1.3+amp*(32+j*1.5)*Math.sin(x*.037+j*.106)+10*Math.sin(x*.019+j*.11)
   d+=(i?'L':'M')+x+','+y.toFixed(1)
  }
  art+='<path d="'+d+'" fill="none" stroke="url(#newsWave)" stroke-width="1.3" opacity="'+(.4+.5*Math.sin(Math.PI*j/25))+'"/>'
 }
 let mark
 if(science){
  mark=[0,60,120].map(a=>'<ellipse rx="64" ry="22" fill="none" stroke="#edfaff" stroke-width="2.5" transform="rotate('+a+')"/><circle r="6" fill="'+gold+'" transform="rotate('+a+') translate(64 0)"/>').join('')+'<circle r="15" fill="url(#newsWave)"/>'
 }else if(theme==='Open source'||theme==='Agents'){
  mark='<path d="M-27 -29L-60 0L-27 29M27 -29L60 0L27 29M10 -38L-10 38" fill="none" stroke="url(#newsWave)" stroke-width="10" stroke-linecap="round" stroke-linejoin="round"/>'
 }else{
  mark='<path d="M-97 0Q0 -94 97 0Q0 94 -97 0Z" fill="#d4e9ff"/><circle r="48" fill="'+base+'"/><circle r="42" stroke="'+mint+'" stroke-width="1.5" fill="none"/><circle r="28" fill="url(#newsIris)"/><circle r="15" fill="'+base+'"/><circle cx="13" cy="-12" r="7" fill="#c6eafe"/>'
 }
 return '<svg class="newsArt" viewBox="0 0 660 184" aria-hidden="true" style="background:'+base+'"><defs><linearGradient id="newsWave"><stop stop-color="'+mint+'"/><stop offset=".5" stop-color="#cdeaff"/><stop offset="1" stop-color="'+gold+'"/></linearGradient><linearGradient id="newsIris" x2=".4" y2="1"><stop stop-color="'+mint+'"/><stop offset="1" stop-color="'+gold+'"/></linearGradient></defs><g opacity=".22" stroke="#cdeaff" fill="none"><path d="M24 25H636M24 159H636M330 8V176" stroke-dasharray="2 6"/><circle cx="330" cy="92" r="73"/></g>'+art+'<g transform="translate(330 92)">'+mark+'</g><path d="M22 37V20H39 M621 20H638V37 M22 147V164H39 M621 164H638V147" fill="none" stroke="#cdeaff" stroke-width="2"/></svg>'
}
function dailyStory(origin=null){
 const host=document.createElement('section')
 host.id='frontStory'
 content.replaceChildren(host)
 let issue=null,seq=0,articleId='',position=0,making=false,menu=null
 const translated=new Set()
 const active=n=>host.isConnected&&n===seq
 const current=()=>issue&&issue.day===issue.today
 const tools=()=>pressButton('archive','往期报纸','history','outline')
 const front=()=>pressButton('today','今日头版','newspaper','soft')
 function closeMenu(focus=false){
  if(!menu)return
  const trigger=menu.previousElementSibling
  trigger.setAttribute('aria-expanded','false')
  menu.hidden=true;menu=null
  if(focus)trigger.focus()
 }
 host.clearTools=()=>{
  if(menu){closeMenu(true);return true}
  if(articleId){
   if(host.querySelector('.newsReader')?.dataset.legacy||!issue)showArchive().catch(e=>toast(e.message))
   else paint(true)
   return true
  }
  if(host.querySelector('#newsArchive')){if(issue)paint(true);else request('front');return true}
  return false
 }
 function navButtons(){
  const next=issue.has_next?'下一版':current()?'再来一版':''
  return (issue.number>1?pressButton('prev','上一版','chevron-left','outline'):'')+
   (next?pressButton('next',making?'正在选稿…':next,making?'loader-circle':'arrow-right','primary',making?'disabled':''):'')
 }
 function card(i){
  const s=issue.stories[i],x=byId(s.item),first=i===0
  const read=issue.opened.includes(s.item),zh=translated.has(s.item),reduced=issue.less.includes(s.topic)
  const category=newsTopics[s.topic]||s.topic
  const title=esc(s.title)
  return '<section class="pressStory" data-index="'+i+'" data-item="'+esc(s.item)+'">'+
   '<div class="pressMeta"><b>'+esc(s.topic)+'</b><span>'+esc(s.source)+'</span>'+
   (x?.done?'<span class="newsRead">已读</span>':read?'<span class="newsRead">已打开</span>':'')+
   '<button type="button" class="pressOpen" data-news="read" title="阅读全文" aria-label="阅读全文 · '+title+'">Read'+icon('arrow-right')+'</button>'+
   '<button type="button" class="pressMore" data-news="menu" aria-label="更多操作 · '+title+'" aria-expanded="false">'+icon('ellipsis')+'</button>'+
   '<div class="pressMenu" hidden>'+
    pressButton('chinese',zh?'收起中文':'查看中文导读','languages')+
    pressButton('less',reduced?'恢复推荐 · '+category:'少看这类 · '+category,reduced?'undo-2':'circle-minus')+
    pressButton('original','在浏览器打开原文','external-link')+
    '<small>发布于 '+esc(s.date)+'</small></div></div>'+
   (first?'<button type="button" class="pressCover" data-news="read" aria-label="阅读头条 · '+title+'">'+coverArt(s)+'</button>':'')+
   '<h2 class="newsHeadline readLine" lang="en" tabindex="0" data-i="0">'+readingWords(s.title)+'</h2>'+
   (s.deck?'<p class="newsDeck readLine" lang="en" tabindex="0" data-i="1">'+readingWords(s.deck)+'</p>':'')+
   (zh?'<div class="pressChinese">'+esc(s.reason)+'<button data-news="chinese" aria-label="收起导读">'+icon('x')+'</button></div>':'')+
   '</section>'
 }
 function paint(restore=false){
  seq++;articleId='';menu=null
  const list=issue.stories
  host.dataset.day=issue.today
  host.innerHTML='<div class="newsPaper"><div class="pressTop"><div><h1>The AI <em>Daily</em></h1>'+
   '<div class="newsDate">'+pressDay(issue.day)+'　/　'+pressNumber(issue.number)+'　/　'+list.length+' STORIES</div></div>'+
   '<div class="row">'+pressButton('quiz','阅读理解','list-checks','soft')+(!current()||issue.number>1?front():'')+tools()+navButtons()+'</div></div>'+
   '<div class="newsFlash" role="status" hidden></div>'+
   '<div class="newsLead'+(list.length===1?' single':'')+'">'+card(0)+(list.length>1?'<div class="newsRail">'+list.slice(1,3).map((s,i)=>card(i+1)).join('')+'</div>':'')+'</div>'+
   (list.length>3?'<div class="newsBriefs">'+list.slice(3).map((s,i)=>card(i+3)).join('')+'</div>':'')+
   '<div class="newsFoot"><small>'+icon('check-check')+' 本版已保存　·　已打开 '+issue.opened.length+' / '+list.length+
   (list.some(s=>!s.ai)?'　·　含本地排序，AI 选稿暂不可用':'')+'</small><small class="pressTip">点词查义，划句分析，点 Read 读原文</small><div class="row">'+navButtons()+'</div></div></div>'
  attachReadingTools(host,host.querySelector('.newsPaper'),frag=>{
   const story=list[+frag.closest('.pressStory').dataset.index],index=+frag.dataset.i
   return {row:index===0?story.title:story.deck,
           params:{unit:'press',day:issue.day,number:issue.number,id:story.item,index}}
  })
  icons()
  window.scrollTo(0,restore?position:0)
  if(origin){highlightOrigin(host,origin);origin=null}
 }
 function flash(message){
  const box=host.querySelector('.newsFlash')
  if(!box)return toast(message)
  box.textContent=message;box.hidden=false
 }
 async function request(op, params={}){
  const next=op==='next'
  if(next&&making)return
  const token=++seq
  closeMenu()
  if(next){
   making=true
   host.querySelectorAll('[data-news=next]').forEach(el=>{el.disabled=true;el.textContent='正在选稿…'})
   flash('正在挑选不同的新闻，本版已保存。')
  }else{
   making=false
   host.innerHTML='<div class="newsPaper pressLoading"><h1>The AI <em>Daily</em></h1><div class="row">'+icon('newspaper')+(op==='front'?'正在准备今天的英文报纸…':'正在翻页…')+'</div>'+tools()+'</div>'
   icons()
  }
  try{
   const data=await newsAPI(op,params)
   if(!active(token))return
   if(!data.stories.length){
    if(next){making=false;paint();flash('最近的报道里暂时没有更多合适的内容。你可以刷新订阅，或翻看往期。');return}
    host.dataset.day=data.today
    host.innerHTML='<div class="panel blank">近期暂无新稿。刷新订阅后再来看看。<div class="row">'+tools()+pressButton('today','重新选稿','refresh-cw','soft')+'</div></div>'
    icons();return
   }
   if(data.stories.some(s=>!byId(s.item)))await load()
   if(!active(token))return
   issue=data;making=false;position=0;paint()
  }catch(e){
   if(!active(token))return
   making=false
   if(issue){paint();flash(e.message);return}
   host.innerHTML='<div class="panel blank">'+esc(e.message)+'<div class="row">'+tools()+pressButton('today','重试','refresh-cw','soft')+'</div></div>';icons()
  }finally{
   if(token!==seq&&next)making=false
  }
 }
 async function showArchive(){
  const token=++seq
  if(!articleId&&!host.querySelector('#newsArchive'))position=window.scrollY
  const {issues,legacy,less}=await newsAPI('archive')
  if(!active(token))return
  articleId=''
  if(issue)issue.less=less
  const rows=issues.map(s=>'<button class="paperIndex" data-news="page" data-day="'+esc(s.day)+'" data-number="'+s.number+'"><time>'+esc(s.day)+'　'+pressNumber(s.number)+'</time><strong lang="en">'+esc(s.title)+'</strong><small>'+s.count+' 条</small>'+icon('chevron-right')+'</button>').join('')
  const old=legacy.map(s=>'<button class="paperIndex" data-news="legacy" data-legacy="'+esc(s.item)+'"><time>'+esc(s.day)+'</time><strong lang="en">'+esc(s.title)+'</strong>'+icon('chevron-right')+'</button>').join('')
  host.innerHTML='<div class="newsPaper" id="newsArchive"><div class="pressTop"><h2>往期报纸</h2><div class="row">'+(issue?pressButton('back','返回本版','arrow-left','outline'):'')+front()+'</div></div>'+
   (rows||'<p class="muted">暂时没有已保存的版面。</p>')+
   (old?'<h3>以前的单篇精选</h3>'+old:'')+
   (less.length?'<h3>已减少的分类</h3><div class="row">'+less.map(t=>pressButton('undo','恢复 · '+(newsTopics[t]||t),'undo-2','outline','data-topic="'+esc(t)+'"')).join('')+'</div>':'')+'</div>'
  icons();window.scrollTo(0,0)
 }
 function bottom(x,i){
  const last=i===issue.stories.length-1
  return '<div class="row newsEnd">'+pressButton('back','返回本版','arrow-left','outline')+'<div class="space"></div>'+
   pressButton('finish',last?'读完，返回本版':x.done?'下一篇':'读完，下一篇',last?'check':'arrow-right','primary')+'</div>'
 }
 async function read(i,legacy='',retry=false){
  const token=++seq
  if(!articleId&&!retry&&!legacy)position=window.scrollY
  closeMenu();making=false
  const key=legacy||issue.stories[i].item
  articleId=key
  if(!byId(key))await load()
  if(!active(token))return
  const x=byId(key)
  const back=pressButton(legacy?'archive':'back',legacy?'返回往期':'返回本版','arrow-left','outline')
  if(!x){host.innerHTML=back+'<p>资料已移除。</p>';icons();return}
  const story=legacy?null:issue.stories[i]
  host.innerHTML='<div class="newsReader" data-place="'+i+'" data-legacy="'+esc(legacy)+'"><div class="row newsActions">'+back+
   '<div class="space"></div>'+star(x)+btn('open','external-link','来源原文',key,'outline')+printButton(x)+
   btn('storyDone','check',x.done?'已完成':'标为完成',key,'soft')+'</div>'+
   '<div class="newsByline">'+esc(story?.source||x.source)+'　·　'+esc(story?.date||x.date)+'</div>'+
   '<h1 lang="en">'+esc(story?.original||x.title)+'</h1><div class="newsWarning"></div>'+
   '<div id="storyReader"><div class="panel blank" role="status">'+(x.sourcefile?'正在打开本地正文…':'正在获取英文原文…')+'</div></div>'+
   (legacy?'':bottom(x,i))+'</div>'
  icons();window.scrollTo(0,0)
  shibeiStudyText(host.querySelector('.newsReader h1'),{id:x.id,locator:{unit:'title'}})
  const warn=host.querySelector('.newsWarning'),reader=host.querySelector('#storyReader')
  try{
   const result=await newsAPI('open',{id:key})
   if(!active(token))return
   if(story&&!issue.opened.includes(key))issue.opened.push(key)
   if(result.article.label!=='英文正文'){
    warn.innerHTML='<div class="newsFlash">暂未获取到全文，以下是'+esc(result.article.label)+'。'+(result.warning?esc(result.warning)+'。':'')+'可打开来源原文阅读。'+pressButton('retry','重试','refresh-cw','link')+'</div>'
   }else{
    const item=byId(key)
    if(item)Object.assign(item,{sourcefile:true,offline:'正文已缓存',ready:true})
   }
   await storyReader(reader,x,result.article)
   icons()
  }catch(e){
   if(!active(token))return
   warn.innerHTML='<div class="newsFlash">'+esc(e.message)+pressButton('retry','重试','refresh-cw','link')+'</div>'
   reader.replaceChildren();icons()
  }
 }
 function toggle(el){
  const panel=el.nextElementSibling
  if(menu===panel){closeMenu(true);return}
  closeMenu()
  menu=panel;menu.hidden=false
  el.setAttribute('aria-expanded','true')
  panel.classList.remove('leftward','upward')
  const rect=panel.getBoundingClientRect()
  if(rect.left<8)panel.classList.add('leftward')
  if(rect.bottom>window.innerHeight-8&&rect.top>rect.height+50)panel.classList.add('upward')
  panel.querySelector('button').focus({preventScroll:true})
 }
 host.closeNewsMenu=where=>{if(menu&&!menu.parentElement.contains(where))closeMenu()}
 async function choose(el){
  const action=el.dataset.news,cardEl=el.closest('.pressStory'),i=Number(cardEl?.dataset.index)
  const s=issue?.stories[i]
  if(action==='menu'){toggle(el);return}
  closeMenu()
  if(action==='read')return read(i)
  if(action==='retry'){
   const block=el.closest('.newsReader')
   return read(+block.dataset.place,block.dataset.legacy,true)
  }
  if(action==='finish'){
   const block=el.closest('.newsReader'),place=+block.dataset.place
   const x=byId(articleId)
   el.disabled=true
   try{
    if(!x.done){await api('progress',{id:x.id,done:1});x.done=1;if(byId(x.id))byId(x.id).done=1}
    if(!block.isConnected)return
    if(place+1<issue.stories.length)return read(place+1)
    paint(true)
   }finally{el.disabled=false}
   return
  }
  if(action==='back'){paint(true);return}
  if(action==='archive'){making=false;return showArchive()}
  if(action==='legacy')return read(-1,el.dataset.legacy)
  if(action==='today')return request('front')
  if(action==='quiz')return window.openQuiz({unit:'press',day:issue.day,number:issue.number,title:'The AI Daily'})
  if(action==='page')return request('get',{day:el.dataset.day,number:+el.dataset.number})
  if(action==='prev')return request('get',{day:issue.day,number:issue.number-1})
  if(action==='next')return issue.has_next?request('get',{day:issue.day,number:issue.number+1}):request('next',{day:issue.day,number:issue.number})
  if(action==='original')return api('open',{id:s.item})
  if(action==='chinese'){
   if(translated.has(s.item))translated.delete(s.item);else translated.add(s.item)
   cardEl.outerHTML=card(i);icons()
   return
  }
  if(action==='less'||action==='undo'){
   const topic=el.dataset.topic||s.topic,enabled=action==='less'&&!issue.less.includes(topic)
   const {less}=await newsAPI('less',{topic,enabled})
   if(issue)issue.less=less
   if(!host.isConnected||!el.isConnected)return
   if(action==='undo'){el.remove();return showArchive()}
   if(cardEl.isConnected){
    host.querySelectorAll('.pressStory').forEach(node=>{
     const j=+node.dataset.index
     if(issue.stories[j].topic===topic)node.outerHTML=card(j)
    })
    icons()
   }
   toast(enabled?'以后少推荐「'+(newsTopics[topic]||topic)+'」。已保存的版面不变。':'已恢复推荐')
  }
 }
 host.onclick=e=>{
  const el=e.target.closest('[data-news]')
  if(el)choose(el).catch(err=>toast(err.message))
 }
 if(origin)request('get',{day:origin.locator.day,number:origin.locator.number})
 else request('front')
}
document.addEventListener('pointerdown',e=>$('#frontStory')?.closeNewsMenu?.(e.target))
document.addEventListener('focusin',e=>$('#frontStory')?.closeNewsMenu?.(e.target))
document.addEventListener('keydown',e=>{
 if(e.key==='Escape'&&!e.defaultPrevented&&!document.querySelector('dialog[open]')&&$('#frontStory')?.clearTools?.())e.preventDefault()
})
