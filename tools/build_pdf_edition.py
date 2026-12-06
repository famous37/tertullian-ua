#!/usr/bin/env python3
"""Build the Ukrainian Tertullian corpus from the canonical manifest, without editing its text."""
import argparse, collections, hashlib, html, json, re, shutil, zipfile
from pathlib import Path
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import A5
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import BaseDocTemplate, Frame, PageTemplate, Paragraph, Spacer, PageBreak, KeepTogether
from reportlab.platypus.tableofcontents import TableOfContents
import fitz

ROOT=Path(__file__).resolve().parents[1]
FONT=Path("/usr/share/fonts/truetype/dejavu")
for n,f in [("Book","DejaVuSerif.ttf"),("BookBold","DejaVuSerif-Bold.ttf"),("BookItalic","DejaVuSerif-Italic.ttf"),("UI","DejaVuSans.ttf"),("UIBold","DejaVuSans-Bold.ttf")]:
    pdfmetrics.registerFont(TTFont(n,str(FONT/f)))
pdfmetrics.registerFontFamily("Book",normal="Book",bold="BookBold",italic="BookItalic",boldItalic="BookBold")
INK=colors.HexColor("#242524"); ACC=colors.HexColor("#735537"); MUT=colors.HexColor("#62666a"); RULE=colors.HexColor("#c9bca9")
W,H=A5; L=42; R=40; TOP=45; BOTTOM=47
def st(n,**kw): return ParagraphStyle(n,**kw)
styles={
 "author":st("author",fontName="UI",fontSize=10,leading=16,alignment=TA_CENTER,textColor=ACC,spaceAfter=15),
 "title":st("title",fontName="BookBold",fontSize=25,leading=31,alignment=TA_CENTER,textColor=INK,spaceAfter=12),
 "latin":st("latin",fontName="BookItalic",fontSize=13,leading=19,alignment=TA_CENTER,textColor=ACC,spaceAfter=12),
 "cover":st("cover",fontName="Book",fontSize=10,leading=16,alignment=TA_CENTER,textColor=MUT),
 "h0":st("h0",fontName="BookBold",fontSize=18,leading=24,textColor=ACC,spaceBefore=9,spaceAfter=14,keepWithNext=True),
 "h1":st("h1",fontName="BookBold",fontSize=14,leading=19,textColor=ACC,spaceBefore=15,spaceAfter=8,keepWithNext=True),
 "body":st("body",fontName="Book",fontSize=10.5,leading=16,alignment=TA_JUSTIFY,textColor=INK,spaceAfter=8,allowWidows=0,allowOrphans=0,splitLongWords=1),
 "note":st("note",fontName="Book",fontSize=9.2,leading=14,alignment=TA_LEFT,textColor=INK,spaceAfter=6,allowWidows=0,allowOrphans=0),
 "small":st("small",fontName="UI",fontSize=8.1,leading=13,textColor=MUT,spaceAfter=7),
}
TITLE={
"De virginibus velandis":"Про покривання дів","De exhortatione castitatis":"Заклик до цнотливості","De fuga in persecutione":"Про втечу під час гонінь","De ieiunio adversus psychicos":"Про піст, проти душевних","De monogamia":"Про одношлюбність",
"Apologeticum":"Апологетик","Ad Scapulam":"До Скапули","Ad nationes":"До язичників","De idololatria":"Про ідолопоклонство","Adversus Iudaeos":"Проти юдеїв","Scorpiace":"Скорпіак, або Протиотрута від ужалення скорпіонів","De resurrectione carnis":"Про воскресіння плоті","De baptismo":"Про хрещення","De carne Christi":"Про плоть Христа","De praescriptione haereticorum":"Про прескрипцію проти єретиків","De testimonio animae":"Про свідчення душі","Adversus Valentinianos":"Проти валентиніан","Adversus Hermogenem":"Проти Гермогена","Adversus Marcionem":"Проти Маркіона","Adversus Praxean":"Проти Праксея","De corona":"Про вінок воїна","De anima":"Про душу","De cultu feminarum":"Про жіноче вбрання","De spectaculis":"Про видовища","De oratione":"Про молитву","De pallio":"Про плащ","De paenitentia":"Про покаяння","De patientia":"Про терпіння","De pudicitia":"Про цнотливість","Ad uxorem":"До дружини","Ad martyras":"До мучеників"}
ROM=re.compile(r"^(?:РОЗДІЛ\s+)?([IVXLCDM]+)\.?\s*$",re.I)
EXTRA=re.compile(r"^ФУЛЬДСЬКИЙ ФРАГМЕНТ",re.I)
TAIL=re.compile(r"^(?:ПРИМІТКИ(?:\s*[:.]|$)|ДЖЕРЕЛ(?:А|О)(?:\s*[:.]|$)|БІБЛІОГРАФІЯ(?:\s*[:.]|$)|КІНЕЦЬ(?:\s|$)|УПОРЯДНИК УКРАЇНСЬКОГО ВИДАННЯ|АВТОР ТВОРУ|РОБОЧИЙ ПЕРЕКЛАД|ПЕРВИННИЙ ПЕРЕКЛАД)",re.I)
NUM=re.compile(r"^(\[\d+\]|\d+[.)])\s+")
URL=re.compile(r'https?://[^\s<>"]+')
def markup(s):
    parts=[]; last=0
    for m in URL.finditer(s):
        raw=m.group().rstrip(".,;:)]")
        parts.append(html.escape(s[last:m.start()]))
        parts.append('<link href="'+html.escape(raw,quote=True)+'" color="#735537">'+html.escape(raw)+'</link>')
        parts.append(html.escape(m.group()[len(raw):])); last=m.end()
    parts.append(html.escape(s[last:]))
    return "".join(parts)
