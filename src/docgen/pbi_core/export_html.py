"""Выгрузка документации в HTML-фрагмент для Confluence.

Формат фрагмента: ``<meta charset>``, ``<style>`` плюс один
``<div class="pbi-wrap">`` без ``<html>/<head>/<body>`` — Confluence
сохраняет макрос как текст, поэтому разметка и стили самодостаточны.
Мета-тег кодировки обязателен: без него браузер на машине с русской
локалью читает UTF-8 как cp1251 и показывает «кракозябры». Тот же файл
открывается локально в браузере.

Таблицы разделов раскрываются: группировка идёт по таблицам модели и листам
отчёта, поэтому название таблицы стоит один раз в заголовке группы, а ниже —
все её столбцы или меры. Служебные разделы lineage в HTML не выводятся.
"""
from __future__ import annotations

import base64
import html
import os
import re
import sys
from datetime import datetime
from typing import Any, List, Optional, Sequence, Tuple

from .document import (
    Block,
    Link,
    Muted,
    RichText,
    Section,
    build_document,
    cell_text,
)
from .fields import FIELD_KIND_LEGEND
from .linkcheck import check_html
from .mockup_grid import (
    KIND_HEADER,
    KIND_NOTE,
    KIND_ROW,
    KIND_SECTION,
    KIND_ZONE,
    build_grid,
    grid_columns,
)
from .mockup_positional import page_visual_count
from .mockup_positional import render_html as render_positional
from .schema import AnalysisResult, PageDoc, mockup_page_anchor, translit

# Первая строка фрагмента: кодировка видна и Confluence, и браузеру.
CHARSET_META = '<meta charset="utf-8">'

CONTENTS_NAME = "Содержание отчета"
# Служебные разделы lineage: в документ для Confluence не попадают.
LINEAGE_NAMES = {"Линейдж", "Lineage_Upstream", "Lineage_Downstream"}
# «Связи» в HTML не выводятся: направления видны на схеме модели.
HIDDEN_NAMES = LINEAGE_NAMES | {"Связи"}
# Справочные разделы уходят вниз — в блок «Дополнительно» после макетов.
DEFERRED_NAMES = {"Статистика", "Что дополнить", "Неиспользуемые объекты",
                  "Риски публикации", "Аудит модели"}

