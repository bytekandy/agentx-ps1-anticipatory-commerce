"""Find the hand words a test shows the reader still needs (see data/dictionary_gaps.json).

    cd backend && python scripts/measure_gaps.py [OLD_LEXICON_PY]

Starts from an agent with NO hand-written synonyms, adds each old hand word back alone and measures
score and accuracy over all test sets. The old tables are read from a copy of the old lexicon.py
(default /tmp/lexicon_old.py: `git show d90fd07:backend/anticipatory/lexicon.py`).
"""
import sys, json, re, importlib.util; sys.path.insert(0,'.')
import evaluate
from agent import Agent
from anticipatory import lexicon as lx
spec=importlib.util.spec_from_file_location("old","/tmp/lexicon_old.py"); 
src=open("/tmp/lexicon_old.py").read()
ns={}
# pull the old tables out of the old source without importing it
def grab(name):
    a=src.index(name+" = {"); b=src.index("\n}\n",a)+3
    exec(src[a:b],ns); return ns[name]
old={"category":grab("CATEGORY_SYNONYMS"),"colour":{**grab("COLOUR_SYNONYMS")}}
shade=grab("SHADE_SYNONYMS"); wordshade=grab("COLOUR_WORD_SHADES")
for v,ws in shade.items(): old["colour"].setdefault(v,[]); old["colour"][v]=old["colour"][v]+ws
for v,ws in wordshade.items():
    old["colour"].setdefault(v,[]); old["colour"][v]=old["colour"][v]+[f"{w} {x}" for w in ws for x in ("colour","coloured","color","colored","rang")]
SETS=[("dev","dev.jsonl"),("extra","data/dev_extra.jsonl"),("blind","data/dev_blind.jsonl"),("brutal","data/dev_brutal.jsonl"),("hn","data/dev_hn.jsonl"),("hb","data/dev_hb.jsonl")]
DATA={n:[json.loads(l) for l in open(f)] for n,f in SETS}
texts=" "+" ".join(" ".join(r["words"]).lower().replace(","," ") for d in DATA.values() for r in d)+" "
def read_right(res):
    """How many gold filters (category, colour, size, brand, budget) the agent had read at the last
    word: what a live demo shows, and what the final-answer search can quietly paper over."""
    count = 0
    for r in res:
        rep, gold = r["filters_reported"] or {}, r["filters_gold"] or {}
        count += sum(1 for k, v in gold.items() if v is not None and rep.get(k) == v)
    return count


def run(gaps):
    lx.load_gaps=lambda path=None: gaps
    tot=acc=n=read=0
    for name,_ in SETS:
        res,_=evaluate.run(Agent,DATA[name]); s=evaluate.summarise(res); tot+=s["score"]*s["requests"]; acc+=s["accuracy"]*s["requests"]; n+=s["requests"]; read+=read_right(res)
    return tot/n, acc/n, read
base=run({"category":{},"colour":{}}); print("zero hand words: score %.3f acc %.4f filters read right %d"%base)
cands=[(slot,v,w) for slot,t in old.items() for v,ws in t.items() for w in ws if f" {w} " in texts]
print(len(cands),"hand words appear in a test text")
keep={"category":{},"colour":{}}; results=[]
for slot,v,w in cands:
    s,a,rd=run({slot:{v:[w]}})
    results.append((slot,v,w,round(s-base[0],3),round(a-base[1],4),rd-base[2]))
    if a-base[1]>=0.0005 or rd-base[2]>=1: keep[slot].setdefault(v,[]).append(w)
for r in results: print(r)
print("KEEP",json.dumps(keep))
print("with all kept: score %.3f acc %.4f filters read right %d"%run(keep))
json.dump(keep,open("/tmp/claude-1000/-home-kandy-Dev-agentx1-hack/bbea0b13-c018-4c89-b26c-4a16068a5d45/scratchpad/keep.json","w"))
