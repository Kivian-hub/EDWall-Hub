# EDWall contributors, Apache-2.0. Adapted for in-package exchange.
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from .supply_fonts import font_pair


for face, font_path in zip(("Body", "Bold"), font_pair()):
    pdfmetrics.registerFont(TTFont(face, str(font_path)))


def leaf(path,r,code,title,extra,footer,day):
    path.parent.mkdir(exist_ok=True,parents=True)
    c=canvas.Canvas(str(path),pagesize=A4,invariant=1,pageCompression=1)
    c.setTitle(title+' | '+r['row']+' | R02')
    c.setAuthor('EDWall  •  учебный проект')
    ink='#16334a';teal='#007467';light='#577084'
    def block(x,y,w,h,fill):
        c.setFillColor(HexColor(fill));c.rect(x,y,w,h,stroke=0,fill=1)
    def label(x,y,v,size=10,font='Body',color=ink,limit=503):
        v=str(v)
        width=pdfmetrics.stringWidth(v,font,size)
        if width>limit:size=size*limit/width
        assert size>=7.7,(v,size)
        c.setFont(font,size);c.setFillColor(HexColor(color));c.drawString(x,y,v)
    block(0,742,596,100,ink);block(0,742,8,100,'#28b99e')
    label(40,808,r['project']+'    /    '+code+'    /    '+r['row']+'    •    '+r['module'],11,'Bold','#86ebd5')
    label(410,808,day+'.12.2026    /    R02',10,'Bold','#ffffff')
    label(40,764,title,23,'Bold','#ffffff')
    label(40,701,r['tag'],21,'Bold',teal)
    label(40,680,r['type']+'   /   '+r['eq']+'   /   '+r['tagId'],11)
    rows=[('Заводской номер',r['serial']),('Модель и класс изделия',r['model']+'   /   '+r['equipmentClass']),
         ('Поставщик и договор',r['supplier']+'   /   '+r['company']+'   /   '+r['contract']),
         ('Заявка и пакет',r['request']+'   /   '+r['package']),('Заказ',r['order'])]+extra
    step=min(34,478/len(rows))
    for i,(key,value) in enumerate(rows):
        y=650-(i+1)*step
        if not i%2:block(36,y,523,step,'#edf4f6')
        label(45,y+step/2-3,key,9.4,'Body',light,159)
        label(211,y+step/2-3,value,10,'Bold',ink,340)
    block(36,81,523,72,'#e5f5ef')
    for i,line in enumerate(footer):label(46,134-i*18,line,9.4,'Body',ink,500)
    label(40,52,'УЧЕБНАЯ РЕДАКЦИЯ    /    Без подписи. Не применять для строительства и пуска.',9,'Bold',teal)
    label(524,52,'1 / 1',9)
    c.showPage();c.save()