def p(s,style="body"):
    m=NUM.match(s)
    if m and style=="body":
        return Paragraph('<font name="UI" size="8.5" color="#735537">'+html.escape(m.group(1))+'</font>  '+markup(s[m.end():]),styles[style])
    return Paragraph(markup(s),styles[style])
def base_name(t):return re.sub(r" (?:I|II|III|IV|V)$","",t)
def slug(t):return re.sub(r"[^A-Za-z0-9]+","_",t).strip("_")
def roman(n):
    out=""
    for val,s in [(100,"C"),(90,"XC"),(50,"L"),(40,"XL"),(10,"X"),(9,"IX"),(5,"V"),(4,"IV"),(1,"I")]:
        while n>=val:out+=s;n-=val
    return out
def read_unit(u):
    chapters=[]; ancillary=[]
    for file in u["files"]:
        path=ROOT/file["path"]
        raw=path.read_text(encoding="utf-8-sig")
        current=None; pre=[]; tail=[]; in_tail=False; seen=[]
        for line in raw.splitlines():
            line=line.strip()
            if not line:continue
            m=ROM.fullmatch(line)
            if not in_tail and (m or EXTRA.match(line)):
                if current:chapters.append(current)
                label=m.group(1).upper() if m else line
                current=[label,[]]
                if m:seen.append(label)
            elif current is None:pre.append(line)
            elif in_tail or TAIL.match(line):
                in_tail=True;tail.append(line)
            else:current[1].append(line)
        if current:chapters.append(current)
        expected=[roman(i) for i in range(file["first"],file["last"]+1)]
        if seen!=expected:raise ValueError(f"{path}: chapters {seen} != {expected}")
        # Keep source metadata and inline notes in an appendix, not the reading flow.
        pre=[x for x in pre if not (x.startswith("ТЕРТУЛІАН") or x.startswith("КВІНТ СЕПТИМІЙ") or x.startswith("Розділи ") or x.startswith("КНИГА "))]
        if pre or tail:ancillary.append((file["path"],pre+tail))
    if sum(bool(re.fullmatch("[IVXLCDM]+",c[0])) for c in chapters)!=u["expected_chapters"]:raise ValueError(u["title"])
    if any(not lines for _,lines in chapters):raise ValueError("Empty chapter: "+u["title"])
    return chapters,ancillary

