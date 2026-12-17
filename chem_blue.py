"""Extract blue numbered exercises from the Silberberg 2e project PDF."""
import json
import re
from collections import Counter
from pathlib import Path
import pymupdf as fitz

root = Path("raw_materials/普化")
doc = fitz.open(next(root.glob("Principles of General Chemistry 2e*.pdf")))
ranges = [(232,236),(264,267),(298,300),(325,327),(351,354),(376,378)]
blue = set()
for chapter, (first, last) in enumerate(ranges, 6):
    starts, text = {}, []
    for page in range(first, last+1):
        p = doc[page-1]
        for block in p.get_text("dict")["blocks"]:
            for line in block.get("lines", []):
                for span in line["spans"]:
                    x,y = span["origin"]
                    col = int(x > (318 if page%2==0 else 294))
                    pos = (page,col,round(y),x)
                    value = span["text"].strip()
                    m = re.fullmatch(fr"{chapter}\.(\d+)", value)
                    if page == 264 and y < 480:  # Chapter Review Guide repeats exercise numbers
                        continue
                    if m and span["font"]=="Futura-Bold" and x < (78 if not col else 346):
                        starts[int(m[1])] = (pos,span["color"])
                    if y>42 and y<729:
                        text.append((pos,value))
    colors = Counter(c for _,c in starts.values())
    print(chapter, {f"#{c:06x}":n for c,n in colors.items()}, "missing",sorted(set(range(1,max(starts)+1))-starts.keys()))
    if chapter==6:
        for c in colors:
            r,g,b = c>>16,c>>8&255,c&255
            if b>100 and b>r+35 and b>g+15:
                blue.add(c)
        assert blue
    starts = dict(sorted(starts.items()))
    out = {}
    for n,(pos,c) in starts.items():
        if c not in blue:
            continue
        end = starts.get(n+1,((last+1,),None))[0]
        out[n] = dict(page=pos[0], rgb=f"#{c:06x}", text=" ".join(v for k,v in sorted(text) if pos<=k<end))
    path = root/f"blue{chapter}.json"
    path.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding="utf8")
    data = Path(f"data/普化/chem_ch{chapter:02}.json")
    if data.exists():
        groups = json.loads(data.read_text(encoding="utf8"))["groups"]
        assert Counter(n for g in groups for n in g["numbers"]) == Counter(map(str,out))
        print({g["topic"]:len(g["numbers"]) for g in groups})
