"""SQLite wallet. Transactions are atomic; Telegram charge IDs are unique."""
import sqlite3, time, secrets, datetime
from contextlib import contextmanager

PACKS = {'starter':(25,100),'basic':(100,500),'pro':(200,1200),'premium':(500,3500),'ultimate':(1000,8000),'elite':(2000,20000)}

class Wallet:
    def __init__(self,path,welcome=10):
        self.path=path; self.welcome=max(0,welcome)
        with self.tx() as c:
            c.executescript('''CREATE TABLE IF NOT EXISTS wallets(uid INTEGER PRIMARY KEY, balance INTEGER NOT NULL DEFAULT 0, banned INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS ledger(id INTEGER PRIMARY KEY,uid INTEGER,delta INTEGER,reason TEXT,ts INTEGER);
            CREATE TABLE IF NOT EXISTS invoices(payload TEXT PRIMARY KEY,uid INTEGER,stars INTEGER,credits INTEGER,ts INTEGER,charge TEXT UNIQUE,state TEXT DEFAULT 'new');
            CREATE TABLE IF NOT EXISTS holds(id TEXT PRIMARY KEY,uid INTEGER,credits INTEGER,micro INTEGER,day TEXT,state TEXT);
            CREATE TABLE IF NOT EXISTS promos(code TEXT PRIMARY KEY,credits INTEGER,left INTEGER);
            CREATE TABLE IF NOT EXISTS redeemed(code TEXT,uid INTEGER,PRIMARY KEY(code,uid));
            CREATE TABLE IF NOT EXISTS checkins(uid INTEGER,day TEXT,PRIMARY KEY(uid,day));
            CREATE TABLE IF NOT EXISTS tickets(id INTEGER PRIMARY KEY,uid INTEGER,body TEXT,ts INTEGER);
            CREATE TABLE IF NOT EXISTS creditpacks(name TEXT PRIMARY KEY,stars INTEGER,credits INTEGER);
            CREATE TABLE IF NOT EXISTS referrals(uid INTEGER PRIMARY KEY,referrer INTEGER,credited INTEGER DEFAULT 0);''')
            c.executemany('INSERT OR IGNORE INTO creditpacks VALUES(?,?,?)',[(k,*v) for k,v in PACKS.items()])
    @contextmanager
    def tx(self):
        c=sqlite3.connect(self.path,timeout=10)
        try:
            c.execute('BEGIN IMMEDIATE'); yield c; c.commit()
        except BaseException:
            c.rollback(); raise
        finally: c.close()
    @staticmethod
    def day(): return datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    def ensure(self,c,u):
        if c.execute('INSERT OR IGNORE INTO wallets(uid,balance) VALUES(?,?)',(u,self.welcome)).rowcount:
            if self.welcome: c.execute('INSERT INTO ledger(uid,delta,reason,ts) VALUES(?,?,?,?)',(u,self.welcome,'welcome',int(time.time())))
    def change(self,c,u,n,reason,negative=False):
        self.ensure(c,u)
        if n<0 and not negative and c.execute('SELECT balance FROM wallets WHERE uid=?',(u,)).fetchone()[0]+n<0: raise ValueError('Insufficient credits. Open /buy.')
        c.execute('UPDATE wallets SET balance=balance+? WHERE uid=?',(n,u)); c.execute('INSERT INTO ledger(uid,delta,reason,ts) VALUES(?,?,?,?)',(u,n,reason,int(time.time())))
    def balance(self,u):
        with self.tx() as c:
            self.ensure(c,u); return c.execute('SELECT balance FROM wallets WHERE uid=?',(u,)).fetchone()[0]
    def banned(self,u):
        with self.tx() as c:
            row=c.execute('SELECT banned FROM wallets WHERE uid=?',(u,)).fetchone(); return bool(row and row[0])
    def ban(self,u,yes):
        with self.tx() as c: self.ensure(c,u); c.execute('UPDATE wallets SET banned=? WHERE uid=?',(int(yes),u))
    def adjust(self,u,n):
        with self.tx() as c: self.change(c,u,n,'owner adjustment')
    def packs(self):
        with self.tx() as c: return {k:(s,n) for k,s,n in c.execute('SELECT * FROM creditpacks ORDER BY stars')}
    def setpack(self,k,s,n):
        if k not in PACKS or not 1<=s<=100000 or not 1<=n<=1000000: raise ValueError('Invalid package.')
        with self.tx() as c: c.execute('UPDATE creditpacks SET stars=?,credits=? WHERE name=?',(s,n,k))
    def invoice(self,u,k):
        payload='v6_'+secrets.token_urlsafe(24)
        with self.tx() as c:
            self.ensure(c,u); row=c.execute('SELECT stars,credits FROM creditpacks WHERE name=?',(k,)).fetchone()
            if not row: raise ValueError('Unknown package.')
            c.execute('INSERT INTO invoices(payload,uid,stars,credits,ts) VALUES(?,?,?,?,?)',(payload,u,*row,int(time.time())))
        return payload,*row
    def checkout(self,u,p,s,currency):
        with self.tx() as c:
            row=c.execute('SELECT uid,stars,state,ts FROM invoices WHERE payload=?',(p,)).fetchone()
            if currency!='XTR' or not row or row[:3]!=(u,s,'new') or time.time()-row[3]>86400: return False
            if c.execute('SELECT banned FROM wallets WHERE uid=?',(u,)).fetchone()[0]: return False
            c.execute("UPDATE invoices SET state='checkout' WHERE payload=?",(p,)); return True
    def paid(self,u,p,s,currency,charge):
        if currency!='XTR' or not charge: raise ValueError('Invalid payment.')
        with self.tx() as c:
            row=c.execute('SELECT uid,stars,credits,state,charge FROM invoices WHERE payload=?',(p,)).fetchone()
            if not row or row[:2]!=(u,s): raise ValueError('Payment does not match an invoice; contact support.')
            if row[4]==charge: return 0
            if row[3]!='checkout': raise ValueError('Unexpected payment state; contact support.')
            c.execute("UPDATE invoices SET state='paid',charge=? WHERE payload=?",(charge,p)); self.change(c,u,row[2],'Stars purchase'); return row[2]
    def begin_refund(self,charge):
        with self.tx() as c:
            r=c.execute("SELECT uid,credits FROM invoices WHERE charge=? AND state='paid'",(charge,)).fetchone()
            if not r: raise ValueError('Payment not eligible for refund.')
            self.change(c,r[0],-r[1],'refund hold'); c.execute("UPDATE invoices SET state='refund_pending' WHERE charge=?",(charge,)); return r[0]
    def finish_refund(self,charge):
        with self.tx() as c:
            r=c.execute('SELECT uid,credits,state FROM invoices WHERE charge=?',(charge,)).fetchone()
            if not r: raise ValueError('Unknown charge.')
            if r[2]=='refunded': return
            if r[2]=='paid': self.change(c,r[0],-r[1],'external refund',negative=True)
            elif r[2]!='refund_pending': raise ValueError('Invalid refund state.')
            c.execute("UPDATE invoices SET state='refunded' WHERE charge=?",(charge,))
    def reserve(self,u,credits,micro,cap):
        key=secrets.token_hex(16); day=self.day()
        with self.tx() as c:
            spent=c.execute("SELECT COALESCE(SUM(micro),0) FROM holds WHERE day=? AND state!='released'",(day,)).fetchone()[0]
            if spent+micro>cap: raise ValueError('Daily API spending limit reached.')
            self.ensure(c,u)
            if c.execute('SELECT banned FROM wallets WHERE uid=?',(u,)).fetchone()[0]: raise ValueError('Account blocked.')
            self.change(c,u,-credits,'AI reservation'); c.execute('INSERT INTO holds VALUES(?,?,?,?,?,?)',(key,u,credits,micro,day,'held'))
        return key
    def settle(self,key,success,keep_cost=True):
        with self.tx() as c:
            r=c.execute('SELECT uid,credits,state FROM holds WHERE id=?',(key,)).fetchone()
            if not r or r[2]!='held': return
            if not success: self.change(c,r[0],r[1],'failed request refund')
            c.execute('UPDATE holds SET state=?,micro=CASE WHEN ? THEN micro ELSE 0 END WHERE id=?',('done' if success else 'failed',int(keep_cost),key))
    def recover(self):
        # Only run when no other bot process is using this database.
        with self.tx() as c:
            for key,u,n in c.execute("SELECT id,uid,credits FROM holds WHERE state='held'").fetchall():
                self.change(c,u,n,'interrupted request refund'); c.execute("UPDATE holds SET state='failed' WHERE id=?",(key,))
    def history(self,u):
        with self.tx() as c: return c.execute('SELECT delta,reason,ts FROM ledger WHERE uid=? ORDER BY id DESC LIMIT 20',(u,)).fetchall()
    def promo(self,k,n,uses):
        if not 1<=n<=100000 or not 1<=uses<=100000 or not k.isalnum() or len(k)>32: raise ValueError('Invalid promo.')
        with self.tx() as c: c.execute('INSERT INTO promos VALUES(?,?,?)',(k.upper(),n,uses))
    def redeem(self,u,k):
        k=k.upper()
        with self.tx() as c:
            r=c.execute('SELECT credits,left FROM promos WHERE code=?',(k,)).fetchone()
            if not r or r[1]<1 or c.execute('SELECT 1 FROM redeemed WHERE code=? AND uid=?',(k,u)).fetchone(): raise ValueError('Invalid or used promo.')
            c.execute('INSERT INTO redeemed VALUES(?,?)',(k,u)); c.execute('UPDATE promos SET left=left-1 WHERE code=?',(k,)); self.change(c,u,r[0],'promo'); return r[0]
    def daily(self,u,n):
        if n<=0: raise ValueError('Daily rewards disabled.')
        with self.tx() as c:
            if not c.execute('INSERT OR IGNORE INTO checkins VALUES(?,?)',(u,self.day())).rowcount: raise ValueError('Already claimed today (UTC).')
            self.change(c,u,n,'daily reward'); return n
    def ticket(self,u,t):
        with self.tx() as c: return c.execute('INSERT INTO tickets(uid,body,ts) VALUES(?,?,?)',(u,t[:2000],int(time.time()))).lastrowid
    def refer(self,u,ref):
        if u==ref or ref<=0: raise ValueError('Invalid referral.')
        with self.tx() as c:
            if not c.execute('SELECT uid FROM wallets WHERE uid=? AND banned=0',(ref,)).fetchone(): raise ValueError('Unknown referrer.')
            if c.execute("SELECT 1 FROM invoices WHERE uid=? AND state IN ('paid','refund_pending','refunded')",(u,)).fetchone(): raise ValueError('Referral must be recorded before first purchase.')
            self.ensure(c,u)
            if not c.execute('INSERT OR IGNORE INTO referrals(uid,referrer) VALUES(?,?)',(u,ref)).rowcount: raise ValueError('Referral already recorded.')
    def pending_refs(self):
        with self.tx() as c: return c.execute("SELECT uid,referrer FROM referrals WHERE credited=0 AND EXISTS(SELECT 1 FROM invoices WHERE invoices.uid=referrals.uid AND state='paid') LIMIT 40").fetchall()
    def reward_ref(self,u,n):
        if not 1<=n<=10000: raise ValueError('Invalid reward.')
        with self.tx() as c:
            r=c.execute('SELECT referrer,credited FROM referrals WHERE uid=?',(u,)).fetchone()
            if not r or r[1] or not c.execute("SELECT 1 FROM invoices WHERE uid=? AND state='paid'",(u,)).fetchone(): raise ValueError('Referral not eligible.')
            self.change(c,r[0],n,'reviewed referral bonus'); c.execute('UPDATE referrals SET credited=? WHERE uid=?',(n,u)); return r[0]
    def summary(self):
        with self.tx() as c:
            a=c.execute('SELECT COUNT(*),COALESCE(SUM(balance),0) FROM wallets').fetchone(); b=c.execute("SELECT COALESCE(SUM(stars),0),COUNT(*) FROM invoices WHERE state='paid'").fetchone(); d=c.execute('SELECT COALESCE(SUM(micro),0) FROM holds WHERE day=?',(self.day(),)).fetchone()[0]; pending=c.execute("SELECT COUNT(*) FROM invoices WHERE state='refund_pending'").fetchone()[0]
            return (*a,*b,d,pending)
