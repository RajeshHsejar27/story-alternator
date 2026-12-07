"""Structured story analysis, validated against imported passages."""
import json
import re

def local_analysis(db,book,scope="full",at=None):
    root=db.execute("SELECT id FROM nodes WHERE book=? AND parent IS NULL AND origin='source' ORDER BY rowid DESC LIMIT 1",(book,)).fetchone()
    if not root:
        raise ValueError("This book has no readable source edition.")
    end=at if scope=="progress" and at is not None else 50000
    rows=db.execute("SELECT pos,chapter,text FROM passages WHERE node=? AND pos<=? ORDER BY pos",(root[0],end)).fetchall()
    if not rows:
        raise ValueError("No passages are available to analyze.")
    chunks=[]
    for row in rows:
        for sentence in re.split(r"(?<=[.!?])\s+",row["text"]):
            sentence=sentence.strip()
            if len(sentence)>24:
                chunks.append((row["pos"],row["chapter"],sentence[:520]))
    if not chunks:
        chunks=[(row["pos"],row["chapter"],row["text"][:520]) for row in rows if row["text"].strip()]
    selected=chunks if len(chunks)<=12 else [chunks[round(i*(len(chunks)-1)/11)] for i in range(12)]
    scenes=[]
    for index,(position,chapter,excerpt) in enumerate(selected):
        words=re.findall(r"[A-Z][a-z]+",excerpt)
        characters=[]
        for name in words:
            if name not in characters and name.lower() not in ("the","chapter","once","when","but","and","now"):
                characters.append(name)
            if len(characters)==3:break
        scene_title=(excerpt.split(".")[0][:76].strip() or chapter).rstrip(",;:")
        scenes.append(dict(id=f"scene-{position}",title=scene_title,chapter=chapter,at=position,
            summary=excerpt[:260],characters=characters,order=index))
    return dict(version=1,scope=scope,summary=" ".join(scene["summary"] for scene in scenes[:5])[:2400],
        characters=list(dict.fromkeys(c for s in scenes for c in s["characters"]))[:12],
        scenes=scenes,links=[dict(source=scenes[i]["id"],target=scenes[i+1]["id"],kind="follows") for i in range(len(scenes)-1)],
        generated_by="Passage-based fallback")
