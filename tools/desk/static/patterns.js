/* The writing shelf has its own opt-in collection. Never search the reading
   library, review cards or example sentences here. */
;(()=>{
'use strict'
const call=(op,args={})=>api('patterns',{op,...args})
const channel=typeof BroadcastChannel==='function'?new BroadcastChannel('shibei-patterns'):null
let active=null
function refresh(){
 window.dispatchEvent(new Event('patterns:changed'))
 active?.refresh()
}
if(channel)channel.onmessage=refresh
function changed(){
 refresh()
 channel?.postMessage('updated')
}
const button=(action,label,image='',cls='',aria='')=>
 '<button type="button" data-pt="'+action+'" class="'+cls+'"'+(aria?' aria-label="'+esc(aria)+'" title="'+esc(aria)+'"':'')+'>'+icon(image)+esc(label)+'</button>'
function origin(row){
 const src=row.src||{}
 const where=src.page?'第 '+src.page+' 页':src.locator?.unit==='sentence'||src.start?fmt(src.start):''
 return [src.title,where].filter(Boolean).join(' · ')||'手动收藏'
}
function template(text){
 return text.split(/(\[(?![\d,\s–-]+\])[^\]\n]{1,80}\]|【[^】\n]{1,80}】)/g).map((s,i)=>i%2?'<mark>'+esc(s)+'</mark>':esc(s)).join('')
}
async function copy(text,output){
 try{await navigator.clipboard.writeText(text);return true}catch{
  const range=document.createRange()
  range.selectNodeContents(output)
  const sel=getSelection()
  sel.removeAllRanges();sel.addRange(range)
  try{if(document.execCommand('copy')){sel.removeAllRanges();return true}}catch{}
  return false
 }
}
function open(key,editorOnly=false){
 if(active){active.focus();return}
 window.StudyCards?.close()
 document.getElementById('paperReader')?.dismiss?.()
 document.getElementById('player')?.pause()
 const box=document.createElement('dialog')
 box.className='ptShelf'
 box.setAttribute('aria-labelledby','ptTitle')
 box.innerHTML='<div class="ptHead"><h2 id="ptTitle">'+icon('quote')+(editorOnly?'句型':'句型收藏')+'</h2><span class="space"></span>'+
  button('new','手动收藏','plus','soft')+button('close','','x','tiny','关闭句型收藏')+'</div>'+
  '<section class="ptFind"><label class="ptSearch">'+icon('search')+
  '<input type="search" placeholder="想怎么写？例如，对比两种方法的效果" aria-label="按写作用途或关键词找句型" maxlength="160"></label>'+
  '<div class="ptMeta"></div></section><div class="ptMsg" role="status" aria-live="polite"></div><div class="ptArea"></div>'
 document.body.append(box)
 box.showModal()
 build(box,{key,editorOnly})
}
function mount(host,onCount){
 const box=document.createElement('section')
 box.className='ptShelf ptInline'
 box.setAttribute('aria-label','收藏的句型')
 box.innerHTML='<div class="ptMeta"></div><div class="ptMsg" role="status" aria-live="polite"></div><div class="ptArea"></div>'
 host.replaceChildren(box)
 return build(box,{onCount})
}
// Reading and mini windows keep a temporary lookup. The full collection uses the page search.
function build(box,{key,editorOnly,onCount}){
 const inline=!!onCount
 const visible=()=>inline?box.isConnected:box.open
 const get=s=>box.querySelector(s)
 const query=inline?search:get('input'),area=get('.ptArea'),meta=get('.ptMeta'),msg=get('.ptMsg')
 const focus=()=>{if(visible()&&!editing){query.focus();query.select()}}
 let rows=[],epoch=0,timer,editing=false,working=false,composing=false
 function status(text='',problem=false){
  msg.classList.toggle('bad',problem);msg.textContent=text
 }
 function fail(e){
  if(visible())status(e.message||'未能读取收藏，请重试。',true)
 }
 function viewRecord(row,i){
  const pattern=row.pattern||row.text
  const src=row.src||{}
  const locate=src.id&&src.id!=='practice'
  const distinct=pattern.trim()!==row.text.trim()
  const originLink=locate?button('locate',origin(row),'arrow-up-right','ptOriginLink','回到原文'):
   '<small>'+esc(origin(row))+'</small>'
  return '<section class="ptEntry" data-pos="'+i+'">'+
   '<div class="ptRow">'+(row.intent?'<b>'+esc(row.intent)+'</b>':'')+'<span class="space"></span>'+
   button('edit','','pencil','tiny','编辑用途和句型')+button('remove','','bookmark-check','tiny','取消收藏')+'</div>'+
   '<div class="ptEnglish" lang="en">'+(row.pattern?template(pattern):esc(pattern))+'</div>'+
   '<div class="ptRow ptTools">'+(distinct?button('original','看原句','chevron-down','ptReveal'):originLink)+'<span class="space"></span>'+
   button('copy',row.pattern?'复制句型':'复制原句','copy','ptCopy')+'</div>'+
   (distinct?'<div class="ptSource" hidden><p lang="en">'+esc(row.text)+'</p><div class="ptRow">'+originLink+'</div></div>':'')+'</section>'
 }
 function setMode(edit){
  editing=edit
  get('.ptFind').hidden=edit
  get('[data-pt=new]').hidden=edit
  area.scrollTop=0
  status()
 }
 function loading(){
  ++epoch;clearTimeout(timer)
  area.replaceChildren();meta.textContent='正在查找…'
  status()
 }
 async function list(append=false,notice=''){
  if(editing||!visible())return
  clearTimeout(timer)
  const seq=++epoch,q=query.value.trim()
  const result=await call(q?'recommend':'browse',{q,limit:25,offset:append?rows.length:0})
  if(seq!==epoch||!visible())return
  const offset=append?rows.length:0
  if(!append){rows=[];area.replaceChildren();area.scrollTop=0}
  get('[data-pt=more]')?.remove()
  rows.push(...result.rows)
  onCount?.(result.total)
  meta.innerHTML=q?'<span>从 '+result.total+' 条收藏中找到 '+rows.length+' 条</span>'+button('clear','全部收藏'):
   inline?'':'<span>我的收藏 · '+result.total+'</span><small>只推荐你主动收藏的原句和句型</small>'
  if(!rows.length){
   area.innerHTML='<div class="ptEmpty">'+icon(q?'search':'bookmark-plus')+'<strong>'+(q?'收藏里没有匹配的表达':'先收一句你想学着写的话')+
    '</strong><span>'+(q?'换个关键词，或给已有收藏补上写作用途。':'在论文、字幕或文章里选中原句，点「收藏句型」。也可以手动添加。')+'</span></div>'
  }else{
   area.insertAdjacentHTML('beforeend',result.rows.map((r,i)=>viewRecord(r,offset+i)).join('')+
    (!q&&rows.length<result.matched?button('more','更多收藏','chevron-down','ptMore'):''))
   if(q)get('.ptEntry')?.classList.add('ptBest')
  }
  status(notice);icons()
 }
 function searchNow(){
  if(editing)return
  loading()
  if(!composing)timer=setTimeout(()=>list().catch(fail),140)
 }
 function editor(row=null){
  ++epoch;clearTimeout(timer)
  setMode(true)
  const manual=!row?.src?.id
  area.innerHTML='<form class="ptForm"><h3>'+(row?'整理句型':'手动收藏')+'</h3>'+
   (row?'<div class="ptQuote" lang="en">'+esc(row.text)+'</div>':
   '<label>英文原句或句型<textarea name="text" required rows="3" maxlength="2600" placeholder="粘贴英文原句，或输入带 [占位词] 的句型"></textarea></label>')+
   '<label>写作用途<input name="intent" maxlength="70" placeholder="例如，指出已有方法的局限"></label>'+
   '<label>可复用的句型<textarea name="pattern" rows="3" maxlength="1300" placeholder="可选，例如 We compare [方法 A] with [方法 B]."></textarea></label>'+
   '<div class="ptHint">'+button('slot','替换选中部分','brackets')+button('suggest','从原句提取','wand-sparkles')+'</div>'+
   (manual?'<label>出处<input name="source" maxlength="240" placeholder="可选，论文名或文章名"></label>':'<small>'+esc(origin(row))+'</small>')+
   '<div class="ptRow ptFoot">'+button('back','取消')+'<button type="submit" class="primary">'+(row?'保存修改':'确认收藏')+'</button></div></form>'
  const form=get('form'),fields=form.elements,pattern=fields.pattern,intent=fields.intent
  let ticket=0
  if(row){
   intent.value=row.intent||''
   pattern.value=row.pattern||''
   if(manual)fields.source.value=row.src.title||''
  }
  const source=()=>String(row?row.text:fields.text.value).trim()
  form.oninput=()=>{++ticket;status()}
  get('[data-pt=slot]').onclick=()=>{
   const a=pattern.selectionStart,b=pattern.selectionEnd
   if(!pattern.value&&source().length<=1300)pattern.value=source()
   pattern.focus()
   if(a===b){status('先在句型里选中要替换的部分。');return}
   if(pattern.value.length-(b-a)+5>1300){status('句型太长，请精简。',true);return}
   ++ticket;pattern.setRangeText('[替换项]',a,b,'select')
   pattern.setSelectionRange(a+1,a+4)
   status('可以把选中的字改成「方法」「数据集」等。')
  }
  get('[data-pt=suggest]').onclick=async()=>{
   const text=source()
   if(!text){fields.text?.focus();return status('请先输入英文原句。',true)}
   const seq=++ticket
   try{
    const p=await call('preview',{text})
    if(seq!==ticket||!form.isConnected)return
    const proposal=p.pattern||text
    if(proposal.length<=1300)pattern.value=proposal
    if(!intent.value.trim())intent.value=p.intent||''
    status(proposal.length>1300?'原句较长，可手动摘取需要的部分。':p.pattern?'已在本地提取，可继续调整。':'可以选中句型中的方法名或结果，再点「替换选中部分」。')
   }catch(e){if(seq===ticket)fail(e)}
  }
  form.onsubmit=async e=>{
   e.preventDefault()
   if(working)return
   if(!source()){status('请先填写原句或句型。',true);return}
   const d={intent:intent.value.trim(),pattern:pattern.value.trim()}
   if(manual)d.source=fields.source.value.trim()
   if(!row){
    if(!d.intent)delete d.intent
    if(!d.pattern)delete d.pattern
    d.text=source()
   }else d.key=row.key
   const submit=form.querySelector('[type=submit]')
   submit.disabled=working=true
   ++ticket
   try{
    const res=await call(row?'update':'save',d)
    changed()
    if(!box.open)return
    if(editorOnly){
     box.close()
     toast(res.existing?'已在收藏中，未重复添加。':row?'修改已保存。':'已收藏。')
     return
    }
    query.value=''
    setMode(false)
    await list(false,res.existing?'已在收藏中，未重复添加。':row?'修改已保存。':'已收藏。')
   }catch(err){fail(err)}
   finally{working=false;submit.disabled=false}
  }
  icons();(fields.text||intent).focus()
 }
 async function act(el){
  const action=el.dataset.pt
  if(working)return
  const entry=el.closest('.ptEntry'),row=entry&&rows[+entry.dataset.pos]
  switch(action){
   case 'new':editor();break
   case 'close':box.close();break
   case 'back':if(editorOnly){box.close();break}setMode(false);await list();focus();break
   case 'more':el.disabled=true;try{await list(true)}finally{el.disabled=false}break
   case 'clear':query.value='';await list();focus();break
   case 'edit':if(inline)open(row.key,true);else editor(row);break
   case 'original':{
    const detail=entry.querySelector('.ptSource')
    detail.hidden=!detail.hidden
    el.setAttribute('aria-expanded',String(!detail.hidden))
    el.innerHTML=icon(detail.hidden?'chevron-down':'chevron-up')+(detail.hidden?'看原句':'收起原句')
    icons()
    if(!detail.hidden)detail.scrollIntoView({block:'nearest'})
    break
   }
   case 'copy':{
    const ok=await copy(row.pattern||row.text,entry.querySelector('.ptEnglish'))
    status(ok?'已复制。':'已选中，请按 Ctrl+C 复制。')
    break
   }
   case 'locate':{
    if(!inline)box.close()
    try{await locateSource({...row.src,text:row.text})}catch(err){toast(err.message)}
    break
   }
   case 'remove':
    if(!el.dataset.confirm){
     el.textContent='确认取消收藏'
     el.dataset.confirm='1'
     el.classList.add('ptDelete')
     setTimeout(()=>{if(el.isConnected&&!el.disabled){delete el.dataset.confirm;el.classList.remove('ptDelete');el.innerHTML=icon('bookmark-check');icons()}},3500)
     return
    }
    el.disabled=true
    try{
     await call('remove',{key:row.key})
     changed()
    }finally{el.disabled=false}
    break
  }
 }
 const self={focus,searchNow,refresh(){
  if(!visible()||editing)return
  loading();list().catch(fail)
 }}
 box.addEventListener('click',e=>{
  const el=e.target.closest('[data-pt]')
  if(el)act(el).catch(fail)
 })
 if(inline){
  list().catch(fail)
  return self
 }
 active=self
 box.addEventListener('keydown',e=>{
  if(e.key==='Escape'&&!e.isComposing){
   e.stopPropagation()
   if(editorOnly&&!working)return
   if(working||editing||query.value){
    e.preventDefault()
    if(!working){if(editing)setMode(false);else query.value='';list().catch(fail);focus()}
   }
  }
 })
 query.addEventListener('compositionstart',()=>{composing=true})
 query.addEventListener('compositionend',()=>{composing=false;searchNow()})
 query.addEventListener('input',searchNow)
 query.addEventListener('keydown',e=>{
  if(!e.isComposing&&e.key==='Enter'){e.preventDefault();list().catch(fail)}
 })
 box.addEventListener('close',()=>{
  ++epoch;clearTimeout(timer)
  if(active===self)active=null
  box.remove()
 },{once:true})
 icons()
 if(key){
  setMode(true)
  call('status',{key}).then(({row})=>{
   if(!box.open||!editing)return
   if(row)editor(row)
   else if(editorOnly){box.close();toast('这条收藏已被移除。')}
   else{setMode(false);return list(false,'这条收藏已被移除。')}
  }).catch(fail)
 }else if(editorOnly)editor()
 else{focus();list().catch(fail)}
}
document.addEventListener('keydown',e=>{
 if(e.altKey&&(e.code==='KeyJ'||e.key?.toLowerCase()==='j')&&!e.ctrlKey&&!e.shiftKey&&!e.metaKey&&!e.isComposing&&!e.repeat){
  e.preventDefault()
  if(current||view==='review'||document.querySelector('dialog[open],.scPopup,.paperToolbar'))return open()
  if(!document.querySelector('.savedShelf .ptInline'))go('saved',{section:'patterns'})
  search.focus();search.select()
 }
},true)
window.PatternShelf={open,changed,mount,add:()=>open(null,true),count:()=>call('status').then(r=>r.total)}
})()
