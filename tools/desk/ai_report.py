"""Summarize local compare_ai result files without calling any model."""
from pathlib import Path
from statistics import median
import json
import compare_ai as a
def load(k):
    return json.loads((a.HERE/(k+".json")).read_text(encoding="utf-8"))
def index(k):
    return {r["job"]:r for r in load(k)["rows"]}
def summarize():
    rows=[index("api")|index("api-short"),index("text-short"),index("vl-short")]
    name=["DeepSeek Flash","Qwen3-8B","Qwen3-VL-8B Instruct"]
    tests=[j for j in a.jobs() if j[0].startswith("sub")]
    report=["# 拾听模型对照与费用估算","",
        "2026-12-20 · Intel Core Ultra 5 225H · 32 GB 内存 · Windows","",
        "保留 DeepSeek Flash 处理日常任务。希望断网练习时，可以用本地模型翻译英文字幕。当前流程输入文字和结构化数据，字幕已有时不需要视觉编码器。","",
        "## 一个月需要多少钱","",
        "以每天 08:00 处理一次导读、每天分一批 4 条视频为例。按 30 天计算，所有输入都按未命中缓存计。实际有些日子复用已分类候选，费用会更低。","",
        "| 工作 | 输入 token | 输出 token | 空闲时段每次（元） |","|---|---:|---:|---:|"]
    def price(r):
        u=r["usage"]
        return (u["prompt_tokens"]+4*u["completion_tokens"])/1e6
    digest=rows[0]["daily"]
    real=load("real4-cost")["rows"][-1]
    for title,r in [("论文和播客导读 · 23 条候选",digest),("4 条真实视频自动分类",real)]:
        u=r["usage"]
        report.append(f"| {title} | {u['prompt_tokens']} | {u['completion_tokens']} | {price(r):.6f} |")
    sub=sum(price(rows[0][k]) for k,_ in tests)/len(tests)
    report+=["| 单条英文字幕平均 | 42.3 | 11.2 | "+f"{sub:.6f} |","",
        "| 每天点击翻译 | 翻译均在空闲时段（元/月） | 翻译均在高峰时段（元/月） |","|---:|---:|---:|"]
    for n in (0,10,30,100):
        base=price(real)+price(digest)
        report.append(f"| {n} | {30*(base+n*sub):.3f} | {30*(base+2*n*sub):.3f} |")
    total=sum(r["rmb_offpeak"] for f in ["api","api-short","real4-cost"] for r in load(f)["rows"])
    report+=["",f"本轮 API 测试按回包用量与空闲费率估算共 {total:.5f} 元，含一次截断重试。导读重放时有 {digest['usage']['prompt_cache_hit_tokens']} 个输入 token 命中缓存，约 {digest['rmb_offpeak']:.5f} 元。以上为估算，最终以平台账单为准。","",
        "按 [DeepSeek 官方价目](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/) 计算。空闲时段每百万 token 的缓存命中输入、未命中输入、输出分别为 0.02、1、4 元，高峰翻倍。北京时间非节假日周一至周五 09:00–12:00、14:00–18:00 为高峰。费用不含电费、网络流量或手动重复刷新。","",
        "## 同一批材料的对照","",
        "本地测试使用 llama.cpp、CPU 6 线程、Q4_K_M、2048 token 上下文，禁用权重重排，按顺序启动独立测试进程。两款都只传文字，VL 不加载图像投影文件。测试期间电脑还在跑其他推理进程，后台负载和 API 网络延迟均有波动。耗时为客户端发送请求到完整收到回复，未计模型启动。","",
        "| 模型 | 6 句翻译中位数 | 最快至最慢 | 6 项精简分类 | 分类符合预期 |","|---|---:|---:|---:|---:|"]
    expected=["神经网络","机器学习","语言模型与对话","视觉与多模态","非AI","非AI"]
    for model,d in zip(name,rows):
        times=[d[k]["seconds"] for k,_ in tests]
        c=d["compact"]
        labels=json.loads(c["content"]).get("topics",[])
        matches=sum(a==b for a,b in zip(expected,labels))
        report.append(f"| {model} | {median(times):.2f} 秒 | {min(times):.2f}–{max(times):.2f} 秒 | {c['seconds']:.2f} 秒 | {matches}/6 |")
    report+=["","精简分类只要求返回 6 个主题。四个 AI 题材为神经网络、机器学习、聊天机器人和计算机视觉，另加机场英语与跑步训练两个干扰项。样本小且标题清晰，不能用来推断一般准确率。","",
        "另用拾听完整分类提示词生成主题、难度与听前提示，同样 6 项，Flash 用时 3.72 秒，VL 用时 159.30 秒。VL 给两项非 AI 素材生成了预设列表之外的专栏名。文本版仅做精简分类，无完整分类耗时。真实整批导读只测了云端，约 7544 个输入 token 已超过本地本轮测试窗口，需要更长上下文或拆批。","",
        "## 逐句译文","",
        "前 3 句取自本地课程字幕，后 3 句用于检查机器学习术语与否定关系。均只看当前一句，未提供上下文。",""]
    for k,req in tests:
        report+=["### "+req["messages"][1]["content"],""]
        for model,d in zip(name,rows):
            report.append("- **"+model+"**　"+d[k]["content"].strip())
        report.append("")
    full=index("vl")
    other=median(full[k]["seconds"] for k,_ in tests)
    prev=index("text-busy")
    busytext=median(prev[k]["seconds"] for k,_ in tests)
    report+=["## 怎样看这些差异","",
        "两款本地模型的主文件均约 5.03 GB。VL 另有约 0.75 GB 的图像投影文件，本次不加载。测试进程的工作集曾达到约 5.1 GB。内存占用与磁盘文件大小是不同指标。","",
        f"前期有两个其他模型进程时，VL 翻译的中位数为 {other:.2f} 秒，文本版为 {busytext:.2f} 秒。表格采用后期只观察到一个其他模型进程时的结果。没有控制后台进程的推理负载，两次本地测试也分别有不同的输出长度。不能把速度差全部归因于模型结构。","",
        "第 2 句来自 TED-Ed 的机器学习内容，self-teaching programs 在这里指会自主学习的计算机程序。单独看一句容易被理解成自学课程。第 4 句的 generalize 在机器学习语境下用「泛化」更自然。语境和术语需要单独看，分类正确不代表译文也准确。","",
        "## 复核条件","",
        "原始耗时、输出和 token 用量在 logs/ai-comparison。测试脚本为 tools/desk/compare_ai.py。测试模型不会常驻，原有视觉模型服务未被修改。","",
        "云端的单句翻译按每次请求收费，本地推理没有逐次接口费。电脑电费需要按额外耗电量计算，本次没有采集整机功率。拾听既有的本地查词、播放器、进度统计和推荐排序不调用大模型。","",
        "API 使用 [thinking.type=disabled](https://api-docs.deepseek.com/zh-cn/guides/thinking_mode/)，本地启动设置 --reasoning off，模板也设置 enable_thinking=false。模型资料见 [Qwen3-8B](https://huggingface.co/Qwen/Qwen3-8B)、[官方 GGUF](https://huggingface.co/Qwen/Qwen3-8B-GGUF) 和 [Qwen3-VL-8B-Instruct](https://huggingface.co/Qwen/Qwen3-VL-8B-Instruct)。"]
    (a.ROOT/"04_学习记录/拾听_AI模型对照与费用.md").write_text("\n".join(report)+"\n",encoding="utf8")
if __name__=="__main__":summarize()
