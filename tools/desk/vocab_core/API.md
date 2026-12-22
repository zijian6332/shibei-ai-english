# 拾贝单词复习 API

服务启动后调用 `memory.init(source=None)` 即可，`dispatch(data)` 也会自动初始化。首次可传只读备份目录（含 progress.json、linguaclip.json），不覆盖已有进度。默认旧数据目录取 SHIBEI_VOCAB_USERDATA 或 clip_sync.APP.parent/userdata，外部只读词库取 SHIBEI_VOCAB_DATA 或 D:\personal_project\doing\vocab-app\vocab-app\data。后续只从 clip_sync.BOOK 增量收词。环境变量或 Python 指定路径，不接受来自网页的文件路径。旧程序停止维护复习后以拾贝为准，旧程序后续答题不会回写到拾贝。SQLite 默认 config/learning.sqlite，测试替换 memory.DB、memory.BOOK、memory.SOURCE。

POST /api/memory，所有请求 JSON 带 op。非法、过期、版本不兼容抛 ValueError，前端提示并重新取当前题。时间戳为 Unix 秒。啰嗦的版本号不需展示给用户。

- status 返回状态 S，包含 book:{id,name,count,path:[字符串]}, due,new,learned,total,next_due（可空）,mode:'brush'|'choice',memory_mode:'fsrs'|'simple',revision 整数,personal:{id,name,count,due,new,learned},imported:{states,reviews,words},quiz_active 布尔。数字仅计当前词书，personal 指个人书。
- books 返回 {books:[{id,name,count,path:[字符串],union:布尔}],book:当前词书ID}。个人书 id 为 personal-linguaclip。
- settings 提交可选 book:词书ID, mode,memory_mode，需带 revision。返回 S。
- browse 提交可选 book,q:关键字,filter:'all'|'new'|'learned'|'due',offset:0,limit:40（最大100），返回 {rows:[W],total,offset,book:词书ID}。W 为 {key,word,ipa,meaning,context,due:数字或null,status:中文}。
- next 返回 S 加 card，没题时 card=null。card 含 token,word,ipa,kind:'new'|'review'|'retry',mode,options:[字符串]。刷词可直接显示 card.meaning、card.context 供自评（点翻面前隐藏），四选一作答后才返回答案。按 card.mode 控制按钮。
- answer 传 token，刷词传 feedback:'known'|'fuzzy'|'unknown'，四选一传 choice:0..3，主动不认识用 choice:null。返回 S 加 result:{review_id,word,ipa,meaning,context,feedback,correct:正确选项序号或null,due,can_correct:布尔}。原请求可安全重试。答题后主动点下一题。改判和撤销仅支持本书最近一次有效作答。
- correct 传 review_id,revision，将刚才回答改成不认识。返回与 answer 同形。
- undo 传 review_id,revision，返回与 next 同形，回到原题。
- quiz 获取或开始词汇量测评，返回 {done:false,token,word,options:[字符串],answered,min:40,max:80}。提交时同样 op:'quiz'，附 token 和 choice:0..3 或 null。自动续题，结束时 {done:true,estimate,low,high,answered,correct}。不改变任何词条排期。quiz_history 返回 {history:[结束时同形加 date 字符串],active:布尔}，最新在前。
- sync 重新扫描 clip_sync.BOOK，返回 S。常规操作会自动按修改时间扫描。

个人词的浏览行、刷词卡片与作答结果附带 senses 数组，保留 meaning、ipa、pos 及 contexts 原始语境数组。四选一作答前不返回答案。book.count 为词书原始条目数，total 为排除已勾选学校词汇后的数目。测评结果 provisional=true 表示估计仍较粗略，测评历史保留旧版原始数据，仅返回同算法的已完成记录。

memory.personal(words=None) 直接读取个人书统计，无需加载内置词库。传词表时原位补充 status 及可用的 due。旧程序数据只读，首次导入后不再回写旧文件。外部新增词由 clip_sync 同步到 SHIBEI_PERSONAL_BOOK 或 config/personal-words.json。
