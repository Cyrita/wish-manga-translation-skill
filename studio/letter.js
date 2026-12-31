/* Independent canvas lettering engine. Job coordinates refer to the trimmed page.
 * No dependencies, network access, OCR or generative image transformations. */
(() => {
  "use strict";
  const faces = {
    sans: '"PingFang SC","Microsoft YaHei","Noto Sans CJK SC","Source Han Sans SC",sans-serif',
    round: '"Yuanti SC","YouYuan","Hiragino Maru Gothic ProN","PingFang SC","Microsoft YaHei","Noto Sans CJK SC",sans-serif',
    serif: '"Songti SC","STSong","SimSun","Noto Serif CJK SC",serif',
    pen: '"Hannotate SC","HanziPen SC","Kaiti SC","KaiTi","Noto Serif CJK SC",serif'
  };
  // Font collections may be hidden from CSS family matching. Resolve the exact
  // PostScript face once per session. Only local references, no bundled fonts.
  const localFaces = new Map([
    ["hei",       ["FZLTZHK--GBK1-0", "sans", 500]],
    ["heavy",     ["FZLTTHK--GBK1-0", "sans", 800]],
    ["yuanBold",  ["STYuanti-SC-Bold", "round", 700]],
    ["yuan",      ["STYuanti-SC-Regular", "round", 400]],
    ["songBold",  ["STSongti-SC-Bold", "serif", 700]],
    ["songBlack", ["STSongti-SC-Black", "serif", 900]]
  ]);
  const cache = new Map();
  async function localFont(key) {
    const [name, fallback, weight] = localFaces.get(key);
    const alias="Studio-"+key;
    try {
      const font = await new FontFace(alias,'local("'+name+'")').load();
      document.fonts.add(font);
      // This static face already has the intended stroke weight.
      return {family:'"'+alias+'",'+faces[fallback],weight:400,name};
    } catch {
      return {family:faces[fallback],weight,name:"fallback:"+fallback};
    }
  }
  const presets = {
    name: {direction:"h",face:"heavy",weight:700,advance:1.06},
    bio: {direction:"h",face:"sans",weight:600,advance:1.04},
    dialogue: {direction:"v",face:"hei",align:"start",advance:1.045,pitch:1.24},
    tag: {direction:"h",face:"yuanBold",advance:1.1,pitch:1.55,halo:2,outline:"#fff"}
  };
  function check(test, message) { if (!test) throw Error(message); }
  function surface(w, h) {
    check(w > 0 && h > 0 && w * h <= 1e8, "画布大小无效");
    const c = document.createElement("canvas");
    c.width = w; c.height = h;
    return c;
  }
  function box(r) {
    check(Array.isArray(r) && r.length === 4 && r.every(Number.isFinite) &&
      r[2] > r[0] && r[3] > r[1], "矩形需要左、上、右、下四个坐标");
    return [r[0], r[1], r[2]-r[0], r[3]-r[1]];
  }
  function polygon(c, points) {
    check(points.length >= 3, "多边形至少需要三个点");
    c.beginPath();
    for (const p of points) c.lineTo(...p);
    c.closePath();
  }
  // White balloons only. Preserve artwork and tone joined to the edge of the mask.
  function clearInterior(c, rect, scale) {
    const [x,y,w,h]=box(rect).map(n=>Math.round(n*scale));
    check(x>=0 && y>=0 && x+w<=c.canvas.width && y+h<=c.canvas.height, "消字区域超出画布");
    const pixels=c.getImageData(x,y,w,h), bytes=pixels.data;
    const todo=[], keep=new Uint8Array(w*h);
    function visit(k) {
      if (!keep[k] && Math.min(bytes[k*4],bytes[k*4+1],bytes[k*4+2])<249) {
        keep[k]=1; todo.push(k);
      }
    }
    for(let i=0;i<w;i++){visit(i);visit((h-1)*w+i);}
    for(let j=0;j<h;j++){visit(j*w);visit(j*w+w-1);}
    while(todo.length) {
      const k=todo.pop();
      if (k%w) visit(k-1);
      if (k%w<w-1) visit(k+1);
      if (k>=w) visit(k-w);
      if (k<(h-1)*w) visit(k+w);
    }
    for(let k=0;k<w*h;k++) if(!keep[k]) bytes.fill(255,k*4,k*4+4);
    c.putImageData(pixels,x,y);
  }
  // Blend inside the approved patch only. A blur extending beyond the polygon
  // would also change adjacent lettering or panel lines.
  function placePatch(c, op, image, s) {
    const [x,y,w,h] = box(op.rect);
    if (!op.feather) return c.drawImage(image,x,y,w,h);
    const radius=op.feather;
    check(Number.isFinite(radius) && radius>0 && radius*2<Math.min(w,h),"修复素材羽化宽度无效");
    const edges=op.clip || [[x,y],[x+w,y],[x+w,y+h],[x,y+h]];
    const tile=surface(Math.round(w*s),Math.round(h*s)), ctx=tile.getContext("2d");
    ctx.imageSmoothingQuality="high";
    ctx.drawImage(image,0,0,tile.width,tile.height);
    const pixels=ctx.getImageData(0,0,tile.width,tile.height);
    const alpha=new Float32Array(tile.width*tile.height).fill(1);
    for (const [k,[a,b]] of edges.entries()) {
      const [u,v]=edges[(k+1)%edges.length], dx=u-a,dy=v-b;
      const m=dx*dx+dy*dy;
      if (!m) continue;
      const x0=Math.max(0,Math.floor((Math.min(a,u)-radius-x)*s));
      const y0=Math.max(0,Math.floor((Math.min(b,v)-radius-y)*s));
      const x1=Math.min(tile.width,Math.ceil((Math.max(a,u)+radius-x)*s));
      const y1=Math.min(tile.height,Math.ceil((Math.max(b,v)+radius-y)*s));
      for (let j=y0;j<y1;j++) for (let i=x0;i<x1;i++) {
        const px=x+(i+.5)/s-a, py=y+(j+.5)/s-b;
        const t=Math.max(0,Math.min(1,(px*dx+py*dy)/m));
        const d=Math.hypot(px-t*dx,py-t*dy)/radius;
        const offset=j*tile.width+i;
        if (d<alpha[offset]) alpha[offset]=d;
      }
    }
    alpha.forEach((a,i)=>{pixels.data[i*4+3]*=a*a*(3-2*a);});
    ctx.putImageData(pixels,0,0);
    c.drawImage(tile,x,y,w,h);
  }
  // Keep non-lettering changes separate from the editable ink layer.
  function paper(c, op, assets, source, crop, s) {
    if (Array.isArray(op)) op = {rect:op};
    if (op.interior) return clearInterior(c,op.interior,s);
    c.save();
    if (op.clip) {polygon(c, op.clip); c.clip();}
    if (op.tile) {
      const [x,y,w,h] = box(op.tile);
      const tile = surface(Math.round(w*s), Math.round(h*s));
      tile.getContext("2d").drawImage(source,crop[0]+x*s,crop[1]+y*s,w*s,h*s,0,0,tile.width,tile.height);
      const pat = c.createPattern(tile, "repeat");
      pat.setTransform(new DOMMatrix().translate(x,y).scale(1/s));
      c.fillStyle = pat;
    } else c.fillStyle = op.fill || "#fff";
    if (op.asset) {
      check(Object.hasOwn(assets,op.asset), "未载入修复素材 "+op.asset);
      placePatch(c,op,assets[op.asset],s);
    } else if (op.poly) {
      polygon(c, op.poly); c.fill();
    } else if (op.line) {
      c.beginPath();
      for (const p of op.line) c.lineTo(...p);
      c.lineWidth = op.width || 1;
      c.lineCap = "round"; c.strokeStyle = op.stroke || "#111";
      c.setLineDash(op.dash || []); c.stroke();
    } else if (op.oval) {
      c.beginPath(); c.ellipse(...op.oval,0,Math.PI*2); c.fill();
    } else c.fillRect(...box(op.rect));
    c.restore();
  }
  function verticalForm(ch) {
    const map = {"（":"︵","）":"︶","《":"︽","》":"︾","「":"﹁","」":"﹂","【":"︻","】":"︼","“":"﹁","”":"﹂"};
    return map[ch] || ch;
  }
  async function layout(c, t, warnings, key, width, height, previous, fonts) {
    if (t.preset != null) {
      check(Object.hasOwn(presets,t.preset),key+" 没有这个排字预设");
      t = {...presets[t.preset],...t};
    }
    const {at, size:em} = t;
    let text = t.text;
    check(Array.isArray(at) && at.length===2 && at.every(Number.isFinite) &&
      Number.isFinite(em) && em>0 && text, key+" 缺少 at、size 或文字");
    check(t.align==null || ["start","center"].includes(t.align),key+" align 需要 start 或 center");
    const ink=em*(t.ink ?? 0);
    check(Number.isFinite(ink) && ink>=0 && ink<=em*.15,key+" ink 应在 0 到 0.15 之间");
    // Preserve the translation and intentional Western spaces. Only close gaps
    // between Han characters in a name. A label's two phrases use a half space.
    if(t.preset==="name" && !t.keepSpaces) text=text.replace(/(\p{Script=Han})[ 　]+(?=\p{Script=Han})/gu,"$1");
    if(t.preset==="bio" && !t.keepSpaces) text=text.replace(/[ 　]+/gu," ");
    const horiz = t.direction === "h", lanes = text.split("|").map(a=>Array.from(a));
    // Each dialogue block has its own baseline. Center the tallest column
    // inside the balloon and start adjacent columns at that same height.
    const align=t.align ?? (horiz ? "center" : "start");
    const step = em*(t.advance ?? 1.1), pitch = em*(t.pitch ?? 1.27);
    let font = faces[t.face||"sans"] || (JSON.stringify(t.face)+","+faces.sans);
    let weight = t.weight || 500;
    if (localFaces.has(t.face)) {
      if (!cache.has(t.face)) cache.set(t.face,localFont(t.face));
      const selected = await cache.get(t.face);
      fonts[t.face]=selected.name;
      font=selected.family;
      weight=selected.weight;
    }
    c.save();
    c.translate(...at); c.rotate((t.angle || 0)*Math.PI/180);
    c.font = weight+" "+em+"px "+font;
    c.textAlign = "center"; c.textBaseline = "alphabetic"; c.lineJoin = "round";
    const length = ch => {
      if (ch===" ") return .45*step;
      // The ink is recentered below: do not add the full-width side bearings
      // again between a parenthesis and the characters it encloses.
      if (horiz && "（）()".includes(ch)) return .58*step;
      if (horiz && /[a-z0-9!]/i.test(ch)) return .68*step;
      if (!horiz && "，。、".includes(ch)) return .56*step;
      return step;
    };
    const spans = lanes.map(l=>l.reduce((a,ch)=>a+length(ch),0));
    const longest = Math.max(...spans), across = pitch*(lanes.length-1)+em;
    if (t.fit) {
      const f = Math.min(1,t.fit[0]/(horiz?longest:across),t.fit[1]/(horiz?across:longest));
      check(f>0 && isFinite(f),key+" fit 尺寸无效");
      if (f<.85) warnings.push(key+" 缩小到 "+Math.round(f*100)+"%，建议精简或重分栏");
      c.scale(f,f);
    }
    const glyphs = [];
    let index=0;
    for (const [j,lane] of lanes.entries()) {
      let pos = -(align==="start"?longest:spans[j])/2;
      const side = (j-(lanes.length-1)/2)*pitch;
      for(const ch of lane) {
        const size = length(ch), mid = pos+size/2;
        pos += size;
        const color = t.colors?.[index++] || t.color || "#121212";
        if (ch===" ") continue;
        let x=horiz?mid:-side,y=horiz?side:mid;
        if(!horiz && "，。、".includes(ch)) {x+=em*.27;y-=em*.08;}
        glyphs.push({ch,x,y,color});
      }
    }
    // Stroke the complete run before filling, so a thick halo never eats the preceding letter.
    const bounds = [];
    function paint(g,stroked) {
      const {ch,x,y,color} = g;
      c.save(); c.translate(x,y);
      if (!horiz && "～~—…".includes(ch)) c.rotate(Math.PI/2);
      const letter = horiz ? ch : verticalForm(ch), m = c.measureText(letter);
      const dy=(m.actualBoundingBoxAscent-m.actualBoundingBoxDescent)/2;
      const dx=(m.actualBoundingBoxLeft-m.actualBoundingBoxRight)/2;
      if(stroked) {
        c.strokeStyle = t.outline || "#fff";
        c.lineWidth = t.halo*2;
        if(t.glow) { c.shadowColor=t.glow; c.shadowBlur=t.halo*3*Math.hypot(c.getTransform().a,c.getTransform().b); }
        c.strokeText(letter,dx,dy);
      } else {
        if (ink>0) {
          c.lineWidth=ink; c.strokeStyle=color; c.strokeText(letter,dx,dy);
        }
        c.fillStyle=color; c.fillText(letter,dx,dy);
        const a=(m.actualBoundingBoxRight+m.actualBoundingBoxLeft+ink)/2;
        const b=(m.actualBoundingBoxAscent+m.actualBoundingBoxDescent+ink)/2;
        const tr=c.getTransform();
        bounds.push({x:tr.e,y:tr.f,ux:tr.a*a,uy:tr.b*a,vx:tr.c*b,vy:tr.d*b});
      }
      c.restore();
    }
    if (t.halo>0) for(const g of glyphs) paint(g,true);
    for(const g of glyphs) paint(g,false);
    if(bounds.some(({x,y,ux,uy,vx,vy})=>Math.min(x,width-x)<Math.abs(ux)+Math.abs(vx) ||
      Math.min(y,height-y)<Math.abs(uy)+Math.abs(vy))) warnings.push(key+" 超出画布");
    // Test rotated rectangles on their own axes, avoiding false hits on slanted captions.
    const hit = (a,b)=>[[a.ux,a.uy],[a.vx,a.vy],[b.ux,b.uy],[b.vx,b.vy]].every(([u,v])=>{
      const radius=r=>Math.abs(r.ux*u+r.uy*v)+Math.abs(r.vx*u+r.vy*v);
      return Math.abs((a.x-b.x)*u+(a.y-b.y)*v)+Math.hypot(u,v)<radius(a)+radius(b);
    });
    if (bounds.some((b,i)=>bounds.slice(0,i).some(a=>hit(a,b)))) warnings.push(key+" 字框接近或交叠，请目检");
    for (const r of previous) if (bounds.some(b=>r.bounds.some(a=>hit(a,b)))) warnings.push(key+" 与 "+r.key+" 字框相交");
    previous.push({key,bounds});
    c.restore();
  }
  window.renderPage = async function(page,sourceImage,assets={}) {
    const w=sourceImage.naturalWidth,h=sourceImage.naturalHeight,s=page.scale ?? 1;
    const crop=box(page.crop || [0,0,w,h]);
    check(crop.every(Number.isInteger) && crop[0]>=0 && crop[1]>=0 &&
      crop[0]+crop[2]<=w && crop[1]+crop[3]<=h && Number.isFinite(s) && s>0, "裁边坐标或比例无效");
    const canvas=surface(crop[2],crop[3]),layer=surface(crop[2],crop[3]);
    // Supersample only lettering, never rescale the source art.
    const ratio=page.textScale ?? 1;
    check([1,2,3].includes(ratio),"textScale 需要 1、2 或 3");
    const inkSurface=ratio===1?layer:surface(layer.width*ratio,layer.height*ratio);
    const bg=canvas.getContext("2d"), ctx=inkSurface.getContext("2d");
    bg.drawImage(sourceImage,...crop,0,0,canvas.width,canvas.height);
    bg.save(); bg.scale(s,s); ctx.scale(s*ratio,s*ratio);
    ctx.textRendering="geometricPrecision";
    for(const op of page.paper || []) paper(bg,op,assets,sourceImage,crop,s);
    const warnings=[], previous=[], fonts={};
    for (const item of page.items) {
      if(item.keep) continue;
      for(const op of item.erase || []) paper(bg,op,assets,sourceImage,crop,s);
      const parts=item.parts || [{text:item.zh}];
      const plain=str=>str.replace(/[|\s]/g,"");
      check(plain(parts.map(t=>t.text).join(""))===plain(item.zh),item.id+" 分段文字与译稿不符");
      for(const part of parts) await layout(ctx,{...item,...part},warnings,page.id+"/"+item.id,inkSurface.width,inkSurface.height,previous,fonts);
    }
    if (ratio>1) {
      const out=layer.getContext("2d");
      out.imageSmoothingQuality="high";
      out.drawImage(inkSurface,0,0,layer.width,layer.height);
      inkSurface.width=inkSurface.height=1;
    }
    bg.restore(); bg.drawImage(layer,0,0);
    return {canvas,layer,warnings,fonts};
  };
})();