_STYLE = """
  .pbi-wrap{font-family:"Segoe UI",Arial,Calibri,sans-serif;color:#1f2937;line-height:1.6;
    max-width:none;width:100%;margin:0;padding:0;background:#fff}
  .pbi-wrap *{box-sizing:border-box}
  .pbi-header{position:relative;background:#001a3d;
    background:linear-gradient(120deg,#001a3d,#004b8f);
    color:#fff;padding:26px 96px 26px 28px;border-radius:10px;margin-bottom:18px}
  .pbi-logo{position:absolute;right:26px;top:50%;transform:translateY(-50%);
    width:52px;height:52px}
  .pbi-header h1{margin:0 0 6px;font-size:25px;color:#fff}
  .pbi-header p{margin:0;color:#cfe0f2;font-size:14px}
  .pbi-badge{display:inline-block;background:rgba(255,255,255,.16);
    border:1px solid rgba(255,255,255,.35);padding:2px 10px;border-radius:20px;
    font-size:12px;margin:6px 8px 0 0}
  .pbi-layout{display:grid;grid-template-columns:minmax(0,1fr) 285px;gap:26px;align-items:start}
  .pbi-content{background:#fff;border:1px solid #dfe3e8;border-radius:10px;
    padding:26px 28px;min-width:0}
  .pbi-content section{margin-bottom:38px;min-width:0}
  .pbi-content h2{font-size:21px;color:#00325f;border-bottom:2px solid #0078d4;
    padding-bottom:8px;margin:0 0 14px}
  .pbi-content h3{font-size:15px;color:#0b3d66;margin:18px 0 8px}
  .pbi-content a{color:#0078d4}
  .pbi-empty{border-left:4px solid #0078d4;background:#e7f1fa;padding:9px 13px;
    border-radius:0 6px 6px 0;margin:13px 0;font-size:13.5px}
  .pbi-wrap table{border-collapse:collapse;width:100%;font-size:13.5px;margin:12px 0}
  .pbi-wrap th,  .pbi-wrap td{border:1px solid #dfe3e8;padding:7px 9px;
    text-align:left;vertical-align:top;overflow-wrap:break-word;
    word-break:normal;hyphens:auto}
  .pbi-wrap th{background:#e7f1fa;color:#00325f}
  .pbi-wrap tr:nth-child(even) td{background:#fafbfc}
  .pbi-content tr:target td{background:#fff3c4}
  .pbi-content :target{scroll-margin-top:14px}
  .pbi-code{margin:0;font-family:Consolas,monospace;font-size:11.5px;
    white-space:pre-wrap;overflow-wrap:anywhere;word-break:normal;
    max-width:100%;color:#1f2430}
  .pbi-inline{font-family:Consolas,monospace;font-size:11.5px;color:#1f2430}
  .pbi-c-kw{color:#0031a8;font-weight:600}
  .pbi-c-fn{color:#7b2d8e}
  .pbi-c-str{color:#a31515}
  .pbi-c-num{color:#0b6b3a}
  .pbi-c-com{color:#8a8a8a;font-style:italic}
  .pbi-group{border:1px solid #dfe3e8;border-radius:8px;margin:10px 0;background:#fff}
  .pbi-group>summary{cursor:pointer;padding:8px 12px;font-weight:600;font-size:14px;
    color:#00325f;background:#f3f7fb;border-radius:8px;list-style-position:inside}
  .pbi-group[open]>summary{border-bottom:1px solid #dfe3e8;border-radius:8px 8px 0 0}
  .pbi-group>summary.pbi-target{background:#fff3c4;box-shadow:inset 3px 0 0 #0078d4}
  .pbi-block-link{color:inherit;text-decoration:none;
    border-bottom:1px dashed #9dc3e6}
  .pbi-block-link:hover{color:#0078d4;border-bottom-color:#0078d4}
  .pbi-group-body{padding:2px 12px 10px}
  .pbi-group .pbi-group{margin:8px 0}
  .pbi-group-note{color:#5b6472;font-size:12.5px;margin:8px 0 0}
  .pbi-group-desc{color:#6b7280;font-weight:400}
  .pbi-muted{color:#6b7280}
  .pbi-wrap .mockup-grid{table-layout:fixed;border-collapse:collapse;width:100%;background:#fff}
  .pbi-wrap .mockup-grid thead th{position:sticky;top:0;z-index:3;
    background:#bdd7ee;color:#0b3d66;border:1px solid #c9ced6;
    padding:4px 6px;text-align:left;font-size:11.5px}
  .pbi-wrap .mockup-grid tbody tr:nth-child(even) td.mockup-cell{background:#fafbfc}
  .pbi-wrap .mockup-grid td{border:1px solid #c9ced6;padding:4px 6px;
    vertical-align:top;min-height:20px;overflow-wrap:break-word;
    word-break:normal}
  .role-chip{display:inline-block;background:#e7f1fa;color:#0b3d66;
    border-radius:10px;padding:0 7px;font-size:11px;margin:1px 3px 1px 0;
    white-space:nowrap}
  .pbi-missing{color:#b45309;background:#fff7ed;border-bottom:1px dotted #b45309;
    padding:0 2px;border-radius:3px}
  .mockup-legend{display:flex;flex-wrap:wrap;gap:8px;margin:6px 0 10px;
    font-size:12px;color:#5b6472}
  .legend-chip{border-left:4px solid #8fa9c9;background:#f7f9fc;padding:1px 8px;
    border-radius:0 4px 4px 0}
  .mockup-field-legend{color:#5b6472;font-size:12px;margin:2px 0 8px}
  .pbi-tools{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 14px}
  .pbi-tools button{cursor:pointer;border:1px solid #b9c6d6;background:#f3f7fb;
    color:#00325f;border-radius:6px;padding:5px 11px;font-size:12.5px}
  .pbi-tools button:hover{background:#e7f1fa;border-color:#0078d4}
  .pbi-section-actions{margin:10px 0 0;text-align:right;font-size:12px}
  .pbi-section-actions a{text-decoration:none}
  .pbi-diagram{margin:12px 0;border:1px solid #dfe3e8;border-radius:8px;
    background:#fbfcfe;padding:8px;overflow:auto;max-width:100%}
  .pbi-diagram svg{display:block;max-width:none;height:auto}
  .pbi-diagram text{pointer-events:none}
  .pbi-diagram a:hover .pbi-node-body{stroke:#0078d4;stroke-width:2}
  .pbi-diagram-link .pbi-link-line{transition:stroke .12s,stroke-width .12s}
  .pbi-diagram-link.is-active .pbi-link-line{stroke:#0078d4;stroke-width:2.4}
  .pbi-diagram-link.is-active .pbi-link-arrow{fill:#0078d4}
  .pbi-rel-label.is-active{fill:#00325f}
  .pbi-rel-field .pbi-field-bg{fill:#dbeafe}
  .pbi-rel-field.is-active .pbi-field-bg{fill:#bfdbfe}
  .pbi-rel-field.is-active .pbi-field-accent{fill:#00325f}
  .pbi-rel-field.is-active text{fill:#00325f;font-weight:700}
  .pbi-wrap .mockup-zone{background:#e2efda;color:#0b3d66;font-weight:600}
  .pbi-wrap .mockup-section{background:#f2f2f2;color:#1f2430;font-weight:600}
  .pbi-wrap .mockup-h{background:#bdd7ee;color:#0b3d66;font-weight:600}
  .pbi-wrap .mockup-cell{color:#0b64a0;font-family:Consolas,monospace;font-size:11px;
    white-space:pre-wrap}
  .pbi-wrap .mockup-group{background:#d9e1f2;color:#1f2430;font-weight:600;font-size:11px}
  .pbi-wrap .mockup-empty{border:0;background:transparent;padding:0}
  .pbi-wrap .mockup-note{color:#6b7280;font-size:11px;margin:8px 0 0}
  .mockup-canvas{position:relative;width:100%;border:1px solid #c9ced6;
    background:#fff;overflow:hidden;margin:10px 0;
    container-type:inline-size;
    font-family:"Segoe UI",Tahoma,sans-serif;color:#1f2430}
  .mockup-box{position:absolute;border:1px solid transparent;border-radius:3px;
    overflow:hidden;box-sizing:border-box;padding:3px 5px 11px;
    display:flex;flex-direction:column;font-size:10px;line-height:1.2;
    background:rgba(255,255,255,.55)}
  .mockup-ghost{background:rgba(255,255,255,.55)}
  .mockup-canvas a.mockup-box{display:flex;text-decoration:none;color:inherit}
  .mockup-canvas a.mockup-box:hover{border-color:#0078d4;
    box-shadow:0 0 0 2px rgba(0,120,212,.25);z-index:2}
  .mockup-title{flex:none;font-weight:600;font-size:11px;white-space:nowrap;
    overflow:hidden;text-overflow:ellipsis;margin-bottom:2px}
  .mockup-body{position:relative;flex:1;min-height:0;overflow:hidden}
  .mockup-kpi{display:flex;flex-direction:column;justify-content:center;
    height:100%;gap:2px}
  .mockup-kpi-value{font-size:24px;font-weight:300;line-height:1}
  .mockup-kpi-label{font-size:9px;color:#4a5568;white-space:nowrap;
    overflow:hidden;text-overflow:ellipsis}
  .mockup-kpi-list{display:flex;flex-direction:column;gap:2px;font-size:9px}
  .mockup-kpi-row{display:flex;justify-content:space-between;gap:8px;
    border-bottom:1px solid #eef1f5}
  .mockup-bars{display:flex;align-items:flex-end;gap:6%;height:100%;
    padding:6px 2px 10px}
  .mockup-bar{flex:1;border-radius:1px 1px 0 0;min-height:6%}
  .mockup-hbars{display:flex;flex-direction:column;justify-content:center;
    gap:4px;height:100%}
  .mockup-hbar{height:8px;border-radius:1px}
  .mockup-chart{height:100%}
  .mockup-combo{position:relative;height:100%}
  .mockup-combo-line{position:absolute;inset:0;pointer-events:none}
  .mockup-combo-line svg{width:100%;height:100%}
  .mockup-waterfall{display:flex;align-items:flex-end;gap:4%;height:100%}
  .mockup-wf-column{position:relative;flex:1;height:100%}
  .mockup-wf-bar{position:absolute;left:12%;right:12%;border-radius:1px}
  .mockup-wf-total{outline:1px solid rgba(60,70,85,.25);outline-offset:-1px}
  .mockup-anchor{position:absolute;pointer-events:none}
  .mockup-svg{display:block;width:100%;height:100%}
  .mockup-donut{position:relative;width:min(70%,86px);aspect-ratio:1;
    border-radius:50%;margin:2px auto}
  .mockup-donut-hole{position:absolute;inset:30%;background:#fff;
    border-radius:50%}
  .mockup-treemap{position:relative;height:100%;background:#fff}
  .mockup-treemap span{position:absolute;border:1px solid #fff;
    border-radius:1px}
  .mockup-hbar-stack{display:flex;align-items:center;gap:1px;height:100%}
  .mockup-hbar-stack span{height:30%;min-height:8px;border-radius:1px}
  .mockup-bar-stack{display:flex;flex-direction:column;justify-content:center;
    gap:1px;height:100%}
  .mockup-bar-stack span{width:34%;margin:0 auto;min-height:4px;
    border-radius:1px}
  .mockup-map{position:relative;height:100%;background:#eef4fb;
    border-radius:2px}
  .mockup-map span{position:absolute;border-radius:1px}
  .mockup-axis{font-size:7.5px;color:#5b6472;white-space:nowrap;
    overflow:hidden;text-overflow:ellipsis}
  .mockup-mini-table{width:100%;border-collapse:collapse;font-size:8px}
  .mockup-mini-table th{background:#f3f6fa;color:#243b53;text-align:left;
    padding:2px 3px;border-bottom:1px solid #dbe3ec;font-weight:600;
    white-space:nowrap;overflow:hidden}
  .mockup-mini-table td{padding:2px 3px;border-bottom:1px solid #eef1f5}
  .mockup-cell-dash{color:#9aa4b2}
  .mockup-table-empty{color:#6b7280;font-size:9px}
  .mockup-slicer{display:flex;flex-direction:column;gap:2px;font-size:9px;
    overflow:hidden}
  .mockup-slicer-head{font-size:8px;color:#6b7280;margin-bottom:1px}
  .mockup-slicer-item{display:flex;align-items:center;gap:4px;
    white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .mockup-slicer-check{width:7px;height:7px;border:1px solid #8a94a6;
    border-radius:2px;flex:none}
  .mockup-slicer-check-on{background:#118dff;border-color:#118dff}
  .mockup-slicer-tiles{display:flex;flex-direction:row;flex-wrap:wrap;
    align-content:center;gap:3px;height:100%;overflow:hidden}
  .mockup-slicer-tile{border:1px solid #c9ced6;border-radius:3px;
    background:#fff;color:#1f2430;font-size:9px;padding:1px 7px;
    white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:100%}
  .mockup-slicer-tile.is-on{background:#118dff;border-color:#118dff;
    color:#fff}
  .mockup-slicer-range{display:flex;flex-direction:row;align-items:center;
    justify-content:center;gap:6px;height:100%;overflow:hidden}
  .mockup-slicer-date{border:1px solid #c9ced6;border-radius:3px;
    background:#fff;font-size:9px;padding:2px 8px;white-space:nowrap;
    overflow:hidden;text-overflow:ellipsis}
  .mockup-slicer-sep{color:#5b6472;font-size:9px}
  .mockup-text{font-size:10px;line-height:1.3;white-space:pre-wrap;
    overflow:hidden}
  .mockup-image{font-size:20px;text-align:center;opacity:.6}
  .mockup-box[data-family="text"]{border-color:transparent !important}
  .mockup-raise,.mockup-back{position:absolute;right:0;width:14px;height:14px;
    line-height:12px;text-align:center;font-size:10px;font-weight:700;
    background:rgba(0,120,212,.85);color:#fff;
    cursor:pointer;display:none;user-select:none}
  .mockup-raise{top:0;border-radius:0 0 0 3px}
  .mockup-back{bottom:0;border-radius:3px 0 0 0;background:rgba(91,100,114,.85)}
  .mockup-box:hover .mockup-raise,.mockup-raise:focus,
  .mockup-box:hover .mockup-back,.mockup-back:focus{display:block}
  .mockup-raise:hover{background:#0078d4}
  .mockup-back:hover{background:#5b6472}
  .mockup-box.is-front{border-color:#00325f;
    box-shadow:0 0 0 2px rgba(0,50,95,.35)}
  .mockup-box.is-back{opacity:.7}
  .mockup-box-type{position:absolute;left:4px;bottom:1px;
    color:rgba(60,70,85,.55);font-size:7px;white-space:nowrap;
    overflow:hidden;text-overflow:ellipsis;pointer-events:none}
  .mockup-bookmark-badge{position:absolute;right:4px;top:4px;z-index:2;
    background:#eef2ff;border:1px solid #b9c2f0;color:#3b3f8f;
    border-radius:3px;font-size:8px;padding:0 4px;line-height:1.5;
    pointer-events:none}
  .mockup-bookmarks{display:flex;flex-wrap:wrap;align-items:center;
    gap:4px;margin:6px 0 0}
  .mockup-bookmarks-label{color:#6b7280;font-size:11px}
  .mockup-bookmark{border:1px solid #c9ced6;border-radius:10px;
    background:#fff;color:#1f2430;font-size:10px;padding:1px 8px;
    font:inherit;font-size:10px;cursor:pointer}
  .mockup-bookmark.is-active{background:#118dff;border-color:#118dff;
    color:#fff}
  .mockup-bookmark-reset{border-style:dashed;color:#5b6472}
  .mockup-off{display:none!important}
  .mockup-button{display:flex;align-items:center;justify-content:center;
    height:100%;border:1px solid #b9c2f0;border-radius:3px;background:#eef2ff;
    color:#1f2430;font-size:9px;padding:0 6px;overflow:hidden}
  .mockup-nav{display:flex;align-items:stretch;gap:3px;height:100%;
    overflow:hidden;padding:1px}
  .mockup-nav-button{display:flex;align-items:center;justify-content:center;
    flex:1 1 0;min-width:0;overflow:hidden;text-overflow:ellipsis;
    white-space:nowrap;border-radius:3px;padding:0 5px;line-height:1.2}
  .mockup-nav-button.is-active{font-weight:600}
  .mockup-placeholder{display:flex;align-items:center;justify-content:center;
    height:100%;color:#9aa3b2;font-size:16px}
  .pbi-toc{background:#fff;border:1px solid #dfe3e8;border-radius:10px;padding:16px 14px;
    position:sticky;top:14px;max-height:calc(100vh - 28px);overflow:auto}
  .pbi-toc h2{margin:0 0 10px;font-size:14px;color:#00325f;text-transform:uppercase;
    letter-spacing:.4px}
  .pbi-toc h3{margin:14px 0 6px;font-size:12px;color:#5b6472;text-transform:uppercase;
    letter-spacing:.3px}
  .pbi-toc ol{list-style:none;margin:0;padding:0;border-top:1px solid #dfe3e8}
  .pbi-toc ul{list-style:none;margin:0 0 6px 14px;padding:0}
  .pbi-toc ul a{padding:4px 8px;font-size:12.5px;color:#5b6472}
  .pbi-toc a{display:block;padding:6px 9px;border-radius:6px;color:#374151;
    font-size:13px;text-decoration:none;border-left:3px solid transparent}
  .pbi-toc a:hover{background:#e7f1fa;color:#00325f}
  .pbi-toc a.pbi-active{background:#0078d4;color:#fff;border-left-color:#00325f}
  .mockup-box:target{border-color:#0078d4;border-width:2px;
    box-shadow:0 0 0 3px rgba(0,120,212,.45);z-index:99}
  .pbi-footer{color:#6b7280;font-size:12.5px;padding:8px 4px 20px}
  @media (max-width:900px){
    /* Содержание остаётся справа и на узкой странице: уехав наверх, оно
       теряется при прокрутке длинного документа. */
    .pbi-layout{grid-template-columns:minmax(0,1fr) 240px;gap:16px}
    .pbi-content{padding:18px 16px}
  }
  @media print{
    .pbi-layout{display:block}
    .pbi-toc,.pbi-badge{display:none}
    .pbi-content{border:0;padding:0}
    .pbi-group{border:0}
    .pbi-group>summary{background:none;padding-left:0}
    .pbi-wrap tr,.pbi-wrap .mockup-canvas{page-break-inside:avoid}
    .pbi-content a{color:#1f2937;text-decoration:none}
    .pbi-content section{page-break-inside:auto}
  }
""".strip("\n")

