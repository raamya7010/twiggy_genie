"""Commerce rules. Every guardrail lives here, so REST, MCP and Genie share it."""
import difflib,re,hashlib,hmac,json,math,os,secrets,sqlite3,time,datetime as dt
from pathlib import Path
ROOT=Path(__file__).parent.parent
CITY={"Bengaluru":(12.97,77.59),"Mumbai":(19.08,72.88),"Delhi":(28.61,77.21),"Hyderabad":(17.39,78.49),"Chennai":(13.08,80.27),"Pune":(18.52,73.86)}
ALLERGENS={"dairy","egg","shellfish","tree_nut","peanut","gluten","soy"}
DIETS=("veg","jain","egg","nonveg")
class Err(Exception): pass
def db():
    c=sqlite3.connect(os.getenv("DB",str(ROOT/"twiggy.db")),timeout=10); c.row_factory=sqlite3.Row; return c
def seed():
    with db() as c:
        c.executescript("""create table if not exists r(id text primary key,name,city,cuisine,lat real,lng real,rating real,hours,is_open int);
        create table if not exists d(id text primary key,rid,name,veg,jain int,spice int,allergens,price int,prep int,rating real);
        create table if not exists u(id integer primary key,name unique,salt,pw,token,profile);
        create table if not exists s(h text primary key,uid int,expires real);
        create table if not exists ok(token text primary key);
        create table if not exists cart(uid int,did text,qty int,primary key(uid,did));
        create table if not exists conf(token text primary key,uid int,snap,expires real,used int default 0);
        create table if not exists o(id integer primary key,uid int,snap,total int,eta int,created real,cancelled int default 0);""")
        for x in json.loads((ROOT/"data/restaurants.json").read_text(encoding="utf-8")):
            c.execute("insert or replace into r values(?,?,?,?,?,?,?,?,?)",[x[k] for k in("id","name","city","cuisine","lat","lng","rating","open_hours","is_open")])
        for x in json.loads((ROOT/"data/dishes.json").read_text(encoding="utf-8")):
            c.execute("insert or replace into d values(?,?,?,?,?,?,?,?,?,?)",(x["id"],x["restaurant_id"],x["name"],x["veg_type"],x["jain_friendly"],x["spice_level"],json.dumps(x["allergens"]),x["price"],x["prep_minutes"],x["rating"]))
def _hash(p,s): return hashlib.pbkdf2_hmac("sha256",p.encode(),s.encode(),200_000).hex()
def _sha(t): return hashlib.sha256(t.encode()).hexdigest()
def session(mcp):
    u=auth(mcp); t=secrets.token_urlsafe(32)
    with db() as c: c.execute("insert into s values(?,?,?)",(_sha(t),u,time.time()+86400))
    return t
def mcp_token(uid): return db().execute("select token from u where id=?",(uid,)).fetchone()[0]
def rotate_mcp(uid):
    with db() as c: c.execute("update u set token=? where id=?",(secrets.token_urlsafe(32),uid))
    return {"mcp_token":mcp_token(uid)}
class Limit(Err): pass
def cfg(name,default): return int(os.getenv(name,default))
def take(*rules):
    """Atomic: every (key,limit,seconds) must have room, else nothing is counted."""
    with db() as c:
        c.execute("begin immediate"); c.execute("create table if not exists f(k,at real)"); now=time.time()
        for k,n,w in rules:
            c.execute("delete from f where k=? and at<?",(k,now-w))
            if c.execute("select count(*) from f where k=?",(k,)).fetchone()[0]>=n: raise Limit("Request limit reached. Please try again later")
        c.executemany("insert into f values(?,?)",[(k,now) for k,_,_ in rules])
def signup_allowed(ip):
    if db().execute("select count(*) from u").fetchone()[0]>=cfg("MAX_USERS",500): raise Limit("Registration is closed: account limit reached")
    take((f"reg:{ip}",cfg("SIGNUPS_PER_IP_HOUR",5),3600),("reg:all",cfg("SIGNUPS_PER_DAY",50),86400))
