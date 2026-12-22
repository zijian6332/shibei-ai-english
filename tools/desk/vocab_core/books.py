# -*- coding: utf-8 -*-
"""词书 V2：三级目录 主类 → 分组 → 词书（+ 分组全选并集 / 教材分册）。

数据来自冻结的 data/books.json（schema 2；保持现有目录与成员顺序）：
  mains[] → groups[] → union{id,count,words} + items[{id,name,display,series,count,words}]

对上层保持简单接口：get/words/size/name/path/all/默认书；
三级目录另给 mains()/groups()/items()。旧 V1.1 的 11 个词书 id 用 LEGACY 映射到
对应分组的「全选」并集，保证旧进度能落到同一批词上。
"""
import io
import json
import os





# 旧 V1.1 词书 id → V2 分组并集 id
LEGACY = {
    "xiaoxue": "xx-ci-all",
    "chuzhong": "zhongkao-all",
    "gaokao": "gaokao-all",
    "cet4": "cet4-all",
    "cet6": "cet6-all",
    "kaoyan": "kaoyan-all",
    "kaobo": "kaoyan-all",
    "ielts": "ielts-all",
    "toefl": "toefl-all",
    "gre": "gre-all",
}


def _load(DATA):
    with io.open(os.path.join(DATA, "books.json"), encoding="utf-8") as f:
        data = json.load(f)
    supplement = os.path.join(DATA, "phrase_books.json")
    if os.path.exists(supplement):
        with io.open(supplement, encoding="utf-8") as f:
            items = json.load(f).get("items", [])
        groups = {g["id"]: g for m in data.get("mains", []) for g in m.get("groups", [])}
        for item in items:
            group = groups.get(item.get("group"))
            if not group or any(old["id"] == item["id"] for old in group["items"]):
                continue
            group["items"].append(item)
            union = group["union"]
            seen = set(union["words"])
            for word in item["words"]:
                if word not in seen:
                    union["words"].append(word)
                    seen.add(word)
            union["count"] = len(union["words"])
    return data


def _build(data):
    books = {}
    mains = []
    groups = {}
    for m in data.get("mains", []):
        mm = {"id": m["id"], "name": m["name"], "groups": []}
        for g in m.get("groups", []):
            u = g["union"]
            gid = g["id"]
            union_book = {
                "id": u["id"],
                "name": g.get("union_name") or (g["name"] + "（全选）"),
                "display": g.get("union_name") or (g["name"] + "（全选）"),
                "count": u["count"],
                "words": u["words"],
                "kind": "union",
                "type": "word",
                "series": "",
                "is_union": True,
                "group": gid,
                "main": m["id"],
                "path": [m["name"], g["name"]],
                "source_status": "community_compilation",
                "source_version": "community",
                "count_rule": "ordered_unique_first_occurrence_union",
                "official_entry_count": None,
                "source_note": "词表由民间整理；分组全选按现有成员首次出现去重。",
            }
            books[union_book["id"]] = union_book
            items = []
            for it in g.get("items", []):
                b = {
                    "id": it["id"],
                    "name": it["name"],
                    "display": it.get("display") or it["name"],
                    "count": it["count"],
                    "words": it["words"],
                    "kind": it.get("kind") or "",
                    "type": it.get("type") or "word",
                    "series": it.get("series") or "",
                    "is_union": False,
                    "group": gid,
                    "main": m["id"],
                    "path": [m["name"], g["name"]],
                }
                b.update({
                    "source_status": "community_compilation",
                    "source_version": "community",
                    "count_rule": "existing_ordered_membership",
                    "official_entry_count": None,
                    "source_note": "词表由民间整理；保留原始成员与顺序。",
                })
                books[b["id"]] = b
                items.append(b)
            series = []
            for it in items:
                s = it.get("series") or ""
                if s and s not in series:
                    series.append(s)
            gg = {
                "id": gid,
                "name": g["name"],
                "main": m["id"],
                "union": union_book,
                "items": items,
                "series": series,
                "count": len(items),
            }
            groups[gid] = gg
            mm["groups"].append(gg)
        mains.append(mm)
    return books, mains, groups