_SCRIPT = """
(function(){
  function idFrom(hash){
    try{return decodeURIComponent((hash||'').replace(/^#/,'')||'');}catch(e){return '';}
  }
  function reveal(id){
    if(!id){return;}
    var target=document.getElementById(id);
    if(!target){return;}
    for(var node=target;node;node=node.parentElement){
      if(node.tagName==='DETAILS'){node.open=true;}
    }
    document.querySelectorAll('.pbi-target').forEach(function(el){
      el.classList.remove('pbi-target');
    });
    if(target.tagName==='DETAILS'){
      var summary=target.querySelector(':scope > summary');
      if(summary){summary.classList.add('pbi-target');}
    }
  }
  function fromHash(){reveal(idFrom(location.hash));}
  document.addEventListener('click',function(event){
    var target=event.target;
    var link=target&&target.closest?target.closest('a[href^="#"]'):null;
    if(link){reveal(idFrom(link.getAttribute('href')));}
  });
  window.addEventListener('hashchange',fromHash);
  fromHash();
  // Подсветка пункта содержания, который сейчас на экране.
  var tocLinks=document.querySelectorAll('.pbi-toc a[href^="#"]');
  var watched=[];
  tocLinks.forEach(function(link){
    var id=idFrom(link.getAttribute('href'));
    var node=id?document.getElementById(id):null;
    if(node){watched.push([link,node]);}
  });
  function mark(active){
    tocLinks.forEach(function(link){
      link.classList.toggle('pbi-active',link===active);
    });
  }
  function spy(){
    var current=null;
    var best=-Infinity;
    watched.forEach(function(pair){
      var top=pair[1].getBoundingClientRect().top;
      if(top<=80&&top>best){best=top;current=pair[0];}
    });
    if(current){mark(current);}
  }
  var ticking=false;
  window.addEventListener('scroll',function(){
    if(ticking){return;}
    ticking=true;
    window.requestAnimationFrame(function(){spy();ticking=false;});
  },{passive:true});
  spy();
  window.addEventListener('beforeprint',function(){
    document.querySelectorAll('.pbi-content details').forEach(function(d){d.open=true;});
  });
})();
""".strip("\n")

