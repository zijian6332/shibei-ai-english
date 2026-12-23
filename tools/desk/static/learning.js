'use strict'
// Mark only the lemma and spellings explicitly saved by the learner. Seeing
// another occurrence never creates an example or implies a particular sense.
let markedBook=null,collectedForms=new Set()
function markCollected(host){
 if(!host||!db?.words)return
 if(markedBook!==db.words){
  markedBook=db.words
  collectedForms=new Set()
  for(const w of markedBook){
   if(w.word)collectedForms.add(w.word.toLowerCase())
   for(const s of w.senses||[])for(const c of s.contexts||[]){
    if(c.raw)collectedForms.add(c.raw.toLowerCase())
   }
  }
 }
 for(const token of host.querySelectorAll('.term,.readLine .readWord,.pdfWords [data-w]')){
  const spelling=token.textContent.toLowerCase().replace(/^[^a-z]+|[^a-z]+$/g,'')
  token.classList.toggle('sbCollected',collectedForms.has(spelling))
 }
}
function sourcePracticeButton(id,label='本篇'){
 return '<button type="button" hidden data-act="practiceWords" data-id="'+esc(id)+'" data-scope="'+label+'" class="sourcePractice soft" title="临时练习，不改变复习排期"></button>'
}
let sourcePracticeSeq=0
window.refreshSourcePractice=async function(){
 const seq=++sourcePracticeSeq
 markCollected(document)
 if(!window.sourceWordCount)return
 const targets=[...document.querySelectorAll('#content .sourcePractice, dialog[open] .sourcePractice')]
 for(const id of new Set(targets.map(b=>b.dataset.id))){
  try{
   const count=await window.sourceWordCount(id)
   if(seq!==sourcePracticeSeq)return
   for(const b of targets)if(b.isConnected&&b.dataset.id===id){
    b.hidden=!count
    b.textContent='只练'+b.dataset.scope+' '+count+' 个词'
   }
  }catch(e){console.warn('暂时无法读取本篇生词数量',e.message)}
 }
}
// Shared selection tools for study prompts, answers, examples and evidence.
window.shibeiStudyText=function(host,source={},fragments=null){
 if(!host)return
 const text=host.textContent.trim()
 if(!text||!/[a-z]/i.test(text))return
 const id=source.id||'practice'
 host.classList.add('learnText')
 // Keep highlighted grammar spans intact and count repeated words across the whole sentence.
 if(fragments){
  for(const node of fragments)node.innerHTML=readingWords(node.textContent)
 }else host.innerHTML=readingWords(text)
 function show(anchor,word,quote){
  if(!quote)return
  ;(host.closest('dialog')?.querySelector('audio,video')||$('#player'))?.pause()
  const locator=source.locator||{unit:'excerpt'}
  StudyCards.popup(anchor,{kind:word?'word':'sentence',id,raw:word?.textContent,text:quote,
   occurrence:word?StudyCards.occurrence(host.querySelectorAll('.readWord'),word):1,
   page:source.page,start:source.start||0,locator,
   analyze:(mode,cache_only,upgrade)=>api('lesson',{id,unit:'excerpt',text:quote,mode,cache_only,upgrade}),
   onClose(){const s=getSelection();if(host.contains(s.anchorNode))s.removeAllRanges()}})
 }
 host.onmouseup=e=>{
  const sel=getSelection()
  if(e.button||sel.isCollapsed||!host.contains(sel.anchorNode)||!host.contains(sel.focusNode))return
  const chosen=sel.toString().trim()
  if(!chosen)return
  const range=sel.getRangeAt(0)
  const word=[...host.querySelectorAll('.readWord')].find(w=>w.textContent===chosen&&range.intersectsNode(w))
  show(word||range.startContainer.parentElement,word,word?text:chosen)
 }
 host.onclick=e=>{
  const word=e.target.closest('.readWord')
  if(!getSelection().isCollapsed){e.stopPropagation();return}
  if(word){e.stopPropagation();show(word,word,source.context||text)}
 }
}
function desktopAction(action){
 if(window.chrome?.webview){window.chrome.webview.postMessage(action);return}
 if(action==='mini'||action==='review'){
  if(!window.reviewPopup||window.reviewPopup.closed)window.reviewPopup=window.open('/#mini','shibeiMini','popup,width=356,height=196')
  else window.reviewPopup.focus()
 }
 else window.opener?.focus()
}
function highlightOrigin(host,src){
 const root=src.locator?.unit==='press'?[...host.querySelectorAll('.pressStory')].find(n=>n.dataset.item===src.id):host
 const lines=[...root?.querySelectorAll('.readLine')||[]]
 const group=new Map()
 for(const line of lines){
  const k=line.dataset.i
  if(!group.has(k))group.set(k,[])
  group.get(k).push(line)
 }
 const hits=[...group].filter(([,list])=>list.map(n=>n.textContent).join('').includes(src.text))
 const match=hits.find(([k])=>Number(k)===src.locator?.index)||(hits.length===1&&hits[0])
 if(!match)return toast('已打开来源，未能锁定原句。')
 for(const node of match[1])node.classList.add('originLine')
 match[1][0].scrollIntoView({block:'center'})
}
async function locateSource(src){
 if(location.hash==='#mini'){
  if(window.chrome?.webview)desktopAction('locate:'+encodeURIComponent(JSON.stringify(src)))
  else if(window.opener)window.opener.locateSource(src)
  return
 }
 StudyCards.close()
 if(dialog.open)dialog.close()
 if(src.id?.startsWith('pdf-')){
  go('papers')
  return openPaper(src.id,src)
 }
 if(src.locator?.unit==='press')return go('daily',{origin:src})
 const x=byId(src.id)
 if(!x)return toast('找不到原资料，仍可在卡片上看原句。')
 if(playable(x)){
  leave()
  await detail(x,false,Number(src.start)||0)
  if(!x.local)toast('原文件未下载，下载后可回听。')
 }else if(x.sourcefile){
  await readArticle(x)
  if(src.locator?.unit==='title')dialog.querySelector('form h2')?.classList.add('originLine')
  else highlightOrigin($('#localStory'),src)
 }else await detail(x,false)
}
async function restoreDrafts(e){
 const field=e.target,report=field.nextElementSibling
 let imported=0,skipped=0
 try{
  for(const f of field.files){
   if(f.size>8*1024*1024)throw Error('备份太大')
   const map=JSON.parse(await f.text())
   if(!map||typeof map!=='object'||Array.isArray(map))throw Error('请选择旧版拾贝的备份')
   for(const [key,value] of Object.entries(map)){
    if(typeof value!=='string'||!/^(?:(?:note|kind):[A-Za-z0-9]{24}|shibei:word:v1:\d+|shibei:sidebar-collapsed)$/.test(key))continue
    if(localStorage.getItem(key)!==null){skipped++;continue}
    localStorage.setItem(key,value);imported++
   }
  }
  report.textContent='导入 '+imported+' 条，保留已有的 '+skipped+' 条。'
 }catch(err){report.textContent='导入中止，已导入 '+imported+' 条。'+err.message}
}
async function desktopRoute(){
 if(location.hash==='#review')history.replaceState(null,'','#mini')
 const hash=location.hash
 document.body.classList.toggle('miniWindow',hash==='#mini')
 if(hash.startsWith('#locate:')){
  const src=JSON.parse(decodeURIComponent(hash.slice(8)))
  history.replaceState(null,'',location.pathname)
  if(!content.children.length)render()
  return locateSource(src)
 }
 if(hash==='#mini'){
  StudyCards.close()
  if(dialog.open)dialog.close()
  return go('review')
 }
 if(hash==='#papers')return go('papers')
 if(hash==='#daily')return go('daily')
 render()
}
