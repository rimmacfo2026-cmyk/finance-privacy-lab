"""Local privacy lab: conservative rule detection, optional Presidio NLP and masking."""
from dataclasses import dataclass
import re
from collections import Counter

@dataclass(frozen=True)
class Match:
    kind: str
    start: int
    end: int
    source: str = "rule"

# Capture only the sensitive value; preserve field labels. These rules detect
# candidates, not document validity. Numeric identifiers may be synthetic or invalid.
RULES = [
    ("RU_SNILS", r"\bСНИЛС\s*[:№=]?\s*(?P<v>\d{3}[ -]?\d{3}[ -]?\d{3}[ -]?\d{2})(?!\d)"),
    ("RU_SNILS", r"(?<!\d)(?P<v>\d{3}-\d{3}-\d{3}[ -]\d{2})(?!\d)"),
    ("RU_INN", r"\bИНН(?:\s+физлица)?\s*[:№=]?\s*(?P<v>\d{12}|\d{10})(?!\d)"),
    ("RU_PASSPORT", r"\bпаспорт(?:\s+РФ)?\s*[:№=]?\s*(?:серия\s*)?(?P<v>\d{2}[ -]?\d{2}\s*(?:номер\s*|№\s*)?\d{6})(?!\d)"),
    ("RU_BANK_ACCOUNT", r"(?:расч[её]тный\s+сч[её]т|лицевой\s+сч[её]т|р/с|к/с|корр(?:еспондентский)?\.?\s*сч[её]т)\s*[:№=]?\s*(?P<v>\d{20})(?!\d)"),
    ("RU_BIK", r"\bБИК\s*[:№=]?\s*(?P<v>\d{9})(?!\d)"),
    ("RU_KPP", r"\bКПП\s*[:№=]?\s*(?P<v>\d{9})(?!\d)"),
    ("RU_OGRN", r"\bОГРНИП\s*[:№=]?\s*(?P<v>\d{15})(?!\d)"),
    ("RU_OGRN", r"\bОГРН\s*[:№=]?\s*(?P<v>\d{13})(?!\d)"),
    ("EMPLOYEE_ID", r"(?:табельный\s+номер|таб\.\s*номер)\s*[:№=]?\s*(?P<v>[\w-]{1,30})"),
    ("DATE_OF_BIRTH", r"(?:дата\s+рождения|д\.\s*р\.)\s*[:=]?\s*(?P<v>\d{1,2}[./-]\d{1,2}[./-]\d{4})"),
    ("RU_ADDRESS", r"(?:адрес(?:\s+(?:регистрации|проживания))?)\s*[:=]\s*(?P<v>[^\r\n;]+)"),
    ("PERSON", r"(?:^|\n)[ \t]*(?:ФИО|Ф\.\s*И\.\s*О\.|сотрудник|получатель|подотч[её]тное\s+лицо)\s*[:=]\s*(?P<v>[А-ЯЁа-яё-]+(?:[ \t]+[А-ЯЁа-яё-]+){1,2})(?=[ \t]*(?:$|[\n;,]))"),
    ("PERSON", r"(?<![А-ЯЁа-яё])(?P<v>[А-ЯЁ][а-яё-]+\s+[А-ЯЁ]\.\s*[А-ЯЁ]\.)(?![А-ЯЁа-яё])"),
    ("EMAIL_ADDRESS", r"(?P<v>[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)"),
    ("PHONE_NUMBER", r"(?<!\d)(?P<v>(?:\+7|8)[ \t-]*(?:\(\d{3}\)|\d{3})[ \t-]*\d{3}[ \t-]*\d{2}[ \t-]*\d{2})(?!\d)"),
    ("CREDIT_CARD", r"(?:номер\s+карты|банковская\s+карта|карта)\s*[:№=]?\s*(?P<v>\d{4}(?:[ -]?\d{4}){3})(?!\d)"),
    ("IP_ADDRESS", r"(?<![\d.])(?P<v>(?:\d{1,3}\.){3}\d{1,3})(?![\d.])"),
]
COMPILED = [(kind, re.compile(pattern, re.MULTILINE | (0 if pattern.startswith(r"(?<![А-ЯЁа-яё])") else re.IGNORECASE))) for kind, pattern in RULES]

