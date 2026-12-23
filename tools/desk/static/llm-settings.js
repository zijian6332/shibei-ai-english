'use strict'

window.openLLMSettings=async function(){
 const cfg=await api('llm',{op:'status'})
 const protocols=[
  ['auto','自动识别'],
  ['standard','通用 OpenAI 兼容'],
  ['deepseek','DeepSeek'],
  ['qwen','通义千问 / DashScope'],
  ['vllm','本地 vLLM']
 ]
 const option=(value,label,selected)=>'<option value="'+value+'" '+(selected?'selected':'')+'>'+esc(label)+'</option>'
 const credential=cfg.has_key||cfg.keyless||!cfg.enabled?'keep':'new'
 const keepLabel=cfg.has_key?'沿用已配置的密钥':cfg.keyless?'沿用无密钥配置':'沿用原有密钥设置'
 modal('AI 模型','<div class="llmSettings">'+
  '<div class="llmEnable"><strong>使用 AI 助手</strong><label class="llmCheck"><input type="checkbox" name="enabled" '+(cfg.enabled?'checked':'')+' aria-label="使用 AI 助手"></label></div>'+
  '<label>API 地址<input name="endpoint" type="url" value="'+esc(cfg.endpoint)+'" required maxlength="600" placeholder="https://api.example.com/v1" spellcheck="false"></label>'+
  '<label>模型名称<input name="model" value="'+esc(cfg.model)+'" required maxlength="200" placeholder="例如 deepseek-chat" spellcheck="false"></label>'+
  '<label>API Key<select name="credential">'+option('keep',keepLabel,credential==='keep')+
  option('new','填写新密钥',credential==='new')+option('none','无需密钥',false)+'</select></label>'+
  '<label class="llmSecret" hidden>新密钥<input name="key" type="password" autocomplete="new-password" maxlength="4096" placeholder="输入 API Key"></label>'+
  '<div class="llmOptions"><label>接口类型<select name="protocol">'+protocols.map(([value,label])=>option(value,label,value===cfg.protocol)).join('')+'</select></label>'+
  '<label class="llmThinking"><input type="checkbox" name="thinking" '+(cfg.thinking?'checked':'')+'> 思考模式</label></div>'+
  '<p class="llmHint">AI 释义、问答、翻译等内容会发给这里配置的服务。</p>'+
  '<div class="row llmConnect"><button class="outline" type="button" id="testLLM">'+icon('plug')+'测试连接</button><span class="llmResult" role="status">'+esc(cfg.problem||'')+'</span>'+
  (cfg.custom?'<button type="button" class="link" id="resetLLM">恢复原配置</button>':'')+'</div></div>','保存',async()=>{
  await api('llm',{op:'save',...values()})
 })
 const form=dialog.querySelector('form')
 const fields=form.elements
 const result=form.querySelector('.llmResult')
 const test=form.querySelector('#testLLM')
 function values(){
  return {enabled:fields.enabled.checked,endpoint:fields.endpoint.value.trim(),model:fields.model.value.trim(),
   credential:fields.credential.value,key:fields.credential.value==='new'?fields.key.value:'',
   protocol:fields.protocol.value,thinking:fields.thinking.checked&&!fields.thinking.disabled}
 }
 function sync(){
  const secret=fields.credential.value==='new'
  form.querySelector('.llmSecret').hidden=!secret
  fields.key.required=secret&&fields.enabled.checked
  let protocol=fields.protocol.value
  if(protocol==='auto'){
   try{
    const host=new URL(fields.endpoint.value).hostname
    if(host==='deepseek.com'||host.endsWith('.deepseek.com'))protocol='deepseek'
    else if(host==='aliyuncs.com'||host.endsWith('.aliyuncs.com'))protocol='qwen'
    else protocol='standard'
   }catch{protocol='standard'}
  }
  fields.thinking.disabled=protocol==='standard'
  fields.thinking.parentElement.title=fields.thinking.disabled?'此接口的思考行为由模型服务控制':'由拾贝设置模型思考模式'
 }
 form.addEventListener('input',()=>{
  result.textContent=''
  result.classList.remove('bad','ok')
  sync()
 })
 form.addEventListener('change',sync)
 test.onclick=async()=>{
  if(!form.reportValidity())return
  const payload=values()
  test.disabled=true
  result.classList.remove('bad','ok')
  result.textContent='连接中…'
  try{
   await api('llm',{op:'test',...payload})
   if(form.isConnected&&JSON.stringify(values())===JSON.stringify(payload)){
    result.classList.add('ok')
    result.textContent='连接成功'
   }
  }catch(error){
   if(form.isConnected&&JSON.stringify(values())===JSON.stringify(payload)){
    result.classList.add('bad')
    result.textContent=error.message
   }
  }finally{test.disabled=false}
 }
 const reset=form.querySelector('#resetLLM')
 if(reset)reset.onclick=async()=>{
  // The original environment configuration remains separate from custom model settings.
  modal('恢复原配置','<p>将恢复初始 API 地址、模型和密钥设置。</p>','恢复',async()=>await api('llm',{op:'reset'}))
 }
 sync()
}
