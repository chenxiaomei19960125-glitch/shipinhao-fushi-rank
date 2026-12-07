#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""读取 rank_data.json，生成视频号服饰商品闭环榜单网页（按三级类目各 Top20）"""
import json
import os

WORKDIR = os.path.dirname(os.path.abspath(__file__))
DATA = json.load(open(os.path.join(WORKDIR, "rank_data.json"), encoding="utf-8"))

PERIODS = [
    {"key": "week", "label": "最近7天"},
    {"key": "day", "label": "日榜"},
    {"key": "month", "label": "月榜"},
]

CAT1_ORDER = ["服饰内衣", "箱包皮具", "鞋靴"]
CAT_COLORS = {
    "服饰内衣": {"bg": "#eef2ff", "fg": "#4f46e5"},
    "箱包皮具": {"bg": "#fff4e5", "fg": "#d97706"},
    "鞋靴": {"bg": "#e6f7ee", "fg": "#0e9f6e"},
}

HTML = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>视频号服饰商品闭环榜单</title>
<style>
  :root { --primary:#ff5c1a; --text:#1f2329; --muted:#86909c; --line:#f0f1f3; --bg:#f5f6f8; }
  * { box-sizing:border-box; margin:0; padding:0; }
  body { font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei","Segoe UI",sans-serif; background:var(--bg); color:var(--text); -webkit-font-smoothing:antialiased; }
  .wrap { max-width:1200px; margin:0 auto; padding:24px 16px 60px; }
  .header { display:flex; align-items:flex-start; justify-content:space-between; gap:16px; flex-wrap:wrap; }
  h1 { font-size:24px; font-weight:700; }
  h1 .tag { display:inline-block; font-size:12px; font-weight:600; color:#fff; background:var(--primary); border-radius:6px; padding:3px 8px; vertical-align:4px; margin-left:8px; }
  .sub { color:var(--muted); font-size:13px; margin-top:6px; }
  .filters { display:flex; align-items:center; gap:10px; flex-wrap:wrap; }
  .fgroup { display:flex; align-items:center; gap:6px; background:#fff; border:1px solid #e5e6eb; border-radius:8px; padding:4px 8px; }
  .fgroup .lbl { font-size:12px; color:var(--muted); }
  .pill { border:none; background:transparent; color:#4e5969; padding:6px 12px; border-radius:6px; cursor:pointer; font-size:13px; white-space:nowrap; }
  .pill:hover { color:var(--primary); }
  .pill.on { background:var(--primary); color:#fff; font-weight:600; }
  select { border:1px solid #e5e6eb; border-radius:6px; padding:6px 8px; font-size:13px; color:#4e5969; background:#fff; cursor:pointer; max-width:220px; outline:none; }
  select:focus { border-color:var(--primary); }
  .grp { background:#fff; border-radius:12px; margin-top:16px; overflow:hidden; box-shadow:0 1px 3px rgba(16,24,40,.06); }
  .grp-hd { display:flex; align-items:center; gap:10px; padding:12px 16px; background:#fafbfc; border-bottom:1px solid var(--line); cursor:pointer; }
  .grp-hd .badge { display:inline-block; font-size:11px; font-weight:600; padding:2px 7px; border-radius:4px; white-space:nowrap; }
  .grp-hd .t3 { font-size:15px; font-weight:700; }
  .grp-hd .t2 { font-size:12px; color:var(--muted); }
  .grp-hd .cnt { font-size:12px; color:var(--muted); margin-left:auto; }
  .grp-hd .arrow { color:var(--muted); transition:transform .2s; }
  .grp.open .arrow { transform:rotate(90deg); }
  table { width:100%; border-collapse:collapse; }
  thead th { text-align:left; font-size:13px; color:var(--muted); font-weight:600; padding:12px 16px; background:#fff; border-bottom:1px solid var(--line); white-space:nowrap; }
  tbody td { padding:10px 16px; border-bottom:1px solid var(--line); vertical-align:middle; }
  tbody tr:last-child td { border-bottom:none; }
  tbody tr:hover { background:#fafafa; }
  .rank { font-size:14px; font-weight:700; color:#4e5969; text-align:center; width:52px; }
  .rank.r1 { color:#f43f5e; font-size:17px; } .rank.r2 { color:#fb8c1c; font-size:17px; } .rank.r3 { color:#f5c344; font-size:17px; }
  .prod { display:flex; align-items:center; gap:12px; }
  .prod img { width:48px; height:48px; border-radius:8px; object-fit:cover; background:#f2f3f5; flex-shrink:0; }
  .prod .name { font-size:14px; line-height:1.45; }
  .price { font-size:15px; font-weight:700; color:#f53f3f; white-space:nowrap; }
  .num { font-size:14px; font-weight:600; }
  .amount { color:#1f2329; } .sales { color:#4e5969; }
  .empty { text-align:center; padding:40px; color:var(--muted); }
  th.sortable { cursor:pointer; user-select:none; white-space:nowrap; }
  th.sortable:hover { color:var(--primary); }
  .sarrow { margin-left:4px; color:#c9cdd4; font-size:11px; }
  .sarrow.on { color:var(--primary); font-weight:700; }
  footer { margin-top:20px; font-size:12px; color:var(--muted); text-align:center; line-height:1.8; }
  @media (max-width:720px) { .prod .name { max-width:200px; } }
</style>
</head>
<body>
<div class="wrap">
  <div class="header">
    <div>
      <h1>视频号服饰商品闭环榜单<span class="tag">服饰内衣 · 箱包皮具 · 鞋靴</span></h1>
      <div class="sub" id="subLine">数据来源：友望数据（视频号电商）</div>
    </div>
    <div class="filters">
      <div class="fgroup"><span class="lbl">时间</span>
        <button class="pill on" data-key="week">最近7天</button>
        <button class="pill" data-key="day">日榜</button>
        <button class="pill" data-key="month">月榜</button>
      </div>
      <div class="fgroup"><span class="lbl">一级类目</span>
        <button class="pill on" data-cat1="">全部</button>
        <button class="pill" data-cat1="服饰内衣">服饰内衣</button>
        <button class="pill" data-cat1="箱包皮具">箱包皮具</button>
        <button class="pill" data-cat1="鞋靴">鞋靴</button>
      </div>
      <div class="fgroup"><span class="lbl">三级类目</span>
        <select id="catSel"><option value="">全部三级类目</option></select>
      </div>
    </div>
  </div>
  <div id="content"></div>
  <footer>
    榜单数据抓取自友望数据「商品排行榜」。每个三级类目各展示 Top 20（不足 20 个则展示全部）。<br>
    客单价为该商品售价；销量/销售额为该时间维度的累计值。数据每日 15:00 滚动更新。
  </footer>
</div>
<script>
var DATA = __DATA__;
var PERIODS = __PERIODS__;
var CAT_COLORS = __CAT_COLORS__;
var curPeriod = 'week';
var curCat1 = '';
var curCat3 = '';

function fmtPrice(p){ return p ? ('¥'+p) : '—'; }
function parseSales(s){ s=String(s||''); var n=parseFloat(s.replace(/w/g,''))||0; if(/w$/.test(s)) n*=10000; return n; }

var sortState = {}; // gid -> {key:'amount'|'sales', dir:'desc'|'asc'}
function getSort(gid){ if(!sortState[gid]) sortState[gid]={key:'amount',dir:'desc'}; return sortState[gid]; }
function itemVal(it,key){ return key==='sales' ? parseSales(it.sales) : (it.amountYuan||0); }
function sortGroupItems(g,key,dir){
  g.items.sort(function(a,b){
    var va=itemVal(a,key), vb=itemVal(b,key);
    return dir==='asc' ? va-vb : vb-va;
  });
}
function findGroup(gid){
  var d=currentData();
  for(var i=0;i<d.cat3list.length;i++){ if(String(d.cat3list[i].id)===String(gid)) return d.cat3list[i]; }
  return null;
}
function theadHTML(g){
  var st=getSort(g.id);
  function arrow(key){ return '<span class="sarrow'+(st.key===key?' on':'')+'">'+(st.key===key?(st.dir==='asc'?'▲':'▼'):'⇅')+'</span>'; }
  return '<table><thead><tr>'
    + '<th style="width:52px;text-align:center;">排名</th>'
    + '<th>商品名称</th><th>客单价</th>'
    + '<th class="sortable" data-sort="sales">销量'+arrow('sales')+'</th>'
    + '<th class="sortable" data-sort="amount">销售额'+arrow('amount')+'</th>'
    + '</tr></thead>';
}
function tbodyHTML(g){
  var items=g.items||[];
  var html='<tbody>';
  if(!items.length){ html+='<tr><td colspan="5" class="empty">该三级类目暂无上榜商品</td></tr>'; }
  items.forEach(function(it,i){
    var rcls=i===0?'r1':(i===1?'r2':(i===2?'r3':''));
    html+='<tr><td class="rank '+rcls+'" style="text-align:center;">'+(i+1)+'</td>'
      + '<td><div class="prod"><img src="'+(it.img||'')+'" loading="lazy" onerror="this.style.visibility=\'hidden\'" alt=""><div class="name">'+(it.title||'')+'</div></div></td>'
      + '<td class="price">'+fmtPrice(it.price)+'</td>'
      + '<td class="num sales">'+(it.sales||'—')+'</td>'
      + '<td class="num amount">'+(it.amount||'—')+'</td></tr>';
  });
  html+='</tbody>';
  return html;
}

function currentData(){ return DATA[curPeriod]; }

function cat3List(){
  var d = currentData();
  return (d.cat3list||[]).filter(function(c){ return (!curCat1 || c.cat1===curCat1); });
}

function fillCatSel(){
  var sel = document.getElementById('catSel');
  var cur = sel.value;
  var groups = {};
  currentData().cat3list.forEach(function(c){ (groups[c.cat1]=groups[c.cat1]||[]).push(c); });
  var html = '<option value="">全部三级类目</option>';
  CAT_ORDER.forEach(function(c1){
    if(curCat1 && c1!==curCat1) return;
    var list = groups[c1]||[];
    if(!list.length) return;
    html += '<optgroup label="'+c1+'">';
    list.forEach(function(c){ html += '<option value="'+c.id+'">'+c.cat3+'</option>'; });
    html += '</optgroup>';
  });
  sel.innerHTML = html;
  sel.value = cur;
  curCat3 = sel.value;
}

function render(){
  var d = currentData();
  var groups = cat3List().filter(function(c){ return !curCat3 || String(c.id)===String(curCat3); });
  groups.forEach(function(g){
    var st = getSort(g.id);
    sortGroupItems(g, st.key, st.dir);
  });
  var box = document.getElementById('content');
  var html = '';
  var totalItems = 0;
  if(!groups.length){ html = '<div class="empty">该筛选下暂无数据</div>'; }
  groups.forEach(function(g){
    var items = g.items||[];
    totalItems += items.length;
    var c = CAT_COLORS[g.cat1] || {bg:'#f2f3f5',fg:'#4e5969'};
    html += '<div class="grp open">';
    html += '<div class="grp-hd" data-gid="'+g.id+'">'
      + '<span class="arrow">▶</span>'
      + '<span class="badge" style="background:'+c.bg+';color:'+c.fg+';">'+g.cat1+'</span>'
      + '<span class="t3">'+g.cat3+'</span>'
      + (g.cat2?('<span class="t2">· '+g.cat2+'</span>'):'')
      + '<span class="cnt">'+items.length+' 个商品</span></div>';
    html += theadHTML(g) + tbodyHTML(g) + '</table></div>';
  });
  box.innerHTML = html;
  document.getElementById('subLine').textContent = '数据来源：友望数据（视频号电商） · '+d.label+'（'+d.date+'） · 共 '+(groups.length)+' 个三级类目 · '+totalItems+' 条商品';
}

// 事件委托（折叠 + 排序，只绑定一次）
(function(){
  var box = document.getElementById('content');
  box.addEventListener('click', function(ev){
    var th = ev.target.closest('th.sortable');
    if(th){
      var grp = th.closest('.grp');
      var g = findGroup(grp.getAttribute('data-gid'));
      if(!g) return;
      var st = getSort(g.id);
      var key = th.getAttribute('data-sort');
      if(st.key===key){ st.dir = st.dir==='desc' ? 'asc' : 'desc'; }
      else { st.key = key; st.dir = 'desc'; }
      sortGroupItems(g, st.key, st.dir);
      grp.querySelector('thead').outerHTML = theadHTML(g);
      grp.querySelector('tbody').outerHTML = tbodyHTML(g);
      return;
    }
    var hd = ev.target.closest('.grp-hd');
    if(hd){
      var grp2 = hd.parentElement;
      grp2.classList.toggle('open');
      var tb2 = grp2.querySelector('table');
      if(tb2) tb2.style.display = grp2.classList.contains('open') ? '' : 'none';
    }
  });
})();

var CAT_ORDER = __CAT_ORDER__;
document.querySelectorAll('.pill[data-key]').forEach(function(b){
  b.addEventListener('click', function(){
    document.querySelectorAll('.pill[data-key]').forEach(function(x){ x.classList.remove('on'); });
    b.classList.add('on');
    curPeriod = b.getAttribute('data-key');
    fillCatSel(); render();
  });
});
document.querySelectorAll('.pill[data-cat1]').forEach(function(b){
  b.addEventListener('click', function(){
    document.querySelectorAll('.pill[data-cat1]').forEach(function(x){ x.classList.remove('on'); });
    b.classList.add('on');
    curCat1 = b.getAttribute('data-cat1');
    fillCatSel(); render();
  });
});
document.getElementById('catSel').addEventListener('change', function(){ curCat3 = this.value; render(); });

fillCatSel();
render();
</script>
</body>
</html>
"""

payload = json.dumps(DATA, ensure_ascii=False)
html = (HTML
        .replace("__DATA__", payload)
        .replace("__PERIODS__", json.dumps(PERIODS, ensure_ascii=False))
        .replace("__CAT_COLORS__", json.dumps(CAT_COLORS, ensure_ascii=False))
        .replace("__CAT_ORDER__", json.dumps(CAT1_ORDER, ensure_ascii=False)))

with open(os.path.join(WORKDIR, "index.html"), "w", encoding="utf-8") as f:
    f.write(html)
print("written index.html", len(html), "bytes")
