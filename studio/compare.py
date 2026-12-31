"""Build an offline A/B viewer alongside matching A/, B/ and optional 日文/ PNGs."""

import argparse
import json
import re
import struct
import sys
from pathlib import Path
from urllib.parse import quote


def png_size(path: Path):
    with path.open("rb") as f:
        header = f.read(24)
    if len(header) != 24 or header[:16] != b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR":
        raise ValueError(f"无法识别 PNG 文件 {path}")
    width, height = struct.unpack(">II", header[16:])
    if not width or not height:
        raise ValueError(f"图片尺寸有误 {path}")
    return width, height


def order(name):
    return [int(t) if i % 2 else t.casefold()
            for i, t in enumerate(re.split(r"([0-9]+)", name))], name


def pages(root: Path):
    def names(folder):
        return {p.name for p in (root / folder).iterdir()
                if p.is_file() and not p.name.startswith(".") and p.suffix.lower() == ".png"}

    a, b = names("A"), names("B")
    if not a & b:
        raise ValueError("A 和 B 两个文件夹内没有同名 PNG。")
    if a ^ b:
        print(f"跳过 {len(a ^ b)} 张未配对的图片。", file=sys.stderr)
    for name in sorted(a & b, key=order):
        size = png_size(root / "B" / name)
        if png_size(root / "A" / name) != size:
            raise ValueError(f"A 与 B 尺寸不一致，无法对齐 {name}")
        original = root / "日文" / name
        jp = original.is_file() and png_size(original) == size
        if original.is_file() and not jp:
            print(f"日文原图尺寸不同，跳过该页日文对照 {name}", file=sys.stderr)
        yield {"file": quote(name, safe=""), "w": size[0], "h": size[1], "jp": jp}


def build(root: Path, start=None):
    data = list(pages(root))
    initial = 0
    if start is not None:
        matches = [i for i, p in enumerate(data) if p["file"][:-4] == quote(start, safe="")]
        if len(matches) != 1:
            raise ValueError(f"找不到唯一的起始页 {start}，请输入配对图片的文件名，不含 .png。")
        initial = matches[0]
    output = root / "对比.html"
    with output.open("x", encoding="utf-8") as f:
        f.write(HTML.replace("__START__", str(initial)).replace("__PAGES__", json.dumps(data, ensure_ascii=True)))
    return output


