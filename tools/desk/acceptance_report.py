from pathlib import Path
import json,html
root=Path(__file__).resolve().parents[2]
out=root/'04_学习记录/拾听验收_20261220'
def read(name):return (out/name).read_text(encoding='utf-8-sig')
def data(n):return json.loads(read(n+'.json'))
live=data('live')
before=data('next-before')
after=data('next')
assert all("PASS" in read(f+'.py.log') or "Confirmed rate" in read(f+'.py.log') for f in ['test_acquire','test_study','test_desk','test_listening','verify_live'])
assert "OK" in read("fsrs.log")
def link(n,label):return '<a href="'+n+'">'+label+'</a>'
def fig(n,title):
    return f'<figure><a href="{n}.png"><img src="{n}.png" alt="{title}" loading="lazy"></a><figcaption>{title}</figcaption></figure>'
def proof(name,label):
    return f'<details><summary>{label}</summary><pre>{html.escape(read(name))}</pre></details>'
page="""<!doctype html><html lang="zh"><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>拾听 · 功能验收 2026-12-20</title>
<style>
*{box-sizing:border-box}body{background:#f4f6fb;color:#202c46;font:15px/1.8 'Segoe UI','Microsoft YaHei UI',sans-serif;margin:0}
main{max-width:1080px;margin:auto;padding:36px 24px}header,section{border-radius:18px;padding:26px 32px;background:white;margin-bottom:20px;border:1px solid #e2e7f1}
header{background:#203f97;color:white;padding:34px}header b{color:#adcaff;letter-spacing:1px}h1{font-size:30px;margin:12px 0}h2{font-size:21px;margin:3px 0 12px}h3{font-size:17px}
.cards,.shots{display:grid;gap:14px;grid-template-columns:repeat(2,1fr)}.cards{grid-template-columns:repeat(4,1fr);margin-top:23px}
.cards div{background:#ffffff14;padding:16px;border-radius:11px}.cards strong{display:block;font-size:26px;line-height:1.3}
table{border-collapse:collapse;width:100%;font-size:14px}th,td{text-align:left;padding:12px;vertical-align:top;border-bottom:1px solid #e7ebf4}th{background:#f3f6fd}td:first-child{min-width:98px;font-weight:600}a{color:#2957cb;text-decoration:none}a:hover{text-decoration:underline}summary{cursor:pointer;color:#2a50ab}details{background:#f3f6fd;border-radius:8px;padding:10px 15px;margin:9px 0}
figure{margin:0;padding:4px}img{width:100%;border:1px solid #d9e0ed;border-radius:10px}figcaption,small{color:#576783}pre{white-space:pre-wrap;word-break:break-word;font-size:13px}
.note{padding:13px 17px;background:#fff7dd;border-radius:10px}em{color:#097564;font-style:normal;font-weight:600}
td:last-child{min-width:110px}td:last-child a{white-space:nowrap}
@media(max-width:720px){main{padding:10px}section,header{padding:14px;overflow:auto}.cards{grid-template-columns:1fr 1fr}.shots{grid-template-columns:1fr}td,th{padding:6px}h1{font-size:23px}td:last-child{min-width:78px}td:first-child{min-width:64px}}
</style><main><header><b>拾听　/　验收记录　　2026.12.20</b><h1>从下载一条视频，到复习时回听原句</h1>
这次验证了软件能否完成学习操作。听力、论文阅读能力和科研判断力的长期变化仍需建立基线并持续测量。
<div class="cards"><div><strong>7 / 7</strong>本地影音起播</div><div><strong>47 / 47</strong>当日视频双语对齐</div><div><strong>2 / 2</strong>批量下载哈希一致</div><div><strong>11 / 11</strong>复习集成测试通过</div></div></header>
<section><h2>五个模块的验收结果</h2><table><tr><th>模块</th><th>实测与边界</th><th>证据</th></tr>
<tr><td>资料获取</td><td>通过页面导入本机 MP4 并播放。批量输入 3 行，含 1 条重复，yt-dlp 从本机 HTTP 测试源下载 2 份不同媒体，逐份 SHA-256 校验一致。添加和刷新测试 RSS，取消后保留 2 条历史记录。另从真实 Code.org 来源下载加练视频。</td><td><a href="batch.png">下载队列</a><br><a href="rss.png">订阅记录</a></td></tr>
<tr><td>资料管理</td><td>新建子合集、多合集勾选、BBC × YouTube × 6 Minute English 交叉筛选、添加标签、搜索、收藏、退出后续播均通过。测试用库复制自本机正式目录，测试项不会混入正式记录。</td><td><a href="test_desk.py.log">操作日志</a></td></tr>
<tr><td>英语学习</td><td>当日课程 47 条字幕通过 DeepSeek 分四批翻译，验证中文存在、条数、二次缓存和播放同步。单句在 33.36 秒附近停下，循环回到 28.08 秒附近。跟读用 Chromium 合成麦克风，验证录音、停止和回放。未测本人设备拾音质量，未做发音打分。</td><td><a href="bilingual.png">双语字幕</a><br><a href="shadow.png">跟读</a></td></tr>
<tr><td>记忆管理</td><td>从字幕收藏 neuron，vocab-app 的 ClipBook 读到词义与原句。使用真实 FSRS 调度模块及临时词书，首次 Again 排在 60 秒后，Good 排在 600 秒后。到期前一秒未入队，到期时入队。回听跳到 28.08 秒。句子可手动摘入笔记，不设单独复习任务。</td><td><a href="recall.png">生词与语境</a><br><a href="fsrs.log">调度日志</a></td></tr>
<tr><td>AI 助手</td><td>已验证讲解生成、反馈调整、候选排序和真实下载。难度使用字幕统计、分类和学习记录估算。没有独立英语水平标注，不能据此宣称推荐准确率或学习增益。</td><td><a href="explain.png">概念讲解</a><br><a href="paper.png">论文讲解</a></td></tr></table>
<p class="note">Obsidian 测试在临时库中写入学习记录、灵感、原文链接和 AI 讲解，未向私人库添加测试笔记。Zotero 只验证了 RIS 元数据、8 位作者、PDF 链接及启动参数，测试拦截了启动操作。未确认真实 Zotero 入库及附件下载。</p></section>
<section><h2>发现并修复的推荐问题</h2>
同一份学习记录中模拟完成神经网络视频并选择「有点难」。初始目标速度从每分钟 108 词降至 90 词。原排序过于偏向原始语速，补入按建议倍速计算的收听时间后再次下载。
<table><tr><th>同一反馈</th><th>实际下载</th><th>时长</th><th>建议倍速</th><th>约需</th></tr>"""
for name,r,speed in [('调整前',before,.63),('调整后',after,.6)]:
    sec=round(r['duration']/speed)
    page+=f'<tr><td>{name}</td><td>{html.escape(r["actual"])}</td><td>{r["duration"]} 秒</td><td>{speed}×</td><td>{sec//60} 分 {sec%60} 秒</td></tr>'
