const RULES=[["RU_SNILS", "(?<![\\p{L}\\p{N}_])СНИЛС\\s*[:№=]?\\s*(?<v>\\d{3}[ -]?\\d{3}[ -]?\\d{3}[ -]?\\d{2})(?!\\d)", "gmuid"], ["RU_SNILS", "(?<!\\d)(?<v>\\d{3}-\\d{3}-\\d{3}[ -]\\d{2})(?!\\d)", "gmuid"], ["RU_INN", "(?<![\\p{L}\\p{N}_])ИНН(?:\\s+физлица)?\\s*[:№=]?\\s*(?<v>\\d{12}|\\d{10})(?!\\d)", "gmuid"], ["RU_PASSPORT", "(?<![\\p{L}\\p{N}_])паспорт(?:\\s+РФ)?\\s*[:№=]?\\s*(?:серия\\s*)?(?<v>\\d{2}[ -]?\\d{2}\\s*(?:номер\\s*|№\\s*)?\\d{6})(?!\\d)", "gmuid"], ["RU_BANK_ACCOUNT", "(?:расч[её]тный\\s+сч[её]т|лицевой\\s+сч[её]т|р/с|к/с|корр(?:еспондентский)?\\.?\\s*сч[её]т)\\s*[:№=]?\\s*(?<v>\\d{20})(?!\\d)", "gmuid"], ["RU_BIK", "(?<![\\p{L}\\p{N}_])БИК\\s*[:№=]?\\s*(?<v>\\d{9})(?!\\d)", "gmuid"], ["RU_KPP", "(?<![\\p{L}\\p{N}_])КПП\\s*[:№=]?\\s*(?<v>\\d{9})(?!\\d)", "gmuid"], ["RU_OGRN", "(?<![\\p{L}\\p{N}_])ОГРНИП\\s*[:№=]?\\s*(?<v>\\d{15})(?!\\d)", "gmuid"], ["RU_OGRN", "(?<![\\p{L}\\p{N}_])ОГРН\\s*[:№=]?\\s*(?<v>\\d{13})(?!\\d)", "gmuid"], ["EMPLOYEE_ID", "(?:табельный\\s+номер|таб\\.\\s*номер)\\s*[:№=]?\\s*(?<v>[\\w-]{1,30})", "gmuid"], ["DATE_OF_BIRTH", "(?:дата\\s+рождения|д\\.\\s*р\\.)\\s*[:=]?\\s*(?<v>\\d{1,2}[./-]\\d{1,2}[./-]\\d{4})", "gmuid"], ["RU_ADDRESS", "(?:адрес(?:\\s+(?:регистрации|проживания))?)\\s*[:=]\\s*(?<v>[^\\r\\n;]+)", "gmuid"], ["PERSON", "(?:^|\\n)[ \\t]*(?:ФИО|Ф\\.\\s*И\\.\\s*О\\.|сотрудник|получатель|подотч[её]тное\\s+лицо)\\s*[:=]\\s*(?<v>[А-ЯЁа-яё-]+(?:[ \\t]+[А-ЯЁа-яё-]+){1,2})(?=[ \\t]*(?:$|[\\n;,]))", "gmuid"], ["PERSON", "(?<![А-ЯЁа-яё])(?<v>[А-ЯЁ][а-яё-]+\\s+[А-ЯЁ]\\.\\s*[А-ЯЁ]\\.)(?![А-ЯЁа-яё])", "gmud"], ["EMAIL_ADDRESS", "(?<v>[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\\.[A-Za-z0-9-]+)+)", "gmuid"], ["PHONE_NUMBER", "(?<!\\d)(?<v>(?:\\+7|8)[ \\t-]*(?:\\(\\d{3}\\)|\\d{3})[ \\t-]*\\d{3}[ \\t-]*\\d{2}[ \\t-]*\\d{2})(?!\\d)", "gmuid"], ["CREDIT_CARD", "(?:номер\\s+карты|банковская\\s+карта|карта)\\s*[:№=]?\\s*(?<v>\\d{4}(?:[ -]?\\d{4}){3})(?!\\d)", "gmuid"], ["IP_ADDRESS", "(?<![\\d.])(?<v>(?:\\d{1,3}\\.){3}\\d{1,3})(?![\\d.])", "gmuid"]];
const LABELS={"RU_SNILS": "СНИЛС", "RU_INN": "ИНН", "RU_PASSPORT": "Паспорт", "RU_BANK_ACCOUNT": "Банковский счёт", "RU_BIK": "БИК", "RU_KPP": "КПП", "RU_OGRN": "ОГРН / ОГРНИП", "EMPLOYEE_ID": "Табельный номер", "DATE_OF_BIRTH": "Дата рождения", "RU_ADDRESS": "Адрес", "PERSON": "ФИО", "EMAIL_ADDRESS": "Email", "PHONE_NUMBER": "Телефон", "CREDIT_CARD": "Карта", "IP_ADDRESS": "IP-адрес", "LOCATION": "Местоположение"};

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