HTML = """<!doctype html>
<html lang="zh-Hans">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="dark">
<title>汉化对比</title>
<style>
*{box-sizing:border-box}
:root{--accent:#ffbe92;--panel:#202125;--line:#37393e;--muted:#b3b4ba}
body{margin:0;background:#131417;color:#f5f3ef;height:100vh;height:100dvh;display:grid;
 grid-template-rows:auto minmax(0,1fr) auto;font:14px/1.35 system-ui,"PingFang SC",sans-serif}
header,footer{display:grid;align-items:center;grid-template-columns:1fr auto 1fr;
 padding:10px 22px;gap:12px;background:var(--panel)}
header{border-bottom:1px solid var(--line)}
h1{margin:0;font-size:17px;letter-spacing:.08em;display:flex;align-items:center;gap:10px}
h1:before{content:"";width:22px;height:22px;border-radius:4px;
 background:linear-gradient(105deg,var(--accent) 45%,transparent 46% 55%,#eee 56%)}
nav,.controls,.pager{display:flex;align-items:center;gap:4px}
nav{background:#121316;padding:4px;border-radius:11px}
button,select{font:inherit;color:inherit;background:transparent;cursor:pointer;
 border:none;border-radius:7px;min-width:36px;height:34px;padding:0 11px;white-space:nowrap}
button:hover,select:hover{background:#36383e}
button:disabled{opacity:.36;cursor:default}
button:focus-visible,select:focus-visible{outline:2px solid var(--accent);outline-offset:1px}
button[aria-pressed=true]{background:#414349;color:white}
nav button[aria-pressed=true]{background:var(--accent);color:#24170e;font-weight:650}
nav button{color:#d1d1d5;padding:0 15px}
nav b{font:700 13px ui-monospace,monospace;margin-right:7px}
.controls{justify-self:end;gap:1px}
.controls button{padding:0 9px}
#ratio{font:12px ui-monospace,monospace;min-width:45px;text-align:center;color:var(--muted)}
#full{font-size:19px;margin-left:5px}
main{display:flex;min-width:0;gap:3px;background:#33353a}
section{display:flex;flex-direction:column;min-width:0;flex:1;background:#131417}
section[hidden],main:not(.multi) h2{display:none}
h2{margin:0;padding:6px 0;font-size:13px;text-align:center;background:#27282e;white-space:nowrap}
h2 b{color:var(--accent);margin-right:6px}
.view{position:relative;overflow:auto;overscroll-behavior:contain;overflow-anchor:none;flex:1;
 scrollbar-width:thin;scrollbar-color:#55575d #191a1d}
.space{min-width:100%;min-height:100%;display:grid;place-items:center;width:max-content}
figure{margin:0;position:relative;box-shadow:0 2px 18px #0005;background:#2b2d31}
img{position:absolute;inset:0;width:100%;height:100%;user-select:none}
footer{position:relative;color:var(--muted);font-size:13px}
footer:before{content:"";position:absolute;height:2px;top:0;left:0;width:var(--progress);background:var(--accent)}
.pager{color:white;gap:8px}
.pager button{font-size:20px}
select{background:#303237;font-variant-numeric:tabular-nums;padding:0 7px;max-width:110px}
#status{justify-self:end;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
#status.error{color:var(--accent)}
@media(max-width:1040px){
 header{grid-template-columns:1fr auto;gap:7px;padding:8px 12px}
 h1{display:none}
 .controls button{padding:0 6px}
 nav{justify-self:start}
 nav button{padding:0 10px}
 footer{padding:5px 12px}
 footer span:first-child{visibility:hidden;height:0}
}
@media(max-width:665px){
 header{display:flex;flex-direction:column;padding:6px;gap:3px}
 nav{width:100%;max-width:430px}
 nav button{flex:1;padding:0 3px;height:36px;font-size:13px}
 nav b{margin-right:3px}
 .controls{gap:5px}
 footer{display:flex;justify-content:center}
 footer span:first-child,#status:not(.error){display:none}
 .pager{gap:12px}
 .pager button{min-width:46px}
}
@media(max-width:375px){nav b{display:none}}
@media(max-height:470px) and (min-width:620px){
 header{display:flex;flex-direction:row;justify-content:space-between;padding:3px}
 nav button,.controls button{padding:0 6px}
 nav{width:auto}
 .controls{gap:0}
 nav b{margin-right:2px}
 #ratio{display:none}
 footer{padding:1px}
}
</style>
<header>
 <h1>汉化对比</h1>
 <nav aria-label="切换图层">
  <button id="J" title="按 J"><b>J</b>日文原版</button>
  <button id="A" title="按 A"><b>A</b>老 Skill</button>
  <button id="B" title="按 B"><b>B</b>新 Skill</button>
  <button id="T" title="按 T 切换同步对比"><b>T</b>同屏</button>
 </nav>
 <div class="controls">
  <button id="fit" title="按 0">整页</button>
  <button id="width" title="按 W">适宽</button>
  <button id="less" aria-label="缩小">−</button><output id="ratio"></output>
  <button id="more" aria-label="放大">＋</button>
  <button id="full" aria-label="切换全屏" title="全屏 F">⛶</button>
 </div>
</header>
<main></main>
<footer>
 <span>← → 翻页　空格切换 A / B　T 同屏</span>
 <div class="pager">
  <button id="prev" aria-label="上一页">‹</button>
  <select id="page" aria-label="跳转页码"></select><span id="total"></span>
  <button id="next" aria-label="下一页">›</button>
 </div>
 <span role="status" id="status"></span>
</footer>
<script>
const pages=__PAGES__, el=id=>document.getElementById(id);
const main=document.querySelector('main');
const sources={J:'日文',A:'A',B:'B'};
let index=0, active='B', multi=false, mode='fit', zoom=1, panes={};
const label=n=>String(n).padStart(3,'0');
pages.forEach((p,i)=>el('page').add(new Option(decodeURIComponent(p.file).slice(0,-4),i)));
el('J').hidden=!pages.some(p=>p.jp);
function focusAt(pane,point){
 const {view,frame}=pane;
 const x=point?point[0]:view.clientWidth/2, y=point?point[1]:view.clientHeight/2;
 return [(view.scrollLeft+x-frame.offsetLeft)/(frame.offsetWidth||1),
         (view.scrollTop+y-frame.offsetTop)/(frame.offsetHeight||1)];
}
function select(key,all=false,reset=false){
 if(!panes[key])return;
 const focus=reset?null:focusAt(panes[active]);
 active=key;multi=all;
 main.classList.toggle('multi',multi);
 for(const k of Object.keys(sources)){
  if(panes[k])panes[k].box.hidden=!multi&&k!==key;
  el(k).setAttribute('aria-pressed',!multi&&k===key);
 }
 el('T').setAttribute('aria-pressed',multi);
 const issue=visible().map(p=>p.im.dataset.error).find(Boolean);
 el('status').classList.toggle('error',!!issue);
 el('status').textContent=issue||decodeURIComponent(pages[index].file);
 layout(mode,focus);
}
function visible(){return Object.values(panes).filter(p=>!p.box.hidden)}
function layout(next,focus=focusAt(panes[active]),point=null){
 const p=pages[index], shown=visible();
 const vw=Math.min(...shown.map(p=>p.view.clientWidth)), vh=Math.min(...shown.map(p=>p.view.clientHeight));
 const fit=Math.min(vw/p.w,vh/p.h);
 zoom=next==='fit'?fit:next==='width'?vw/p.w:Math.min(Math.max(4,fit*4),Math.max(fit,next));
 mode=next;
 for(const {view,frame} of shown){
  frame.style.width=Math.max(1,Math.floor(zoom*p.w))+'px';
  frame.style.height=Math.max(1,Math.floor(zoom*p.h))+'px';
  const x=point?point[0]:view.clientWidth/2, y=point?point[1]:view.clientHeight/2;
  view.scrollLeft=focus?frame.offsetLeft+focus[0]*frame.offsetWidth-x:view.scrollWidth;
  view.scrollTop=focus?frame.offsetTop+focus[1]*frame.offsetHeight-y:0;
 }
 el('ratio').textContent=Math.round(zoom*100)+'%';
 el('fit').setAttribute('aria-pressed',next==='fit');
 el('width').setAttribute('aria-pressed',next==='width');
 el('less').disabled=zoom<=fit;
 el('more').disabled=zoom>=Math.max(4,fit*4);
}
function show(i){
 if(i<0||i>=pages.length)return;
 index=i;
 const p=pages[i];
 main.replaceChildren();
 panes={};
 for(const [key,dir] of Object.entries(sources)){
  if(key==='J'&&!p.jp)continue;
  const box=document.createElement('section');
  box.innerHTML='<h2></h2><div class="view"><div class="space"><figure></figure></div></div>';
  box.querySelector('h2').append(...Array.from(el(key).childNodes,n=>n.cloneNode(true)));
  const im=new Image(),view=box.querySelector('.view'),frame=box.querySelector('figure');
  const pane=panes[key]={box,view,frame,im};
  im.alt=el(key).textContent+' · '+decodeURIComponent(p.file);
  im.draggable=false;
  im.onerror=()=>{im.dataset.error='无法读取 '+im.alt;if(panes[key]===pane)select(active,multi)};
  im.src=dir+'/'+p.file;
  frame.append(im);
  main.append(box);
  view.onscroll=()=>{
   if(!multi||panes[key]!==pane)return;
   for(const other of visible())if(other!==pane){
    if(Math.abs(other.view.scrollLeft-view.scrollLeft)>1)other.view.scrollLeft=view.scrollLeft;
    if(Math.abs(other.view.scrollTop-view.scrollTop)>1)other.view.scrollTop=view.scrollTop;
   }
  };
  frame.ondblclick=e=>{
   const r=view.getBoundingClientRect(), point=[e.clientX-r.left,e.clientY-r.top];
   layout(mode==='fit'?Math.max(zoom*2,view.clientWidth/p.w):'fit',focusAt(pane,point),point);
  };
 }
 el('page').value=String(i);
 el('total').textContent=label(i+1)+' / '+label(pages.length);
 el('J').disabled=!p.jp;
 el('prev').disabled=i===0;
 el('next').disabled=i===pages.length-1;
 document.querySelector('footer').style.setProperty('--progress',100*(i+1)/pages.length+'%');
 select(panes[active]?active:'B',multi,true);
}
for(const k of Object.keys(sources))el(k).onclick=()=>select(k);
el('T').onclick=()=>select(active,!multi);
el('page').onchange=()=>{show(Number(el('page').value));el('page').blur()};
el('prev').onclick=()=>show(index-1);
el('next').onclick=()=>show(index+1);
el('fit').onclick=()=>layout('fit');
el('width').onclick=()=>layout('width');
el('more').onclick=()=>layout(zoom*1.3);
el('less').onclick=()=>layout(zoom/1.3);
el('full').hidden=!document.fullscreenEnabled;
el('full').onclick=()=>document.fullscreenElement?document.exitFullscreen():document.documentElement.requestFullscreen();
window.onresize=()=>layout(mode);
window.onkeydown=e=>{
 if(e.altKey||e.metaKey||e.ctrlKey||e.target.tagName==='SELECT')return;
 if(e.key===' '&&e.target.tagName==='BUTTON'&&e.target.matches(':focus-visible'))return;
 const id=({a:'A',b:'B',j:'J',t:'T',' ':active==='A'?'B':'A',arrowleft:'prev',arrowright:'next',
   w:'width',f:'full','0':'fit','-':'less','+':'more','=':'more'})[e.key.toLowerCase()];
 if(id&&el(id)&&!el(id).hidden){e.preventDefault();el(id).click()}
};
show(__START__);
</script>
</html>"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="按同名 PNG 配对，生成离线的对比.html")
    parser.add_argument("root", type=Path, help="包含 A、B 和可选日文文件夹的目录")
    parser.add_argument("--start", help="打开指定页，填写文件名，不含 .png 后缀，例如 002")
    args = parser.parse_args()
    try:
        print(build(args.root, args.start))
    except FileExistsError:
        parser.error("对比.html 已存在，请使用新的输出目录。")
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
