#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""视频号服饰商品闭环榜单 每日更新脚本
流程：登录 -> 拉分类树 -> 按三级类目分组(钻取到叶子)抓 Top20 -> 生成网页/历史日榜快照 -> git 推送
一级类目：服饰内衣 / 箱包皮具 / 鞋靴 / 运动户外 / 珠宝首饰(仅时尚饰品)
"""
import json
import os
import subprocess
import sys
import time
import threading
import urllib.request
import urllib.parse
import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

try:
    from zoneinfo import ZoneInfo
    TZ = ZoneInfo("Asia/Shanghai")
except Exception:
    TZ = datetime.timezone(datetime.timedelta(hours=8))

BASE = "https://api.youwant.cn"
WORKDIR = os.path.dirname(os.path.abspath(__file__))
CRED_FILE = WORKDIR + "/credentials.txt"
DAILY_DIR = WORKDIR + "/data/daily"
HISTORY_DAYS = 3  # 历史日榜保留天数（滚动）

# 限速：全局最小请求间隔（秒），避免触发平台「操作过于频繁」封禁
# 平台风控较严（曾因 ~15 请求/秒被封），这里压到约 2 请求/秒
MIN_GAP = 0.5
_rate_lock = threading.Lock()
_last_req = [0.0]


class FatalError(Exception):
    """不可重试的致命错误（如账号被禁/限流），触发后应立即停止抓取"""
    pass


def throttle():
    global _last_req
    with _rate_lock:
        now = time.time()
        gap = now - _last_req[0]
        if gap < MIN_GAP:
            time.sleep(MIN_GAP - gap)
        _last_req[0] = time.time()

# 一级类目配置：None = 全部二级类目；列表 = 只取这些二级类目
CAT1_CONFIG = {
    "服饰内衣": None,
    "箱包皮具": None,
    "鞋靴": None,
    "运动户外": None,
    "珠宝首饰": ["时尚饰品"],
}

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
        throttle()
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception:
            if i == retries - 1:
                raise
            time.sleep(1 + i)
    return None


def is_ban(j):
    msg = str((j or {}).get("Msg") or "")
    return ("禁止" in msg) or ("频繁" in msg) or ("封" in msg)


def get_tree(cookie):
    j = http_get(BASE + "/v1/rank/GetWxaProductRankData?_=" + str(int(time.time() * 1000)), cookie)
    return (j.get("Data") or {}).get("CateogryListV2") or []


def collect_leaf_ids(node):
    """递归收集某节点下的所有叶子类目 Id"""
    subs = node.get("Sub") or []
    if not subs:
        return [node.get("Id")]
    ids = []
    for s in subs:
        ids += collect_leaf_ids(s)
    return ids


def build_groups(tree):
    """按三级类目分组；每组含其下所有叶子类目 Id（L3 或更深）"""
    groups = []
    for cat1_node in tree:
        cat1 = cat1_node.get("Name")
        if cat1 not in CAT1_CONFIG:
            continue
        allow_cat2 = CAT1_CONFIG[cat1]
        for cat2_node in cat1_node.get("Sub") or []:
            cat2 = cat2_node.get("Name")
            if allow_cat2 and cat2 not in allow_cat2:
                continue
            for cat3_node in cat2_node.get("Sub") or []:
                cat3 = cat3_node.get("Name")
                leaf_ids = collect_leaf_ids(cat3_node)
                groups.append({
                    "cat1": cat1, "cat2": cat2, "cat3": cat3,
                    "leaf_ids": leaf_ids,
                })
    return groups


def fetch_list(cookie, leaf_id, period, date_code):
    url = (f"{BASE}/v1/rank/GetWxaProductRankList?pageIndex=1&pageSize=20"
           f"&dateCode={date_code}&period={period}&categoryId={leaf_id}"
           f"&platformId=-1&rankType=21&isLiveProduct=-1&isVideoProduct=-1"
           f"&isCpsProduct=-1&isCustom=false&saleranktype=")
    j = http_get(url, cookie)
    if j.get("Code") != 200:
        if is_ban(j):
            raise FatalError(f"账号被限流/封禁: {j.get('Msg')}")
        raise RuntimeError(f"榜单拉取失败 {leaf_id}: {j.get('Msg')}")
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


def merge_items(item_lists):
    """合并某三级类目下多个叶子类目的商品，去重、按销售额倒序、取 Top20"""
    seen = set()
    merged = []
    for items in item_lists:
        for it in items:
            key = (it["title"], it["img"])
            if key in seen:
                continue
            seen.add(key)
            merged.append(it)
    merged.sort(key=lambda x: x.get("amountYuan") or 0, reverse=True)
    return merged[:20]


def fetch_groups(cookie, groups, period, date_code):
    """抓取所有组在某时间维度下的数据，返回 [{cat1,cat2,cat3,items}]"""
    tasks = []
    for gi, g in enumerate(groups):
        for lid in g["leaf_ids"]:
            tasks.append((gi, lid))
    log(f"  抓取 {len(tasks)} 个叶子类目 (period={period} dateCode={date_code})")

    leaf_results = {}
    done = 0
    fatal = []

    def do(gi, lid):
        return gi, lid, fetch_list(cookie, lid, period, date_code)

    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = [ex.submit(do, gi, lid) for gi, lid in tasks]
        for fut in as_completed(futs):
            try:
                gi, lid, items = fut.result()
                leaf_results[(gi, lid)] = items
            except FatalError as e:
                fatal.append(str(e))
                break  # 封禁/限流，立即停止
            except Exception as e:
                log(f"  失败 leaf={lid}: {e}")
                leaf_results[(gi, lid)] = []
            done += 1
            if done % 300 == 0:
                log(f"  进度 {done}/{len(tasks)}")
        if fatal:
            for fut in futs:
                fut.cancel()
            raise FatalError(fatal[0])

    out = []
    for gi, g in enumerate(groups):
        lists = [leaf_results.get((gi, lid), []) for lid in g["leaf_ids"]]
        items = merge_items(lists)
        for i, it in enumerate(items):
            it["rank"] = i + 1
        out.append({
            "id": g["leaf_ids"][0], "cat1": g["cat1"], "cat2": g["cat2"], "cat3": g["cat3"],
            "items": items,
        })
    return out


def dates():
    today = datetime.datetime.now(TZ).date()
    yesterday = today - datetime.timedelta(days=1)
    y = yesterday.strftime("%Y%m%d")
    if yesterday.month == 1:
        month_start = datetime.date(yesterday.year - 1, 12, 1)
    else:
        month_start = datetime.date(yesterday.year, yesterday.month - 1, 1)
    return {
        "week": {"label": "最近7天", "period": 7, "dateCode": y, "date": f"截至 {yesterday.strftime('%Y-%m-%d')}"},
        "day": {"label": "日榜", "period": 1, "dateCode": y, "date": yesterday.strftime("%Y-%m-%d")},
        "month": {"label": "月榜", "period": 30, "dateCode": month_start.strftime("%Y%m%d"),
                  "date": f"{month_start.year}-{month_start.month:02d}"},
    }


def main():
    log("开始更新")
    cookie = login()
    log("登录成功")

    tree = get_tree(cookie)
    groups = build_groups(tree)
    n_leaf = sum(len(g["leaf_ids"]) for g in groups)
    log(f"三级类目组 {len(groups)} 个，叶子类目 {n_leaf} 个")

    periods = dates()

    # 1) 当前三大时间维度
    out = {}
    for pk, p in periods.items():
        cat3list = fetch_groups(cookie, groups, p["period"], p["dateCode"])
        n_cat3 = sum(1 for x in cat3list if x["items"])
        n_items = sum(len(x["items"]) for x in cat3list)
        log(f"{p['label']}: {n_cat3} 个组有商品, 共 {n_items} 条")
        out[pk] = {"label": p["label"], "date": p["date"], "cat3list": cat3list}

    # 安全护栏：抓取结果为空时中止，绝不覆盖线上已有数据
    total_items = sum(len(x["items"]) for p in out.values() for x in p["cat3list"])
    if total_items == 0:
        raise FatalError("本次抓取全部为空（账号可能被限流/封禁），已中止，不覆盖线上数据")
    log(f"三个维度合计 {total_items} 条")

    with open(WORKDIR + "/rank_data.json", "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    log("rank_data.json 已生成")

    # 2) 历史日榜快照
    #    日常只写「昨天」的快照（复用第 1 步已抓的日榜数据，零额外请求），历史自然累积；
    #    首次回填旧日期可设置环境变量 BACKFILL_DAYS=7 一次性补齐。
    os.makedirs(DAILY_DIR, exist_ok=True)
    today = datetime.datetime.now(TZ).date()
    try:
        backfill = int(os.environ.get("BACKFILL_DAYS") or 0)
    except ValueError:
        backfill = 0
    span = max(HISTORY_DAYS, backfill)
    daily_dates = [today - datetime.timedelta(days=1 + i) for i in range(span)]

    yesterday = today - datetime.timedelta(days=1)
    for d in daily_dates:
        dc = d.strftime("%Y%m%d")
        fpath = f"{DAILY_DIR}/{d.strftime('%Y-%m-%d')}.json"
        if os.path.exists(fpath):
            continue  # 已存在，跳过
        if d == yesterday:
            cat3list = out["day"]["cat3list"]  # 复用已抓取的日榜，零额外请求
        elif backfill:
            cat3list = fetch_groups(cookie, groups, 1, dc)
        else:
            continue  # 非回填模式不主动补旧日期
        snap = {"label": "日榜", "date": d.strftime("%Y-%m-%d"), "cat3list": cat3list}
        with open(fpath, "w", encoding="utf-8") as f:
            json.dump(snap, f, ensure_ascii=False)
        log(f"历史快照 {d.strftime('%Y-%m-%d')} 已生成")

    # 清理过期快照（保留已有日期，最多 HISTORY_DAYS 个最新）
    existing = sorted([fn[:-5] for fn in os.listdir(DAILY_DIR)
                       if fn.endswith(".json") and fn != "manifest.json"], reverse=True)
    keep = set(existing[:HISTORY_DAYS])
    for fn in existing:
        if fn not in keep:
            os.remove(f"{DAILY_DIR}/{fn}.json")
    with open(f"{DAILY_DIR}/manifest.json", "w", encoding="utf-8") as f:
        json.dump(sorted(keep, reverse=True), f, ensure_ascii=False)
    log(f"历史快照 manifest 已生成（{len(keep)} 天）")

    # 3) 生成网页
    subprocess.run([sys.executable, WORKDIR + "/build_rank_html.py"], check=True)
    log("index.html 已生成")

    if os.environ.get("SKIP_PUSH") == "1":
        log("SKIP_PUSH=1，跳过 git 提交/推送")
        return

    subprocess.run(["git", "-C", WORKDIR, "add", "index.html", "data/daily"], check=True)
    commit_msg = f"daily update {datetime.datetime.now(TZ):%Y-%m-%d %H:%M}"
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
