"use strict";
(()=>{
const $=id=>document.getElementById(id);
const textTab=$("tab-text"),excelTab=$("tab-excel"),fileInput=$("excel-file"),sheet=$("excel-sheet"),header=$("excel-header");
if(!textTab||!excelTab)return;
function tab(excel){$("text-panel").hidden=excel;$("excel-panel").hidden=!excel;textTab.classList.toggle("active",!excel);excelTab.classList.toggle("active",excel);textTab.setAttribute("aria-pressed",String(!excel));excelTab.setAttribute("aria-pressed",String(excel));}
textTab.onclick=()=>tab(false);excelTab.onclick=()=>tab(true);
let encoded=null,revision=0,columns=[],busy=false,inspectedSheet=null,inspectedHeader=null;
const options=[["","Оставить как есть"],["token","Токенизация всего значения"],["replace","Заменить всю ячейку"],["remove","Очистить ячейку"],["mask","Маскировать всю ячейку"],["detect","Presidio: найти и скрыть внутри"],["exclude","Исключить столбец из файла"]];
function fail(msg){$("excel-error").textContent=msg;$("excel-error").hidden=false;}
function clearError(){$("excel-error").hidden=true;$("excel-success").hidden=true;}
function setBusy(v){busy=v;fileInput.disabled=v;$("excel-example").disabled=v;sheet.disabled=v;header.disabled=v;$("excel-inspect").disabled=v;$("excel-suggest").disabled=v;for(const c of $("excel-columns").querySelectorAll("select"))c.disabled=v;updateCount();}
function getActions(){return Object.fromEntries([...$("excel-columns").querySelectorAll("select")].filter(x=>x.value).map(x=>[x.dataset.index,x.value]));}
function stale(){return inspectedSheet!==Number(sheet.value)||inspectedHeader!==Number(header.value);}
function updateCount(){const actions=getActions(),n=Object.keys(actions).length;$("excel-selected").textContent=stale()&&columns.length?"Обновите столбцы после смены листа/строки":n+" столбцов выбрано";$("excel-download").disabled=busy||!n||stale()||Object.values(actions).filter(x=>x==="exclude").length===columns.length;}
function base64(bytes){let binary="";for(let i=0;i<bytes.length;i+=0x8000)binary+=String.fromCharCode(...bytes.subarray(i,i+0x8000));return btoa(binary);}
async function call(path,payload){const r=await fetch(path,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)});if(!r.ok){let msg="Не удалось обработать файл";try{msg=(await r.json()).error||msg}catch{}throw Error(msg);}return r;}
async function inspect(resetSheet=false){
 if(!encoded)return;clearError();setBusy(true);const active=++revision;
 try{
 const index=resetSheet?0:Number(sheet.value);const hr=Number(header.value);if(!Number.isInteger(hr)||hr<1||hr>10001)throw Error("Укажите строку заголовков от 1 до 10001.");
 const r=await call("/api/excel/inspect",{file:encoded,sheet:index,header:hr});
 const d=await r.json();if(active!==revision)return;
 sheet.replaceChildren();d.sheets.forEach((name,i)=>{const o=document.createElement("option");o.value=i;o.textContent=name;sheet.append(o);});sheet.value=d.sheet;inspectedSheet=d.sheet;inspectedHeader=hr;columns=d.columns;
 $("excel-row-count").textContent=d.rows+" строк · "+columns.length+" столбцов";
 const warnings=[];if(d.meta.formulas)warnings.push("Формул: "+d.meta.formulas+" (экспорт только сохранённых значений).");if(d.meta.missing_formula)warnings.push("Без сохранённых значений: "+d.meta.missing_formula+" (пустые ячейки).");if(d.meta.hidden_rows||d.meta.hidden_columns)warnings.push("Скрытые строки/столбцы не попадут в новый файл.");
 $("excel-warnings").hidden=!warnings.length;$("excel-warnings").textContent=warnings.join(" ");
 const body=$("excel-columns");body.replaceChildren();
 for(const c of columns){const row=document.createElement("tr");const title=document.createElement("td");const tag=document.createElement("span");tag.className="col-letter";tag.textContent=c.letter;title.append(tag,document.createTextNode(c.name));const count=document.createElement("td");count.textContent=c.count;const action=document.createElement("td"),select=document.createElement("select");select.dataset.index=c.index;select.setAttribute("aria-label","Способ обработки столбца "+c.name);for(const [v,name] of options){const o=document.createElement("option");o.value=v;o.textContent=name;select.append(o);}select.onchange=()=>{clearError();updateCount()};action.append(select);row.append(title,count,action);body.append(row);}
 $("excel-config").hidden=false;
 }catch(e){$("excel-config").hidden=true;columns=[];fail(e.message);}
 finally{setBusy(false);}
}
async function load(blob,name){
 if(blob.size>8*1024*1024){fail("Файл больше 8 МБ.");return;}
 if(!name.toLowerCase().endsWith(".xlsx")){fail("Выберите файл .xlsx.");return;}
 encoded=null;$("excel-config").hidden=true;columns=[];clearError();setBusy(true);
 try{encoded=base64(new Uint8Array(await blob.arrayBuffer()));$("excel-filename").textContent=name;header.value=1;await inspect(true);}
 catch(e){fail(e.message);setBusy(false);}
}
fileInput.onchange=()=>{const file=fileInput.files[0];if(file)load(file,file.name);};
$("excel-example").onclick=async()=>{try{setBusy(true);const r=await fetch("/api/excel/sample",{cache:"no-store"});if(!r.ok)throw Error("Обновите локальный сервер до новой версии.");await load(await r.blob(),"privacy-lab-sample.xlsx");}catch(e){fail(e.message);}finally{setBusy(false);}};
$("excel-inspect").onclick=()=>inspect(false);sheet.onchange=()=>inspect(false);header.oninput=()=>{clearError();updateCount();};
$("excel-suggest").onclick=()=>{
 const rx=/фио|сотрудник|фамили|отчеств|имя|инн|снилс|паспорт|телефон|email|e-mail|почта|адрес|дата рождения|табельн|банковск|расч[её]тный сч[её]т|номер карты|бик/i;
 for(const c of columns){if(rx.test(c.name)){const s=[...$("excel-columns").querySelectorAll("select")].find(x=>Number(x.dataset.index)===c.index);if(s)s.value="token";}}
 clearError();updateCount();
};
$("excel-download").onclick=async()=>{
 if(!encoded||stale())return;const actions=getActions();if(!Object.keys(actions).length)return;
 clearError();setBusy(true);$("excel-download").textContent="Обрабатываем…";
 try{
 const r=await call("/api/excel/transform",{file:encoded,sheet:Number(sheet.value),header:Number(header.value),actions});
 const blob=await r.blob();const url=URL.createObjectURL(blob);const a=document.createElement("a");a.href=url;a.download="privacy-lab-result.xlsx";document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),10000);
 $("excel-success").textContent="Новый .xlsx сформирован. Перед передачей проверьте все оставленные столбцы, заголовки и значения.";$("excel-success").hidden=false;
 }catch(e){fail(e.message);}finally{setBusy(false);$("excel-download").textContent="Обработать и скачать .xlsx";}
};
})();
