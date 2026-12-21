"""Three-page, printable Pilgrim GEO decision brief."""
from io import BytesIO
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.utils import simpleSplit
from reportlab.lib.colors import HexColor
from app.pipeline.citations import domain

INK,TEAL,SEA,GOLD,GREY,PALE="#172E2A","#006D68","#00A2A9","#FFC105","#506763","#E8F6F4"


def render(r):
    stream = BytesIO()
    c = Canvas(stream,pagesize=(595,842))
    c.setTitle("Pilgrim | GEO assessment")
    c.setAuthor("Pilgrim GEO Intelligence")

    def rect(x,y,w,h,color):
        c.setFillColor(HexColor(color))
        c.rect(x,842-y-h,w,h,stroke=0,fill=1)

    def label(x,y,text,size=11,bold=False,color=INK,width=510,limit=1,url=None):
        font = "Helvetica-Bold" if bold else "Helvetica"
        c.setFont(font,size)
        c.setFillColor(HexColor(color))
        clean = str(text).encode("cp1252","replace").decode("cp1252")
        lines = simpleSplit(clean,font,size,width)
        for i,line in enumerate(lines[:limit]):
            if (i==limit-1 and len(lines)>limit) or c.stringWidth(line,font,size)>width:
                while line and c.stringWidth(line+"...",font,size)>width:
                    line = line[:-1]
                line += "..."
            yy=842-y-i*(size+4)
            c.drawString(x,yy,line)
            if url and domain(url):
                c.linkURL(url,(x,yy-2,x+c.stringWidth(line,font,size),yy+size),relative=0)

    def page(n,title,sub):
        rect(0,0,595,6,TEAL)
        rect(40,35,12,12,GOLD)
        label(60,46,"PILGRIM    /    GEO INTELLIGENCE",10,True,TEAL)
        label(428,46,"ISSUED   "+r["created"],9,True,GREY)
        label(40,93,title,26,True)
        label(40,116,sub,11,False,GREY,510,2)
        rect(40,794,515,1,PALE)
        label(40,815,"PILGRIM    /    INDIA                                     EXECUTIVE ASSESSMENT",9,True,GREY)
        label(521,815,f"0{n} / 03",9,True,TEAL)

    def table(y,head,rows,widths):
        rect(40,y,515,25,TEAL)
        for i,row in enumerate([head]+rows):
            if i and i%2: rect(40,y+25*i,515,25,PALE)
            x=50
            for item,w in zip(row,widths):
                label(x,y+17+i*25,item,10,i==0 or row[0]=="Pilgrim",INK if i else "#FFFFFF",w-11)
                x+=w

    page(1,"Hair fall and growth","India shopper benchmark   /   "+(r["day"] or "No live run")+"   /   "+
         str(r["questions"])+" distinct questions   /   "+str(r["total"])+" answers")
    rect(40,146,515,110,TEAL)
    label(56,174,"PILGRIM MENTION RATE",10,True,"#FFFFFF")
    label(56,219,f"{r['own']['rate']:g}%" if r["own"] else "N/A",32,True,GOLD)
    label(192,191,r["lead"],16,True,"#FFFFFF",280,3)
    label(40,286,r["trend"],11,False,GREY,510,2)
    label(40,336,"Brand mentions",16,True)
    for i,b in enumerate(r["brands"]):
        y=367+i*32
        label(40,y,b["name"],11,True,TEAL if b["name"]=="Pilgrim" else INK,130)
        rect(178,y-9,245,9,PALE)
        rect(178,y-9,2.45*b["rate"],9,GOLD if b["name"]=="Pilgrim" else SEA)
        label(442,y,f"{b['hits']} / {r['total']}",10,False,GREY)
        label(510,y,f"{b['rate']:g}%",11,True)
    label(40,570,"Pilgrim by model",15,True)
    for i,m in enumerate(r["models"][:3]):
        label(40,593+18*i,m["name"]+"   /   "+str(m["hits"])+" of "+str(m["n"])+" answers",11)
    native=", ".join(f"{k} ({n})" for k,n in r["native"]) or "No source domains recorded"
    label(40,653,"Links in unaided answers   /   "+native,10,True,TEAL,510,2)
    rect(40,683,515,90,PALE)
    label(54,708,"How to interpret the baseline",12,True,TEAL)
    label(54,729,"The prompts ask for Indian shopping advice without naming Pilgrim. Each answer counts once per brand, including matches in returned URLs. Several brands may appear together. These rates describe the measured answers and do not estimate market share.",10,False,INK,485,3)
    c.showPage()

    page(2,"What shoppers ask","Recurring forum discussions and the editorial decisions they support. Click teal source links to open the original evidence.")
    label(40,161,"Recurring questions",16,True)
    if not r["topics"]:label(40,196,"No recurring groups with linked sources yet.")
    for i,t in enumerate(r["topics"]):
        y=193+72*i
        label(40,y,t["question"],12,True)
        label(40,y+18,f"{t['mentions']} mentions   /   Latest {t['latest']}   /   Open discussion on {t['site']}",10,True,TEAL,url=t["url"])
        label(40,y+35,"Draft   /   "+t["draft"],10,False,GREY)
    label(40,417,"Recommended publishing order",16,True)
    if not r["actions"]:label(40,450,"Run the live benchmark to rank topics.")
    for i,a in enumerate(r["actions"]):
        y=447+i*84
        label(40,y,f"0{i+1}    {a['topic']}    /    {a['score']:g} points",12,True)
        label(40,y+18,a["task"],10,False,INK,510,2)
        label(40,y+48,f"{a['threads']} threads   /   {a['suggestions']} India suggestions",10,False,GREY)
        if a["page"]:label(267,y+48,"Open related Pilgrim article",10,True,TEAL,280,url=a["page"]["url"])
    rect(40,693,515,82,PALE)
    label(54,715,"Editorial review",11,True,TEAL)
    label(54,735,"Global forum threads provide qualitative context. Check older questions against current India suggestions. Scores combine discussion frequency, recency, search suggestions and visibility gaps. Verify claims before publication.",10,False,INK,485,3)
    c.showPage()

    s,p=r["citations"],r["pilot"]
    page(3,"Sources and discovery","Separate experiments   /   Source selection and ranked products use different prompts from the haircare benchmark.")
    label(40,162,"Assisted citations   /   "+(s["day"] or "Pending"),15,True)
    label(40,185,f"{s['n']} answers. Pilgrim pages were offered in {s['offered']} answers and cited in {s['picked']}.",11)
    label(40,206,f"{s['matched']} of {s['links']} quotes matched Tavily excerpts. This checks wording only.",10,False,GREY)
    for i,site in enumerate(s["sources"]):
        label(40,232+i*17,site["site"]+"   /   "+str(site["n"])+" matches",10,True,TEAL,url=site["url"])
    label(40,322,"Advanced product rankings",16,True)
    label(40,344,f"{p['complete']} of {p['target']} questions complete in both modes and models. {p['responses']} first-pass answers.",10,False,GREY)
    table(360,["Prompt","Method","Pilgrim ranked","Rate"],
          [[g["segment"],g["mode"],f"{g['hits']} / {g['total']}",g["rate"]] for g in p["groups"]],[130,155,145,85])
    label(40,511,"Unbranded, unaided rankings by category",13,True)
    table(526,["Category","Most frequent","Hits","Pilgrim"],
          [[g["category"],g["leader"],f"{g['top']} / {g['total']}",g["hits"]] for g in p["categories"]],[116,210,88,101])
    label(40,672,"Branded prompts name Pilgrim explicitly. Each brand counts once per answer. First-pass results include partial coverage and use the earliest answer per model, question and mode.",10,False,GREY,510,3)
    rect(40,713,515,63,PALE)
    label(54,734,"Next review   /   "+r["schedule"],11,True,TEAL)
    label(54,752,"Record publication dates. Repeat the fixed benchmark and compare matching pairs. Review source selection separately before attributing any change to content.",10,False,INK,485,2)
    c.save()
    return stream.getvalue()
