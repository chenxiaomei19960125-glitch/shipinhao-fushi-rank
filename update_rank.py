#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""视频号服饰商品闭环榜单 每日更新脚本（按三级类目各抓 Top20）
流程：登录 -> 拉分类树 -> 逐三级类目抓 Top20 -> 生成网页 -> git 推送
"""
import json
import os
import subprocess
import sys
import time
import urllib.request
import urllib.parse
import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

BASE = "https://api.youwant.cn"
WORKDIR = os.path.dirname(os.path.abspath(__file__))
CRED_FILE = WORKDIR + "/credentials.txt"

CAT1_TARGET = ["服饰内衣", "箱包皮具", "鞋靴"]

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/142.0 Safari/537.36")


def log(msg):
    print(f"[{datetime.datetime.now():%Y-%m-%d %H:%M:%S}] {msg}", flush=True)


def login():
    tel = os.environ.get("YOUWANT_TEL") or ""
    pwd = os.environ.get("YOUWANT_PWD") or ""
    if not tel or not pwd:
        tel, pwd = open(CRED_FILE, encoding="utf-8").read().strip().splitlines()[:2]
    data = urllib.parse.urlencode({"tel": tel, "pwd": pwd}).encode()
    req = urllib.request.Request(BASE + "/login/Login", data=data, method="POST")
    req.add_header("Content-Type", "application/x-www-form-urlencoded; charset=UTF-8")
    req.add_header("Origin", "https://www.youwant.cn")
    req.add_header("Referer", "https://www.youwant.cn/")
    req.add_header("User-Agent", UA)
    r = urllib.request.urlopen(req, timeout=30)
    body = json.loads(r.read().decode("utf-8"))
    if body.get("Code") != 200:
        raise RuntimeError(f"登录失败: {body.get('Msg')}")
    for hdr in r.headers.get_all("Set-Cookie") or []:
        if hdr.startswith("YOUWANTDATA="):
            return hdr.split(";", 1)[0]
    raise RuntimeError("登录响应中未找到 YOUWANTDATA cookie")


def http_get(url, cookie, retries=3):
    req = urllib.request.Request(url)
    req.add_header("Cookie", cookie)
    req.add_header("User-Agent", UA)
    req.add_header("Referer", "https://www.youwant.cn/")
    req.add_header("Origin", "https://www.youwant.cn")
    for i in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception:
            if i == retries - 1:
                raise
            time.sleep(1 + i)
    return None


def get_cat3_list(cookie):
    """从分类树里提取 服饰内衣/箱包皮具/鞋靴 下的所有三级类目"""
    j = http_get(BASE + "/v1/rank/GetWxaProductRankData?_=" + str(int(time.time() * 1000)), cookie)
    v2 = (j.get("Data") or {}).get("CateogryListV2") or []
    result = []

    def walk(nodes, cat1, cat2):
        for n in nodes:
            name = n.get("Name", "")
            lv = n.get("Level")
            if lv == 1:
                walk(n.get("Sub") or [], name, None)
            elif lv == 2:
                walk(n.get("Sub") or [], cat1, name)
            elif lv == 3:
                result.append({"id": n.get("Id"), "cat1": cat1, "cat2": cat2, "cat3": name})

    for n in v2:
        if n.get("Name") in CAT1_TARGET:
            walk(n.get("Sub") or [], n.get("Name"), None)
    return result


def fetch_list(cookie, cat3, period, date_code):
    url = (f"{BASE}/v1/rank/GetWxaProductRankList?pageIndex=1&pageSize=20"
           f"&dateCode={date_code}&period={period}&categoryId={cat3['id']}"
           f"&platformId=-1&rankType=21&isLiveProduct=-1&isVideoProduct=-1"
           f"&isCpsProduct=-1&isCustom=false&saleranktype=")
    j = http_get(url, cookie)
    if j.get("Code") != 200:
        raise RuntimeError(f"榜单拉取失败 {cat3['id']}: {j.get('Msg')}")
    items = (j.get("Data") or {}).get("ItemList") or []
    return [
        {
            "title": it.get("Title", ""),
            "img": it.get("ImgUrl", ""),
            "price": it.get("MinPriceDesc", ""),
            "sales": it.get("SaleCountDesc", ""),
            "amount": it.get("SaleAmountDesc", ""),
            "amountYuan": it.get("SaleAmountToYuan", 0),
        }
        for it in items
    ]


def dates():
    today = datetime.date.today()
    yesterday = today - datetime.timedelta(days=1)
    y = yesterday.strftime("%Y%m%d")
    if yesterday.month == 1:
        month_start = datetime.date(yesterday.year - 1, 12, 1)
    else:
        month_start = datetime.date(yesterday.year, yesterday.month - 1, 1)
    return {
        "day": {"label": "日榜", "period": 1, "dateCode": y, "date": yesterday.strftime("%Y-%m-%d")},
        "week": {"label": "最近7天", "period": 7, "dateCode": y, "date": f"截至 {yesterday.strftime('%Y-%m-%d')}"},
        "month": {"label": "月榜", "period": 30, "dateCode": month_start.strftime("%Y%m%d"),
                  "date": f"{month_start.year}-{month_start.month:02d}"},
    }


def main():
    log("开始更新")
    cookie = login()
    log("登录成功")

    cat3_list = get_cat3_list(cookie)
    log(f"三级类目共 {len(cat3_list)} 个")

    periods = dates()
    out = {}
    for pk, p in periods.items():
        out[pk] = {"label": p["label"], "date": p["date"], "cat3list": []}

    # 逐三级类目抓取（按时间维度并行为每个三级类目抓）
    tasks = [(pk, p, c) for pk, p in periods.items() for c in cat3_list]
    log(f"待抓取 {len(tasks)} 个 (三级类目 x 时间维度)")

    results = {}
    with ThreadPoolExecutor(max_workers=10) as ex:
        futs = {ex.submit(fetch_list, cookie, c, p["period"], p["dateCode"]): (pk, c)
                for pk, p, c in tasks}
        done = 0
        for fut in as_completed(futs):
            pk, c = futs[fut]
            try:
                items = fut.result()
            except Exception as e:
                log(f"失败 {pk}/{c['cat3']}: {e}")
                items = []
            results[(pk, c["id"])] = items
            done += 1
            if done % 100 == 0:
                log(f"进度 {done}/{len(tasks)}")

    # 组装
    for pk, p in periods.items():
        for c in cat3_list:
            items = results.get((pk, c["id"]), [])
            for i, it in enumerate(items):
                it["rank"] = i + 1
            out[pk]["cat3list"].append({
                "id": c["id"], "cat1": c["cat1"], "cat2": c["cat2"], "cat3": c["cat3"],
                "items": items,
            })
        n_cat3 = sum(1 for x in out[pk]["cat3list"] if x["items"])
        n_items = sum(len(x["items"]) for x in out[pk]["cat3list"])
        log(f"{p['label']}: {n_cat3} 个三级类目有商品, 共 {n_items} 条")

    with open(WORKDIR + "/rank_data.json", "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    log("rank_data.json 已生成")

    subprocess.run([sys.executable, WORKDIR + "/build_rank_html.py"], check=True)
    log("index.html 已生成")

    if os.environ.get("SKIP_PUSH") == "1":
        log("SKIP_PUSH=1，跳过 git 提交/推送")
        return

    subprocess.run(["git", "-C", WORKDIR, "add", "index.html"], check=True)
    commit_msg = f"daily update {datetime.datetime.now():%Y-%m-%d %H:%M}"
    r = subprocess.run(["git", "-C", WORKDIR, "commit", "-m", commit_msg])
    if r.returncode != 0:
        log("无变更，跳过提交")
        return
    subprocess.run(["git", "-C", WORKDIR, "push", "origin", "main"], check=True)
    log("已推送到 GitHub Pages")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        log(f"更新失败: {e}")
        sys.exit(1)