class BookDoc(BaseDocTemplate):
    def __init__(self,path,title,latin):
        super().__init__(str(path),pagesize=A5,leftMargin=L,rightMargin=R,topMargin=TOP,bottomMargin=BOTTOM,title=title,author="Тертуліан",subject="Український переклад з латини; упорядник Василь Шлемко")
        self.short=latin
        self.addPageTemplates(PageTemplate(id="Book",frames=[Frame(L,BOTTOM,W-L-R,H-TOP-BOTTOM,id="text",leftPadding=0,rightPadding=0,topPadding=0,bottomPadding=0)],onPage=self.decorate))
    def decorate(self,c,d):
        c.saveState()
        if d.page==1:
            c.setStrokeColor(RULE);c.setLineWidth(.65);c.rect(25,25,W-50,H-50,stroke=1,fill=0)
            c.setStrokeColor(ACC);c.line(W/2-29,H-77,W/2+29,H-77)
        else:
            c.setFont("UI",7.6);c.setFillColor(MUT)
            c.drawString(L,H-28,self.short[:65]);c.drawRightString(W-R,H-28,"ТЕРТУЛІАН")
            c.setStrokeColor(RULE);c.setLineWidth(.4);c.line(L,H-34,W-R,H-34)
            c.line(L,36,W-R,36)
            c.setFont("UI",8);c.setFillColor(ACC);c.drawString(L,21,"До змісту");c.linkRect("", "contents",(L,16,L+65,31),relative=0,thickness=0)
            c.setFillColor(INK);c.drawRightString(W-R,21,str(d.page))
        c.restoreState()
    def afterFlowable(self,f):
        key=getattr(f,"nav_key",None)
        if key:
            self.canv.bookmarkPage(key)
            self.canv.addOutlineEntry(f.nav_label,key,level=f.nav_level,closed=False)
            if key!="contents":self.notify("TOCEntry",(f.nav_level,f.nav_label,self.page,key))

def heading(label,key,level=0,style="h0"):
    q=p(label,style);q.nav_key=key;q.nav_label=label;q.nav_level=level;return q

def make_pdf(out,units,source_notes,commit):
    title0=base_name(units[0]["title"]); title=TITLE[title0]
    latin=title0
    multi=len(units)>1
    if not multi and units[0]["title"]!=title0:
        book=units[0]["title"].split()[-1];title+=". Книга "+book;latin+=" · Liber "+book
    doc=BookDoc(out,title,latin)
    story=[Spacer(1,92),p("КВІНТ СЕПТИМІЙ ФЛОРЕНС", "author"),p("ТЕРТУЛІАН","title"),Spacer(1,15),p(title,"title"),p(latin,"latin"),Spacer(1,25),p("Український переклад з латини","cover"),Spacer(1,40),p("Упорядник українського видання<br/>Василь Шлемко, 2026".replace("<br/>"," — "),"cover"),PageBreak()]
    story.append(heading("Зміст","contents"))
    story.append(p("Натисніть назву розділу для переходу. На кожній сторінці є посилання «До змісту».","small"))
    toc=TableOfContents()
    toc.levelStyles=[st("toc0",fontName="UIBold",fontSize=9.4,leading=15,leftIndent=0,firstLineIndent=0,spaceBefore=3,textColor=INK),st("toc1",fontName="UI",fontSize=9,leading=14,leftIndent=14,firstLineIndent=0,textColor=INK)]
    toc.dotsMinLevel=0; story.extend([toc,PageBreak()])
    annotations=[]
    body_count=0
    for i,u in enumerate(units):
        chapters,ancillary=read_unit(u)
        if multi:
            if i:story.append(PageBreak())
            story.append(heading("Книга "+u["title"].split()[-1],f"unit{i}"))
        for j,(label,lines) in enumerate(chapters):
            name="Розділ "+label if re.fullmatch("[IVXLCDM]+",label) else label
            story.append(heading(name,f"u{i}c{j}",int(multi),"h1"))
            for line in lines:
                story.append(p(line));body_count+=bool(NUM.match(line))
        annotations.extend((u["title"],path,lines) for path,lines in ancillary)
    story.extend([PageBreak(),heading("Примітки та джерела","notes")])
    story.append(p("Матеріали українського видання. Окремі редакційні примітки наведено після основного тексту.","small"))
    for u,path,lines in annotations:
        story.append(p(u+" · "+Path(path).name,"small"))
        for line in lines:story.append(p(line,"note"))
    for path in source_notes:
        story.append(p(path.stem.replace("_"," "),"h1"))
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():story.append(p(line.strip(),"note"))
    story.append(p("Електронні першоджерела та реєстр видання","h1"))
    for text in ["Tertullian Project: https://www.tertullian.org/","Каталог латинських творів: https://www.tertullian.org/works.htm","Тексти, бібліографія та редакційні протоколи: https://github.com/famous37/tertullian-ua","Версія вихідного корпусу: "+commit,"Упорядник українського видання — Василь Шлемко, 2026.","Це видання відтворює актуальний український корпус. Незалежна академічна рецензія та повне звірення критичного апарату не завершені."]:
        story.append(p(text,"note"))
    doc.multiBuild(story,maxPasses=8)
    with fitz.open(out) as pdf:
        actual=sum(u["expected_chapters"] for u in units)
        bookmarks=pdf.get_toc()
        ch=[x for x in bookmarks if x[1].startswith("Розділ ")]
        if len(ch)!=actual:raise ValueError(f"{out}: bookmark count {len(ch)} != {actual}")
        if not all(1<=b[2]<=len(pdf) for b in bookmarks):raise ValueError("Bad outline")
        links=sum(len(page.get_links()) for page in pdf)
        if links<actual+len(pdf)-1:raise ValueError("Missing navigation")
        if any(not page.get_text().strip() for page in pdf):raise ValueError("Empty page")
        return {"file":out.name,"title":title,"pages":len(pdf),"chapters":actual,"numbered_paragraphs":body_count,"bookmarks":len(bookmarks),"links":links,"sha256":hashlib.sha256(out.read_bytes()).hexdigest()}