def chat_allowed(uid):
    take((f"cm:{uid}",cfg("CHAT_PER_MIN",5),60),(f"cd:{uid}",cfg("CHAT_PER_DAY",30),86400),
         ("chat:min",cfg("CHAT_GLOBAL_PER_MIN",20),60),("chat:day",cfg("CHAT_GLOBAL_PER_DAY",200),86400))
def throttle(key,limit,add=True,window=900):
    with db() as c:
        c.execute("create table if not exists f(k,at real)"); c.execute("delete from f where k=? and at<?",(key,time.time()-window))
        if c.execute("select count(*) from f where k=?",(key,)).fetchone()[0]>=limit: raise Err("Too many attempts. Try again in 15 minutes")
        if add: c.execute("insert into f values(?,?)",(key,time.time()))
def creds(name,password):
    if not(isinstance(name,str) and isinstance(password,str)) or len(name)>64 or len(password)>128: raise Err("Invalid name or password")
def approve(uid,token,large_order_confirmed=False):
    if pending(uid,token)["total"]>2000 and large_order_confirmed is not True: raise Err("Above Rs 2000: a second confirmation is required in the browser")
    with db() as c:
        if not c.execute("select 1 from conf where token=? and uid=? and used=0 and expires>?",(token,uid,time.time())).fetchone(): raise Err("Nothing to approve")
        c.execute("insert or ignore into ok values(?)",(token,))
    return {"approved":True}
def pending(uid,token):
    x=db().execute("select snap from conf where token=? and uid=? and used=0 and expires>?",(token,uid,time.time())).fetchone()
    if not x: raise Err("Nothing to approve")
    items=[dict(name=db().execute("select name from d where id=?",(i,)).fetchone()[0],qty=q,price=p) for i,q,p in json.loads(x[0])]
    return dict(items=items,total=sum(i["qty"]*i["price"] for i in items))
def match_restaurant(name,rows):
    norm=lambda s:" ".join(re.findall(r"[a-z0-9]+",s.lower()))
    n=norm(name); exact=[r for r in rows if norm(r["name"])==n]
    if exact: return exact[0],[]
    num=re.search(r"\d+$",n)
    close=[r for r in rows if (num and r["id"]==f"R{int(num[0]):03d}") or (not num and norm(r["name"]).startswith(n+" "))]
    close+=[r for r in rows if norm(r["name"]) in difflib.get_close_matches(n,[norm(x["name"]) for x in rows],3,.75) and r not in close]
    return None,close[:3]
def history(uid): return [track(uid,x["id"]) for x in db().execute("select id from o where uid=? order by id desc limit 10",(uid,))]
def register(name,password,city="Bengaluru",diet="veg",allergens=()):
    creds(name,password)
    if len(name)<3 or len(password)<8: raise Err("Name needs 3+ characters and password 8+")
    if city not in CITY or diet not in DIETS or set(allergens)-ALLERGENS: raise Err("Unknown city, diet or allergen")
    s,t=secrets.token_hex(16),secrets.token_urlsafe(32)
    try:
        with db() as c: c.execute("insert into u(name,salt,pw,token,profile) values(?,?,?,?,?)",(name,s,_hash(password,s),t,json.dumps(dict(city=city,diet=diet,allergens=list(allergens),max_total=None))))
    except sqlite3.IntegrityError: raise Err("Name already taken")
    return session(t)
def login(name,password,ip="local"):
    creds(name,password); keys=[(f"n:{ip}:{name}",5),(f"ip:{ip}",20)]
    for k,n in keys: throttle(k,n,add=False)
    u=db().execute("select * from u where name=?",(name,)).fetchone()
    if not u or not hmac.compare_digest(u["pw"],_hash(password,u["salt"])):
        for k,n in keys: throttle(k,n)
        raise Err("Wrong name or password")
    return session(u["token"])