_TOOLS_SCRIPT = """
(function(){
  var all=function(){return document.querySelectorAll('.pbi-content details');};
  var open=document.getElementById('pbi-expand');
  var close=document.getElementById('pbi-collapse');
  if(open){open.addEventListener('click',function(){
    all().forEach(function(detail){detail.open=true;});
  });}
  if(close){close.addEventListener('click',function(){
    all().forEach(function(detail){detail.open=false;});
  });}
})();
""".strip("\n")

# Макет листа: кнопки ⤒ и ⤓ меняют слой блока (наложения слоёв).
_MOCKUP_SCRIPT = """
(function(){
  document.addEventListener('click',function(event){
    var target=event.target;
    var button=target&&target.closest
      ?target.closest('.mockup-raise,.mockup-back'):null;
    if(!button){return;}
    event.preventDefault();
    event.stopPropagation();
    var box=button.closest('.mockup-box');
    var canvas=box&&box.parentElement;
    if(!box||!canvas){return;}
    var boxes=canvas.querySelectorAll('.mockup-box');
    if(button.classList.contains('mockup-raise')){
      var top=0;
      boxes.forEach(function(item){
        top=Math.max(top,parseInt(item.style.zIndex||'0',10)||0);
      });
      box.style.zIndex=top+10;
      box.classList.add('is-front');
      box.classList.remove('is-back');
      return;
    }
    // На задний план: блок остаётся в самом низу, соседи сдвигаются выше.
    var min=Infinity;
    boxes.forEach(function(item){
      min=Math.min(min,parseInt(item.style.zIndex||'0',10)||0);
    });
    box.style.zIndex=min;
    boxes.forEach(function(item){
      if(item===box){return;}
      var z=parseInt(item.style.zIndex||'0',10)||0;
      if(z<=min){item.style.zIndex=z+1;}
    });
    box.classList.add('is-back');
    box.classList.remove('is-front');
  });
  document.addEventListener('click',function(event){
    var target=event.target;
    var chip=target&&target.closest
      ?target.closest('.mockup-bookmark'):null;
    if(!chip){return;}
    event.preventDefault();
    var page=chip.closest('.mockup-page');
    if(!page){return;}
    var reset=chip.hasAttribute('data-reset');
    page.querySelectorAll('.mockup-bookmark').forEach(function(item){
      item.classList.remove('is-active');
    });
    if(!reset){chip.classList.add('is-active');}
    // Группа закладок: одно нажатие переключает на следующее состояние.
    var states=null;
    try{states=JSON.parse(chip.getAttribute('data-states')||'null');}
    catch(e){states=null;}
    var hidden=[];
    var shown=[];
    var suppress=false;
    if(states&&states.length){
      var index=parseInt(chip.getAttribute('data-cycle')||'-1',10);
      if(isNaN(index)){index=-1;}
      // Сразу берём следующее состояние: data-cycle хранит текущее.
      index=(index+1)%states.length;
      var state=states[index];
      chip.setAttribute('data-cycle',String(index));
      hidden=state.h||[];
      shown=state.s||[];
      suppress=!!state.x;
    }else{
      hidden=(chip.getAttribute('data-hidden')||'').split(' ')
        .filter(Boolean);
      shown=(chip.getAttribute('data-shown')||'').split(' ')
        .filter(Boolean);
      suppress=chip.getAttribute('data-suppress')==='1';
      // Одиночная закладка сбрасывает группы к их исходному состоянию.
      page.querySelectorAll('.mockup-bookmark[data-states]').forEach(
        function(item){
          item.setAttribute('data-cycle',item.getAttribute('data-start')||'-1');
        });
    }
    // Каждая закладка меняет только свои targets: выбор в другой группе
    // (например, all/closed) не сбрасывается кликом по graff/matrix.
    var targets=(chip.getAttribute('data-targets')||'').split(' ')
      .filter(Boolean);
    page.querySelectorAll('.mockup-box').forEach(function(box){
      var id=box.getAttribute('data-bookmark')||'';
      var off=box.getAttribute('data-base-hidden')==='1';
      if(!reset&&targets.length&&targets.indexOf(id)===-1){return;}
      if(!suppress&&hidden.indexOf(id)!==-1){off=true;}
      if(!suppress&&shown.indexOf(id)!==-1){off=false;}
      box.classList.toggle('mockup-off',off);
    });
  });
})();
""".strip("\n")

