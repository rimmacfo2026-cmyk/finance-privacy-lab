"""Build the offline HTML demo from the same Python rule definitions."""
from pathlib import Path
import re,json
from privacy import COMPILED,LABELS
root=Path(__file__).parent
rules=[(k,p.pattern.replace(r"\b",r"(?<![\p{L}\p{N}_])").replace("(?P<v>","(?<v>"),"gmu"+("i" if p.flags&re.I else "")+"d") for k,p in COMPILED]
source="const RULES="+json.dumps(rules,ensure_ascii=False)+";\nconst LABELS="+json.dumps(LABELS,ensure_ascii=False)+";\n"
source+=r'''
function offlineProcess(text,method) {
 let found=[];
 for(const [kind,pattern,flags] of RULES){
   for(const m of text.matchAll(new RegExp(pattern,flags))){
     if(kind==="IP_ADDRESS"&&!m.groups.v.split(".").every(x=>Number(x)>=0&&Number(x)<=255)) continue;
     const [start,end]=m.indices.groups.v;
     found.push({kind,start,end});
   }
 }
 found.sort((a,b)=>a.start-b.start||b.end-a.end);
 const merged=[];
 for(const m of found){const prev=merged.at(-1);if(prev&&m.start<prev.end){prev.end=Math.max(prev.end,m.end);}else merged.push({...m});}
 const counts=new Map(), running=new Map(), tokens=new Map(), replacements=[];
 for(const m of merged){
  counts.set(m.kind,(counts.get(m.kind)||0)+1);
  let replacement="",value=text.slice(m.start,m.end);
  if(method==="replace")replacement="["+LABELS[m.kind].toUpperCase()+"]";
  if(method==="mask")replacement="*".repeat(value.length);
  if(method==="token"){
   const key=m.kind+":"+value.toLowerCase();
   if(!tokens.has(key)){running.set(m.kind,(running.get(m.kind)||0)+1);tokens.set(key,"["+m.kind+"_"+String(running.get(m.kind)).padStart(3,"0")+"]");}
   replacement=tokens.get(key);
  }
  replacements.push(replacement);
 }
 for(let i=merged.length-1;i>=0;i--)text=text.slice(0,merged[i].start)+replacements[i]+text.slice(merged[i].end);
 return {text,total:merged.length,types:[...counts].map(([kind,count])=>({kind,label:LABELS[kind],count})),engine:"rules"};
}
async function offlineApi(path,options){
 if(path==="/api/status")return {ok:true,json:async()=>({engine:"rules",detail:"Автономный HTML-демо: работают только браузерные правила. Presidio не подключён; сетевых запросов нет."})};
 const data=JSON.parse(options.body);
 return {ok:true,json:async()=>offlineProcess(data.text,data.method)};
}
'''
(root/"offline_engine.js").write_text(source)
html=(root/"static/index.html").read_text()
# Offline demo is text-only: Excel uses the local Python server.
html=re.sub(r'<nav class="tabs".*?</nav>\s*<div id="text-panel">', "", html, count=1,flags=re.S)
html=re.sub(r'</div>\s*<section id="excel-panel".*?</section>\s*(?=<p class="footnote">)', "",html,count=1,flags=re.S)
html=html.replace('<script defer src="/excel.js"></script>',"")
html=html.replace('<link rel="stylesheet" href="/style.css">','<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; script-src \'unsafe-inline\'; connect-src \'none\'; base-uri \'none\'"><style>'+(root/"static/style.css").read_text()+'</style>')
html=html.replace('<script defer src="/app.js"></script>','').replace("Локальный режим · 127.0.0.1","Офлайн · только правила")
html=html.replace("</body>","<script>"+source+"\n"+(root/"static/app.js").read_text().replace("fetch(","offlineApi(")+"</script></body>")
(root/"PrivacyLab.html").write_text(html)
