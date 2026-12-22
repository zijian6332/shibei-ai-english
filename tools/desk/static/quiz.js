'use strict'
;(()=>{
const levels=['入门','标准','挑战']
const tips=['找出材料直接提到的信息。','换个说法，考主旨、细节和因果。','比较证据，判断哪些结论能成立。']
const letters='ABCD'
const button=(action,label,cls='',extra='')=>'<button type="button" data-quiz="'+action+'" class="'+cls+'" '+extra+'>'+label+'</button>'
const line=(left,right)=>'<div class="qBar">'+left+right+'</div>'
const pane=(n,text,cls='')=>'<span class="qStudy '+cls+'" data-source="'+n+'" lang="en">'+esc(text)+'</span>'
const stamp=(a,b)=>fmt(a)+' – '+fmt(b)

window.openQuiz=function openQuiz(options){
 if(document.getElementById('shibeiQuiz'))return
 const ref=options.unit==='press'?{unit:'press',day:options.day,number:options.number}:{id:options.id}
 const box=document.createElement('dialog')
 box.id='shibeiQuiz'
 box.setAttribute('aria-label','篇章理解')
 box.innerHTML='<div class="qTop"><strong>'+icon('book-open-check')+'篇章理解</strong>'+
   '<span class="qHint">点词查义，划句看语法</span>'+button('close',icon('x'),'','aria-label="关闭练习"')+'</div>'+
   '<div class="qColumns"><section class="qMaterial"></section><section class="qPractice"></section></div>'
 const left=box.querySelector('.qMaterial'),right=box.querySelector('.qPractice')
 let source,media,stopAt=null,frame,timer,listen=false,sub=false
 let level=0,count=3,edition=1,params,questions=[],picks=[],pos=0,review=false,cached=false,score=0
 const request=(op,data={})=>api('quiz',{...ref,op,...data})
 const saveKey='shibei:quiz:'+JSON.stringify(ref)
 let draft=null
 function remember(){
  if(!params||review||questions[0]?.answer!==undefined)return
  draft={params,picks,pos,questions}
  try{localStorage.setItem(saveKey,JSON.stringify(draft))}catch{}
 }
 function resume(){
  if(!draft)return
  ;({params,picks,pos,questions}=draft)
  count=params.count;level=levels.indexOf(params.level);edition=params.edition;cached=true
  task()
 }
 function studyText(host){
  for(const node of host.querySelectorAll('.qStudy')){
   const row=source.rows[+node.dataset.source]
   const locator=ref.unit==='press'?{...ref,index:row.index}:
    row.index!==undefined?{unit:'reading',index:row.index}:undefined
   window.shibeiStudyText(node,{id:row.id||source.id,title:row.title||source.title,
    kind:source.kind,page:row.page,start:row.start||0,locator})
  }
 }
 function waiting(message){
  right.innerHTML='<div class="qWait" role="status">'+icon('loader-circle')+esc(message)+'</div>'
  icons()
 }
 function failure(err,action){
  right.innerHTML='<div class="qWait"><p role="alert">'+esc(err.message||'暂时无法加载练习。')+'</p>'+
   button(action,'重试','primary')+(action==='source'?'':button('setup','调整题目'))+'</div>'
 }
 function cancelStop(){
  cancelAnimationFrame(frame)
  clearTimeout(timer)
  stopAt=null
 }
 function watch(){
  if(stopAt===null||!media)return
  cancelAnimationFrame(frame);clearTimeout(timer)
  if(media.currentTime>=stopAt-.015){
   media.pause()
   cancelStop()
  }else if(!media.paused){
   frame=requestAnimationFrame(watch)
   timer=setTimeout(watch,Math.max(24,1000*(stopAt-media.currentTime)/media.playbackRate))
  }
 }
 function playRange(a,b){
  if(!media)return
  cancelStop()
  media.currentTime=a;stopAt=b
  media.play().then(watch).catch(err=>{
   if(box.open&&err.name!=='AbortError')left.querySelector('.qMediaError').textContent='播放失败，可以展开英文字幕继续。'
  })
 }
 function controls(){
  const b=left.querySelector('[data-quiz="sub"]')
  if(!b)return
  b.textContent=sub?'收起英文字幕':'展开英文字幕'
  b.setAttribute('aria-expanded',String(sub))
  left.querySelector('.qOriginal').hidden=!sub
 }
 function buildSource(){
  listen=['视频','播客'].includes(source.kind)
  const rows=source.rows
  let body='',group=null,page=0
  for(const [n,row] of rows.entries()){
   if(group!==row.group){
    if(group!==null)body+='</p>'
    group=row.group
    if(row.page&&row.page!==page){
     page=row.page
     body+='<div class="qPage">第 '+page+' 页</div>'
    }
    body+='<p>'
    if(listen&&source.media)body+=button('cue:'+n,fmt(row.start),'qTime')
   }
   body+=pane(n,row.text,source.kind==='报纸'&&row.index===0?'qLine qHeadline':'qLine')+' '
  }
  body+='</p>'
  const captions=source.auto_sub?' · 本机自动字幕'+(source.excerpt_minutes?' · 前 '+esc(source.excerpt_minutes)+' 分钟':''):''
  left.innerHTML='<div class="qType">'+icon(listen?'headphones':'book-open')+
   esc(source.kind)+captions+(source.kind==='论文'?' · 英文正文节选':source.sampled?' · 节选':'')+'</div><h2>'+esc(source.title)+'</h2>'+
   (source.media?'<'+source.media+' controls preload="metadata" src="/media/'+encodeURIComponent(source.id)+'"></'+source.media+'>'+
    '<div class="qMediaError" role="status"></div>'+line(button('sub','展开英文字幕','outline'),button('speed','1.0×','soft'))+
    '<div class="qProof"></div>':listen?'<p class="qHint">本地原声不可用，可对照英文字幕练习。</p>':'')+
   '<div class="qOriginal" lang="en">'+body+'</div>'
  media=left.querySelector('video,audio')
  if(media){
   for(const event of ['timeupdate','playing','ratechange'])media.addEventListener(event,watch)
   media.addEventListener('ended',cancelStop)
   media.addEventListener('error',()=>{
    if(box.open)left.querySelector('.qMediaError').textContent='本地原声不可用，可以展开英文字幕继续。'
   })
   controls()
  }
  studyText(left)
 }
 function showProof(focus=false){
  const panel=left.querySelector('.qProof')
  if(panel)panel.replaceChildren()
  for(const el of left.querySelectorAll('.qMarked'))el.classList.remove('qMarked')
  if(!review)return
  const proof=questions[pos].proof
  for(const n of proof)left.querySelector('.qLine[data-source="'+n+'"]').classList.add('qMarked')
  if(panel){
   const [a,b]=range()
   panel.innerHTML=line('<b>答案依据</b>',button('listen',icon('repeat')+'重听 '+stamp(a,b),'soft'))+
     '<p>'+proof.map(n=>pane(n,source.rows[n].text)).join(' ')+'</p>'
   studyText(panel)
   left.scrollTop=0
  }
  const target=panel||left.querySelector('.qMarked')
  if(focus)target.scrollIntoView({block:'center',behavior:'smooth'})
  else if(!panel)left.scrollTop+=target.getBoundingClientRect().top-left.getBoundingClientRect().top-left.clientHeight*.35
 }
 function range(){
  const proof=questions[pos].proof
  return [source.rows[proof[0]].start,source.rows[proof[proof.length-1]].end]
 }
 function proofLabel(proof){
  if(media)return '重听依据'
  if(source.kind!=='论文')return '定位原文'
  const rows=proof.map(n=>source.rows[n])
  const first=rows[0].page,last=rows[rows.length-1].endPage
  return '定位第 '+first+(first===last?'':'–'+last)+' 页'
 }
 async function loadSource(){
  waiting('正在读取英文材料…')
  try{
   source=await request('source')
   if(!box.open)return
   try{
    const d=JSON.parse(localStorage.getItem(saveKey))
    if(d?.params?.version===source.version&&d.questions?.length===d.params.count&&
      d.picks?.length===d.params.count&&d.questions?.[d.pos])draft=d
   }catch{}
   buildSource()
   setup()
  }catch(err){if(box.open)failure(err,'source')}
 }
 const choices=(items,current,action)=>'<div class="qChoices">'+items.map((label,i)=>
  button(action+':'+i,label,'','aria-pressed="'+(current===i)+'"')).join('')+'</div>'
 const heading=()=>listen?'听力理解':'阅读理解'
 function setup(){
  review=false
  showProof()
  const changes=edition>1?'<p class="qHint">换一组会重新出题。</p>':''
  right.innerHTML=line('<h2>'+heading()+'</h2>','<small>英文单选 · 每题四个选项</small>')+
   (draft?button('resume','继续上次练习 · 已答 '+draft.picks.filter(v=>v>=0).length+' / '+draft.picks.length,'soft'):'')+
   '<h3>难度</h3>'+choices(levels,level,'level')+'<p class="qHint">'+tips[level]+'</p>'+
   '<h3>题量</h3>'+choices(['1 题','2 题','3 题','4 题','5 题'],count-1,'count')+
   '<div class="qNotice">交卷后查看中文解析和'+(media?'对应原声':'原文依据')+'。'+
   (source.auto_sub?'自动字幕可能有识别误差，请以原声为准。':'')+
   (source.sampled?'材料较长，本组取自左侧节选。':'')+
   (source.kind==='论文'?'开始时会将练习用的英文片段发给已配置的 AI，不上传 PDF。':'')+'</div>'+
   changes+button('start','开始练习 '+icon('arrow-right'),'primary qStart')
  right.scrollTop=0
  icons()
 }
 async function start(){
  params={version:source.version,level:levels[level],count,edition}
  waiting('正在准备英文单选题…')
  try{
   const data=await request('start',params)
   if(!box.open)return
   questions=data.questions
   cached=data.cached
   picks=questions.map(()=>-1)
   pos=0;review=false
   task()
  }catch(err){if(box.open)failure(err,'start')}
 }
 function navigation(){
  const n=questions.length,done=picks.filter(i=>i>=0).length
  const nav=questions.map((q,i)=>{
   const result=review?(q.answer===picks[i]?'ok':'bad'):''
   const badge=review?(result==='ok'?' ✓':' ×'):''
   return button('jump:'+i,(i+1)+badge,result||(picks[i]>=0?'filled':''),'aria-pressed="'+(pos===i)+'"')
  }).join('')
  return '<div class="qSteps" aria-label="题号">'+nav+'<small>'+
    (review?'解析':done+' / '+n+' 已答')+(cached?' · 本地缓存':'')+'</small></div>'
 }
 function footer(){
  const n=questions.length,done=!picks.includes(-1)
  if(review){
   const retry=score<n?button('retry',icon('rotate-cw')+'只练错题 '+(n-score),'outline'):button('setup','调整题目','outline')
   return line(retry,n===1?button('close','完成','primary'):button('advance',pos===n-1?'回到第 1 题':'下一题 '+icon('arrow-right'),'soft'))
  }
  return line(pos>0?button('prev',icon('arrow-left')+'上一题'):'<small>点字母作答</small>',
   done?button('submit','交卷看解析','primary'):
   pos<n-1?button('advance',(picks[pos]<0?'先跳过':'下一题')+' '+icon('arrow-right'),picks[pos]<0?'soft':'primary'):
   picks[pos]<0?'<small>请先选一项</small>':button('blank','去答剩下的题','primary'))
 }
 function task(){
  remember()
  const q=questions[pos],picked=picks[pos],anchor=review?q.proof[0]:q.anchor
  const label=review?'答对 '+score+' / '+questions.length:heading()+' · '+levels[level]
  const answers=q.options.map((text,j)=>{
   const marked=picked===j,correct=review&&j===q.answer
   const cls=review?(correct?'ok':marked?'bad':''):marked?'filled':''
   const choice=review?'<span class="qLetter">'+letters[j]+'</span>':
    button('pick:'+j,letters[j],'qLetter','aria-label="选择 '+letters[j]+'" aria-pressed="'+marked+'"')
   return '<div class="qOption '+cls+'">'+choice+pane(anchor,text)+
    (review&&(correct||marked)?'<small>'+(correct?'✓ 正确':'× 你选的')+'</small>':'')+'</div>'
  }).join('')
  const why=review?'<div class="qReason">'+line('<b class="'+(q.answer===picked?'ok':'bad')+'">'+
   (q.answer===picked?'答对了':'你选了 '+letters[picked]+'，正确答案是 '+letters[q.answer])+'</b>',
   button(media?'listen':'proof',proofLabel(q.proof),'soft'))+'<p>'+esc(q.why)+'</p></div>':''
  right.innerHTML=line('<h2>'+label+'</h2>',button(review?'again':'setup',review?'再来一组':'调整题目'))+
    navigation()+'<div class="qStem">'+pane(anchor,q.stem)+'</div>'+
    '<div class="qAnswers">'+answers+'</div>'+why+'<div class="qFooter">'+footer()+'</div>'
  right.scrollTop=0
  studyText(right)
  showProof()
  icons()
 }
 function choose(j){
  picks[pos]=j
  remember()
  right.querySelectorAll('.qOption').forEach((el,i)=>{
   el.classList.toggle('filled',i===j)
   el.querySelector('.qLetter').setAttribute('aria-pressed',String(i===j))
  })
  right.querySelector('.qSteps').outerHTML=navigation()
  right.querySelector('.qFooter').innerHTML=footer()
  icons()
 }
 async function submit(){
  if(picks.includes(-1))return
  if(questions[0].answer===undefined){
   waiting('正在核对答案…')
   try{
    const result=await request('grade',{...params,picks})
    if(!box.open)return
    questions=result.questions
    score=result.score
   }catch(err){if(box.open)failure(err,'submit');return}
  }else score=questions.filter((q,i)=>q.answer===picks[i]).length
  review=true
  draft=null
  try{localStorage.removeItem(saveKey)}catch{}
  pos=Math.max(0,questions.findIndex((q,i)=>q.answer!==picks[i]))
  task()
 }
 function retry(){
  // Keep the order if an explanation refers to a particular letter or position.
  questions=questions.filter((q,i)=>q.answer!==picks[i]).map(q=>{
   const fixed=/[A-D](?:项|选项)|选项\s*[A-D]|第\s*[一二三四1234]\s*(?:个|项)|\b[A-D]\b/.test(q.why)
   const shift=fixed?0:1+Math.floor(Math.random()*3)
   return {...q,options:q.options.slice(shift).concat(q.options.slice(0,shift)),answer:(q.answer+4-shift)%4,anchor:q.proof[0]}
  })
  picks=questions.map(()=>-1)
  review=false;pos=0;cached=true
  task()
 }
 box.addEventListener('click',event=>{
  const target=event.target.closest('[data-quiz]')
  if(!target)return
  const [action,v]=target.dataset.quiz.split(':'),i=+v
  if(['jump','advance','prev','again','setup','retry','submit','blank'].includes(action)&&stopAt!==null){
   media.pause();cancelStop()
  }
  switch(action){
   case 'close':box.close();break
   case 'resume':resume();break
   case 'source':loadSource();break
   case 'setup':setup();break
   case 'again':edition++;setup();break
   case 'level':level=i;edition=1;setup();break
   case 'count':count=i+1;edition=1;setup();break
   case 'start':start();break
   case 'jump':pos=i;task();break
   case 'pick':choose(i);break
   case 'prev':pos--;task();break
   case 'advance':pos=(pos+1)%questions.length;task();break
   case 'blank':pos=picks.indexOf(-1);task();break
   case 'submit':submit();break
   case 'retry':retry();break
   case 'proof':showProof(true);break
   case 'sub':sub=!sub;controls();break
   case 'speed':media.playbackRate=media.playbackRate===1?.8:1;target.textContent=media.playbackRate.toFixed(1)+'×';break
   case 'listen':playRange(...range());break
   case 'cue':playRange(source.rows[i].start,source.rows[i].end);break
  }
 })
 box.addEventListener('close',()=>{
  cancelStop()
  if(media){media.pause();media.removeAttribute('src');media.load()}
  box.remove()
 },{once:true})
 window.StudyCards?.close()
 document.getElementById('player')?.pause()
 document.body.append(box)
 box.showModal()
 loadSource()
}
})()
