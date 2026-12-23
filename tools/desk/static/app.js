'use strict'
const $=s=>document.querySelector(s), content=$('#content'), side=$('#sidebar'), dialog=$('#dialog'), search=$('#search')
const esc=v=>String(v??'').replace(/[&<>"']/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]))
const icon=n=>n?' <i data-lucide="'+n+'"></i>':''
const icons=()=>lucide.createIcons()
const btn=(a,i,label='',id='',cls='',tip='')=>`<button type="button" class="${cls}" data-act="${a}" data-id="${esc(id)}" title="${esc(tip||label)}" aria-label="${esc(tip||label)}">${icon(i)}${esc(label)}</button>`
const bar=(l,r='')=>`<div class="bar">${l}${r}</div>`
function detailMore(actions){
 return actions?`<details class="detailMore"><summary aria-label="更多操作" title="更多操作">${icon('ellipsis')}更多</summary><div class="detailMoreActions">${actions}</div></details>`:''
}
function detailToolbar(left,actions,extra=''){
 return `<div class="detailToolbar"><div class="detailToolbarBack">${left}</div><div class="detailToolbarActions">${actions}${extra}</div></div>`
}
document.addEventListener('click',e=>{
 for(const menu of document.querySelectorAll('.detailMore[open]')){
  if(!menu.contains(e.target)||e.target.closest('.detailMoreActions button'))menu.open=false
 }
})
document.addEventListener('keydown',e=>{
 if(e.key!=='Escape')return
 const menu=document.querySelector('.detailMore[open]')
 if(menu){e.preventDefault();e.stopPropagation();menu.open=false;menu.querySelector('summary').focus()}
},true)
const fmt=t=>[Math.floor(t/60),Math.floor(t%60)].map(v=>String(v).padStart(2,'0')).join(':')
const kinds=['视频','播客','博客','资讯'], levels={beginner:'入门',intermediate:'进阶',advanced:'挑战'}
const symbols={'视频':'film','播客':'headphones','论文':'file-text','博客':'notebook-text','资讯':'newspaper'}
const tabs={today:['house','今日学习'],daily:['sparkles','AI 前沿'],papers:['book-open-text','论文精读'],all:['library-big','资料库'],star:['star','我的收藏'],saved:['notebook-tabs','词句收录']}
let db,view='today',current='',filters={},timer,tick=0,lines=[],active=-1,loop=-1,scroll=0
const byId=id=>db.items.find(x=>x.id===id)
const group=id=>db.groups.find(x=>x.id===Number(id))
const under=(id,g)=>id==g||(group(id)?.parent&&under(group(id).parent,g))
const paths=g=>(g.parent?paths(group(g.parent))+' / ':'')+g.name
const inGroup=(x,id)=>x.groups.some(n=>under(n,id))
const latest=()=>db.items.map(x=>x.day||'').sort().at(-1)
const running=k=>db.tasks[k]?.running
function toast(t){
 if(dialog.open&&$('#err')){$('#err').textContent=t;return}
 const e=$('#toast');e.textContent=t;e.style.display='block';clearTimeout(timer);timer=setTimeout(()=>e.style.display='none',3600)
}
async function api(route,data){
 const res=await fetch('/api/'+route,data?{method:'POST',headers:{'Content-Type':'application/json','X-Study':'1'},body:JSON.stringify(data),keepalive:route==='progress'}:{})
 if(!res.headers.get('content-type')?.includes('application/json'))throw Error('请求失败，请检查本地服务和日志')
 const d=await res.json();if(!res.ok)throw Error(d.error);return d
}
async function load(){db=await api('state')}
const sidebarToggle=$('#toggle'),drawerWidth=matchMedia('(max-width:940px)')
const sidebarKey='shibei:sidebar-collapsed'
let compactSidebar=false
let sidebarMotionTimer
try{compactSidebar=localStorage.getItem(sidebarKey)==='1'}catch{}
function stopSidebarMotion(){
 clearTimeout(sidebarMotionTimer)
 document.documentElement.classList.remove('sidebarMotion')
}
function animateSidebar(){
 clearTimeout(sidebarMotionTimer)
 document.documentElement.classList.add('sidebarMotion')
 sidebarMotionTimer=setTimeout(stopSidebarMotion,300)
}
function syncSidebar(){
 const drawer=drawerWidth.matches
 const expanded=drawer?side.classList.contains('visible'):!compactSidebar
 document.documentElement.classList.toggle('compactSide',!drawer&&compactSidebar)
 const label=drawer?(expanded?'关闭菜单':'打开菜单'):(expanded?'收起侧栏':'展开侧栏')
 sidebarToggle.setAttribute('aria-expanded',String(expanded))
 sidebarToggle.setAttribute('aria-label',label)
 sidebarToggle.title=label+' · Ctrl+Shift+S'
}
function closeDrawer(){
 if(side.classList.contains('visible')&&drawerWidth.matches)animateSidebar()
 side.classList.remove('visible')
 syncSidebar()
}
sidebarToggle.onclick=()=>{
 animateSidebar()
 if(drawerWidth.matches)side.classList.toggle('visible')
 else{
  compactSidebar=!compactSidebar
  try{localStorage.setItem(sidebarKey,compactSidebar?'1':'0')}catch{}
 }
 syncSidebar()
}
drawerWidth.addEventListener('change',()=>{
 stopSidebarMotion()
 side.classList.remove('visible')
 syncSidebar()
})
document.addEventListener('pointerdown',e=>{
 if(side.classList.contains('visible')&&!dialog.open&&!side.contains(e.target)&&!sidebarToggle.contains(e.target))closeDrawer()
})
document.addEventListener('keydown',e=>{
 if(e.ctrlKey&&e.shiftKey&&!e.altKey&&!e.metaKey&&e.code==='KeyS'&&!e.isComposing&&$('#page>header').offsetHeight&&!document.querySelector('dialog[open],.scPopup')){
  e.preventDefault()
  if(!e.repeat)sidebarToggle.click()
  return
 }
 if(e.key==='Escape'&&side.classList.contains('visible')&&!document.querySelector('dialog[open],.scPopup')){
  e.preventDefault();closeDrawer();sidebarToggle.focus()
 }
},true)
syncSidebar()
// Only hide the in-page control once the desktop frame acknowledges it.
if(window.chrome?.webview&&location.hash!=='#mini'){
 const bridge=window.chrome.webview
 bridge.addEventListener('message',e=>{
  if(e.data==='sidebar:ready')document.documentElement.classList.add('nativeSidebar')
  if(e.data==='sidebar:toggle'&&!document.querySelector('dialog[open]')&&$('#page>header').offsetHeight)sidebarToggle.click()
 })
 new ResizeObserver(([entry])=>bridge.postMessage(entry.contentRect.height?'sidebar:on':'sidebar:off')).observe($('#page>header'))
}
// Keep the logo mounted while navigation and study progress update.
const pearlLogo=$('#pearlLogo')
let pearlTimer
function shinePearl(){
 clearTimeout(pearlTimer)
 pearlLogo.classList.add('showPearl')
 pearlTimer=setTimeout(()=>pearlLogo.classList.remove('showPearl'),1050)
}
pearlLogo.addEventListener('pointerenter',e=>{
 if(e.pointerType!=='mouse')return
 clearTimeout(pearlTimer)
 pearlLogo.classList.add('showPearl')
})
pearlLogo.addEventListener('pointerleave',e=>{
 if(e.pointerType==='mouse')pearlLogo.classList.remove('showPearl')
})
pearlLogo.addEventListener('click',()=>{
 if(!pearlLogo.classList.contains('showPearl'))shinePearl()
 else for(const spark of pearlLogo.querySelector('.pearlSpark').getAnimations())spark.currentTime=0
})
if(!drawerWidth.matches)shinePearl()
function groupTags(parent=null){
 return db.groups.filter(g=>g.parent===parent).map(g=>btn('go','',g.name,'g'+g.id,'groupTag '+(view==='g'+g.id?'chosen':''),paths(g))+groupTags(g.id)).join('')
}
function nav(){
 function tab(k,name,i){
  const selected=view===k||(k==='all'&&view.startsWith('g'))
  return `<button class="nav ${selected?'active':''}" data-act="go" data-id="${k}" title="${esc(name)}" aria-label="${esc(name)}"${selected?' aria-current="page"':''}>${icon(i)}<span>${esc(name)}</span></button>`
 }
 $('#sidebarNav').innerHTML=Object.entries(tabs).map(([k,[i,l]])=>tab(k,l,i)).join('')+
 `<div class="space"></div><div class="tools">
 <button class="nav" data-act="settings" title="设置" aria-label="设置">${icon('settings')}<span>设置</span></button></div>`
}
function settings(){
 const failed=db.feeds.filter(f=>f.error).length
 modal('设置','<div class="settingsLinks">'+
 btn('reviewSettings','sliders-horizontal','单词卡设置')+
 btn('pressSettings','newspaper','AI 前沿')+
 btn('feeds','rss','管理订阅 · '+db.feeds.length+' 个来源'+(failed?' · '+failed+' 个异常':''))+
 btn('resourcesSettings','folder','资料管理')+
 btn('llmSettings','brain-circuit','AI 模型')+'</div>'+
 '<small class="settingsVersion">拾贝 0.3.0</small>')
}
async function pressSettings(){
 const settingsForm=dialog.querySelector('form')
 await pressSettings.pending
 const {count,counts}=await api('press',{op:'preferences'})
 if(!dialog.open||dialog.querySelector('form')!==settingsForm)return
 const options=counts.map((n,i)=>{
  return '<label><input type="radio" name="count" value="'+n+'" '+(n===count?'checked':'')+'><span class="pressAmountTile"><b>'+['少','中','多'][i]+'</b><span>'+n+' 篇</span></span></label>'
 }).join('')
 modal('AI 前沿','<fieldset class="pressAmount"><legend>每日文章数量</legend><div class="pressAmountChoices">'+options+'</div></fieldset>'+
  '<small>每天一版，调整后从下次出刊起生效。<span class="pressAmountStatus" role="status"></span></small>')
 const group=dialog.querySelector('.pressAmount'),status=dialog.querySelector('.pressAmountStatus'),error=dialog.querySelector('#err')
 error.setAttribute('role','alert')
 let confirmed=count,revision=0
 group.onchange=e=>{
  const value=Number(e.target.value),request=++revision
  status.textContent='正在保存…';error.textContent=''
  // Send preference changes in selection order, including when the dialog is reopened.
  pressSettings.pending=(pressSettings.pending||Promise.resolve()).then(async()=>{
   try{
    confirmed=(await api('press',{op:'preferences',count:value})).count
    if(request===revision)status.textContent='已保存'
   }catch(err){
    if(request!==revision)return
    group.querySelector('input[value="'+confirmed+'"]').checked=true
    status.textContent='';error.textContent='保存失败，请重试。'+err.message
    if(!dialog.open)toast(error.textContent)
   }
  })
 }
}
const star=x=>btn('star','star','',x.id,'tiny '+(x.star?'star':''),x.star?'取消收藏':'收藏')
const badge=x=>levels[x.level]?`<span class="badge ${x.level}">${levels[x.level]}</span>`:''
const playable=x=>['视频','播客'].includes(x.kind)
let playWhenReady=''
function playButton(x){
 if(!playable(x))return ''
 if(x.local)return btn('play','play','播放',x.id,'link')
 return btn('listenNow','download',running(x.id)?'下载中…':'下载并播放',x.id,'link')
}
function card(x){
 return `<article data-act="detail" data-id="${x.id}" tabindex="0" role="link">
 ${x.cover?`<div class="cover"><img loading="lazy" src="/cover/${x.id}" alt=""><span class="duration">${fmt(x.duration)}</span><div class="track" style="width:${x.done?100:Math.min(100,x.position*100/x.duration)}%"></div></div>`:''}
 <div class="body"><div class="meta">${icon(symbols[x.kind])}${esc(x.source)} · ${esc(x.kind)}<div class="space"></div>${x.done?'已完成':esc(x.date||'')}</div><h3>${esc(x.title)}</h3>
 <div class="row">${badge(x)}<span class="meta">${esc(x.series)}</span><div class="space"></div>${playButton(x)}${star(x)}${btn('edit','folder-plus','',x.id,'tiny','编辑与归入合集')}</div></div></article>`
}
function nextPick(x,home=false){
 const {pick,preview,profile,ratings,today}=db.listen
 const chosen=pick.item===x.id
 const waiting=running('listen')
 const fresh=byId(pick.item)
 const arrived=!home&&fresh&&fresh.id!==x.id&&fresh.local&&!fresh.done&&x.done
 const heading=x.kind==='播客'?'播客收听':chosen?(pick.day===today?(pick.slot?'加练推荐':'每日听力'):pick.day+' 推荐'):'听力反馈'
 const explain=chosen?pick.why:(x.wpm?'原速约 '+x.wpm+' 词/分 · 建议 '+x.pace+'×':'')
 const feedback=x.kind==='播客'?'':['hard','right','easy'].map((k,i)=>btn('feedback','',['有点难','正合适','太简单'][i],k,ratings[x.id]===k?'soft':'outline')).join('')
 const suggestion=arrived?fresh:preview
 const label=waiting?'正在获取英文字幕和视频…':(suggestion.title?(suggestion.local?'下一条已下载 · ':'下一条 · ')+suggestion.title:'从英文视频中继续挑选')
 const next=arrived?btn('switch','play','开始学习',fresh.id,'primary'):btn('next','skip-forward',waiting?'正在准备…':preview.local?'学习下一条':'下载下一条',x.id,'soft')
 return `<div class="coach">
 ${!home&&feedback?'<div class="row rating"><small>这条听起来</small>'+feedback+btn('profile','info','','','link','为什么推荐')+'</div>':''}
 ${x.done||arrived||waiting?'<div class="row upnext"><div class="space">'+esc(label)+'</div>'+next+'</div>':home?'<p>每天最多准备一条，学完后可按需加练。</p>':''}
 ${db.tasks.listen?.error?'<p class="error">'+esc(db.tasks.listen.error)+'</p>':''}
 </div>`
}
function repaintCoach(){
 const x=byId(current)
 if(x&&$('#coach')){$('#coach').innerHTML=nextPick(x);icons()}
}
function explainPick(){
 const p=db.listen.profile
 modal('为什么推荐这条视频',`<h3>${esc(p.level)} · 目标约 ${p.target} 词/分</h3><p>${p.count?'最近 '+p.count+' 条视频有学习或收藏记录，其中 '+p.completed+' 条已完成。':'先按听力入门推荐，学习几次后会逐步调整。'} 这是练习速度的估计值。</p>
 <p>优先选择时长适中、有英文字幕的 AI 视频。根据字幕估算原速、长词比例和建议倍速，结合词汇难度与近期主题排序。</p>
 <p>「有点难」会降低目标速度，「太简单」会提高目标速度。「正合适」让难度保持接近。重听、查词次数和完成情况起辅助作用。下一条会重新计算。</p>
 <small>学习记录在本机处理。AI 分类使用公开视频标题和一小段英文字幕。每天最多预下载一条。上一条没学完时继续学习，完成后可按需下载下一条。</small>`)
}

function home(){
 const local=db.items.filter(x=>x.local&&x.kind==='视频')
 const chosen=local.find(y=>y.id===db.listen.pick.item)
 const x=chosen||local.filter(x=>!x.done&&x.position>0).sort((a,b)=>b.touched-a.touched)[0]||local.find(x=>!x.done&&x.source==='TED-Ed')||local.find(x=>!x.done)||local[0]
 const news=db.items.filter(y=>y.kind==='播客'&&!y.done).sort((a,b)=>Number(b.position>0)-Number(a.position>0)||Number(b.local)-Number(a.local)||(b.date||'').localeCompare(a.date||''))
 const hero=x?`<div class="hero">${x.cover?'<img src="/cover/'+x.id+'" alt="">':''}<span class="eyebrow">${icon('headphones')} ${x.done?'已完成':x.position?'继续学习':chosen&&db.listen.pick.day!==db.listen.today?'上次推荐':chosen&&db.listen.pick.slot?'加练推荐':'今日精听'}</span><h2>${esc(x.title)}</h2><small>${esc(x.source)}　·　${fmt(x.duration)}　·　${x.zh?'中英字幕':x.subtitle?'英文字幕':'本地视频'}</small><div>${btn('play','play',x.position&&!x.done?'从 '+fmt(x.position)+' 继续':x.done?'再听一次':'开始学习',x.id)}</div></div>`:''
 content.innerHTML=bar('<h1>今日学习</h1>','<span class="date">'+new Date().toLocaleDateString('zh-CN',{month:'long',day:'numeric',weekday:'long'})+'</span>')+
 `<div class="home"><div>${hero}${chosen&&(x.done||running('listen'))?nextPick(x,true):''}<div class="section">${bar('<h2>本地视频</h2>',btn('local','arrow-right','查看全部','','link'))}</div><div class="grid">${local.filter(y=>y!==x).sort((a,b)=>Number(a.done)-Number(b.done)||b.touched-a.touched||String(b.date||'').localeCompare(a.date||'')).slice(0,4).map(card).join('')}</div></div>
 <div>
 <div class="panel">${bar('<div class="row"><span class="glyph purple">'+icon('sparkles')+'</span><h2>播客收听</h2></div>',btn('podcasts','chevron-right','全部','','link'))}
 ${news.slice(0,3).map(y=>`<button class="news" data-act="detail" data-id="${y.id}"><span class="meta">${esc(y.source)} · ${esc(y.kind)}</span><h3>${esc(y.title)}</h3><p>${esc(y.date)} · ${y.local?(y.position?'继续收听':'本地可播'):'按需下载'}</p></button>`).join('')||'暂无未听播客'}</div></div></div>`
}
const opts=(arr,v)=>arr.map(t=>`<option value="${esc(t)}" ${t===v?'selected':''}>${esc(t)}</option>`).join('')
function libraryRow(x){
 const details=[x.source,x.kind,x.date,x.done?'已完成':x.position?'学习中':x.ready?'已下载':''].filter(Boolean)
 return `<article class="resource" data-act="detail" data-id="${x.id}" tabindex="0" role="link">
 <div class="mediaMark">${x.cover?'<img alt="" loading="lazy" src="/cover/'+x.id+'">':icon(symbols[x.kind])}</div>
 <div class="space"><h3>${esc(x.title)}</h3><small>${esc(details.join('　·　'))}</small></div>
 <div class="row">${playable(x)?btn(x.local?'play':'listenNow',x.local?'play':'download','',x.id,'tiny link',x.local?'播放':'下载并播放'):''}${star(x)}${btn('edit','folder-plus','',x.id,'tiny','编辑与归入合集')}</div></article>`
}
function listing(){
 const g=group(view.slice(1)), mode=filters.mode||'全部'
 const modes={'全部':()=>true,'视频':x=>x.kind==='视频','播客':x=>x.kind==='播客','文章':x=>['博客','资讯'].includes(x.kind),'已下载':x=>x.ready,'最新收录':x=>x.feed}
 const q=search.value.trim().toLowerCase()
 const found=db.items.filter(x=>(!g||inGroup(x,g.id))&&(view!=='star'||x.star)&&
   modes[mode](x)&&(!filters.local||x.local)&&['source','series','platform'].every(k=>!filters[k]||x[k]===filters[k])&&
   [x.title,x.source,x.series,x.platform,x.column,...(x.tags||[])].join(' ').toLowerCase().includes(q))
 found.sort((a,b)=>(mode==='最新收录'?0:b.touched-a.touched||Number(b.local)-Number(a.local))||(b.date||'').localeCompare(a.date||''))
 const more=g?btn('rename','pencil','',g.id,'','重命名')+btn('remove','trash-2','',g.id,'','删除合集'):''
 const scope=filters.local?'本地视频':filters.series||filters.source||filters.platform
 const pills=Object.keys(modes).filter(k=>view==='all'||k!=='最新收录').map(k=>btn('filter','',k,k,k===mode?'chosen':'')).join('')
 content.innerHTML=bar('<h1>'+esc(g?g.name:tabs[view][1])+'</h1>','<div class="row">'+more+'</div>')+
 '<div class="row libPills">'+(g?'':pills)+(scope?btn('reset','x',scope,'','soft'):'')+'<div class="space"></div><small>'+found.length+' 条</small></div>'+
 '<div class="shelf">'+(found.map(libraryRow).join('')||'<div class="blank">'+(g?'在资料旁点击文件夹图标，即可加入合集。':view==='star'?'点击资料旁的星标即可收藏。':'暂无匹配资料')+'</div>')+'</div>'
}
function render(){
 if(view==='review')return mountReview(content)
 nav()
 if(view==='saved'){mountSaved(content);icons();return}
 if(view==='papers'){paperShelf();icons();return}
 if(view==='daily')dailyStory(filters.origin)
 else if(view==='today')home()
 else listing()
 downloadStatus()
 icons()
}
function downloadStatus(){
 $('#queue')?.remove()
 if(current)return
 const tasks=Object.entries(db.tasks).filter(([id])=>byId(id))
 if(!tasks.length||view==='daily'||view==='saved')return
 const busy=tasks.filter(([,r])=>r.running).length,errors=tasks.filter(([,r])=>r.error)
 const box=document.createElement('div');box.id='queue';box.className='panel'
 box.innerHTML='<div class="row"><b>本次下载</b><span>已就绪 '+(tasks.length-busy-errors.length)+'　处理中 '+busy+'　失败 '+errors.length+'</span></div>'+errors.map(([id,r])=>'<div class="row"><span class="error space">'+esc(byId(id).title)+' · '+esc(r.error)+'</span>'+btn('download','refresh-cw','重试',id,'link')+'</div>').join('')
 if(busy||errors.length||view==='all')content.prepend(box)
}
function leave(){playWhenReady='';resetLesson();const p=$('#player');if(p){p.onpause=p.ontimeupdate=p.onended=null;p.pause();persist(p)}current='';active=loop=-1;lines=[]}
function go(v,f={}){leave();if(location.hash&&location.hash!=="#mini")history.replaceState(null,"",location.pathname);filters=f;search.value='';search.placeholder=v==='papers'?'搜索已导入的论文':'搜索资料、专栏或标签';view=v;closeDrawer();render();window.scrollTo(0,0)}

function modal(title,body,submit,fn,tools=''){
 const close=btn('close','x','','','tiny','关闭')
 const actions=tools?'<div class="detailToolbarActions">'+tools+close+'</div>':close
 dialog.innerHTML=bar('<h2>'+esc(title)+'</h2>',actions)+'<form>'+body+'<div id="err" class="error"></div>'+(submit?'<div class="actions row">'+btn('close','','取消')+'<button class="primary" type="submit">'+esc(submit)+'</button></div>':'')+'</form>'
 const form=dialog.querySelector('form')
 form.onsubmit=async e=>{e.preventDefault();const b=form.querySelector('[type=submit]');if(!b)return;b.disabled=true
 try{const f=new FormData(form);await fn(Object.fromEntries(f),f);dialog.close()}catch(err){toast(err.message)}finally{b.disabled=false}}
 if(!dialog.open)dialog.showModal();icons()
}
const field=(label,k,v='',required=false)=>`<label>${label}<input name="${k}" value="${esc(v)}" ${required?'required':''}></label>`
const fields=(x={})=>'<div class="row">'+field('来源机构','source',x.source)+field('平台','platform',x.platform)+field('专栏','series',x.series)+'</div>'
const kindField='<label>资料类型<select name="kind">'+opts(kinds)+'</select></label>'
const checks=x=>'<div>加入合集</div><div class="checks">'+db.groups.map(g=>`<label><input type="checkbox" name="groups" value="${g.id}" ${x.groups.includes(g.id)?'checked':''}>${esc(paths(g))}</label>`).join('')+'</div>'
async function saveEdit(x,p={}){
 const {id,title,source,platform,series,tags=[],level='',groups}=x
 await api('edit',{id,title,source,platform,series,tags,level,groups,...p})
}
function edit(x){
 modal('编辑资料与合集',field('标题','title',x.title,true)+fields(x)+field('主题标签，用逗号分隔','tags',(x.tags||[]).join('，'))+
 '<label>难度<select name="level"><option value="">未标注</option>'+Object.keys(levels).map(k=>`<option value="${k}" ${x.level===k?'selected':''}>${levels[k]}</option>`).join('')+'</select></label>'+checks(x),'保存',async(d,f)=>{
 await saveEdit(x,{...d,groups:f.getAll('groups').map(Number),tags:d.tags.split(/[,，]/).map(t=>t.trim()).filter(Boolean)})
 await load();if(current){$('#title').textContent=d.title;$('#meta').textContent=meta(byId(current));nav();icons()}else render()
 })
}
function add(){
 modal('添加资料',btn('paperAdd','file-text','导入论文 · Zotero 或本地 PDF','','soft')+`<label>网址或本地媒体完整路径，每行一条<textarea name="url" rows="3" required placeholder="https://…&#10;D:\\视频\\lesson.mp4"></textarea></label>`+kindField+field('标题（批量添加时自动忽略）','title')+fields()+checks({groups:view.startsWith('g')?[+view.slice(1)]:[]})+
 '<div class="checks"><label><input type="checkbox" name="grab">同时下载有权保存的视频或音频</label></div>','添加',async(d,f)=>{
 const urls=[...new Set(d.url.split(/\n/).map(t=>t.trim()).filter(Boolean))]
 if(!urls.length)throw Error('缺少地址')
 const failed=[]
 for(const url of urls){try{
 const {id}=await api('add',{...d,url,title:urls.length>1?'':d.title})
 await load();const x=byId(id)
 if(d.groups)await saveEdit(x,{groups:[...new Set([...x.groups,...f.getAll('groups').map(Number)])]})
 if(d.grab&&!x.local&&['视频','播客'].includes(x.kind))await api('download',{id})
 }catch(e){failed.push([url,e.message])}}
 if(failed.length){dialog.querySelector('textarea').value=failed.map(r=>r[0]).join('\n');throw Error('已处理 '+(urls.length-failed.length)+' 条，剩余 '+failed.length+' 条。'+failed[0][1])}
 await load();go(view.startsWith('g')?view:'all')
 })
}
function manage(){
 modal('管理订阅','<div class="row">'+btn('refresh','refresh-cw','刷新订阅','','outline')+'<span class="space"></span>'+btn('newfeed','plus','新增订阅','','primary')+'</div>'+db.feeds.map(f=>`<div class="feed"><div class="space"><b>${esc(f.source)} · ${esc(f.series)}</b><div class="meta">${esc(f.updated||'待刷新')} ${esc(f.kind)}</div><div class="error">${esc(f.error)}</div></div>${btn('unsubscribe','minus','取消订阅',f.id,'outline')}</div>`).join(''))
}
function addFeed(){
 modal('新增 RSS 或 Atom 订阅',field('订阅地址','url','',true)+field('来源机构','source','',true)+field('专栏','series','',true)+kindField,'订阅',async d=>{await api('feed',d);await load();go('all',{mode:'最新收录'})})
}
function editGroup(id,rename=false){
 const g=group(id)
 modal(rename?'重命名合集':'新建合集',field('名称','name',rename?g.name:'',true)+(rename?'':'<label>上级合集<select name="parent"><option value="">顶层</option>'+db.groups.map(t=>`<option value="${t.id}" ${g===t?'selected':''}>${esc(paths(t))}</option>`).join('')+'</select></label>'),'保存',async d=>{
 const out=await api('group',{name:d.name,id:rename?g.id:null,parent:+d.parent||null})
 await load();go('g'+out.id)
 })
}
const terms=s=>String(s??'').split(/(\b[a-zA-Z]+(?:['’-][a-zA-Z]+)*\b)/g).map((t,i)=>i%2?'<button type="button" class="term" data-act="word">'+esc(t)+'</button>':esc(t)).join('')
const meta=x=>[x.kind,x.source,x.platform,x.series,x.date,...(x.tags||[])].filter((v,i,a)=>v&&a.indexOf(v)===i).join('  ·  ')
function printButton(x,cls='outline'){
 return !x.arxiv&&(playable(x)||['博客','资讯'].includes(x.kind))?btn('handout','printer','打印文稿',x.id,cls):''
}
function handoutDialog(x){
 const media=playable(x),d=document.createElement('dialog')
 const needsFile=()=>media?!x.subtitle&&!x.local&&x.kind==='视频':!x.sourcefile
 $('#player')?.pause()
 d.setAttribute('aria-label','打印文稿')
 d.innerHTML='<div class="row"><h2 style="flex:1">打印文稿</h2><button aria-label="关闭">×</button></div><p></p>'+
 '<p class="muted">A4 · '+(media?'按句排版，保留时间戳':'保留正文段落和小标题，不含网页图片')+'</p>'+
 '<label><input type="checkbox" checked name="notes"> 右侧留笔记栏</label>'+
 (x.zh?'　<label><input type="checkbox" name="zh"> 附上中文字幕</label>':'')+
 '<p role="status" style="overflow-wrap:anywhere"></p><div class="row actions"><button class="outline">打开文件夹</button><button class="primary"></button></div>'
 const [close,folder,make]=d.querySelectorAll('button'),status=d.querySelector('[role=status]')
 d.querySelector('p').textContent=x.title
 const notes=d.querySelector('[name=notes]'),zh=d.querySelector('[name=zh]')
 let file
 function reset(){
  file=null;folder.style.display='none'
  make.textContent=needsFile()?'下载并预览 PDF':'生成并预览 PDF'
  make.disabled=media&&!x.subtitle&&!needsFile()
  status.textContent=make.disabled?'缺少英文字幕，暂时无法生成文稿。':needsFile()?(media?'将下载这个视频。有英文字幕才能生成文稿。':'将先下载这篇文章的正文。'):'生成的 PDF 会自动保存，预览时按 Ctrl + P 打印。'
 }
 d.onchange=reset
 close.onclick=()=>d.close()
 d.onclose=()=>d.remove()
 folder.onclick=()=>api('previewHandout',{name:file.name,folder:true}).catch(e=>status.textContent=e.message)
 make.onclick=async()=>{
  make.disabled=notes.disabled=true
  if(zh)zh.disabled=true
  try{
   const id=x.id
   if(needsFile()){
    status.textContent='正在下载，关闭窗口后下载仍会继续。'
    await api(media?'download':'archive',{id})
    do{
     await new Promise(resolve=>setTimeout(resolve,900))
     if(!d.open)return
     await load()
    }while(running(id))
    if(db.tasks[id]?.error)throw Error(db.tasks[id].error)
    x=byId(id)
    if(current===id){
     if(playable(x)&&x.local&&!$('#player'))await detail(x,false)
     else refreshDetailResources(x)
    }
   }
   status.textContent='正在排版…'
   if(!file)file=await api('handout',{id,notes:notes.checked,bilingual:!!zh?.checked})
   if(!d.open)return
   folder.style.display=''
   make.textContent='再次打开 PDF'
   status.textContent='文稿已保存。在 PDF 预览中按 Ctrl + P 打印。'
   await api('previewHandout',{name:file.name})
  }catch(e){status.textContent=file?'已保存，请打开文件夹查看。':e.message}
  finally{make.disabled=notes.disabled=false;if(zh)zh.disabled=false}
 }
 reset()
 document.body.append(d)
 d.showModal()
}
function downloadBtn(x){
 if(playable(x)&&x.local)return ''
 if(x.arxiv||['博客','资讯'].includes(x.kind)){
  if(!x.sourcefile)return sources(x)
  return x.arxiv?btn('pdf','file-text','打开本地 PDF',x.id,'primary'):btn('readLocal','book-open','离线阅读',x.id,'primary')
 }
 if(!playable(x))return ''
 return btn('listenNow','download',running(x.id)?'下载中…':db.tasks[x.id]?.error?'重试并播放':'下载并播放',x.id,'soft')+'<span class="error">'+esc(db.tasks[x.id]?.error)+'</span>'
}
function detailResources(x,locate=true){
 return detailMore((x.url?btn('open','external-link','打开原文',x.id):'')+printButton(x,'')+
  (locate&&(x.ready||x.local||x.sourcefile)?btn('file','folder-open','定位文件',x.id):'')+
  (x.arxiv?btn('zotero','library','转入 Zotero',x.id):''))
}
function detailQuiz(x){
 return x.subtitle||x.sourcefile?btn('quiz','list-checks',playable(x)?'听力理解':'阅读理解',x.id,'soft'):''
}
function refreshDetailResources(x){
 const resources=$('#detailResources'),quiz=$('#detailQuiz'),download=$('#download'),status=$('#offlineStatus')
 if(resources){
  const actions=detailResources(x)
  if(resources.dataset.actions!==actions){resources.dataset.actions=actions;resources.innerHTML=actions}
 }
 if(download)download.innerHTML=downloadBtn(x)
 if(status)status.innerHTML=localBadge(x)
 if(quiz&&!quiz.firstElementChild)quiz.innerHTML=detailQuiz(x)
 icons()
}
function asrBar(x){
 if(!x.local||!playable(x)||x.subtitle&&!x.auto_sub)return ''
 const task=db.tasks['asr:'+x.id]
 if(task?.running)return '<small>正在本机识别英文，完成后将自动载入字幕…</small>'
 if(x.auto_sub&&!x.excerpt_minutes)return '<small>本机自动字幕 · 可能有识别误差</small>'
 const long=x.duration>300
 return '<div class="row"><small>'+(x.excerpt_minutes?'自动字幕 · 前 5 分钟':'无英文字幕')+'</small>'+
 (!x.subtitle?btn('asr','captions',long?'识别前 5 分钟':'本机生成英文字幕',x.id,'soft'):'')+
 (long?btn('asrFull','file-audio','识别全片',x.id,'outline'):'')+(task?.error?'<small class="error">'+esc(task.error)+'</small>':'')+'</div>'
}
async function detail(x,play,from=null){
 resetLesson()
 scroll=window.scrollY;current=x.id;active=loop=-1;lines=[]
 const media=x.kind==='视频'?'video':'audio'
 const video=x.local?`<${media} id="player" controls controlslist="nofullscreen" preload="metadata" aria-keyshortcuts="Space ArrowLeft ArrowRight" title="空格 暂停或继续 · ← 回退 5 秒 · → 快进 5 秒" src="/media/${x.id}"></${media}>`:''
 const transcript=video&&x.subtitle?`<div class="panel">${bar('<h2>英文字幕</h2>','<small>点时间跳转 · 点词查询</small>')}<div class="transcript" id="cues"></div></div>`:''
 content.innerHTML=detailToolbar(btn('back','arrow-left','返回'),'<div id="detailQuiz">'+detailQuiz(x)+'</div>'+sourcePracticeButton(x.id,playable(x)?'本集':'本篇')+star(x),'<div id="detailResources">'+detailResources(x)+'</div>')+
 `<div class="study ${transcript?'':'solo'}"><div><div class="meta" id="meta">${esc(meta(x))}</div><h1 id="title">${esc(x.title)}</h1><div id="offlineStatus" class="row">${localBadge(x)}</div>${video?stage(x,video):''}
 <div class="row" id="download">${downloadBtn(x)}</div>
 <div class="row controls mediaActions"><div id="asrStatus">${asrBar(x)}</div>${!x.subtitle&&(x.summary||x.intro)?btn('explain','sparkles','AI 讲解','','soft'):''}</div>
 ${transcript?studyBar():''}
 ${playable(x)&&x.local&&x.kind==='视频'?'<div id="coach">'+nextPick(x)+'</div>':''}
 ${x.reason||x.intro?`<div class="panel"><h2>学习导读</h2><p class="prose">${esc(x.reason)}</p><p class="prose">${terms(x.intro||'')}</p>${(x.words||[]).map(w=>'<p>'+terms(w.word)+'　'+esc(w.meaning_zh)+'</p>').join('')}</div>`:''}
 ${x.summary?'<div class="panel"><h2>内容摘要</h2><p class="prose">'+terms(x.summary)+'</p></div>':''}</div>
 ${transcript?'<div>'+transcript+'</div>':''}</div>`
 $('#detailResources').dataset.actions=detailResources(x)
 window.scrollTo(0,0);icons()
 shibeiStudyText($('#title'),{id:x.id,locator:{unit:'title'}})
 refreshSourcePractice()
 for(const row of content.querySelectorAll('.prose'))shibeiStudyText(row,{id:x.id})
 const p=$('#player');if(!p)return
 p.onseeked=()=>{if(current===x.id&&lines.length)follow(p)}
 p.onloadedmetadata=()=>{if(from!==null)p.currentTime=from;else if(x.position&&!x.done&&x.position<p.duration-1)p.currentTime=x.position}
 p.onpause=()=>persist(p)
 p.onended=()=>{if(current===x.id&&drill<0&&!byId(current)?.done)markComplete(x.id).catch(e=>toast(e.message))}
 p.ontimeupdate=()=>{if(current===x.id){follow(p);if(!p.paused&&Date.now()-tick>4000)persist(p)}}
 p.onerror=()=>toast('浏览器无法解码该文件，可定位文件后用本地播放器打开')
 if(x.pace&&$('#speed')){
 const speed=$('#speed'),label=x.pace+'×'
 if(![...speed.options].some(t=>t.value===label))speed.add(new Option(label+' 推荐',label))
 speed.value=label;p.defaultPlaybackRate=x.pace;p.playbackRate=x.pace
 }
 p.onplay=()=>{if(p.paused||p!==$('#player'))return;StudyCards.close();prepareDrillPlay(p);stopVoice();$('#recording audio')?.pause()}
 p.onseeking=()=>{
  if(drill>=0&&p===$('#player')&&lines[drill]&&p.currentTime<lines[drill][0])p.currentTime=lines[drill][0]+.005
 }
 if(play)startMedia(p).catch(e=>toast(e.name==='NotAllowedError'?'已下载，请按空格开始播放':e.message))
 if(!x.subtitle)return
 $('#speed').onchange=e=>p.playbackRate=parseFloat(e.target.value)
 $('#cues').textContent='正在按完整句子整理字幕，首次对齐可能需要几十秒…'
 const cues=await api('sentences/'+x.id);if(current!==x.id)return
 lines=cues;$('#cues').innerHTML=cues.map(([s,e,t],i)=>`<div class="cue" id="c${i}" data-act="sentence" data-id="${i}"><span class="cueTools">${btn('seek','',fmt(s),i)}${btn('grammar','','语法',i,'','AI 语法分析 · '+fmt(s))}</span><div>${terms(t)}</div></div>`).join('')
 markCollected($('#cues'))
 if(!cues.length)$('#cues').textContent='未识别到有效字幕，请检查字幕文件。'
 readTimer=setInterval(()=>{if(!p.paused&&(drill>=0||single>=0||loop>=0))cutoff(p)},15)
 captionMode='en';updateModes()
 active=-2;follow(p)
}
function follow(p){
 if(!lines.length)return
 showGap(p)
 if(cutoff(p))return
 const i=lines.findIndex(([s,e])=>s<=p.currentTime&&e>p.currentTime)
 if(i===active)return
 $('.cue.current')?.classList.remove('current');active=i
 $('#translation').textContent=dual&&i>=0?chinese[i]||'':'';$('#caption').innerHTML=i<0?'':terms(lines[i][2])
 $('#caption').classList.toggle('longLine',i>=0&&lines[i][2].length>145)
 markCollected($('#caption'))
 if(i<0)return
 const c=$('#c'+i),list=$('#cues');c.classList.add('current')
 list.scrollTop=c.offsetTop-list.offsetTop-list.clientHeight*.3
}
function persist(p){
 const x=byId(current);if(!x||!p.readyState||(!p.currentTime&&!x.position))return
 tick=Date.now();x.position=p.currentTime;x.touched=tick/1000
 api('progress',{id:x.id,position:x.position}).catch(e=>toast(e.message))
}
async function markComplete(id){
 await api('progress',{id,done:1})
 await load()
 if(current!==id)return
 repaintCoach()
 $('#coach')?.scrollIntoView({block:'nearest',behavior:'smooth'})
}
function word(el){
 $('#player')?.pause()
 const id=current,idx=+(el.closest('.cue')?.dataset.id??(el.closest('#caption')?active:-1))
 const [start,,text]=lines[idx]||[0,0,el.parentElement.textContent]
 if(byId(id).kind==='视频')api('signal',{id,kind:'lookups'}).catch(()=>{})
 const occurrence=StudyCards.occurrence(el.parentElement.querySelectorAll('.term'),el)
 StudyCards.popup(el,{kind:'word',id,raw:el.textContent,text,start,occurrence,...videoOptions(idx)})
}
function outside(box,e){
 const r=box.getBoundingClientRect()
 return e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom
}
async function act(el){
 const a=el.dataset.act,id=el.dataset.id,x=byId(id||current),p=$('#player')
 switch(a){
 case 'collections':
 modal('我的合集','<div class="tagList">'+groupTags()+'</div>'+btn('group','plus','新建合集','','link'))
 break
 case 'go':if(dialog.contains(el))dialog.close();go(id);break
 case 'settings':settings();break
 case 'pressSettings':await pressSettings();break
 case 'resourcesSettings':
  modal('资料管理','<div class="settingsLinks">'+btn('add','plus','添加资料')+btn('collections','folders','我的合集')+'</div>')
  break
 case 'llmSettings':await window.openLLMSettings();break
 case 'reviewSettings':await openReviewSettings();break
 case 'patterns':closeDrawer();PatternShelf.open();break
 case 'practiceWords':p?.pause();await window.practiceSourceWords(id);break
 case 'mini':desktopAction('mini');break
 case 'asr':case 'asrFull':
 el.disabled=true
 try{
  await api('transcribe',{id,full:a==='asrFull'});await load()
  if(current===id){
   if(!running('asr:'+id)&&byId(id).subtitle)await detail(byId(id),!p.paused,p.currentTime)
   else $('#asrStatus').innerHTML=asrBar(byId(id))
  }
  icons()
 }finally{el.disabled=false}
 break
 case 'quiz':p?.pause();openQuiz({id:x.id,title:x.title,kind:x.kind});break
 case 'filter':delete filters.local;filters.mode=id;listing();icons();break
 case 'podcasts':go('all',{mode:'播客'});break
 case 'listenNow':{
 if(x.local){await detail(x,true);break}
 playWhenReady=id
 if(current!==id)await detail(x,false)
 if(!running(id))await api('download',{id})
 await load()
 if(current!==id)break
 const selected=byId(id)
 if(selected.local){playWhenReady='';await detail(selected,true)}
 else{refreshDetailResources(selected);toast(db.tasks[id]?.error||'正在下载这条内容，完成后自动播放')}
 break}
 case 'handout':handoutDialog(x);break
 case 'readLocal':await readArticle(x);break
 case 'pdf':await api('open',{id,pdf:true});break
 case 'archive':await api(a,{id});await load();if(current)refreshDetailResources(byId(current));else render();toast('已在后台准备离线资料');break
 case 'expand':if(document.fullscreenElement)await document.exitFullscreen();else await $('#stage').requestFullscreen();break
 case 'dual':await setCaptions(dual?'en':'both');break
 case 'english':await setCaptions('en');break
 case 'hideSubs':await setCaptions('off');break
 case 'local':go('all',{mode:'视频',local:true});break
 case 'reset':go(view);break
 case 'app':await api('app',{name:id});break
 case 'close':dialog.close();break
 case 'play':case 'detail':if(x.sourcefile&&!x.arxiv)await readArticle(x);else await detail(x,a==='play');break
 case 'back':leave();render();window.scrollTo(0,scroll);break
 case 'star':{
 const value=1-x.star
 await api('progress',{id,star:value})
 x.star=value
 if(byId(id))byId(id).star=value
 for(const button of document.querySelectorAll('[data-act=star]')){
  if(button.dataset.id===id)button.outerHTML=star(x)
 }
 if(!current&&view==='star')render()
 icons();break}
 case 'profile':explainPick();break
 case 'feedback':{
 await api('signal',{id:current,kind:id});await load();repaintCoach()
 toast('已记录，下一条会按新的难度推荐');break}
 case 'next':{
 if(running('listen'))return
 el.disabled=true
 try{await api('next',{id,expected:db.listen.pick.item||''});await load()
 if(current)repaintCoach();else render()
 toast('已开始准备下一条，下载完成后可播放')}finally{el.disabled=false}
 break}
 case 'switch':leave();await detail(x,true);break
 case 'add':add();break
 case 'paperAdd':dialog.close();go('papers');pickPaper();break
 case 'edit':edit(x);break
 case 'group':case 'rename':editGroup(id,a==='rename');break
 case 'remove':modal('删除「'+group(id).name+'」','只会解除资料与该合集的关联，文件和进度都会保留。','删除合集',async()=>{await api('removeGroup',{id:+id});await load();go('all')});break
 case 'feeds':manage();break
 case 'newfeed':addFeed();break
 case 'unsubscribe':await api('unsubscribe',{id:+id});await load();manage();break
 case 'open':case 'file':await api('open',{id,file:a==='file'});break
 case 'zotero':await api(a,{id});toast('已发送给 Zotero，请在导入窗口确认');break
 case 'origin':await detail(x,true,Math.max(0,Number(el.closest('.recall').dataset.start)));break
 case 'seek':await advance(p,+id);break
 case 'sentence':sentenceMenu(p,+id,el);break
 case 'grammar':sentenceMenu(p,id===''?focusIndex(p):+id,el,true);break
 case 'step':await advance(p,Math.min(lines.length-1,Math.max(0,focusIndex(p)+Number(id))),true);break
 case 'shadow':drillLine(p,focusIndex(p));break
 case 'listenOne':await advance(p,drill,true);break
 case 'record':await recordVoice(p,el);break
 case 'takeNext':if(drill+1<lines.length){drillLine(p,drill+1);await advance(p,drill,true)}else toast('已是最后一句');break
 case 'endShadow':stopLoop();stopVoice();if(recordURL)URL.revokeObjectURL(recordURL);recordURL='';drill=-1;$('#shadow').innerHTML='';$('[data-act=loop]').disabled=false;break
 case 'explain':askAI(x,p);break
 case 'ask':await explain(el);break
 case 'replay':if(x.kind==='视频')api('signal',{id:current,kind:'replay'}).catch(()=>{});if(drill>=0){await advance(p,drill);break}p.currentTime=active<0?Math.max(0,p.currentTime-5):lines[active][0]+.01;await startMedia(p);break
 case 'loop':single=-1;if(loop<0&&active<0)return toast('请先播放到一条字幕');loop=loop<0?active:-1;el.classList.toggle('soft',loop>=0);break
 case 'translate':{
 if(captionMode==='off')await setCaptions('en')
 if(active<0)return toast('请先播放到一条字幕')
 p.pause();const node=$('#translation'),index=active;node.textContent='正在翻译…'
 try{const k=current;const out=await api('lesson',{id:k,mode:'bilingual',unit:'sentence',index,single:true});if(current===k){chinese[index]=out.result[0];if(active===index)node.textContent=out.result[0]}}catch(e){node.textContent=e.message}break}
 case 'word':await word(el);break
 case 'refresh':case 'update':case 'download':{
 if(a==='refresh')dialog.close();await api(a,{id});await load();toast('已在后台处理')
 if(current&&$('#download'))refreshDetailResources(byId(current));else if(!current&&view!=='daily')render()
 break}
 }
}
document.addEventListener('click',e=>{
 const el=e.target.closest('[data-act]')
 if(!el)return
 const cue=e.target.closest('.cue,#caption')
 if(cue&&['sentence','word'].includes(el.dataset.act)){
  const selection=window.getSelection()
  const range=selection?.rangeCount&&!selection.isCollapsed&&selection.getRangeAt(0)
  if(range&&cue.contains(range.startContainer)&&cue.contains(range.endContainer)&&
     selection.toString().trim().split(/\s+/).length>1){
   const idx=cue.id==='caption'?active:+cue.dataset.id
   sentenceMenu($('#player'),idx,range.startContainer.parentElement.closest('.term')||cue)
   return
  }
 }
 act(el).catch(err=>toast(err.message))
})
function playbackKey(e){
 if(![' ','ArrowLeft','ArrowRight'].includes(e.key)||e.defaultPrevented||e.isComposing||e.ctrlKey||e.altKey||e.metaKey||e.shiftKey)return
 const p=$('#player')
 if(!p||e.target.isContentEditable||e.target.closest('input,textarea,select,#recording,.detailMore')||recorder?.state==='recording')return
 if(document.querySelector('dialog[open],.scPopup')){
  // The native player can still hold focus beneath a non-modal word card.
  if(e.target===p)e.preventDefault()
  return
 }
 // Handle the key once even when the native video controls have focus.
 e.preventDefault()
 if(e.key===' '){
  if(e.repeat)return
  if(p.paused)startMedia(p).catch(err=>toast(err.message))
  else p.pause()
 }else if(Number.isFinite(p.duration)){
  stopLoop()
  const [lo,hi]=lines[drill]||[0,p.duration]
  p.currentTime=Math.max(lo,Math.min(hi,p.currentTime+(e.key==='ArrowLeft'?-5:5)))
 }
}
document.addEventListener('keydown',playbackKey,true)
document.addEventListener('keydown',e=>{
 if(document.querySelector('dialog[open],.scPopup'))return
 if(e.ctrlKey&&e.key.toLowerCase()==='k'){e.preventDefault();search.focus();search.select()}
 if(e.key==='Enter'&&e.target.matches('article'))e.target.click()
 if(e.key==='Escape'&&!e.defaultPrevented&&current)$('[data-act=back]').click()
})
search.oninput=()=>{if(view==='saved'&&!current){window.refreshSaved?.(true);return}if(view==='papers'){paperShelf();return}leave();filters={};view='all';render()}
document.addEventListener('change',e=>{if(e.target.dataset.filter){filters[e.target.dataset.filter]=e.target.value;listing();icons()}})
for(const event of ['pagehide','shibei:hide'])window.addEventListener(event,()=>{stopVoice();if($('#player'))persist($('#player'))})
async function poll(){
 if(!db)return
 const waiting=Object.keys(db.tasks).filter(running)
 if(!waiting.length)return
 await load()
 const done=waiting.filter(k=>!running(k));if(!done.length)return
 const error=done.map(k=>db.tasks[k]?.error).find(Boolean)
 if(!document.querySelector('dialog[open],.scPopup'))toast(error||(db.feeds.some(f=>f.error)?'部分订阅更新失败，详见管理订阅':'更新完成'))
 if(current){
 const x=byId(current)
 if(done.includes('asr:'+current)){
  const p=$('#player')
  if(!db.tasks['asr:'+current]?.error&&x.subtitle&&p){
   const pos=p.currentTime,play=!p.paused;p.pause()
   await detail(x,play,pos)
  }else if($('#asrStatus'))$('#asrStatus').innerHTML=asrBar(x)
 }
 if(done.includes('listen')||done.includes('buffer'))repaintCoach()
 if(done.includes(current)&&x.local&&!$('#player')){const play=playWhenReady===current;playWhenReady='';await detail(x,play)}
 else if($('#download'))refreshDetailResources(x)
 }else if(view!=='review'&&view!=='saved'&&view!=='papers'&&!document.querySelector('dialog[open],.scPopup')&&view!=='daily')render()
}
setInterval(()=>poll().catch(e=>toast(e.message)),2200)
window.addEventListener('focus',async()=>{if(db&&!dialog.open&&!current&&view==='today'&&!Object.keys(db.tasks).some(running)){await refreshVisible()}})
async function refreshVisible(){
 const here=view
 if(!['today','daily','all'].includes(here)||current||dialog.open||document.hidden||!db||Object.keys(db.tasks).some(running))return
 const stamp=d=>JSON.stringify([d.listen,d.feeds,d.items.map(x=>[x.id,x.day,x.offline])])
 const fresh=await api('state')
 if(here!==view||current||dialog.open||Object.keys(db.tasks).some(running))return
 const changed=stamp(fresh)!==stamp(db)
 db=fresh
 if(here==='daily'&&(document.querySelector('#frontStory')?.dataset.day===fresh.listen.today||$('#storyReader')||$('#newsArchive')))return
 if(changed||here==='daily')render()
}
setInterval(()=>refreshVisible().catch(()=>{}),60000)
async function startDesk(){
 await load()
 window.addEventListener('hashchange',()=>desktopRoute().catch(e=>toast(e.message)))
 await desktopRoute()
}
window.addEventListener('DOMContentLoaded',()=>startDesk().catch(e=>{
 content.textContent='拾贝启动失败。'+e.message
}))
