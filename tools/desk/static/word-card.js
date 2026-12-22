/* The same compact dictionary, context and save controls in all three readers. */
;(() => {
 'use strict'
 const writes = new Map()
 const svg = name => name ? '<i data-lucide="'+name+'"></i>' : ''
 const btn = (a,icon,caption,cls='',title=caption,disabled=false) =>
  '<button type="button" data-a="'+a+'" class="'+cls+'" title="'+esc(title)+'" aria-label="'+esc(title)+'"'+
  (disabled?' disabled':'')+'>'+svg(icon)+esc(caption)+'</button>'
 const norm = t => String(t||'').trim().replace(/\s+/g,' ').toLowerCase()
 // Remember the display mode and respect previously saved custom definitions.
 function preferenceKey(raw,text,n) {
  let hash=2166136261
  for(const ch of JSON.stringify([norm(raw),norm(text),n])) hash=Math.imul(hash^ch.codePointAt(0),16777619)
  return 'shibei:word:v1:'+(hash>>>0)
 }
 function definitions(meaning) {
  const groups=[],defs=[]
  let group
  for(const line of meaning.split(/[；;\n]+/)){
   const match=line.trim().match(/^([a-z]{1,9}\.)\s*/i)
   const pos=match?.[1]||group?.pos||''
   const body=line.trim().slice(match?.[0].length||0)
   if(!body)continue
   if(!group||group.pos!==pos){group={pos,items:[]};groups.push(group)}
   for(const part of body.split(/[，、]/)){
    const text=part.trim()
    if(!text||group.items.some(d=>d.text===text))continue
    const d={text,index:defs.length,pos}
    defs.push(d);group.items.push(d)
   }
  }
  for(const d of defs)d.value=defs.some(other=>other!==d&&other.text===d.text)?d.pos+d.text:d.text
  return {groups,defs}
 }
 function mount(host,opts) {
  const {id,raw,text='',page=null,start=0,onResize,onAsk,onSentence,extra}=opts
  const occurrence=Number(opts.occurrence)||1
  const key=preferenceKey(raw,text,occurrence)
  const here={id,word:raw,text,occurrence}
  const root=document.createElement('div')
  root.className='wordCard'
  host.replaceChildren(root)
  let dead=false,busy='',utterance=null,issue=''
  let data,choice,formInfo,context,why
  const alive=()=>!dead&&root.parentNode===host
  const render=(html)=>{
   if(!alive())return
   root.innerHTML=html
   if(extra)root.append(extra)
   icons()
   onResize?.()
  }
  function stopSpeech(){
   if(!utterance)return
   utterance.onend=utterance.onerror=null
   utterance=null
   window.speechSynthesis?.cancel()
   root.querySelector('.speak')?.classList.remove('playing')
  }
  function destroy(){
   dead=true
   stopSpeech()
   root.remove()
  }
  function speak(){
   if(utterance){stopSpeech();return}
   try{
    const engine=window.speechSynthesis
    const u=new SpeechSynthesisUtterance(raw)
    const voices=engine.getVoices().filter(v=>/^en\b/i.test(v.lang))
    const local=voices.find(v=>v.localService&&v.lang==='en-US')||voices.find(v=>v.localService)
    if(local)u.voice=local
    u.lang=local?.lang||'en-US';u.rate=.85
    u.onend=()=>{utterance=null;root.querySelector('.speak')?.classList.remove('playing')}
    u.onerror=()=>{u.onend();if(alive())toast('暂时无法发音，请检查系统英文语音。')}
    utterance=u
    root.querySelector('.speak')?.classList.add('playing')
    engine.speak(u)
   }catch{stopSpeech();toast('当前浏览器不支持朗读。')}
  }
  function senses(term){
   const known=db.words.find(w=>norm(w.word)===norm(term))
   return known?.senses|| (known?.meaning?[{meaning:known.meaning,contexts:[known]}]:[])
  }
  function entriesHere(term){
   return senses(term).filter(s=>s.contexts?.some(c=>
    text&&norm(c.text)===norm(text)&&Number(c.occurrence||1)===occurrence&&
    (!c.media_id||c.media_id===id)&&(!page||c.page===page||!c.page&&(!c.video||c.video.endsWith('第 '+page+' 页')))&&
    (c.start==null||Number(c.start)===Number(start))))
  }
  const savedHere=term=>entriesHere(term).map(s=>s.meaning)
  function metadata(){
   if(norm(data.lemma)!==norm(choice.term))return {pos:'',ipa:''}
   const pos=choice.type==='ai'?data.context_pos:
    choice.type==='one'?formInfo.defs.find(d=>d.value===choice.value)?.pos:data.pos
   return {pos:pos||'',ipa:data.ipa||data.context_ipa||''}
  }
  function alreadySaved(){
   const {pos,ipa}=metadata()
   return entriesHere(choice.term).some(s=>{
    const matches=s.meaning===choice.value||pos&&s.pos===pos&&
     (s.meaning===pos+choice.value||choice.value===pos+s.meaning)
    return matches&&(choice.type!=='ai'||(!pos||pos===s.pos)&&(!ipa||s.ipa))
   })
  }
  function setEntry(entry){
   data={...data,...entry}
   formInfo=definitions(data.meaning)
  }
  function remember(c){
   try{localStorage.setItem(key,JSON.stringify({term:c.term,type:c.type}))}catch{}
  }
  function restore(){
   let meta
   try{meta=JSON.parse(localStorage.getItem(key))}catch{}
   const term=(data.choice&&meta?.type==='edit'&&meta.term)||data.lemma
   const value=data.choice||savedHere(term).at(-1)||context||data.meaning
   const selected=data.choice&&meta?.type
   const single=formInfo.defs.some(d=>d.value===value)
   const type=selected==='edit'?'edit':selected==='one'&&single?'one':
    selected!=='dict'&&context&&context===value?'ai':value===data.meaning?'dict':single?'one':'edit'
   return {type,term,value}
  }
  function choose(type,value,term=data.lemma){
   issue=''
   const next=choice={type,term,value}
   draw()
   if(!text||!value)return
   // Serialize rapid clicks so an older reply cannot replace the last selection.
   const task=(writes.get(key)||Promise.resolve()).then(async()=>{
    try{
     await api('contextChoice',{...here,meaning:value})
     remember(next)
    }catch(e){
     if(alive()&&choice===next){issue='本句释义未记住。'+e.message;draw()}
    }
   })
   writes.set(key,task)
   task.finally(()=>{if(writes.get(key)===task)writes.delete(key)})
  }
  async function aiSense(){
   if(!context||data.incomplete){
    busy='ai';issue='';draw()
    try{
     const result=await api('context',here)
     if(!alive())return
     context=result.result
     data.context_pos=result.pos||data.pos
     data.context_ipa=result.ipa||data.ipa
     data.incomplete=!!result.incomplete
     why=result.why||''
     if(!context)throw Error()
    }catch{
     if(alive()){busy='';issue='暂时无法获取语境义，请稍后重试。';draw()}
     return
    }
    busy=''
   }
   choose('ai',context)
   if(data.incomplete){issue='暂时没能确认完整的词性和读音。';draw()}
  }
  async function addToDictionary(){
   if(busy)return
   busy='add';issue='';draw()
   try{
    const added=await api('addToDictionary',here)
    if(!alive())return
    setEntry(added)
   }catch(err){issue='未能加入词库。'+err.message}
   finally{busy='';if(alive())draw()}
  }
  async function save(){
   if(!choice.value)return
   if(alreadySaved())return
   const current=choice,details=metadata()
   busy='save';issue='';draw()
   const task=(writes.get(key)||Promise.resolve()).then(async()=>{
    await api('word',{id,raw,text,occurrence,page,start,locator:opts.locator,word:current.term,meaning:current.value,source:current.type,...details})
    remember(current)
   })
   writes.set(key,task.catch(()=>{}))
   const job=writes.get(key)
   try{
    await task
    try{await load()}catch{issue='已收录，重新打开后可查看更新。'}
    if(alive()&&['missing','review'].includes(data.source)&&norm(data.lemma)===norm(current.term)){
     try{setEntry(await api('lookup',here))}catch{ /* The review book is already saved. */ }
    }
    window.reviewChanged?.('word')
    if(alive()){shinePearl();toast('已收录 · '+current.term)}
   }catch(e){issue='未能确认收录。'+e.message}
   finally{
    if(writes.get(key)===job)writes.delete(key)
    busy='';if(alive())draw()
   }
  }
  function head(){
   const ipa=String(data?.ipa||data?.context_ipa||'').trim().replace(/^[\[/]+|[\]/]+$/g,'').replace(/[;；]\s*/g,', ')
   const lemma=ipa&&norm(raw)!==norm(data.lemma)?esc(data.lemma)+' ':''
   return '<div class="wcRow"><div class="wcName"><h2>'+esc(raw)+'</h2><span class="wcPronounce">'+
    (ipa?'<span class="ipa">'+lemma+'['+esc(ipa)+']</span>':'')+
    btn('speak','volume-2','','small speak'+(utterance?' playing':''),'听发音')+'</span></div>'+
    (onAsk?btn('ask','message-circle-question','','small','问 AI'):'')+
    btn('close','x','','small','关闭卡片')+'</div>'
  }
  function draw(){
   if(!alive())return
   const {term,value,type}=choice,ai=type==='ai',custom=type==='edit'
   const prior=savedHere(term),same=alreadySaved()
   const info=metadata()
   const incomplete=ai&&data.incomplete
   const canAdd=ai&&['missing','review'].includes(data.source)&&!incomplete
   const personal=data.source==='personal'
   const savedPos=data.source==='review'&&formInfo.defs.length===1?data.context_pos:''
   const {groups,defs}=formInfo
   const meanings=(ai||custom||!defs.length)?
    '<div class="wcSense">'+(ai||custom?'<span class="aiLabel">'+(ai?svg('sparkles')+'本句':'自定')+'</span>':'')+
    (ai&&info.pos?'<span class="pos">'+esc(info.pos)+'</span>':'')+
    '<strong>'+esc(value||'词典暂未收录，点「AI 语境义」查这个词。')+'</strong></div>':
    groups.map(g=>'<div class="wcSense">'+(g.pos||savedPos?'<span class="pos">'+esc(g.pos||savedPos)+'</span>':'')+'<div>'+
     g.items.map(d=>defs.length===1?'<strong>'+esc(d.text)+'</strong>':
      '<button type="button" class="def" data-def="'+d.index+'" title="选用这个释义" aria-pressed="'+(type==='one'&&value===d.value)+'"'+(busy?' disabled':'')+'>'+esc(d.text)+'</button>').join('<span class="sep"> / </span>')+'</div></div>').join('')
   const saveLabel=busy==='save'?'收录中':same?'已收录':prior.length?'更新收录':'收录'
   const saveHint=same?'这个义项已收录，原句仅作例句':prior.length?'补充这个词的释义，仍只复习一个词':'收录到个人词书，句子可以单独收录'
   const contextButton=canAdd?
    btn('add','book-plus',busy==='add'?'加入中…':'加入词库','tint','加入个人词库，暂不安排复习',!!busy):
    ai&&!incomplete?btn('dict','book-open','词典义','tint','词典义',!!busy):
    btn('ai','sparkles',busy==='ai'?'查询中…':incomplete?'补全信息':'AI 语境义','tint',
     incomplete?'用 AI 补全缺少的词性或音标':'AI 语境义',!!busy||!text)
   render(head()+'<div class="mean"><div class="mainmean">'+meanings+
    (personal?'<span class="bankStatus">'+svg('book-check')+'已加入个人词库</span>':'')+
    (norm(term)!==norm(raw)?'<div class="subtle">收录为 '+esc(term)+'</div>':'')+'</div></div>'+
    (ai&&why?'<div class="note">'+esc(why)+'</div>':'')+
    (issue?'<div class="wcError" role="status">'+esc(issue)+'</div>':'')+
    '<div class="actions">'+contextButton+
    (onSentence?btn('sentence','text-select','看整句','plain'):'')+
    '<div class="wcSpacer"></div>'+btn('save',same?'bookmark-check':'bookmark',saveLabel,same?'saved':'primary',value?saveHint:'请先获取释义',!!busy||same||!value)+'</div>'+
    (custom&&data.meaning?'<div class="revert">'+btn('dict','','恢复词典义','small','恢复词典义',!!busy)+'</div>':''))
  }
  root.onclick=e=>{
   const b=e.target.closest('button')
   if(!b||b.disabled||extra?.contains(b))return
   if(b.dataset.def!==undefined){
    const v=formInfo.defs[+b.dataset.def].value
    if(choice.type==='one'&&choice.value===v)choose('dict',data.meaning)
    else choose('one',v)
    return
   }
   switch(b.dataset.a){
    case 'close':opts.onClose?opts.onClose():destroy();break
    case 'speak':speak();break
    case 'sentence':onSentence?.();break
    case 'ask':onAsk?.();break
    case 'save':save();break
    case 'ai':aiSense();break
    case 'add':addToDictionary();break
    case 'dict':choose('dict',data.meaning);break
   }
  }
  async function init(){
   try{
    const pending=writes.get(key)
    if(pending)await pending
    const response=await (!pending&&opts.lookup||api('lookup',{word:raw,text,occurrence}))
    if(!alive())return
    setEntry({...response,lemma:response.lemma||raw,meaning:response.meaning||''})
    context=data.context||''
    why=data.why||''
    choice=restore();draw()
   }catch(e){
    if(alive())render(head()+'<div class="wcError" role="status">无法查词。'+esc(e.message)+'</div>')
   }
  }
  render(head()+'<div class="subtle">正在查词…</div>')
  init()
  return {destroy}
 }
 window.WordCard={mount}
})()
