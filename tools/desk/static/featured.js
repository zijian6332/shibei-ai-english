'use strict'
function articleTools(x){
 return btn('quiz','list-checks','阅读理解',x.id,'soft')+sourcePracticeButton(x.id)+star(x)+detailResources(x,false)
}
async function readArticle(x){
 modal('离线阅读','<h2>'+esc(x.title)+'</h2><small>'+esc(x.source)+' · '+esc(x.date)+'</small><div id="localStory"></div>',null,null,articleTools(x))
 shibeiStudyText(dialog.querySelector('form h2'),{id:x.id,locator:{unit:'title'}})
 dialog.classList.add('reader','wideReader')
 dialog.addEventListener('close',()=>dialog.classList.remove('reader','wideReader'),{once:true})
 await storyReader($('#localStory'),x)
}
async function storyReader(host,x,article=null){
 if(!host)return
 host.innerHTML='<small>正在读取本地内容…</small>'
 const {rows,label,blocks}=article||await api('reading/'+x.id)
 if(!host.isConnected)return
 const words=rows.reduce((n,s)=>n+s.split(/\s+/).length,0)
 host.innerHTML='<section class="panel storyText">'+bar('<h2>'+esc(label)+'</h2>','<small>'+words+' 词</small>')+
 '<div class="proseBody" lang="en"></div></section>'
 refreshSourcePractice()
 const list=host.querySelector('.proseBody')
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
  if(article){
   const img=make('img')
   img.alt=run.alt||'原文配图';img.loading='lazy';img.referrerPolicy='no-referrer'
   img.onerror=()=>img.replaceWith(b)
   img.src=run.image
   return img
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
     frag.innerHTML=readingWords(part)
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
 attachReadingTools(host,list,frag=>({
  row:rows[+frag.dataset.i],
  params:{id:x.id,unit:'reading',index:+frag.dataset.i}
 }))
}
function readingWords(text){
 return text.split(/(\b[a-zA-Z]+(?:['’-][a-zA-Z]+)*\b)/g)
  .map((part,i)=>i%2?'<span class="readWord">'+esc(part)+'</span>':esc(part)).join('')
}
// The article and newspaper share the same study tools. Each supplies its own
// original text and identifier so an edited headline never uses the article's offsets.
function attachReadingTools(host,list,source){
 markCollected(list)
 function open(frag,word,selection){
  const {row,params}=source(frag)
  const text=selection&&row.includes(selection)?selection:row
  const scope=frag.closest('.pressStory')||list
  const parts=[...scope.querySelectorAll('.readLine[data-i="'+params.index+'"]')]
  if(!word)parts.forEach(el=>el.classList.add('chosenLine'))
  const occurrence=word?StudyCards.occurrence(parts.flatMap(el=>[...el.querySelectorAll('.readWord')]),word):1
  host.dismiss=StudyCards.popup(word||frag,{
   kind:word?'word':'sentence',id:params.id,raw:word?.textContent,text,occurrence,locator:params,
   analyze:(mode,cache_only,upgrade)=>api('lesson',{upgrade,...params,mode,text,cache_only,
    unit:mode==='grammar'&&text!==row?'excerpt':params.unit}),
   onClose(){
    parts.forEach(el=>el.classList.remove('chosenLine'))
    const sel=window.getSelection()
    if(sel?.rangeCount&&list.contains(sel.anchorNode))sel.removeAllRanges()
   }
  })
 }
 function lineAt(node){
  return (node.nodeType===Node.ELEMENT_NODE?node:node.parentElement)?.closest('.readLine')
 }
 function selectText(){
  const sel=window.getSelection()
  if(!sel?.rangeCount||sel.isCollapsed||!list.isConnected)return
  const r=sel.getRangeAt(0)
  if(!list.contains(r.commonAncestorContainer))return
  const first=lineAt(r.startContainer),last=lineAt(r.endContainer)
  const chosen=sel.toString().replaceAll('↗','').trim()
  if(!first||!chosen)return
  const word=[...first.querySelectorAll('.readWord')].find(w=>w.textContent===chosen&&r.intersectsNode(w))
  if(word)open(first,word)
  else open(first,null,last&&first.dataset.i===last.dataset.i&&first.closest('.pressStory')===last.closest('.pressStory')?chosen:null)
 }
 list.addEventListener('mouseup',e=>{if(!e.button&&!e.target.closest('button,a'))selectText()})
 list.addEventListener('touchend',()=>setTimeout(selectText,90))
 list.onclick=e=>{
  if(e.target.closest('a,button')||!window.getSelection().isCollapsed)return
  const frag=e.target.closest('.readLine')
  if(frag)open(frag,e.target.closest('.readWord'))
 }
 list.onkeydown=e=>{
  if(e.key==='Enter'&&e.target.matches('.readLine'))open(e.target)
 }
}
