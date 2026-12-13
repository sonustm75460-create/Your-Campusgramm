import os, sqlite3
from datetime import datetime, timedelta, timezone
from functools import wraps
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from flask import Flask, request, jsonify, session, send_from_directory

ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRONT=os.path.join(ROOT,'Frontend'); UPLOAD=os.path.join(FRONT,'uploads'); DB=os.path.join(ROOT,'Backend','database.db')
os.makedirs(UPLOAD,exist_ok=True)
app=Flask(__name__,static_folder=FRONT,static_url_path='')
app.secret_key=os.environ.get('CAMPUSGRAMM_SECRET','change-this-secret-before-deployment')
app.config['MAX_CONTENT_LENGTH']=50*1024*1024

def connect():
    c=sqlite3.connect(DB); c.row_factory=sqlite3.Row; c.execute('PRAGMA foreign_keys=ON'); return c
def now(): return datetime.now(timezone.utc).isoformat()
def init_db():
    with connect() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,name TEXT NOT NULL,email TEXT UNIQUE NOT NULL,password_hash TEXT NOT NULL,bio TEXT DEFAULT '',created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS posts(id INTEGER PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,caption TEXT DEFAULT '',media TEXT DEFAULT '',media_type TEXT DEFAULT 'text',created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS likes(user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,post_id INTEGER REFERENCES posts(id) ON DELETE CASCADE,created_at TEXT,PRIMARY KEY(user_id,post_id));
        CREATE TABLE IF NOT EXISTS comments(id INTEGER PRIMARY KEY,user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,post_id INTEGER REFERENCES posts(id) ON DELETE CASCADE,text TEXT NOT NULL,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS stories(id INTEGER PRIMARY KEY,user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,media TEXT NOT NULL,media_type TEXT NOT NULL,created_at TEXT NOT NULL,expires_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY,sender_id INTEGER REFERENCES users(id) ON DELETE CASCADE,receiver_id INTEGER REFERENCES users(id) ON DELETE CASCADE,text TEXT NOT NULL,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS notifications(id INTEGER PRIMARY KEY,user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,actor_id INTEGER REFERENCES users(id) ON DELETE SET NULL,kind TEXT,message TEXT,created_at TEXT,is_read INTEGER DEFAULT 0);
        ''')
init_db()
def require_login(fn):
    @wraps(fn)
    def inner(*a,**kw):
        if not session.get('uid'): return jsonify(success=False,message='Please login first.'),401
        return fn(*a,**kw)
    return inner
def user_dict(uid):
    with connect() as c: r=c.execute('SELECT id,name,email,bio FROM users WHERE id=?',(uid,)).fetchone()
    return dict(r) if r else None
def notify(uid,actor,kind,msg):
    if uid and uid!=actor:
        with connect() as c: c.execute('INSERT INTO notifications(user_id,actor_id,kind,message,created_at) VALUES(?,?,?,?,?)',(uid,actor,kind,msg,now()))
def save_media(f):
    if not f or not f.filename: return '', 'text'
    name=secure_filename(f.filename); ext=name.rsplit('.',1)[-1].lower() if '.' in name else ''
    if ext not in {'jpg','jpeg','png','gif','webp','mp4','webm'}: raise ValueError('Only JPG, PNG, GIF, WEBP, MP4 and WEBM files are allowed.')
    name=f'{datetime.now().strftime("%Y%m%d%H%M%S%f")}_{name}'; f.save(os.path.join(UPLOAD,name))
    return '/uploads/'+name, ('video' if ext in {'mp4','webm'} else 'image')
def post_obj(r,uid):
    with connect() as c:
        liked=c.execute('SELECT 1 FROM likes WHERE user_id=? AND post_id=?',(uid,r['id'])).fetchone()
        likes=c.execute('SELECT COUNT(*) n FROM likes WHERE post_id=?',(r['id'],)).fetchone()['n']
        comments=c.execute('SELECT COUNT(*) n FROM comments WHERE post_id=?',(r['id'],)).fetchone()['n']
    return dict(id=r['id'],user_id=r['user_id'],name=r['name'],caption=r['caption'],media=r['media'],media_type=r['media_type'],created_at=r['created_at'],liked=bool(liked),likes=likes,comments=comments)
@app.get('/')
def home(): return send_from_directory(FRONT,'index.html')
@app.get('/uploads/<path:name>')
def uploads(name): return send_from_directory(UPLOAD,name)
@app.get('/api/me')
def me(): return jsonify(success=True,user=user_dict(session['uid']) if session.get('uid') else None)
@app.post('/api/register')
def register():
    d=request.get_json() or {}; name=(d.get('name') or '').strip(); email=(d.get('email') or '').strip().lower(); pw=d.get('password') or ''
    if not name or not email or len(pw)<8: return jsonify(success=False,message='Enter name, valid email and password of at least 8 characters.'),400
    try:
        with connect() as c: cur=c.execute('INSERT INTO users(name,email,password_hash,created_at) VALUES(?,?,?,?)',(name,email,generate_password_hash(pw),now())); session['uid']=cur.lastrowid
        return jsonify(success=True,message='Account created.',user=user_dict(session['uid']))
    except sqlite3.IntegrityError: return jsonify(success=False,message='Email is already registered.'),409
@app.post('/api/login')
def login():
    d=request.get_json() or {}; email=(d.get('email') or '').strip().lower(); pw=d.get('password') or ''
    with connect() as c: u=c.execute('SELECT * FROM users WHERE email=?',(email,)).fetchone()
    if not u or not check_password_hash(u['password_hash'],pw): return jsonify(success=False,message='Incorrect email or password.'),401
    session.clear(); session['uid']=u['id']; return jsonify(success=True,message='Login successful.',user=user_dict(u['id']))
@app.post('/api/logout')
@require_login
def logout(): session.clear(); return jsonify(success=True)
@app.get('/api/posts')
@require_login
def posts():
    with connect() as c: rows=c.execute('SELECT p.*,u.name FROM posts p JOIN users u ON u.id=p.user_id ORDER BY p.id DESC LIMIT 100').fetchall()
    return jsonify(success=True,posts=[post_obj(r,session['uid']) for r in rows])
@app.post('/api/posts')
@require_login
def create_post():
    try: media,typ=save_media(request.files.get('media'))
    except ValueError as e: return jsonify(success=False,message=str(e)),400
    caption=(request.form.get('caption') or '').strip()
    if not caption and not media: return jsonify(success=False,message='Write a caption or choose a photo/video.'),400
    with connect() as c: cur=c.execute('INSERT INTO posts(user_id,caption,media,media_type,created_at) VALUES(?,?,?,?,?)',(session['uid'],caption,media,typ,now())); pid=cur.lastrowid
    with connect() as c: r=c.execute('SELECT p.*,u.name FROM posts p JOIN users u ON u.id=p.user_id WHERE p.id=?',(pid,)).fetchone()
    return jsonify(success=True,post=post_obj(r,session['uid']))
@app.post('/api/posts/<int:pid>/like')
@require_login
def like(pid):
    uid=session['uid']
    with connect() as c:
        p=c.execute('SELECT user_id FROM posts WHERE id=?',(pid,)).fetchone()
        if not p: return jsonify(success=False,message='Post not found.'),404
        old=c.execute('SELECT 1 FROM likes WHERE user_id=? AND post_id=?',(uid,pid)).fetchone()
        if old: c.execute('DELETE FROM likes WHERE user_id=? AND post_id=?',(uid,pid)); liked=False
        else: c.execute('INSERT INTO likes VALUES(?,?,?)',(uid,pid,now())); liked=True
        count=c.execute('SELECT COUNT(*) n FROM likes WHERE post_id=?',(pid,)).fetchone()['n']
    if liked: notify(p['user_id'],uid,'like','liked your post')
    return jsonify(success=True,liked=liked,likes=count)
@app.get('/api/posts/<int:pid>/comments')
@require_login
def comments(pid):
    with connect() as c: rows=c.execute('SELECT c.*,u.name FROM comments c JOIN users u ON u.id=c.user_id WHERE post_id=? ORDER BY c.id',(pid,)).fetchall()
    return jsonify(success=True,comments=[dict(r) for r in rows])
@app.post('/api/posts/<int:pid>/comments')
@require_login
def add_comment(pid):
    text=(request.get_json() or {}).get('text','').strip()
    if not text: return jsonify(success=False,message='Comment cannot be empty.'),400
    with connect() as c:
        p=c.execute('SELECT user_id FROM posts WHERE id=?',(pid,)).fetchone()
        if not p: return jsonify(success=False,message='Post not found.'),404
        c.execute('INSERT INTO comments(user_id,post_id,text,created_at) VALUES(?,?,?,?)',(session['uid'],pid,text,now()))
    notify(p['user_id'],session['uid'],'comment','commented on your post'); return jsonify(success=True)
@app.get('/api/stories')
@require_login
def stories():
    with connect() as c: rows=c.execute('SELECT s.*,u.name FROM stories s JOIN users u ON u.id=s.user_id WHERE expires_at>? ORDER BY s.id DESC',(now(),)).fetchall()
    return jsonify(success=True,stories=[dict(r) for r in rows])
@app.post('/api/stories')
@require_login
def add_story():
    try: media,typ=save_media(request.files.get('media'))
    except ValueError as e: return jsonify(success=False,message=str(e)),400
    if not media: return jsonify(success=False,message='Choose a photo or video.'),400
    t=datetime.now(timezone.utc)
    with connect() as c: c.execute('INSERT INTO stories(user_id,media,media_type,created_at,expires_at) VALUES(?,?,?,?,?)',(session['uid'],media,typ,t.isoformat(),(t+timedelta(hours=24)).isoformat()))
    return jsonify(success=True,message='Story added for 24 hours.')
@app.get('/api/users')
@require_login
def users():
    with connect() as c: rows=c.execute('SELECT id,name,email FROM users WHERE id!=? ORDER BY name',(session['uid'],)).fetchall()
    return jsonify(success=True,users=[dict(r) for r in rows])
@app.get('/api/messages/<int:other>')
@require_login
def get_messages(other):
    uid=session['uid']
    with connect() as c: rows=c.execute('SELECT * FROM messages WHERE (sender_id=? AND receiver_id=?) OR (sender_id=? AND receiver_id=?) ORDER BY id LIMIT 300',(uid,other,other,uid)).fetchall()
    return jsonify(success=True,messages=[dict(r) for r in rows])
@app.post('/api/messages/<int:other>')
@require_login
def send_message(other):
    text=(request.get_json() or {}).get('text','').strip()
    if not text: return jsonify(success=False,message='Message is empty.'),400
    with connect() as c:
        if not c.execute('SELECT id FROM users WHERE id=?',(other,)).fetchone(): return jsonify(success=False,message='User not found.'),404
        c.execute('INSERT INTO messages(sender_id,receiver_id,text,created_at) VALUES(?,?,?,?)',(session['uid'],other,text,now()))
    notify(other,session['uid'],'message','sent you a message'); return jsonify(success=True)
@app.get('/api/notifications')
@require_login
def notifications():
    with connect() as c:
        rows=c.execute('SELECT n.*,u.name actor_name FROM notifications n LEFT JOIN users u ON u.id=n.actor_id WHERE n.user_id=? ORDER BY n.id DESC LIMIT 100',(session['uid'],)).fetchall()
        c.execute('UPDATE notifications SET is_read=1 WHERE user_id=?',(session['uid'],))
    return jsonify(success=True,notifications=[dict(r) for r in rows])
@app.get('/api/profile')
@require_login
def profile():
    with connect() as c:
        u=c.execute('SELECT id,name,email,bio FROM users WHERE id=?',(session['uid'],)).fetchone(); n=c.execute('SELECT COUNT(*) n FROM posts WHERE user_id=?',(session['uid'],)).fetchone()['n']
    return jsonify(success=True,user=dict(u),posts=n)
@app.post('/api/profile')
@require_login
def edit_profile():
    d=request.get_json() or {}; name=(d.get('name') or '').strip(); bio=(d.get('bio') or '').strip()
    if not name: return jsonify(success=False,message='Name is required.'),400
    with connect() as c: c.execute('UPDATE users SET name=?,bio=? WHERE id=?',(name,bio,session['uid']))
    return jsonify(success=True,user=user_dict(session['uid']))
@app.errorhandler(413)
def too_big(e): return jsonify(success=False,message='Upload is larger than 50 MB.'),413
if if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(
        host="0.0.0.0",
        port=port,
        debug=False
    )