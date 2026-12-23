/* Shared, non-modal study cards for PDF selections, articles and subtitles. */
;(()=>{
'use strict'
function annotateArrow(card){
 const panel=card.querySelector('.scSyntax')
 if(!panel||card.hidden)return
 const start=panel.querySelector('.origin .uText')
 const end=panel.querySelector('.aim')
 if(!start||!end)return
 const svg=panel.querySelector('.pointer'), box=svg.getBoundingClientRect()
 function coords(node){
  const r=node.getBoundingClientRect()
  return {x:r.left+r.width/2-box.left,y:r.top-box.top-3,b:r.bottom-box.top+2,l:r.left-box.left,r:r.right-box.left}
 }
 const a=coords(start),b=coords(end)
 if(end.classList.contains('exact'))b.b+=2
 // Stay in the row gutters. A single arrowhead always faces the modified phrase.
 let path
 const dx=Math.sign(b.x-a.x)||1
 if(Math.abs(a.y-b.y)<4){
  const top=Math.min(a.y,b.y)-17,rad=Math.min(8,Math.abs(a.x-b.x)/2)
  path='M '+a.x+' '+a.y+' Q '+a.x+' '+top+' '+(a.x+rad*dx)+' '+top+' H '+(b.x-rad*dx)+' Q '+b.x+' '+top+' '+b.x+' '+b.y
 }else{
  const down=a.y<b.y
  const upper=down?a:b,lower=down?b:a
  const gap=lower.y-upper.b
  // Adjacent phrases can be connected through the empty space between rows.
  if(gap>0 && gap<=32){
   const from=down?{x:upper.x,y:upper.b}:a
   const to=down?b:{x:upper.x,y:upper.b}
   const mid=(from.y+to.y)/2
   const dir=Math.sign(to.x-from.x)||1,r=Math.min(5,Math.abs(to.x-from.x)/2)
   path='M '+from.x+' '+from.y+' V '+(mid+(down?-r:r))+' Q '+from.x+' '+mid+' '+(from.x+r*dir)+' '+mid+' H '+(to.x-r*dir)+' Q '+to.x+' '+mid+' '+to.x+' '+(mid+(down?r:-r))+' V '+to.y
  }else{
   const side=a.x+b.x<box.width?4:box.width-4
   const dir=side===4?1:-1,step=down?1:-1,r=7,y=a.y-15,z=b.y-15
   path='M '+a.x+' '+a.y+' Q '+a.x+' '+y+' '+(a.x-dir*r)+' '+y+' H '+(side+dir*r)+' Q '+side+' '+y+' '+side+' '+(y+step*r)+' V '+(z-step*r)+' Q '+side+' '+z+' '+(side+dir*r)+' '+z+' H '+(b.x-dir*r)+' Q '+b.x+' '+z+' '+b.x+' '+b.y
  }
 }
 svg.innerHTML='<defs><marker id="scArrowTip" markerUnits="userSpaceOnUse" markerWidth="10" markerHeight="10" refX="9" refY="5" orient="auto"><path d="M0 0 L10 5 L0 10 L2 5 Z" fill="#b65b12"/></marker></defs><path class="shaft" d="'+path+'" fill="none" stroke="#b65b12" stroke-width="1.9" stroke-linejoin="round" stroke-linecap="round" marker-end="url(#scArrowTip)"/>'
}

function caption(node,aim,format){
 // Highlight original substrings only. Never run replacements on generated HTML.
 const t=node.t, spans=[]
 let at=0
 for(const peer of node.peers||[]){
  const i=t.indexOf(peer,at)
  if(i<0)continue
  at=i+peer.length
  spans.push([i,at,'equal'])
 }
 if(aim&&node.anchor&&!spans.length){
  const i=t.indexOf(node.anchor)
  if(i>=0)spans.push([i,i+node.anchor.length,'exact aim'])
 }
 at=0
 let s=''
 for(const [i,j,cls] of spans){
  s+=format(t.slice(at,i))+'<span class="'+cls+'">'+format(t.slice(i,j))+'</span>'
  at=j
 }
 return '<span lang="en" class="uText'+(aim&&!spans.some(s=>s[2]==='exact aim')?' aim':'')+'">'+s+format(t.slice(at))+'</span>'
}
function diagram(lesson,part,format){
 const {units,rows,object}=lesson,u=units[part],target=u?.to
 function unit(i){
  const node=units[i],selected=part===i
  const classes=['scUnit',node.t.length<=4?'compactUnit':'',node.main?'essential':'',selected?'selectedUnit':'',selected&&target!=null?'origin':'',u?.groupEnd>part&&i>part&&i<=u.groupEnd?'inScope':'']
  return '<button type="button" class="'+classes.join(' ')+'" data-unit="'+i+'" aria-pressed="'+selected+'"'+(selected?' aria-describedby="scDetail"':'')+'>'+caption(node,i===target,format)+'</button>'
 }
 const lines=rows.map((row,j)=>'<div class="syntaxLine'+(object&&j===1?' objectGroup':'')+'">'+row.map(unit).join(' ')+'</div>').join(' ')
 let note=''
 if(u){
  const list=u.peers||u.parallel
  const explanation=list?
   '<div class="parallel">'+(u.shared||u.parallel?'<span class="shared">'+esc(u.shared||u.t)+'</span>':'')+'<span class="branches">'+list.map(p=>'<span>'+esc(p)+'</span>').join('')+'</span></div>':
   '<span class="roleHelp">'+esc(u.tip)+'</span>'
  note='<div id="scDetail" class="scDetail'+(list?' hasList':'')+(target!=null?' modifying':'')+'" aria-live="polite"><strong class="roleLabel">'+esc(u.role)+'</strong>'+explanation+'</div>'
 }
 return '<div class="scSyntax" aria-label="点击语块查看句子成分">'+lines+'<svg class="pointer" aria-hidden="true"></svg></div>'+note
}
function sentence(host,opts){
 const format=opts.formatText||esc
 let saved=!!opts.saved,saving=false
 let favorite=null,collecting=false,check=0
 const source={id:opts.id||'practice',text:opts.text,page:opts.page,start:opts.start||0,locator:opts.locator}
 let lesson=null,part=-1,message='',extra='',mode='',pending='',revision=0,closed=false
 const card=document.createElement('div')
 card.className='scSentence'
 host.replaceChildren(card)
 const resize=new ResizeObserver(()=>{annotateArrow(card);opts.onResize?.()})
 resize.observe(card)
 const tool=(action,image,title,label='')=>'<button type="button" data-card-action="'+action+'" aria-label="'+title+'" title="'+title+'">'+icon(image)+label+'</button>'
 function render(){
  const collectLabel=saved?'已加入句子本':saving?'加入中…':'加入句子本'
  const modeBtn=(key,image,label)=>'<button type="button" class="scMode" data-mode="'+key+'" aria-pressed="'+(mode===key)+'"'+(pending===key?' disabled':'')+'>'+icon(image)+label+'</button>'
  const header='<div class="gramhead">'+(opts.onBack?tool('back','arrow-left','返回单词'):'')+
    (lesson?'<strong>语法分析</strong>':modeBtn('grammar','braces','语法分析'))+
    (lesson?.legacy?tool('upgrade','refresh-cw','用新版 AI 重新分析'):'')+
    modeBtn('bilingual','languages',mode==='bilingual'?'收起译文':'译文')+
    modeBtn('explain','sparkles',mode==='explain'?'收起讲解':'AI 讲解')+
    '<span class="scSpace"></span>'+(opts.onAsk?tool('ask','message-circle-question','问 AI'):'')+
    tool('close','x','关闭')+'</div>'
  card.innerHTML=header+'<div class="scBody">'+(lesson?diagram(lesson,part,format):'<div lang="en" class="scQuote">'+format(opts.text)+'</div>')+'</div>'+
    (message?'<div class="scMessage" role="status">'+esc(message)+'</div>':'')+
    (extra?'<div class="scTranslation">'+esc(extra)+'</div>':'')+
    '<div class="scPlay">'+(opts.onPlay?tool('play','play','听整句','听整句')+tool('practice','mic','跟读','跟读'):'')+
    tool('collect',saved?'check':'plus',collectLabel,collectLabel)+
    (window.PatternShelf?tool('pattern',favorite?'check':'quote',favorite?'编辑收藏的句型':'收藏句型',favorite?'已收藏 · 编辑':collecting?'收藏中…':'收藏句型'):'')+'</div>'
  const collect=card.querySelector('[data-card-action="collect"]')
  collect.disabled=saving||saved
  collect.classList.toggle('saved',saved)
  icons()
  opts.onResize?.()
  annotateArrow(card)
 }
 async function checkFavorite(){
  const seq=++check
  try{
   const {row}=await api('patterns',{op:'status',...source})
   if(closed||seq!==check||collecting||row?.key===favorite?.key)return
   favorite=row
   render()
  }catch{} // The save action still works if this optional check failed.
 }
 async function request(key,cacheOnly=false){
  const seq=++revision
  if(!cacheOnly){
   extra='';message='';pending=''
   if(mode===key){mode='';render();return}
   mode=key
   if(key==='bilingual'&&lesson?.meaning){extra=lesson.meaning;render();return}
   message=key==='grammar'?'正在分析句子…':key==='bilingual'?'正在翻译…':'正在讲解…'
   pending=key;render()
  }
  try{
   const {result}=await opts.analyze(key,cacheOnly,!!lesson?.legacy&&key==='grammar')
   if(closed||seq!==revision)return
   if(!result&&cacheOnly)return
   if(key==='grammar'){
    if(!result?.units?.length||!result.rows?.length)throw Error('暂时无法分析这句话，请重试。')
    lesson=result;part=-1;mode=''
   }else extra=key==='bilingual'?result[0]:result
   message=''
  }catch(err){
   if(closed||seq!==revision||cacheOnly)return
   mode='';message=err.message||'请稍后重试。'
  }
  pending='';render()
 }
 card.addEventListener('click',async e=>{
  const b=e.target.closest('button')
  if(!b)return
  if(b.dataset.unit!=null){
   const i=+b.dataset.unit
   part=part===i?-1:i
   card.querySelector('.scBody').innerHTML=diagram(lesson,part,format)
   opts.onResize?.()
   annotateArrow(card)
   if(e.detail===0)card.querySelector('[data-unit="'+i+'"]').focus({preventScroll:true})
   const detail=card.querySelector('.scDetail')
   if(detail&&detail.getBoundingClientRect().bottom>host.getBoundingClientRect().bottom)
    detail.scrollIntoView({block:'nearest'})
  }else if(b.dataset.mode)request(b.dataset.mode)
  else switch(b.dataset.cardAction){
   case 'pattern':{
    if(collecting)return
    if(favorite){PatternShelf.open(favorite.key);return}
    ++check;collecting=true;render()
    try{
     const result=await api('patterns',{op:'save',...source})
     favorite=result.row
     PatternShelf.changed()
     shinePearl()
    }catch(err){message=err.message}
    finally{collecting=false;if(!closed)render()}
    break
   }
   case 'collect':{
    if(saving||saved)return
    saving=true;render()
    try{
     const result=await api('grammarReview',{op:'save',id:opts.id||'practice',text:opts.text,start:opts.start,
      page:opts.page,locator:opts.locator,focus:part})
     saved=true
     message=result.existing?'这句话已在句子本中。':'可在「词句收录」的「句子」里查看。'
     window.reviewChanged?.('sentence')
     shinePearl()
    }catch(err){message=err.message}
    finally{saving=false;if(!closed)render()}
    break
   }
   case 'upgrade':if(!pending)request('grammar');break
   case 'close':opts.onClose();break
   case 'back':opts.onBack();break
   case 'ask':opts.onAsk();break
   case 'play':opts.onPlay(false);break
   case 'practice':opts.onPlay(true);break
  }
 })
 render()
 if(window.PatternShelf){
  checkFavorite()
  window.addEventListener('patterns:changed',checkFavorite)
 }
 request('grammar',!opts.autoAnalyze)
 return {destroy(){closed=true;window.removeEventListener('patterns:changed',checkFavorite);resize.disconnect();card.remove()}}
}
function mount(host,opts){
 host.classList.add('studyCardHost')
 host.dataset.kind=opts.kind
 host.scrollTop=0
 return opts.kind==='word'?WordCard.mount(host,opts):sentence(host,opts)
}
let currentPopup
function close(){currentPopup?.()}
function popup(anchor,opts){
 close()
 const host=document.createElement('div'),modal=anchor.closest('dialog[open]')
 host.className='scPopup'
 host.setAttribute('role','dialog')
 ;(modal||document.fullscreenElement||document.body).append(host)
 const events=new AbortController(),signal=events.signal
 let controller,kind=opts.kind,side
 function dispose(){
  if(signal.aborted)return
  events.abort();controller?.destroy()
  host.remove();anchor.classList.remove('scChosen')
  currentPopup=null
  opts.onClose?.()
 }
 function position(){
  if(signal.aborted)return
  if(!anchor.isConnected||modal&&!modal.open){dispose();return}
  const r=anchor.getBoundingClientRect(),gap=10
  const top=Math.max(gap,r.top),bottom=Math.min(innerHeight-gap,r.bottom)
  const above=top-gap*2,below=innerHeight-bottom-gap*2
  const w=host.offsetWidth
  const x=Math.max(gap,Math.min(innerWidth-w-gap,r.left+(r.width-w)/2))
  if(!side||Math.max(above,below)>250&&(side==='above'?above:below)<180)
   side=below>=Math.min(kind==='word'?300:370,innerHeight*.55)||below>=above?'below':'above'
  const space=side==='above'?above:below
  host.style.maxHeight=Math.min(innerHeight-2*gap,Math.max(220,space))+'px'
  const y=side==='above'?top-gap-host.offsetHeight:bottom+gap
  host.style.left=x+'px'
  host.style.top=Math.max(gap,Math.min(innerHeight-gap-host.offsetHeight,y))+'px'
 }
 function show(next){
  controller?.destroy()
  kind=next;side=null
  anchor.classList.toggle('scChosen',kind==='word')
  host.setAttribute('aria-label',kind==='word'?'查词':'句子工具')
  controller=mount(host,{...opts,kind,onClose:dispose,onResize:position,
   onSentence:opts.analyze?()=>show('sentence'):null,
   onBack:opts.kind==='word'&&kind==='sentence'?()=>show('word'):null,
   autoAnalyze:opts.autoAnalyze||opts.kind==='word'})
  position()
 }
 currentPopup=dispose
 window.addEventListener('keydown',e=>{
  if(e.key==='Escape'){e.preventDefault();e.stopPropagation();dispose()}
 },{signal,capture:true})
 document.addEventListener('pointerdown',e=>{if(!host.contains(e.target))dispose()},{signal,capture:true})
 window.addEventListener('scroll',e=>{if(!host.contains(e.target))position()},{capture:true,signal})
 window.addEventListener('resize',position,{signal})
 document.addEventListener('fullscreenchange',dispose,{signal})
 modal?.addEventListener('close',dispose,{signal})
 show(kind)
 return dispose
}
function occurrence(nodes,word){
 let n=0
 for(const el of nodes){
  if(el.textContent.toLowerCase()===word.textContent.toLowerCase())n++
  if(el===word)return n
 }
 return 1
}
window.StudyCards={mount,popup,close,occurrence}
})()