def auth(token,web=False):
    x=db().execute("select uid from s where h=? and expires>?",(_sha(token or ""),time.time())).fetchone()
    if x: return x[0]
    if web: raise Err("Unauthorized")
    u=db().execute("select id from u where token=?",(token or "",)).fetchone()
    if not u: raise Err("Unauthorized")
    return u["id"]
def profile(uid): return json.loads(db().execute("select profile from u where id=?",(uid,)).fetchone()[0])
def set_prefs(uid,diet=None,add_allergens=(),max_total=None):
    p=profile(uid)
    if set(add_allergens)-ALLERGENS or diet not in (None,*DIETS): raise Err("Unknown diet or allergen")
    if diet:
        rank={"jain":3,"veg":2,"egg":1,"nonveg":0}
        if rank[diet]>rank[p["diet"]]: p["diet"]=diet
    if add_allergens: p["allergens"]=sorted(set(p["allergens"])|set(add_allergens))
    if max_total is not None: p["max_total"]=max_total if max_total>0 else None
    with db() as c: c.execute("update u set profile=? where id=?",(json.dumps(p),uid))
    return p
def is_open(r):
    if not r["is_open"]: return False
    t=os.getenv("TWIGGY_NOW") or dt.datetime.now(dt.timezone(dt.timedelta(hours=5,minutes=30))).strftime("%H:%M")
    try: a,b=r["hours"].split("-")
    except ValueError: return False
    return a<=t<b if a<=b else t>=a or t<b
def eta(r,prep,city):
    la,lo=CITY[city]; km=math.hypot((r["lat"]-la)*111,(r["lng"]-lo)*111*math.cos(math.radians(la)))
    return round(prep+km*3)
def violation(d,p):
    if p["diet"]=="veg" and d["veg"]!="veg": return "is not vegetarian"
    if p["diet"]=="jain" and not(d["jain"] and d["veg"]=="veg"): return "is not Jain friendly"
    if p["diet"]=="egg" and d["veg"]=="nonveg": return "contains meat"
    bad=set(json.loads(d["allergens"]))&set(p["allergens"])
    if bad: return "contains "+", ".join(sorted(bad))
Q="select d.*,r.name restaurant,r.city,r.cuisine,r.lat,r.lng,r.hours,r.is_open from d join r on r.id=d.rid "
def public(x,city): return dict(id=x["id"],name=x["name"],restaurant_id=x["rid"],restaurant=x["restaurant"],price=x["price"],veg_type=x["veg"],spice=x["spice"],allergens=json.loads(x["allergens"]),eta_minutes=eta(x,x["prep"],city),rating=x["rating"])
def search(uid,query="",cuisine="",max_price=None,max_eta=None,min_spice=1,restaurant_id="",limit=8):
    p=profile(uid); out=[]; cap=min(filter(None,[max_price,p["max_total"]]),default=None)
    for x in db().execute(Q+"where r.city=? order by d.rating desc,d.price",(p["city"],)):
        if not is_open(x) or violation(x,p) or x["spice"]<min_spice or (restaurant_id and x["rid"]!=restaurant_id): continue
        if query.lower() not in x["name"].lower() or cuisine.lower() not in x["cuisine"].lower(): continue
        if (cap and x["price"]>cap) or (max_eta and eta(x,x["prep"],p["city"])>max_eta): continue
        out.append(public(x,p["city"]))
        if len(out)>=limit: break
    return out
def restaurants(uid,cuisine=""):
    return [dict(id=r["id"],name=r["name"],cuisine=r["cuisine"],rating=r["rating"],open_now=is_open(r)) for r in db().execute("select * from r where city=? and cuisine like ?",(profile(uid)["city"],f"%{cuisine}%"))]
def cart(uid):
    p=profile(uid); rows=db().execute(Q.replace("d.*","d.*,c.qty")+"join cart c on c.did=d.id where c.uid=?",(uid,)).fetchall()
    return dict(items=[dict(public(x,p["city"]),qty=x["qty"]) for x in rows],total=sum(x["price"]*x["qty"] for x in rows),eta_minutes=max([eta(x,x["prep"],p["city"]) for x in rows],default=0),max_total=p["max_total"])