def main():
    parser=argparse.ArgumentParser();parser.add_argument("--out",default="dist/pdf");parser.add_argument("--commit",default="local");parser.add_argument("--only");a=parser.parse_args()
    out=ROOT/a.out;out.mkdir(parents=True,exist_ok=True)
    books=out/"books";works=out/"works";books.mkdir(exist_ok=True);works.mkdir(exist_ok=True)
    manifest=json.loads((ROOT/"CORPUS_MANIFEST.json").read_text(encoding="utf-8"))
    units=manifest["units"]
    grouped=collections.defaultdict(list)
    for u in units:grouped[base_name(u["title"])].append(u)
    # Note files remain separate from the translation; match exact work prefix.
    notes=sorted((ROOT/"notes").glob("*.md"))
    def relevant(us):
        names=[slug(u["title"]) for u in us]
        base=slug(base_name(us[0]["title"]))
        if len(grouped[base_name(us[0]["title"])])==1:names.append(base)
        return [p for p in notes if any(p.stem==n or p.stem.startswith(n+"_") for n in names)]
    results=[]
    for i,u in enumerate(units,1):
        if a.only and base_name(u["title"])!=a.only:continue
        path=books/f"{i:02d}_{slug(u['title'])}_UA.pdf"
        r=make_pdf(path,[u],relevant([u]),a.commit);r["category"]="book";results.append(r);print(json.dumps(r,ensure_ascii=False),flush=True)
    for i,(name,us) in enumerate(grouped.items(),1):
        if a.only and name!=a.only:continue
        path=works/f"{i:02d}_{slug(name)}_UA.pdf"
        if len(us)==1:
            src=next(x for x in results if x["file"].endswith("_"+slug(name)+"_UA.pdf") and x["category"]=="book")
            shutil.copyfile(books/src["file"],path);r={**src,"file":path.name}
        else:r=make_pdf(path,us,relevant(us),a.commit)
        r["category"]="work";results.append(r);print(json.dumps(r,ensure_ascii=False),flush=True)
    if not a.only:
        assert len(units)==manifest["book_units"] and len(grouped)==manifest["distinct_works"] and len(results)==len(units)+len(grouped)
        assert sum(r["chapters"] for r in results if r["category"]=="book")==manifest["expected_chapters"]
    (out/"catalog.json").write_text(json.dumps({"source_commit":a.commit,"editions":results},ensure_ascii=False,indent=2),encoding="utf-8")
    lines=["# Тертуліан — українське PDF-видання","","Книжковий формат A5. Інтерактивний зміст, закладки, повернення до змісту, пошук тексту.",""]
    for category,label in [("work","Цілісні твори"),("book","Окремі книги")]:
        lines+=["## "+label,""]+[f"- [{r['title']}]({('works' if category=='work' else 'books')}/{r['file']}) — {r['pages']} с." for r in results if r["category"]==category]+[""]
    (out/"README.md").write_text("\n".join(lines),encoding="utf-8")
    with zipfile.ZipFile(out/"Tertullian_UA_PDF.zip","w",zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for p in sorted(out.rglob("*")):
            if p.is_file() and p.suffix in (".pdf",".json",".md"):z.write(p,p.relative_to(out))
if __name__=="__main__":main()