page+="""</table><p>两轮都实际下载并检查了音视频解码和英文字幕，均未回退到本地旧视频。下载文件在临时目录中验证后清除。单次结果只说明这次选择更短，实际是否更容易听懂仍取决于学习者。</p>"""
page+=proof('next-before.json','调整前的真实下载结果')+proof('next.json','调整后的真实下载结果')
page+='</section><section><h2>正式应用的只读检查</h2><p>正式库共 '+str(live['items'])+' 条。使用 Edge 逐条起播并确认播放时间增加，检查字幕时间范围。没有逐帧观看所有视频。</p><table><tr><th>本地资料</th><th>时长</th><th>英文字幕</th></tr>'
for x in live['media']:
    t=round(x["duration"])
    page+=f'<tr><td>{html.escape(x["title"])}</td><td>{t//60}:{t%60:02d}</td><td>{x["cues"] or "暂无"}</td></tr>'
page+='</table><p>手动触发已注册的 Windows 任务并检查返回值。四个公开订阅源记录均已更新，未等待下一次早上 8 点的自然触发。DeepSeek 配置文件哈希保持一致，新增请求也显式关闭思考。</p>'
page+=proof('task.log','Windows 任务与下次运行时间')+proof('live.json','正式库媒体与配置校验')
page+='</section><section><h2>浏览器实测截图</h2><small>点击可看大图，截图中的练习记录来自临时库。</small><div class="shots">'
for name,title in [('bilingual','中英逐段对齐'),('shadow','跟读与回放'),('explain','基于字幕提问'),('paper','论文主张与证据'),('recall','词义、来源与排期'),('batch','批量下载与文件去重')]:
    page+=fig(name,title)
page+='</div></section><section><h2>测试日志与方法</h2><p>测试脚本保存在研习库 tools/desk 中。test_listening.py 以替身测试切换逻辑，test_next_live.py 单独验证真实下载。test_study.py 使用合成麦克风、真正的浏览器和 vocab-app 源码。verify_live.py 对正式服务做只读检查。</p>'
for name,label in [('test_acquire.py.log','导入、批量下载和订阅'),('test_desk.py.log','播放、续播、合集、笔记与 RIS'),('test_study.py.log','双语、跟读、讲解与排期'),('test_listening.py.log','反馈与自动切换'),('translation.json','字幕首次生成与二次读取缓存'),('fsrs.log','vocab-app 复习集成测试'),('verify_live.py.log','正式服务起播日志')]:
    page+=proof(name,label)
page+='</section></main></html>'
(out/'验收报告.html').write_text(page,encoding='utf8')