def check(uid,d,qty):
    p=profile(uid)
    if not d: raise Err("No such dish")
    if d["city"]!=p["city"]: raise Err("Restaurant does not deliver to your city")
    if not is_open(d): raise Err("Restaurant is closed")
    v=violation(d,p)
    if v: raise Err(f"Blocked: {d['name']} {v}")
    if not 1<=qty<=50: raise Err("Quantity must be 1 to 50")
def set_item(uid,dish_id,qty):
    with db() as c:
        c.execute("begin immediate")
        if qty==0: c.execute("delete from cart where uid=? and did=?",(uid,dish_id))
        else:
            d=c.execute(Q+"where d.id=?",(dish_id,)).fetchone(); check(uid,d,qty)
            others=c.execute("select d.rid,d.price,c.qty from cart c join d on d.id=c.did where uid=? and did!=?",(uid,dish_id)).fetchall()
            if any(o["rid"]!=d["rid"] for o in others): raise Err("Cart holds another restaurant; clear it first")
            total=d["price"]*qty+sum(o["price"]*o["qty"] for o in others); cap=profile(uid)["max_total"]
            if cap and total>cap: raise Err(f"Blocked: total Rs {total} exceeds budget Rs {cap}")
            c.execute("insert or replace into cart values(?,?,?)",(uid,dish_id,qty))
    return cart(uid)
def clear(uid):
    with db() as c: c.execute("delete from cart where uid=?",(uid,))
    return cart(uid)
def validate(uid):
    k=cart(uid)
    if not k["items"]: raise Err("Cart is empty")
    for i in k["items"]: check(uid,db().execute(Q+"where d.id=?",(i["id"],)).fetchone(),i["qty"])
    if k["max_total"] and k["total"]>k["max_total"]: raise Err("Cart exceeds budget")
    return k
def snap(k): return json.dumps([[i["id"],i["qty"],i["price"]] for i in k["items"]])
def prepare(uid):
    k=validate(uid); t=secrets.token_urlsafe(16)
    with db() as c: c.execute("insert into conf(token,uid,snap,expires) values(?,?,?,?)",(t,uid,snap(k),time.time()+300))
    return dict(k,confirmation_token=t,large_order=k["total"]>2000,instruction="Show this to the user. Call place_order only after they say yes.")
def place(uid,token,user_confirmed=False,large_order_confirmed=False):
    if user_confirmed is not True: raise Err("Explicit user confirmation required")
    k=validate(uid)
    if k["total"]>2000 and large_order_confirmed is not True: raise Err("Order is above Rs 2000: ask the user a second time")
    if not db().execute("select 1 from ok where token=?",(token,)).fetchone(): raise Err("Not approved: the user must approve this order in Genie")
    with db() as c:
        if not c.execute("update conf set used=1 where token=? and uid=? and snap=? and used=0 and expires>?",(token,uid,snap(k),time.time())).rowcount: raise Err("Confirmation is invalid, expired or the cart changed")
        oid=c.execute("insert into o(uid,snap,total,eta,created) values(?,?,?,?,?)",(uid,snap(k),k["total"],k["eta_minutes"],time.time())).lastrowid
        c.execute("delete from cart where uid=?",(uid,))
    return track(uid,oid)
def track(uid,order_id):
    o=db().execute("select * from o where id=? and uid=?",(order_id,uid)).fetchone()
    if not o: raise Err("No such order")
    f=(time.time()-o["created"])/(max(o["eta"],1)*60)
    s="cancelled" if o["cancelled"] else "placed" if f<.1 else "preparing" if f<.6 else "out_for_delivery" if f<1 else "delivered"
    return dict(order_id=o["id"],status=s,total=o["total"],eta_minutes=o["eta"])
def cancel(uid,order_id):
    if track(uid,order_id)["status"]!="placed": raise Err("Too late to cancel")
    with db() as c: c.execute("update o set cancelled=1 where id=? and uid=?",(order_id,uid))
    return track(uid,order_id)
