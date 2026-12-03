"""GrievAI demo API: persistent, explainable grievance workflow."""
from __future__ import annotations
import json, os, re, sqlite3, uuid, hmac, hashlib
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, HTTPException, Header, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1]
DB = Path(os.getenv("GRIEVAI_DB", ROOT / "grievai.db"))
app = FastAPI(title="GrievAI", version="1.0.0", description="Explainable civic grievance analysis and resolution")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

def now(): return datetime.now(timezone.utc).isoformat()
def db():
    con=sqlite3.connect(DB); con.row_factory=sqlite3.Row; con.execute("PRAGMA foreign_keys=ON"); return con
def init():
    with db() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS complaints(id TEXT PRIMARY KEY, client_key TEXT UNIQUE, text TEXT NOT NULL, language TEXT, locality TEXT, landmark TEXT, created_at TEXT, status TEXT, category TEXT, confidence REAL, department TEXT, priority TEXT, score REAL, explanation TEXT, factors TEXT, entities TEXT, sentiment TEXT, ai_override TEXT, incident_id TEXT, resolved_at TEXT);
        CREATE TABLE IF NOT EXISTS history(id INTEGER PRIMARY KEY, complaint_id TEXT, status TEXT, actor TEXT, note TEXT, at TEXT, FOREIGN KEY(complaint_id) REFERENCES complaints(id));
        CREATE TABLE IF NOT EXISTS feedback(id INTEGER PRIMARY KEY, complaint_id TEXT, rating INTEGER, text TEXT, at TEXT, FOREIGN KEY(complaint_id) REFERENCES complaints(id));
        CREATE TABLE IF NOT EXISTS incidents(id TEXT PRIMARY KEY, locality TEXT, family TEXT, hypothesis TEXT, status TEXT, created_at TEXT, verified_by TEXT);
        CREATE TABLE IF NOT EXISTS members(incident_id TEXT, complaint_id TEXT UNIQUE, similarity REAL, confirmed INTEGER DEFAULT 0, FOREIGN KEY(incident_id) REFERENCES incidents(id), FOREIGN KEY(complaint_id) REFERENCES complaints(id));
        CREATE TABLE IF NOT EXISTS users(username TEXT PRIMARY KEY, password TEXT, role TEXT, department TEXT);
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
        ''')
        # Demo-only staff credentials; replace through environment/configuration in deployment.
        if not c.execute("SELECT 1 FROM users").fetchone():
            for username,role,department in (("officer","officer","Public Works"),("admin","admin","All departments")):
                salt=uuid.uuid4().hex
                digest=hashlib.pbkdf2_hmac("sha256",b"demo123",salt.encode(),180000).hex()
                c.execute("INSERT INTO users VALUES(?,?,?,?)",(username,salt+":"+digest,role,department))
        if not c.execute("SELECT 1 FROM complaints").fetchone(): seed(c)

def seed(c):
    examples=[("Water is leaking from a broken pipe near Jayanagar park for three days. Several homes have low pressure.","Jayanagar","water"),("There is no water supply in Jayanagar since yesterday; many families are affected.","Jayanagar","water"),("A large pothole on 4th Main Road, Indiranagar has damaged vehicles for a week.","Indiranagar","roads"),("Live electrical wire hanging beside a school in Malleshwaram. Children pass here.","Malleshwaram","electricity"),("Garbage has not been collected on 2nd Cross, Basavanagudi for five days.","Basavanagudi","sanitation"),("Drain is overflowing after rain near Jayanagar market.","Jayanagar","drainage")]
    for i,(text,loc,cat) in enumerate(examples):
        d=analyze(text,loc); cid=f"GRV-{100+i}"
        c.execute("INSERT INTO complaints VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(cid,str(uuid.uuid4()),text,"English",loc,"",(datetime.now(timezone.utc)-timedelta(days=i+1)).isoformat(),"In Progress" if i<3 else "Submitted",d["category"],d["confidence"],d["department"],d["priority"],d["score"],json.dumps(d["explanation"]),json.dumps(d["factors"]),json.dumps(d["entities"]),d["sentiment"],None,None,None))
        c.execute("INSERT INTO history(complaint_id,status,actor,note,at) VALUES(?,?,?,?,?)",(cid,"Submitted","Citizen","Demo record",""))
    # Explicitly group demo candidates for a reviewable incident.
    rows=c.execute("SELECT id FROM complaints WHERE locality='Jayanagar' AND category='Water Supply'").fetchall()
    if len(rows)>1:
        iid="INC-001"; c.execute("INSERT INTO incidents VALUES(?,?,?,?,?,?,?)",(iid,"Jayanagar","Water supply infrastructure","Possible pipeline disruption affecting nearby streets; hypothesis requires officer verification.","Candidate",now(),None))
        for row in rows: c.execute("UPDATE complaints SET incident_id=? WHERE id=?",(iid,row[0])); c.execute("INSERT INTO members(incident_id,complaint_id,similarity) VALUES(?,?,?)",(iid,row[0],0.77))

CATS={"Water Supply":(["water","pipe","leak","pressure","tap","supply"],"Water Department","Water supply infrastructure"),"Roads":(["road","pothole","pavement","street","asphalt"],"Public Works","Road infrastructure"),"Electricity":(["wire","electric","power","transformer","shock"],"Electricity Department","Electrical infrastructure"),"Sanitation":(["garbage","waste","trash","clean","litter"],"Sanitation Department","Waste collection"),"Drainage":(["drain","flood","sewer","overflow","waterlogging"],"Public Works","Drainage infrastructure"),"Public Safety":(["fire","accident","collapse","injury"],"Emergency Services","Public safety")}
SAFETY=[("exposed wire",100),("live wire",100),("fire",100),("collapse",100),("accident",90),("electrocut",100)]
def analyze(text,locality=""):
    # Transparent lexical baseline: confidence is rule coverage, not a trained model probability.
    lower=text.lower(); scores={k:sum(1 for w in words if w in lower) for k,(words,_,__) in CATS.items()}; category=max(scores,key=scores.get); hits=scores[category]
    if not hits: category="Other"; department="General Grievance Cell"; family="Other civic issue"; confidence=.28
    else: department=CATS[category][1]; family=CATS[category][2]; confidence=min(.96,.48+.15*hits)
    safety=[(term,val) for term,val in SAFETY if term in lower]
    if re.search(r"expos\w*.{0,24}wire|live.{0,18}wire|wire.{0,24}(school|children)|structural collapse",lower): safety.append(("exposed/live electrical wire or structural collapse",100))
    safety_score=max([v for _,v in safety],default=0)
    severity=min(100,25+20*hits); people=70 if any(x in lower for x in ["many","families","households","residents","school"]) else 25
    duration=75 if any(x in lower for x in ["week","days","month","since yesterday"]) else 15
    escalation=65 if any(x in lower for x in ["again","still","repeated","previously","continues"]) else 10
    safety_factor=max(10,safety_score); factors={"severity":severity,"safety_risk":safety_factor,"people_affected":people,"duration":duration,"escalation":escalation}
    score=round(.3*severity+.3*safety_factor+.2*people+.1*duration+.1*escalation,1); override=bool(safety)
    if override: score=max(score,76)
    level="Critical" if score>=75 else "High" if score>=50 else "Medium" if score>=25 else "Low"
    if override and level not in ("High","Critical"): level="High"
    evidence=[term for term,_ in safety]+[w for w in re.findall(r"[\w]+",lower) if w in CATS.get(category,([],))[0]][:6]
    entities={"locality":locality or None,"duration":next((x for x in ["today","yesterday","days","week","month"] if x in lower),None),"people_affected":people>=60,"evidence":list(dict.fromkeys(evidence))}
    sentiment="Concerned" if any(x in lower for x in ["urgent","danger","terrible","please","still"]) else "Neutral"
    why=[f"Severity contributes {severity} × 30%",f"Safety risk contributes {safety_factor} × 30%",f"Affected-people signal contributes {people} × 20%",f"Duration contributes {duration} × 10%",f"Escalation history signal contributes {escalation} × 10%"]
    if override: why.append("Safety override applied because the text includes: "+", ".join(t for t,_ in safety))
    return {"category":category,"confidence":confidence,"department":department,"family":family,"priority":level,"score":score,"factors":factors,"explanation":why,"entities":entities,"sentiment":sentiment,"safety_override":override}

class ComplaintIn(BaseModel): text:str=Field(min_length=8,max_length=5000); client_key:str=Field(min_length=8,max_length=100); language:str="English"; locality:str=Field(min_length=2,max_length=120); landmark:str=""; created_at:Optional[str]=None
class StatusIn(BaseModel): status:str; note:str=""; actor:str="Officer"
class FeedbackIn(BaseModel): complaint_id:str; rating:int=Field(ge=1,le=5); text:str=""
class OverrideIn(BaseModel): category:str; priority:Optional[str]=None; actor:str="Officer"
class IncidentAction(BaseModel): action:str; actor:str="Officer"
class LoginIn(BaseModel): username:str; password:str

def auth(x_staff_token:Optional[str]=Header(default=None)):
    # Demo credential gate; use signed sessions/SSO for production.
    if not x_staff_token: raise HTTPException(401,"Staff sign-in required")
    username,sep,provided=x_staff_token.partition(":")
    with db() as c: row=c.execute("SELECT username,role,department,password FROM users WHERE username=?",(username,)).fetchone()
    if row and sep:
        salt,stored=row["password"].split(":",1)
        valid=hmac.compare_digest(stored,hashlib.pbkdf2_hmac("sha256",provided.encode(),salt.encode(),180000).hex())
    else: valid=False
    if not valid: raise HTTPException(401,"Invalid staff token")
    return {k:row[k] for k in ("username","role","department")}

@app.on_event("startup")
def startup(): init()
@app.get("/api/health")
def health(): return {"status":"ok","database":"sqlite","model":"transparent lexical baseline"}
@app.post("/api/login")
def login(data:LoginIn):
    with db() as c: u=c.execute("SELECT username,role,department,password FROM users WHERE username=?",(data.username,)).fetchone()
    if u:
        salt,stored=u["password"].split(":",1)
        valid=hmac.compare_digest(stored,hashlib.pbkdf2_hmac("sha256",data.password.encode(),salt.encode(),180000).hex())
    else: valid=False
    if not valid: raise HTTPException(401,"Incorrect username or password")
    return {"token":f"{u['username']}:{data.password}","role":u["role"],"department":u["department"],"username":u["username"]}
@app.post("/api/complaints",status_code=201)
def submit(data:ComplaintIn):
    with db() as c:
        prior=c.execute("SELECT id FROM complaints WHERE client_key=?",(data.client_key,)).fetchone()
        if prior: return get_complaint(prior[0])
        d=analyze(data.text,data.locality); cid="GRV-"+uuid.uuid4().hex[:6].upper()
        c.execute("INSERT INTO complaints VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(cid,data.client_key,data.text,data.language,data.locality,data.landmark,data.created_at or now(),"AI Analysed",d["category"],d["confidence"],d["department"],d["priority"],d["score"],json.dumps(d["explanation"]),json.dumps(d["factors"]),json.dumps(d["entities"]),d["sentiment"],None,None,None))
        c.execute("INSERT INTO history(complaint_id,status,actor,note,at) VALUES(?,?,?,?,?)",(cid,"Submitted","Citizen","Complaint received",now()))
        c.execute("INSERT INTO history(complaint_id,status,actor,note,at) VALUES(?,?,?,?,?)",(cid,"AI Analysed","GrievAI","Analysis generated",now()))
        correlate(c,cid,d,data.locality)
    return get_complaint(cid)
def correlate(c,cid,d,locality):
    # Candidate only: issue family + locality + 30-day window + token overlap. Never auto-confirms.
    cutoff=(datetime.now(timezone.utc)-timedelta(days=30)).isoformat(); family=d["family"]
    rows=c.execute("SELECT id,text,incident_id FROM complaints WHERE id<>? AND locality=? AND created_at>=? AND category=?",(cid,locality,cutoff,d["category"])).fetchall()
    own=c.execute("SELECT text FROM complaints WHERE id=?",(cid,)).fetchone()
    tokens=set(re.findall(r"[a-z]{4,}",own[0].lower()))
    candidates=[]
    for r in rows:
        a=set(re.findall(r"[a-z]{4,}",r["text"].lower())); sim=len(tokens&a)/max(1,len(tokens|a)); candidates.append((r,sim))
    if candidates:
        existing=next((r["incident_id"] for r,_ in candidates if r["incident_id"]),None)
        iid=existing or "INC-"+uuid.uuid4().hex[:6].upper()
        if not existing: c.execute("INSERT INTO incidents VALUES(?,?,?,?,?,?,?)",(iid,locality,family,f"Possible recurring {family.lower()} problem; hypothesis requires officer verification.","Candidate",now(),None))
        c.execute("UPDATE complaints SET incident_id=? WHERE id=?",(iid,cid))
        for r,sim in candidates:
            c.execute("UPDATE complaints SET incident_id=? WHERE id=?",(iid,r["id"]))
            c.execute("INSERT OR IGNORE INTO members(incident_id,complaint_id,similarity) VALUES(?,?,?)",(iid,r["id"],sim))
        c.execute("INSERT OR IGNORE INTO members(incident_id,complaint_id,similarity) VALUES(?,?,?)",(iid,cid,.5))
@app.get("/api/complaints")
def list_complaints(q:str="",status:str="",priority:str="",category:str="",locality:str=""):
    sql="SELECT * FROM complaints WHERE 1=1"; args=[]
    for col,val in [("text",q),("status",status),("priority",priority),("category",category),("locality",locality)]:
        if val: sql+=f" AND {col} LIKE ?" if col in ("text","locality") else f" AND {col}=?"; args.append(f"%{val}%" if col in ("text","locality") else val)
    with db() as c: rows=c.execute(sql+" ORDER BY CASE priority WHEN 'Critical' THEN 0 WHEN 'High' THEN 1 ELSE 2 END,created_at DESC",args).fetchall()
    return [serialize(r) for r in rows]
def serialize(r):
    d=dict(r)
    for k in ("explanation","factors","entities"): d[k]=json.loads(d[k] or "{}")
    d["original_text"]=d.pop("text"); return d
def get_complaint(cid):
    with db() as c:
        r=c.execute("SELECT * FROM complaints WHERE id=?",(cid,)).fetchone()
        if not r: raise HTTPException(404,"Grievance not found")
        d=serialize(r); d["history"]=[dict(x) for x in c.execute("SELECT status,actor,note,at FROM history WHERE complaint_id=? ORDER BY id",(cid,))]; d["feedback"]=[dict(x) for x in c.execute("SELECT rating,text,at FROM feedback WHERE complaint_id=?",(cid,))]
        d["similar"]=[dict(x) for x in c.execute("SELECT c.id,c.category,c.locality,c.priority,m.similarity,m.confirmed FROM members m JOIN complaints c ON c.id=m.complaint_id WHERE m.incident_id=? AND c.id<>?",(r["incident_id"],cid))] if r["incident_id"] else []
        return d
@app.get("/api/complaints/{cid}")
def complaint(cid:str): return get_complaint(cid)
@app.patch("/api/complaints/{cid}/status")
def set_status(cid:str,data:StatusIn,user=Depends(auth)):
    allowed={"Assigned","In Progress","Resolved","Reopened","Submitted"}
    if data.status not in allowed: raise HTTPException(400,"Unsupported status")
    with db() as c:
        if not c.execute("SELECT id FROM complaints WHERE id=?",(cid,)).fetchone(): raise HTTPException(404,"Grievance not found")
        c.execute("UPDATE complaints SET status=?,resolved_at=? WHERE id=?",(data.status,now() if data.status=="Resolved" else None,cid)); c.execute("INSERT INTO history(complaint_id,status,actor,note,at) VALUES(?,?,?,?,?)",(cid,data.status,user["username"],data.note,now()))
    return get_complaint(cid)
@app.post("/api/feedback")
def feedback(data:FeedbackIn):
    with db() as c:
        if not c.execute("SELECT id FROM complaints WHERE id=?",(data.complaint_id,)).fetchone(): raise HTTPException(404,"Grievance not found")
        c.execute("INSERT INTO feedback(complaint_id,rating,text,at) VALUES(?,?,?,?)",(data.complaint_id,data.rating,data.text,now()))
        # Negative feedback triggers officer review only; it is not a misconduct finding.
        if data.rating<=2 or any(w in data.text.lower() for w in ("still","unresolved","continues","not fixed")):
            c.execute("UPDATE complaints SET status='Review Required' WHERE id=?",(data.complaint_id,)); c.execute("INSERT INTO history(complaint_id,status,actor,note,at) VALUES(?,?,?,?,?)",(data.complaint_id,"Review Required","GrievAI","Citizen feedback requests review; officer assessment required",now()))
    return get_complaint(data.complaint_id)
@app.patch("/api/complaints/{cid}/analysis")
def correct(cid:str,data:OverrideIn,user=Depends(auth)):
    if data.category not in (*CATS.keys(),"Other"): raise HTTPException(400,"Unknown category")
    with db() as c:
        if data.priority and data.priority not in ("Low","Medium","High","Critical"): raise HTTPException(400,"Unknown priority")
        c.execute("UPDATE complaints SET category=?,department=?,ai_override=?,priority=COALESCE(?,priority) WHERE id=?",(data.category,CATS.get(data.category,([],"General Grievance Cell"))[1],user["username"],data.priority,cid))
    return get_complaint(cid)
@app.get("/api/incidents")
def incidents():
    with db() as c:
        out=[]
        for r in c.execute("SELECT * FROM incidents ORDER BY created_at DESC"):
            d=dict(r); d["members"]=[dict(x) for x in c.execute("SELECT c.id,c.text,c.category,c.priority,c.created_at,m.similarity,m.confirmed FROM members m JOIN complaints c ON c.id=m.complaint_id WHERE m.incident_id=?",(r["id"],))]; d["count"]=len(d["members"]); d["breakdown"]={}
            for m in d["members"]: d["breakdown"][m["category"]]=d["breakdown"].get(m["category"],0)+1
            out.append(d)
        return out
@app.patch("/api/incidents/{iid}")
def incident_action(iid:str,data:IncidentAction,user=Depends(auth)):
    with db() as c:
        if not c.execute("SELECT id FROM incidents WHERE id=?",(iid,)).fetchone(): raise HTTPException(404,"Incident not found")
        if data.action not in ("confirm","reject","split","merge"): raise HTTPException(400,"Unsupported incident action")
        status={"confirm":"Confirmed","reject":"Rejected","split":"Split","merge":"Confirmed"}[data.action]
        c.execute("UPDATE incidents SET status=?,verified_by=? WHERE id=?",(status,user["username"],iid))
        if data.action=="reject":
            c.execute("UPDATE complaints SET incident_id=NULL WHERE incident_id=?",(iid,))
            c.execute("DELETE FROM members WHERE incident_id=?",(iid,))
        if data.action=="split":
            ids=[x[0] for x in c.execute("SELECT complaint_id FROM members WHERE incident_id=?",(iid,))]
            for cid in ids[1:]:
                c.execute("UPDATE complaints SET incident_id=NULL WHERE id=?",(cid,))
                c.execute("DELETE FROM members WHERE incident_id=? AND complaint_id=?",(iid,cid))
        c.execute("UPDATE members SET confirmed=? WHERE incident_id=?",(1 if data.action in ("confirm","merge") else 0,iid))
    return {"ok":True,"status":status}
@app.get("/api/analytics")
def analytics():
    with db() as c:
        total=c.execute("SELECT count(*) FROM complaints").fetchone()[0]
        rows=[dict(r) for r in c.execute("SELECT status,count(*) count FROM complaints GROUP BY status")]; pri=[dict(r) for r in c.execute("SELECT priority,count(*) count FROM complaints GROUP BY priority")]; cats=[dict(r) for r in c.execute("SELECT category,count(*) count FROM complaints GROUP BY category")]; loc=[dict(r) for r in c.execute("SELECT locality,count(*) count FROM complaints GROUP BY locality ORDER BY count DESC")]
        unresolved=c.execute("SELECT count(*) FROM complaints WHERE status NOT IN ('Resolved','Feedback Received')").fetchone()[0]; recurrence=c.execute("SELECT count(*) FROM incidents WHERE status IN ('Candidate','Confirmed')").fetchone()[0]
        return {"total":total,"statuses":rows,"priorities":pri,"categories":cats,"localities":loc,"unresolved":unresolved,"incidents":recurrence,"departments":[dict(r) for r in c.execute("SELECT department,count(*) count FROM complaints GROUP BY department")],"review_required":c.execute("SELECT count(*) FROM complaints WHERE status='Review Required'").fetchone()[0]}
@app.get("/api/recurrence")
def recurrence():
    with db() as c:
        return [dict(r) for r in c.execute("SELECT locality,category,count(*) AS complaint_count,SUM(CASE WHEN status NOT IN ('Resolved','Feedback Received') THEN 1 ELSE 0 END) AS unresolved, SUM(CASE WHEN status='Review Required' THEN 1 ELSE 0 END) AS failed_closures, MAX(created_at) latest FROM complaints GROUP BY locality,category HAVING count(*)>=2 OR SUM(CASE WHEN status='Review Required' THEN 1 ELSE 0 END)>0 ORDER BY unresolved DESC,complaint_count DESC")]

init()
app.mount("/",StaticFiles(directory=ROOT/"frontend",html=True),name="frontend")
#to run the code :python -m uvicorn backend.app:app --reload