# Логотип в шапке документа: PNG в base64, чтобы фрагмент был самодостаточным.
_LOGO_HTML: Optional[str] = None


def _logo_html() -> str:
    """Иконка приложения в шапке HTML (пусто, если файла нет)."""
    global _LOGO_HTML
    if _LOGO_HTML is None:
        _LOGO_HTML = ""
        roots: List[str] = [os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "assets")]
        bundle = getattr(sys, "_MEIPASS", "")
        if bundle:
            roots.insert(0, os.path.join(bundle, "assets"))
        for root in roots:
            path = os.path.join(root, "PowerBI_DocGen_icon_64.png")
            if not os.path.isfile(path):
                continue
            with open(path, "rb") as handle:
                data = base64.b64encode(handle.read()).decode("ascii")
            _LOGO_HTML = (f'<img class="pbi-logo" alt="" '
                          f'src="data:image/png;base64,{data}">')
            break
    return _LOGO_HTML


# Подсветка связи схемы модели: линия и оба поля связи в блоках таблиц.
_DIAGRAM_SCRIPT = """
(function(){
  function toggle(rel,on){
    if(!rel){return;}
    document.querySelectorAll('[data-rel~="'+rel+'"]').forEach(function(el){
      el.classList.toggle('is-active',on);
    });
  }
  document.querySelectorAll('.pbi-diagram-link[data-rel], .pbi-rel-field[data-rel]')
    .forEach(function(el){
      var rels=(el.getAttribute('data-rel')||'').split(/\\s+/).filter(Boolean);
      el.addEventListener('mouseenter',function(){
        rels.forEach(function(rel){toggle(rel,true);});
      });
      el.addEventListener('mouseleave',function(){
        rels.forEach(function(rel){toggle(rel,false);});
      });
    });
})();
""".strip("\n")

_LAYOUT_STYLE = ("display:grid;grid-template-columns:minmax(0,1fr) 285px;"
                 "gap:26px;align-items:start;")
_TOC_STYLE = ("position:sticky;top:14px;background:#fff;border:1px solid #dfe3e8;"
              "border-radius:10px;padding:16px 14px;"
              "max-height:calc(100vh - 28px);overflow:auto;")

CODE_HEADERS = {
    "Формула (DAX)", "Формула (если вычисляемый)", "Как создается",
    "DAX-выражение", "Выражение M", "Правило RLS",
}

# Ключевые слова DAX и M — подсвечиваются в формулах.
CODE_KEYWORDS = {
    "var", "return", "in", "not", "and", "or", "true", "false", "blank",
    "evaluate", "define", "measure", "column", "table", "function", "order",
    "by", "asc", "desc", "start", "at", "let", "each", "then", "else",
    "try", "otherwise", "error", "type", "meta", "null", "as", "is",
    "optional",
}

_CODE_TOKEN = re.compile(
    r"(?P<comment>//[^\n]*|/\*.*?\*/)"
    r"|(?P<string>\"(?:[^\"]|\"\")*\"|'(?:[^']|'')*')"
    r"|(?P<number>\d+(?:[.,]\d+)?)"
    r"|(?P<word>[A-Za-z_А-Яа-яЁё][\w.А-Яа-яЁё]*)"
    r"|(?P<other>.)",
    re.S,
)

# Ширина колонок структуры: поле и примечание шире, служебные — уже.
GRID_WIDTHS = ("4%", "11%", "25%", "13%", "9%", "5%", "11%", "22%")

GRID_CLASSES = {
    KIND_ZONE: "mockup-zone",
    KIND_SECTION: "mockup-section",
    KIND_HEADER: "mockup-h",
    KIND_ROW: "mockup-cell",
    KIND_NOTE: "mockup-group",
}


def _escape(value: Any) -> str:
    return html.escape("" if value is None else str(value), quote=True)


# Цвет из условного форматирования: ``#d64550`` или ``rgb(214, 69, 80)``.
_HEX_COLOR = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
_RGB_COLOR = re.compile(r"^rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)")


