"""Cache extractive highlights for immutable passage groups, with exact evidence anchors."""
from collections import Counter
import hashlib
import json
import re

BLOCK = 32
VERSION = 2
STOP = frozenset("the a an of to for on and but so in into it its is as had have has at from he she they was were that this then with his her their them would could said".split())

def words(text):
    return [w for w in re.findall(r"[^\W\d_]+",text.casefold()) if w not in STOP and len(w)>2]

def summarize(rows):
    candidates = []
    frequency = Counter()
    for row in rows:
        for sentence in re.split(r"(?<=[.!?])\s+|\n+",row["text"]):
            sentence = sentence.strip()
            if sentence:
                tokens = set(words(sentence))
                candidates.append((row["node"],row["pos"],sentence,tokens))
                frequency.update(tokens)
    if not candidates:
        return []
    def score(item):
        tokens=item[3]
        return sum(frequency[t] for t in tokens)/max(1,len(tokens))**0.7
    winner=max(candidates,key=score)
    # Include the latest event even when earlier vocabulary is more frequent.
    return [dict(node=n,at=p,text=s[:360]+("…" if len(s)>360 else "")) for n,p,s,_ in
            ([winner] if winner==candidates[-1] else sorted([winner,candidates[-1]],key=lambda x:x[1]))]

def context_recap(db,node,at,segments):
    saved=db.execute("SELECT evidence FROM recaps WHERE node=? AND pos=? AND version=?",(node,at,VERSION)).fetchone()
    if saved:
        return json.loads(saved[0])
    highlights=[]
    for owner,stop in segments:
        # Only complete groups ending before this pivot may share cached chapter context.
        for start in range(0,stop+1,BLOCK):
            end=min(start+BLOCK-1,stop)
            cached=db.execute("SELECT evidence FROM context_blocks WHERE node=? AND start=? AND end=? AND version=?",
                              (owner,start,end,VERSION)).fetchone()
            if cached:
                evidence=json.loads(cached[0])
            else:
                rows=db.execute("SELECT node,pos,text FROM passages WHERE node=? AND pos BETWEEN ? AND ? ORDER BY pos",
                                (owner,start,end)).fetchall()
                evidence=summarize(rows)
                if end-start+1==BLOCK:
                    fingerprint=hashlib.sha256(json.dumps([r["text"] for r in rows]).encode()).hexdigest()
                    db.execute("INSERT OR IGNORE INTO context_blocks VALUES(?,?,?,?,?,?)",
                               (owner,start,end,VERSION,fingerprint,json.dumps(evidence)))
            highlights.extend(evidence)
    # Allocate evidence across the path and always retain the final pivot.
    if len(highlights)>6:
        highlights=[highlights[round(i*(len(highlights)-1)/5)] for i in range(6)]
    db.execute("INSERT OR IGNORE INTO recaps VALUES(?,?,?,?)",(node,at,VERSION,json.dumps(highlights)))
    return highlights