LABELS = {
    "RU_SNILS":"СНИЛС","RU_INN":"ИНН","RU_PASSPORT":"Паспорт",
    "RU_BANK_ACCOUNT":"Банковский счёт","RU_BIK":"БИК","RU_KPP":"КПП",
    "RU_OGRN":"ОГРН / ОГРНИП","EMPLOYEE_ID":"Табельный номер",
    "DATE_OF_BIRTH":"Дата рождения","RU_ADDRESS":"Адрес","PERSON":"ФИО",
    "EMAIL_ADDRESS":"Email","PHONE_NUMBER":"Телефон","CREDIT_CARD":"Карта",
    "IP_ADDRESS":"IP-адрес","LOCATION":"Местоположение"
}

def detect_rules(text):
    out=[]
    for kind, pattern in COMPILED:
        for m in pattern.finditer(text):
            if kind=="IP_ADDRESS" and not all(0<=int(x)<=255 for x in m.group("v").split(".")):
                continue
            a,b=m.span("v")
            out.append(Match(kind,a,b))
    return out

def merge(matches):
    # Merge intersecting spans: preserve all potentially sensitive characters.
    out=[]
    for m in sorted(matches,key=lambda x:(x.start,-x.end, x.source!="rule")):
        if out and m.start<out[-1].end:
            prev=out[-1]
            preferred=prev if prev.source=="rule" or m.source!="rule" else m
            out[-1]=Match(preferred.kind,prev.start,max(prev.end,m.end),preferred.source)
        else:
            out.append(m)
    return out

class PrivacyEngine:
    def __init__(self):
        self.analyzer=None
        self.anonymizer=None
        self.detail="Presidio не установлен. Работают только локальные правила."
        try:
            from presidio_analyzer import AnalyzerEngine
            from presidio_analyzer.nlp_engine import NlpEngineProvider
            from presidio_anonymizer import AnonymizerEngine
            import spacy
            if not spacy.util.is_package("ru_core_news_sm"):
                self.detail="Библиотеки найдены, но русская модель не установлена."
                return
            provider=NlpEngineProvider(nlp_configuration={
                "nlp_engine_name":"spacy",
                "models":[{"lang_code":"ru","model_name":"ru_core_news_sm"}]})
            analyzer=AnalyzerEngine(nlp_engine=provider.create_engine(),supported_languages=["ru"])
            anonymizer=AnonymizerEngine()
            # Probe before advertising the mode; no actual user data.
            analyzer.analyze(text="Иванов Иван Иванович",language="ru",entities=["PERSON"])
            self.analyzer=analyzer
            self.anonymizer=anonymizer
            self.detail="Presidio и русская модель загружены. Дополнительно проверяются российские форматы."
        except ImportError:
            pass
        except Exception:
            self.detail="Presidio не удалось инициализировать. Работают только локальные правила."

    def status(self):
        return {"engine":"presidio" if self.analyzer else "rules","detail":self.detail}

    def process(self,text,method="replace"):
        if method not in {"replace","remove","mask","token"}:
            raise ValueError("Неизвестная операция")
        matches=detect_rules(text)
        if self.analyzer:
            for x in self.analyzer.analyze(text=text,language="ru",entities=["PERSON","LOCATION"],score_threshold=0.3):
                matches.append(Match(x.entity_type,x.start,x.end,"presidio"))
        matches=merge(matches)
        replacements={}
        tokens={}
        running=Counter()
        for m in matches:
            value=text[m.start:m.end]
            if method=="replace": replacement="["+LABELS.get(m.kind,m.kind).upper()+"]"
            elif method=="remove": replacement=""
            elif method=="mask": replacement="*"*len(value)
            else:
                key=(m.kind,value.casefold())
                if key not in tokens:
                    running[m.kind]+=1
                    tokens[key]=f"[{m.kind}_{running[m.kind]:03}]"
                replacement=tokens[key]
            replacements[(m.start,m.end)]=replacement
        if self.anonymizer and matches:
            # Use distinct entity types per span to guarantee the selected replacement.
            from presidio_analyzer import RecognizerResult
            from presidio_anonymizer.entities import OperatorConfig
            results=[]
            ops={}
            for i,m in enumerate(matches):
                identifier=f"LAB_{i}"
                results.append(RecognizerResult(entity_type=identifier,start=m.start,end=m.end,score=1.0))
                value=replacements[(m.start,m.end)]
                ops[identifier]=OperatorConfig("replace",{"new_value":value}) if value else OperatorConfig("redact")
            output=self.anonymizer.anonymize(text=text,analyzer_results=results,operators=ops).text
        else:
            output=text
            for m in reversed(matches):
                output=output[:m.start]+replacements[(m.start,m.end)]+output[m.end:]
        counts=Counter(m.kind for m in matches)
        return {"text":output,"total":len(matches),"types":[{"kind":k,"label":LABELS.get(k,k),"count":v} for k,v in counts.items()],
                "engine":self.status()["engine"]}