def _soft_breaks(text: str) -> str:
    """Мягкие переносы после подчёркиваний.

    Без них браузер рвёт ``СПР_стоимость_доставки`` посреди слова
    («СПР_стоимос» / «ть_доставки»), а по правилам перенос ставится
    на границе частей: после ``_``.
    """
    return text.replace("_", "_<wbr>")


def _color_value(value: Any) -> str:
    """Нормализованный цвет для заливки или пустая строка."""
    text = str(value or "").strip()
    if _HEX_COLOR.match(text):
        if len(text) == 4:
            text = "#" + "".join(char * 2 for char in text[1:])
        return text.upper()
    match = _RGB_COLOR.match(text)
    if match:
        red, green, blue = (int(match.group(index)) for index in (1, 2, 3))
        return f"#{red:02X}{green:02X}{blue:02X}"
    return ""


def _contrast_color(color: str) -> str:
    """Цвет текста, отличный от заливки и читаемый на ней."""
    value = color.lstrip("#")
    try:
        red, green, blue = (int(value[index:index + 2], 16)
                            for index in (0, 2, 4))
    except ValueError:
        return "#1f2937"
    return "#1f2937" if (0.299 * red + 0.587 * green + 0.114 * blue) > 150 \
        else "#ffffff"


def _link_html(value: Link) -> str:
    return (f'<a href="{_escape(value.href)}">'
            f"{_soft_breaks(_escape(value.text))}</a>")


def _highlight_code(text: str) -> str:
    """Подсветка DAX/M: ключевые слова, функции, строки, числа, комментарии."""
    parts: List[str] = []
    position = 0
    for match in _CODE_TOKEN.finditer(text):
        if match.start() > position:
            parts.append(_escape(text[position:match.start()]))
        position = match.end()
        token = match.group()
        kind = match.lastgroup
        if kind == "comment":
            parts.append(f'<span class="pbi-c-com">{_escape(token)}</span>')
        elif kind == "string":
            parts.append(f'<span class="pbi-c-str">{_escape(token)}</span>')
        elif kind == "number":
            parts.append(f'<span class="pbi-c-num">{_escape(token)}</span>')
        elif kind == "word" and token.casefold() in CODE_KEYWORDS:
            parts.append(f'<span class="pbi-c-kw">{_escape(token)}</span>')
        elif kind == "word" and text[position:position + 40].lstrip().startswith("("):
            parts.append(f'<span class="pbi-c-fn">{_escape(token)}</span>')
        else:
            parts.append(_escape(token))
    if position < len(text):
        parts.append(_escape(text[position:]))
    return "".join(parts)


def _text_html(value: Any, code: bool) -> str:
    text = cell_text(value)
    if code:
        return _highlight_code(text)
    return _soft_breaks(_escape(text).replace("\n", "<br>"))


def _muted_html(value: Muted) -> str:
    return f'<span class="pbi-muted">{_escape(cell_text(value))}</span>'


def _cell_html(value: Any, code: bool = False) -> str:
    """Ячейка таблицы: текст, ссылка или несколько фрагментов."""
    if isinstance(value, RichText):
        inner = "".join(
            _link_html(part) if isinstance(part, Link)
            else _muted_html(part) if isinstance(part, Muted)
            else _text_html(part, code)
            for part in value.parts
        )
        return f'<pre class="pbi-code">{inner}</pre>' if code else inner
    if isinstance(value, Link):
        return _link_html(value)
    if isinstance(value, Muted):
        return _muted_html(value)
    text = cell_text(value)
    if text == "—":
        return "—"
    if code:
        body = _highlight_code(text)
        if "\n" in text:
            return f'<pre class="pbi-code">{body}</pre>'
        return f'<code class="pbi-inline">{body}</code>'
    return _soft_breaks(_escape(text).replace("\n", "<br>"))


# Фон строк сравнения: вид изменения виден и без чтения колонки.
DIFF_ROW_TINTS = {
    "Добавлено": "#eef7e9",
    "Удалено": "#fdecea",
    "Изменено": "#fff8e1",
    "Переименовано": "#e8f1fb",
}


def _table_html(section: Section, block: Block) -> str:
    head = "".join(f"<th>{_escape(header)}</th>" for header in section.headers)
    code_columns = {
        index for index, header in enumerate(section.headers)
        if header in CODE_HEADERS
    }
    # «Что дополнить»: у всех групп одинаковая ширина колонок, иначе
    # таблицы таблиц и мер выглядят по-разному при одной шапке.
    table_open = "<table>"
    if section.name == "Что дополнить":
        table_open = ('<table class="pbi-fixed" style="table-layout:fixed">'
                      '<colgroup><col style="width:50%">'
                      '<col style="width:50%"></colgroup>')
    body: List[str] = []
    for row_index, row in enumerate(block.rows):
        anchor = (block.anchors[row_index]
                  if row_index < len(block.anchors) else "")
        anchor_attr = f' id="{_escape(anchor)}"' if anchor else ""
        cells: List[str] = []
        for index, value in enumerate(row):
            header = (section.headers[index]
                      if index < len(section.headers) else "")
            if header == "Цвет":
                # Ячейка залита самим цветом правила; текст оставлен, но
                # пишется контрастным цветом, чтобы читался на заливке.
                raw = cell_text(value)
                color = _color_value(raw)
                if color:
                    cells.append(
                        f'<td style="background:{color};'
                        f'color:{_contrast_color(color)};font-weight:600">'
                        f"{_escape(raw)}</td>")
                    continue
            cells.append(
                f"<td>{_cell_html(value, index in code_columns)}</td>")
        tint = DIFF_ROW_TINTS.get(str(row[1])) if len(row) > 1 else None
        row_style = f' style="background:{tint}"' if tint else ""
        body.append(f"<tr{anchor_attr}{row_style}>{''.join(cells)}</tr>")
    return (f"{table_open}<thead><tr>{head}</tr></thead>"
            f"<tbody>{''.join(body)}</tbody></table>")


def _has_content(block: Block) -> bool:
    return bool(block.title or block.rows
                or any(_has_content(child) for child in block.blocks))


