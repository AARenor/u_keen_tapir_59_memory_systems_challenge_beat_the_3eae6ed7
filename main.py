import json,os,re,sys,unicodedata as u
S=set("a an the and or of to in on with for is are was were be been being do does did what whats how should i me my we our you your it its this that these those as at by if when where who which their them then there here into out up down not no yes question questions open unresolved decision decisions preference preferences summarize overview work working way ways good best tell give suggest know think really use using want need next own any some all one".split())
P=re.compile("[^a-z0-9]+")
def w(x):return[t for t in P.split(u.normalize("NFKD",str(x or "")).lower())if t]
def stem(t):
 if len(t)>5 and t.endswith("ies"):return t[:-3]+"y"
 for z in("ments","ment","ation","ing","ed","es","s"):
  if len(t)>=len(z)+3 and t.endswith(z):return t[:-len(z)]
 return t
def T(x):return[t for t in map(stem,w(x))if len(t)>1 and t not in S]
def Q(x):
 q=list(dict.fromkeys(T(x)))
 return q+[stem("moved")]if set(q)&{"live","city","reside","located","living"}else q
def D(a,b):
 if a==b:return 0
 if abs(len(a)-len(b))>1:return 3
 r=list(range(len(b)+1))
 for i,c in enumerate(a,1):
  n=[i]
  for j,d in enumerate(b,1):
   n.append(min(r[j]+1,n[j-1]+1,r[j-1]+(c!=d)))
   if i>1 and j>1 and c==b[j-2] and a[i-2]==d:n[j]=min(n[j],r[j-2]+1)
  r=n
 return r[-1]
def C(a,b):return a==b or(len(a)>2 and len(b)>2 and a[:2]==b[:2]and(D(a,b)<=1 or(D(a,b)==2 and min(len(a),len(b))>=6)))
def A(e):return e.get("attributes")or{}
def E(e,r):
 if e.get("owner")!=r.get("user"):return 0
 a=A(e);sc=a.get("scope")or[]
 if a.get("pinned")is True or a.get("superseded_by")or a.get("resolved_at")or"user:universal"in sc:return 0
 if"question"in str(a.get("type","")).lower()or str(a.get("epistemic_status","")).lower()in("superseded","archived"):return 0
 return not sc or bool(set(sc)&set(r.get("scope")or[]))
def solve(data):
 es=data.get("events")or[];r=data.get("request")or{};q=Q(r.get("query",""));b=r.get("budget")or{};k=min(10,max(0,int(b.get("top_k",10))))
 if not q or not k or not es:return[]
 mb=b.get("maxBeliefs")
 if mb is not None:
  sc=set(r.get("scope")or[]);p=sum(1 for e in es if e.get("owner")==r.get("user")and A(e).get("pinned")is True and"question"not in str(A(e).get("type","")).lower()and not A(e).get("superseded_by")and not A(e).get("resolved_at")and sc.intersection(A(e).get("scope")or[]))
  if mb<=0 or p>=mb:return[]
 ph=" "+" ".join(q)+" ";R=[]
 for e in es:
  a=A(e);one=set();many=[]
  for x in a.get("aliases")or[]:
   z=w(x)
   if len(z)==1:one.update(T(x))
   elif len(z)>1:many.append(T(x))
  cn=T(a.get("canonical_name"));keys=set(cn)|one;s=0
  for t in q:s+=3 if t in keys else sum(C(t,v)for v in keys)
  for z in[cn]+many:
   if len(z)>1 and set(z)<=set(q):s+=2+2*(" "+" ".join(z)+" "in ph)
  if not s:
   h=len(set(q)&set(T(e.get("content"))));s=h if h>=2 or(not a and h)else 0
  R.append([s,e])
 M={e["id"]:v for v in R for e in[v[1]]}
 for s,e in R:
  if s>0:
   n=A(e).get("superseded_by")
   while n:
    z=M.get(n)
    if not z or z[1]is e:break
    z[0]=max(z[0],int(s*.9));n=A(z[1]).get("superseded_by")
 C2=[[s,e]for s,e in R if s>0 and E(e,r)]
 C2.sort(key=lambda p:(-p[0],p[1].get("sequence",0)))
 return[e["id"]for s,e in C2[:k]]
if __name__=="__main__" and len(sys.argv)>1:
 d=json.load(open(sys.argv[1],encoding="utf-8"));a=solve(d)
 p=sys.argv[2]if len(sys.argv)>2 else"/output/"+next(x for x in os.listdir("/input")if x.endswith(".in"))[:-3]+".out"
 open(p,"w",encoding="utf-8").write(json.dumps(a,separators=(",",":")))
