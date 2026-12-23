'use strict'
let captionMode='en'
function stage(x,video){
 if(!x.subtitle)return video
 const cc='<div id="captions"><div id="caption"></div><div id="translation"></div></div>'
 const modes='<div class="row ccRow"><div class="switch">'+btn('english','captions','英文字幕','','','英文字幕 · E')+btn('dual','languages','双语字幕','','','双语字幕 · B，未缓存时会将字幕分批发送至 DeepSeek')+btn('hideSubs','','关闭','','','关闭字幕 · C')+'</div><small id="dualState"></small><div class="space"></div>'+(x.kind==='视频'?btn('expand','maximize','全屏','','','带字幕全屏 · F'):'')+'</div>'
 return '<div id="stage">'+modes+'<div class="'+(x.kind==='视频'?'film':'sound')+'">'+video+cc+'</div><div id="gap"></div></div>'
}
function updateModes(){
 const hidden=captionMode==='off'
 const p=$('#player')
 if(p&&p.tagName==='VIDEO')p.ondblclick=e=>{e.preventDefault();$('[data-act=expand]')?.click()}
 for(const [action,mode] of [['english','en'],['dual','both'],['hideSubs','off']]){
  const b=$('[data-act='+action+']')
  b.classList.toggle('selected',mode===captionMode)
  b.setAttribute('aria-pressed',String(mode===captionMode))
 }
 $('#captions').hidden=hidden
 $('#cues').hidden=hidden
 const h=$('#cues').parentElement.querySelector('h2')
 h.textContent=hidden?'盲听模式':dual?'双语字幕':'英文字幕'
 const desc=h.nextElementSibling
 desc.textContent=hidden?'按 E 显示英文字幕':'按整句 · 点词查询'
}
function showGap(p){
 const gap=$('#gap')
 if(!gap||!lines.length)return
 const end=lines.length-1
 const pos=p.currentTime
 const before=pos<lines[0][0],after=pos>=lines[end][1]
 const state=before?'before':after?'after':''
 if(gap.dataset.state===state)return
 gap.dataset.state=state;gap.innerHTML=''
 if(before||after){
  gap.innerHTML=(before?'首句从 '+fmt(lines[0][0])+' 开始':'片尾 · 字幕已结束')+
    btn('seek','play',before?'跳到首句':'回听末句',before?0:end,'link')+
    (after?btn('seek','rotate-ccw','从首句重听',0,'link'):'')
  icons()
  const list=$('#cues');list.scrollTop=before?0:list.scrollHeight
 }
}
async function setCaptions(mode){
 if(!$('#caption')||!lines.length)return
 if(dual)await dualMode($('[data-act=dual]'))
 captionMode=mode
 if(mode==='both'){
  const x=byId(current)
  if(x.zh&&!chinese.length){
   const rows=await api('sentence-zh/'+x.id)
   if(x.id!==current)return
   if(rows.length===lines.length&&rows.every((r,i)=>Math.abs(r[0]-lines[i][0])<.02&&Math.abs(r[1]-lines[i][1])<.02))chinese=rows.map(r=>r[2])
  }
  if(captionMode!=='both'||dual)return
  const task=dualMode($('[data-act=dual]'));updateModes();await task
 }else{
  updateModes();$('#translation').textContent=''
 }
 if($('#captions')){active=-2;follow($('#player'))}
}
document.addEventListener('keydown',e=>{
 if(!$('#caption')||document.querySelector("dialog[open],.scPopup,.detailMore[open]")||e.ctrlKey||e.metaKey||e.altKey||e.repeat||e.target.closest('textarea,input,select,[contenteditable=true]'))return
 const action={e:'english',b:'dual',c:'hideSubs',f:'expand'}[e.key.toLowerCase()]
 if(action){e.preventDefault();$('[data-act='+action+']')?.click()}
})
document.addEventListener('fullscreenchange',()=>{
 const el=$('[data-act=expand]')
 if(el){el.innerHTML=document.fullscreenElement?icon('minimize')+'退出全屏':icon('maximize')+'全屏';icons()}
})
function localBadge(x){
 return '<span class="availability '+(x.ready?'ready':'')+'">'+icon(x.ready?'circle-check':'cloud')+esc(x.offline||'仅链接')+(x.zh?' · 中英字幕':x.subtitle?' · 英文字幕':'')+'</span>'
}
function sources(x){
 if(x.sourcefile)return (x.arxiv?btn('pdf','file-text','打开本地 PDF',x.id,'primary'):btn('readLocal','book-open','离线阅读',x.id,'primary'))+btn('file','folder-open','定位文件',x.id,'outline')
 return btn('archive','download',running(x.id)?'下载中…':'保存原文',x.id,'soft')+'<small class="error">'+esc(db.tasks[x.id]?.error||x.offline_error||'')+'</small>'
}
let feedView='media'
function frontMatch(x,tab){
 switch(tab){
  case 'media':return playable(x)&&(x.feed||x.day||x.candidate||x.listening)
  case 'podcasts':return x.kind==='播客'
  case 'news':return x.kind!=='论文'&&(x.front||x.feed&&!playable(x))
  case 'all':return true
 }
}
function frontTabs(base){
 const tab=feedView
 const tabs=[['media','影音动态'],['podcasts','播客'],['news','博客与资讯'],['all','全部订阅']]
 const newest=base.map(x=>x.date||'').sort().at(-1)
 const errors=db.feeds.filter(f=>f.error)
 return '<div class="frontLine"><div class="row">'+tabs.map(([k,l])=>btn('frontTab','',l,k,k===tab?'soft':'outline')).join('')+
  '</div><small>已保存 '+base.filter(x=>x.ready).length+' / '+base.length+'　·　最近发布 '+esc(newest||'—')+(errors.length?'　·　'+errors.length+' 个订阅更新异常':'')+'</small></div>'
}