def _block_html(section: Section, block: Block) -> str:
    """Блок раздела: раскрывающаяся группа строк."""
    parts: List[str] = []
    expanded = bool(block.title)
    if expanded:
        anchor = f' id="{_escape(block.anchor)}"' if block.anchor else ""
        summary = _escape(block.title)
        if block.link:
            # Название визуала ведёт к его блоку на макете листа.
            summary = (f'<a class="pbi-block-link" href="{_escape(block.link)}">'
                       f"{summary}</a>")
        if block.subtitle:
            summary += (' <span class="pbi-group-desc">'
                        f"({_escape(block.subtitle)})</span>")
        parts.append(f'<details class="pbi-group"{anchor}>')
        parts.append(f"<summary>{summary}</summary>")
        parts.append('<div class="pbi-group-body">')
    if block.note:
        parts.append(f'<p class="pbi-group-note">{_escape(block.note)}</p>')
    if block.rows:
        parts.append(_table_html(section, block))
    for child in block.blocks:
        if _has_content(child):
            parts.append(_block_html(section, child))
    if expanded:
        parts.append("</div></details>")
    return "".join(parts)


def _section_html(section: Section) -> str:
    parts = [_block_html(section, block)
             for block in section.blocks if _has_content(block)]
    return "".join(parts) or '<p class="pbi-empty">Нет строк</p>'


def _contents_section(entries: Sequence[Tuple[str, str, Optional[str]]]) -> Section:
    """«Содержание отчета» по фактически выведенным разделам."""
    contents = Section(CONTENTS_NAME, ["№ раздела", "Имя раздела"])
    block = contents.add_block()
    for index, (anchor, name, _content) in enumerate(entries, start=1):
        block.add([index, Link(name, f"#{anchor}")])
    return contents


def _grid_html(page: PageDoc, positional: bool = True) -> str:
    rows = build_grid(page, positional=positional)
    if not rows:
        return '<p class="pbi-empty">Нет строк</p>'
    columns = grid_columns(rows)
    header = next((item for item in rows if item.kind == KIND_HEADER), None)
    parts: List[str] = ['<table class="mockup-grid">']
    if header is not None and len(header.cells) == len(GRID_WIDTHS):
        # Фиксированные ширины: иначе равные доли на восемь колонок узки
        # для поля и примечания, и текст налезает на соседние ячейки.
        parts.append("<colgroup>" + "".join(
            f'<col style="width:{width}">' for width in GRID_WIDTHS) +
            "</colgroup>")
    if header is not None:
        # Шапка закреплена при прокрутке длинной структуры.
        parts.append("<thead><tr>" + "".join(
            f"<th>{_escape(cell)}</th>" for cell in header.cells) +
            "</tr></thead>")
    parts.append("<tbody>")
    for grid_row in rows:
        if grid_row.kind == KIND_HEADER:
            continue
        if (grid_row.kind == KIND_NOTE and len(grid_row.cells) > 1
                and grid_row.cells[1] == "Значки полей"):
            # Легенда значков уже стоит над таблицей — не дублируем.
            continue
        css = GRID_CLASSES.get(grid_row.kind, "mockup-cell")
        filled = [cell for cell in grid_row.cells if cell]
        if grid_row.kind == KIND_ZONE or (
                grid_row.kind == KIND_NOTE and len(filled) <= 1):
            text = " · ".join(filled)
            parts.append(f'<tr><td class="{css}" colspan="{columns}">'
                         f"{_escape(text)}</td></tr>")
            continue
        cells: List[str] = []
        for cell_index, value in enumerate(grid_row.cells):
            href = (grid_row.links[cell_index]
                    if cell_index < len(grid_row.links) else "")
            if not value:
                cells.append('<td class="mockup-empty"></td>')
                continue
            if href:
                cells.append(f'<td class="{css}">'
                             f'<a href="{_escape(href)}">'
                             f"{_soft_breaks(_escape(value))}</a></td>")
                continue
            if grid_row.kind == KIND_SECTION and cell_index == 4 \
                    and value not in ("", "—"):
                # Роли — чипами: «Category, Y» читаются как метки.
                chips = "".join(
                    f'<span class="role-chip">{_escape(part.strip())}</span>'
                    for part in value.split(",") if part.strip())
                cells.append(f'<td class="{css}">{chips}</td>')
                continue
            if cell_index in grid_row.missing:
                # Поле без ссылки — не найдено в модели.
                cells.append(f'<td class="{css}"><span class="pbi-missing" '
                             f'title="Поле не найдено в модели">'
                             f"{_soft_breaks(_escape(value))}</span></td>")
                continue
            cells.append(f'<td class="{css}">'
                         f"{_soft_breaks(_escape(value))}</td>")
        row_id = f' id="{_escape(grid_row.anchor)}"' if grid_row.anchor else ""
        parts.append(f"<tr{row_id}>" + "".join(cells) + "</tr>")
    parts.append("</tbody></table>")
    return "".join(parts)


def _diagram_html(result: AnalysisResult) -> str:
    """SVG-схема модели; блоки таблиц ведут на строки «Источников»."""
    from .diagram import render_html as render_diagram

    if not result.diagram.nodes:
        return ""
    from .document import _is_service_table

    anchors = {table.name.casefold(): f"#row-src-{table.table_id}"
               for table in result.model.tables
               if not _is_service_table(table)}
    return render_diagram(result.diagram, result.model, anchors)


def _mockup_html(page: PageDoc, mode: str) -> str:
    """Блоки макета: сначала расположение, затем структура."""
    parts: List[str] = []
    count = page_visual_count(page)
    has_grid = mode in ("both", "grid")
    if mode in ("both", "positional"):
        parts.append(f"<h3>Расположение · визуальных элементов: {count}</h3>")
        parts.append(render_positional(page, grid=has_grid))
    if has_grid:
        parts.append(f"<h3>Структура · визуальных элементов: {count}</h3>")
        # Легенда значков — сразу под названием блока: ▦ и Σ читаются до
        # таблицы, а строка «Значки полей» в ней не повторяется.
        parts.append('<p class="mockup-field-legend">'
                     f"{_escape(FIELD_KIND_LEGEND)}</p>")
        parts.append(_grid_html(page, positional=mode in ("both", "positional")))
    return "".join(parts)


