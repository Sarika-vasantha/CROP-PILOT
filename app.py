import os, sqlite3
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, g
from werkzeug.security import generate_password_hash, check_password_hash

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE, "agrigrain.db")
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-this-secret-key-before-deployment")

def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db

@app.teardown_appcontext
def close_db(exc):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()

def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS users(
      id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
      email TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,
      role TEXT NOT NULL CHECK(role IN ('farmer','buyer','dealer')),
      phone TEXT, location TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS farms(
      id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL UNIQUE,
      acres REAL, soil TEXT, water TEXT, season TEXT,
      FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS listings(
      id INTEGER PRIMARY KEY AUTOINCREMENT, farmer_id INTEGER NOT NULL,
      crop TEXT NOT NULL, quantity REAL NOT NULL, unit TEXT DEFAULT 'quintals',
      price REAL NOT NULL, quality TEXT, location TEXT, available_date TEXT,
      status TEXT DEFAULT 'active', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
      FOREIGN KEY(farmer_id) REFERENCES users(id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS inquiries(
      id INTEGER PRIMARY KEY AUTOINCREMENT, listing_id INTEGER NOT NULL,
      buyer_id INTEGER NOT NULL, message TEXT NOT NULL,
      status TEXT DEFAULT 'new', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
      FOREIGN KEY(listing_id) REFERENCES listings(id) ON DELETE CASCADE,
      FOREIGN KEY(buyer_id) REFERENCES users(id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS facilities(
      id INTEGER PRIMARY KEY AUTOINCREMENT, owner_id INTEGER NOT NULL,
      name TEXT NOT NULL, facility_type TEXT NOT NULL, crops TEXT,
      capacity TEXT, location TEXT, price_info TEXT, contact_info TEXT,
      FOREIGN KEY(owner_id) REFERENCES users(id) ON DELETE CASCADE
    );
    """)
    conn.commit()
    conn.close()

def login_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            flash("Please log in to continue.", "warning")
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapped

def role_required(*roles):
    def decorator(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            if not session.get("user_id"):
                return redirect(url_for("login"))
            if session.get("role") not in roles:
                flash("That page is not available for your account type.", "warning")
                return redirect(url_for("dashboard"))
            return fn(*args, **kwargs)
        return wrapped
    return decorator

@app.context_processor
def inject_user():
    if session.get("user_id"):
        user = db().execute("SELECT * FROM users WHERE id=?", (session["user_id"],)).fetchone()
    else:
        user = None
    return {"current_user": user}

@app.route("/")
def index():
    if session.get("user_id"):
        return redirect(url_for("dashboard"))
    listings = db().execute("""SELECT l.*, u.name AS farmer_name FROM listings l
      JOIN users u ON u.id=l.farmer_id WHERE l.status='active'
      ORDER BY l.created_at DESC LIMIT 6""").fetchall()
    return render_template("landing.html", listings=listings)

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name","").strip()
        email = request.form.get("email","").strip().lower()
        password = request.form.get("password","")
        role = request.form.get("role","farmer")
        phone = request.form.get("phone","").strip()
        location = request.form.get("location","").strip()
        if not name or not email or len(password) < 8 or role not in ("farmer","buyer","dealer"):
            flash("Enter all required details. Password must be at least 8 characters.", "error")
            return render_template("register.html")
        try:
            cur = db().execute("INSERT INTO users(name,email,password_hash,role,phone,location) VALUES(?,?,?,?,?,?)",
                (name,email,generate_password_hash(password),role,phone,location))
            uid = cur.lastrowid
            if role == "farmer":
                db().execute("INSERT INTO farms(user_id,acres,soil,water,season) VALUES(?,?,?,?,?)",
                             (uid,0,"Not specified","Not specified","Not specified"))
            db().commit()
            session.update(user_id=uid, name=name, role=role)
            flash("Your AgriGrain account is ready.", "success")
            return redirect(url_for("dashboard"))
        except sqlite3.IntegrityError:
            flash("That email is already registered. Please log in.", "error")
    return render_template("register.html")

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        email=request.form.get("email","").strip().lower()
        password=request.form.get("password","")
        user=db().execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session.update(user_id=user["id"], name=user["name"], role=user["role"])
            return redirect(url_for("dashboard"))
        flash("Incorrect email or password.", "error")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("index"))

@app.route("/dashboard")
@login_required
def dashboard():
    role=session["role"]
    if role=="farmer":
        listings=db().execute("SELECT * FROM listings WHERE farmer_id=? ORDER BY created_at DESC",(session["user_id"],)).fetchall()
        inquiries=db().execute("""SELECT i.*,l.crop,l.quantity,u.name buyer_name FROM inquiries i
          JOIN listings l ON i.listing_id=l.id JOIN users u ON i.buyer_id=u.id
          WHERE l.farmer_id=? ORDER BY i.created_at DESC""",(session["user_id"],)).fetchall()
        farm=db().execute("SELECT * FROM farms WHERE user_id=?",(session["user_id"],)).fetchone()
        return render_template("farmer_dashboard.html", listings=listings, inquiries=inquiries, farm=farm)
    if role=="buyer":
        listings=db().execute("""SELECT l.*,u.name farmer_name,u.location farmer_location FROM listings l
          JOIN users u ON u.id=l.farmer_id WHERE l.status='active' ORDER BY l.created_at DESC""").fetchall()
        sent=db().execute("""SELECT i.*,l.crop,u.name farmer_name FROM inquiries i
          JOIN listings l ON i.listing_id=l.id JOIN users u ON l.farmer_id=u.id
          WHERE i.buyer_id=? ORDER BY i.created_at DESC""",(session["user_id"],)).fetchall()
        return render_template("buyer_dashboard.html", listings=listings, sent=sent)
    facilities=db().execute("SELECT * FROM facilities WHERE owner_id=? ORDER BY id DESC",(session["user_id"],)).fetchall()
    return render_template("dealer_dashboard.html", facilities=facilities)

@app.route("/farm-profile", methods=["GET","POST"])
@role_required("farmer")
def farm_profile():
    if request.method=="POST":
        try: acres=max(0,float(request.form.get("acres",0)))
        except ValueError: acres=0
        db().execute("""INSERT INTO farms(user_id,acres,soil,water,season) VALUES(?,?,?,?,?)
          ON CONFLICT(user_id) DO UPDATE SET acres=excluded.acres,soil=excluded.soil,
          water=excluded.water,season=excluded.season""",
          (session["user_id"],acres,request.form.get("soil"),request.form.get("water"),request.form.get("season")))
        db().commit()
        flash("Farm profile saved.", "success")
        return redirect(url_for("farm_profile"))
    farm=db().execute("SELECT * FROM farms WHERE user_id=?",(session["user_id"],)).fetchone()
    return render_template("farm_profile.html", farm=farm)

@app.route("/crop-planner", methods=["GET","POST"])
@role_required("farmer")
def crop_planner():
    results=[]
    if request.method=="POST":
        soil=request.form.get("soil","")
        water=request.form.get("water","")
        season=request.form.get("season","")
        fertility=request.form.get("fertility","")
        # Transparent demo scoring rules; replace with validated local agronomy/ML model.
        crops=[
          {"name":"Maize","water":"Medium","seasons":["Kharif","Rabi"],"soils":["Black soil","Red soil"],"base":70,"note":"Compare local seed variety, rainfall and market access."},
          {"name":"Groundnut","water":"Low–Medium","seasons":["Kharif","Rabi"],"soils":["Red soil","Sandy loam","Black soil"],"base":68,"note":"Check drainage and local disease pressure."},
          {"name":"Paddy","water":"High","seasons":["Kharif","Rabi"],"soils":["Clay","Alluvial soil","Black soil"],"base":65,"note":"Requires reliable water and suitable field conditions."},
          {"name":"Chilli","water":"Medium","seasons":["Kharif","Rabi"],"soils":["Red soil","Black soil"],"base":62,"note":"Price volatility and crop protection costs can be high."},
          {"name":"Millets","water":"Low","seasons":["Kharif","Rabi"],"soils":["Red soil","Sandy loam"],"base":66,"note":"Check local procurement and buyer demand."}
        ]
        for c in crops:
            score=c["base"]
            if soil in c["soils"]: score+=12
            if season in c["seasons"]: score+=6
            if water=="Low" and c["water"]=="High": score-=18
            elif water=="High" and c["water"]=="Low": score-=4
            if fertility=="Low": score-=3
            c["score"]=min(95,max(35,score))
            results.append(c)
        results.sort(key=lambda x:x["score"],reverse=True)
    return render_template("crop_planner.html", results=results)

@app.route("/market")
@login_required
def market():
    # Illustrative values only. Replace with official/local market feed before real use.
    prices=[
      ("Paddy","₹2,300","Illustrative"),("Maize","₹2,150","Illustrative"),
      ("Groundnut","₹5,800","Illustrative"),("Chilli","₹12,000","Illustrative"),
      ("Millets","₹2,600","Illustrative")
    ]
    return render_template("market.html", prices=prices)

@app.route("/listings/new", methods=["GET","POST"])
@role_required("farmer")
def new_listing():
    if request.method=="POST":
        crop=request.form.get("crop","").strip()
        try: qty=float(request.form.get("quantity",0)); price=float(request.form.get("price",0))
        except ValueError: qty=price=0
        if not crop or qty<=0 or price<=0:
            flash("Enter a crop, positive quantity and positive asking price.", "error")
        else:
            db().execute("""INSERT INTO listings(farmer_id,crop,quantity,price,quality,location,available_date)
              VALUES(?,?,?,?,?,?,?)""",(session["user_id"],crop,qty,price,request.form.get("quality",""),
              request.form.get("location",""),request.form.get("available_date","")))
            db().commit()
            flash("Produce listing published.", "success")
            return redirect(url_for("dashboard"))
    return render_template("new_listing.html")

@app.route("/listing/<int:listing_id>")
@login_required
def listing_detail(listing_id):
    listing=db().execute("""SELECT l.*,u.name farmer_name,u.location farmer_location,u.phone farmer_phone
      FROM listings l JOIN users u ON u.id=l.farmer_id WHERE l.id=?""",(listing_id,)).fetchone()
    if not listing: flash("Listing not found.","error"); return redirect(url_for("dashboard"))
    return render_template("listing_detail.html", listing=listing)

@app.route("/listing/<int:listing_id>/inquire", methods=["POST"])
@role_required("buyer","dealer")
def inquire(listing_id):
    listing=db().execute("SELECT * FROM listings WHERE id=? AND status='active'",(listing_id,)).fetchone()
    if not listing: flash("This listing is no longer available.","error"); return redirect(url_for("dashboard"))
    if listing["farmer_id"]==session["user_id"]:
        flash("You cannot send an inquiry to your own listing.","warning")
    else:
        msg=request.form.get("message","").strip()
        if msg:
            db().execute("INSERT INTO inquiries(listing_id,buyer_id,message) VALUES(?,?,?)",
                         (listing_id,session["user_id"],msg))
            db().commit()
            flash("Your inquiry was sent to the farmer.", "success")
    return redirect(url_for("dashboard"))

@app.route("/listing/<int:listing_id>/close", methods=["POST"])
@role_required("farmer")
def close_listing(listing_id):
    db().execute("UPDATE listings SET status='closed' WHERE id=? AND farmer_id=?",(listing_id,session["user_id"]))
    db().commit()
    flash("Listing marked as closed.", "success")
    return redirect(url_for("dashboard"))

@app.route("/facilities/new", methods=["GET","POST"])
@role_required("dealer")
def new_facility():
    if request.method=="POST":
        name=request.form.get("name","").strip()
        if name:
            db().execute("""INSERT INTO facilities(owner_id,name,facility_type,crops,capacity,location,price_info,contact_info)
              VALUES(?,?,?,?,?,?,?,?)""",(session["user_id"],name,request.form.get("facility_type"),
              request.form.get("crops"),request.form.get("capacity"),request.form.get("location"),
              request.form.get("price_info"),request.form.get("contact_info")))
            db().commit()
            flash("Your service/facility has been published.", "success")
            return redirect(url_for("dashboard"))
        flash("Facility name is required.","error")
    return render_template("new_facility.html")

@app.route("/facilities")
@login_required
def facilities():
    rows=db().execute("""SELECT f.*,u.name owner_name FROM facilities f
      JOIN users u ON f.owner_id=u.id ORDER BY f.id DESC""").fetchall()
    return render_template("facilities.html", facilities=rows)

@app.route("/inquiries")
@role_required("farmer")
def inquiries():
    rows=db().execute("""SELECT i.*,l.crop,l.quantity,u.name buyer_name,u.email buyer_email
      FROM inquiries i JOIN listings l ON i.listing_id=l.id JOIN users u ON i.buyer_id=u.id
      WHERE l.farmer_id=? ORDER BY i.created_at DESC""",(session["user_id"],)).fetchall()
    return render_template("inquiries.html", inquiries=rows)

@app.errorhandler(404)
def not_found(e):
    return render_template("404.html"),404

if __name__=="__main__":
    init_db()
    app.run(debug=True, host="127.0.0.1", port=5000)