def document_entries(result: AnalysisResult, focus: str = "",
                     mockup: str = "both",
                     sections: Optional[Sequence[Section]] = None
                     ) -> List[Tuple[str, str, str, List[Tuple[str, str]]]]:
    """Разделы документа для HTML: ``(anchor, имя, содержимое, подпункты)``.

    Табличные разделы идут без служебного lineage, затем макеты листов;
    «Содержание отчета» получает ссылки на уже выведенные разделы.
    Справочные разделы собираются в блок «Дополнительно», и его подпункты
    (Риски, Аудит, Статистика…) выводятся в содержании вложенным списком.
    """
    if sections is None:
        sections = build_document(result, focus, mockup=mockup)

    rendered: List[Tuple[str, str, Optional[str], List[Tuple[str, str]]]] = []
    deferred: List[Tuple[str, str, str]] = []
    for index, section in enumerate(sections, start=1):
        if section.name in HIDDEN_NAMES:
            continue
        anchor = section.anchor or f"sec-{index}"
        content = None if section.name == CONTENTS_NAME else _section_html(section)
        if content is not None and section.name == "Схема модели":
            # Схема самодостаточна: таблица координат после неё не нужна.
            content = _diagram_html(result) or content
        if section.name in DEFERRED_NAMES and content is not None:
            deferred.append((section.name, content,
                             f"sec-dopolnitelno-{translit(section.name)}"))
            continue
        rendered.append((anchor, section.name, content, []))

    if mockup != "none" and result.report.has_report_layer:
        # Свой префикс: анкоры разделов заняты, в том числе скрытыми lineage.
        for page in result.report.pages:
            rendered.append((mockup_page_anchor(page),
                             f"Макет листа: {page.name}",
                             _mockup_html(page, mockup), []))

    if deferred:
        blocks = "".join(
            f'<h3 id="{_escape(anchor)}">{_escape(name)}</h3>{content}'
            for name, content, anchor in deferred)
        rendered.append(("sec-dopolnitelno", "Дополнительно", blocks,
                         [(anchor, name) for name, _content, anchor in deferred]))

    contents = _section_html(
        _contents_section([(anchor, name, content)
                           for anchor, name, content, _children in rendered]))
    return [(anchor, name, contents if content is None else content, children)
            for anchor, name, content, children in rendered]


def build_html(result: AnalysisResult, sections: Optional[Sequence[Section]] = None,
               title: str = "", focus: str = "",
               mockup: str = "both") -> str:
    """Собрать HTML-фрагмент документа (без ``<html>/<body>``)."""
    entries = document_entries(result, focus=focus, mockup=mockup,
                               sections=sections)

    doc_title = title or result.title
    stamp = result.generated_at or datetime.now().strftime("%d.%m.%Y %H:%M")
    nav: List[str] = []
    body: List[str] = []
    for anchor, name, content, children in entries:
        item = f'<li><a href="#{_escape(anchor)}">{_escape(name)}</a>'
        if children:
            item += '<ul>' + "".join(
                f'<li><a href="#{_escape(child_anchor)}">'
                f"{_escape(child_name)}</a></li>"
                for child_anchor, child_name in children) + "</ul>"
        nav.append(item + "</li>")
        body.append(f'<section id="{_escape(anchor)}"><h2>{_escape(name)}</h2>'
                    f"{content}"
                    '<p class="pbi-section-actions">'
                    '<a href="#pbi-top">Наверх ↑</a></p></section>')

    badges = "".join(
        f'<span class="pbi-badge">{_escape(value)}</span>' for value in (
            f"Файл: {result.file_name}",
            f"Разделов: {len(entries)}",
            f"Экспорт {stamp}",
        ))

    footer = "Документация сформирована из метаданных Power BI."
    if not result.report.has_report_layer:
        footer += f" {result.report.absent_reason}"

    return (
        CHARSET_META + "\n"
        "<style>" + _STYLE + "</style>\n\n"
        '<div class="pbi-wrap" id="pbi-top" lang="ru">\n\n'
        '  <div class="pbi-header">\n'
        f"    {_logo_html()}\n"
        f"    <h1>{_escape(doc_title)}</h1>\n"
        "    <p>Документация по отчёту · PowerBI DocGen</p>\n"
        f"    <div>{badges}</div>\n"
        "  </div>\n\n"
        '  <div class="pbi-tools">\n'
        '    <button type="button" id="pbi-expand">Развернуть всё</button>\n'
        '    <button type="button" id="pbi-collapse">Свернуть всё</button>\n'
        "  </div>\n\n"
        '  <div class="pbi-layout" style="' + _LAYOUT_STYLE + '">\n\n'
        '    <main class="pbi-content">\n\n'
        + "\n\n".join("      " + part for part in body)
        + "\n\n    </main>\n\n"
        f'    <aside class="pbi-toc" style="{_TOC_STYLE}">\n'
        "      <h2>Содержание</h2>\n"
        '      <nav aria-label="Содержание">\n'
        f"        <ol>{''.join(nav)}</ol>\n"
        "      </nav>\n"
        "    </aside>\n\n"
        "  </div>\n\n"
        f'  <div class="pbi-footer">{_escape(footer)}</div>\n\n'
        f"  <script>{_SCRIPT}</script>\n"
        f"  <script>{_TOOLS_SCRIPT}</script>\n"
        f"  <script>{_DIAGRAM_SCRIPT}</script>\n"
        f"  <script>{_MOCKUP_SCRIPT}</script>\n\n"
        "</div>\n"
    )


def export_html(result: AnalysisResult, path: str, focus: str = "",
                mockup: str = "both", title: str = "",
                problems: Optional[List[str]] = None) -> str:
    """Записать HTML-фрагмент в файл UTF-8 и вернуть путь.

    Если передан ``problems``, в него попадут найденные при самопроверке
    дефекты ссылок: пустой id, дубликат id, переход без цели.
    """
    content = build_html(result, title=title or result.title,
                         focus=focus, mockup=mockup)
    if problems is not None:
        problems.extend(check_html(content))
    directory = os.path.dirname(os.path.abspath(path))
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(content)
    return path


def file_stem(stem: str, title: str = "") -> str:
    """Часть имени файла: название отчёта из настроек или имя файла."""
    value = (title or "").strip()
    fallback = (stem or "report").strip() or "report"
    if not value:
        return fallback
    cleaned = "".join(char if char.isalnum() or char in "._-" else "_"
                      for char in value)
    cleaned = "_".join(part for part in cleaned.split("_") if part)
    return cleaned or fallback


def default_html_name(result: AnalysisResult, title: str = "") -> str:
    """Имя файла по умолчанию: ``FSD_<отчёт>_<дата>.html``."""
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return f"FSD_{file_stem(result.stem, title)}_{stamp}.html"
