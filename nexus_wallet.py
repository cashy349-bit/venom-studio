"""Additive credit business features. No recurring charges or cash payouts."""
import datetime as dt, secrets, time
from aurora_wallet import AuroraWallet, IST

class NexusWallet(AuroraWallet):
    def __init__(self,path,welcome=10):
        super().__init__(path,welcome)
        with self.tx() as c:
            c.executescript('''
            CREATE TABLE IF NOT EXISTS nexus_plans(name TEXT PRIMARY KEY,stars INTEGER,credits INTEGER);
            CREATE TABLE IF NOT EXISTS nexus_pass_invoice(payload TEXT PRIMARY KEY,name TEXT);
            CREATE TABLE IF NOT EXISTS nexus_passes(charge TEXT PRIMARY KEY,uid INTEGER,name TEXT,expires INTEGER);
            CREATE TABLE IF NOT EXISTS nexus_gifts(id INTEGER PRIMARY KEY,sender INTEGER,recipient INTEGER,amount INTEGER,day TEXT);
            ''')
    def plans(self):
        with self.tx() as c: return c.execute('SELECT name,stars,credits FROM nexus_plans ORDER BY stars').fetchall()
    def setplan(self,name,stars,credits):
        if name not in ('Pro','Developer') or not 1<=stars<=10000 or not 1<=credits<=1000000: raise ValueError('Use /setplan Pro STARS CREDITS or Developer STARS CREDITS.')
        with self.tx() as c: c.execute('INSERT OR REPLACE INTO nexus_plans VALUES(?,?,?)',(name,stars,credits))
    def pass_invoice(self,u,name):
        p='v8pass_'+secrets.token_urlsafe(24)
        with self.tx() as c:
            self.ensure(c,u)
            r=c.execute('SELECT stars,credits FROM nexus_plans WHERE name=?',(name,)).fetchone()
            if not r: raise ValueError('Membership pass not configured.')
            c.execute('INSERT INTO invoices(payload,uid,stars,credits,ts) VALUES(?,?,?,?,?)',(p,u,*r,int(time.time())))
            c.execute('INSERT INTO nexus_pass_invoice VALUES(?,?)',(p,name))
            return p,*r
    def paid(self,u,p,s,currency,charge):
        if currency!='XTR' or not charge: raise ValueError('Invalid payment.')
        with self.tx() as c:
            row=c.execute('SELECT uid,stars,credits,state,charge FROM invoices WHERE payload=?',(p,)).fetchone()
            if not row or row[:2]!=(u,s): raise ValueError('Payment does not match invoice.')
            if row[4]==charge: return 0
            if row[3]!='checkout': raise ValueError('Unexpected payment state.')
            c.execute("UPDATE invoices SET state='paid',charge=? WHERE payload=?",(charge,p))
            self.change(c,u,row[2],'Stars purchase')
            plan=c.execute('SELECT name FROM nexus_pass_invoice WHERE payload=?',(p,)).fetchone()
            if plan:
                c.execute('INSERT INTO nexus_passes VALUES(?,?,?,?)',(charge,u,plan[0],int(time.time())+30*86400))
            return row[2]
    def membership(self,u):
        with self.tx() as c:
            r=c.execute("SELECT p.name,p.expires FROM nexus_passes p JOIN invoices i ON i.charge=p.charge WHERE p.uid=? AND p.expires>? AND i.state='paid' ORDER BY CASE p.name WHEN 'Developer' THEN 0 ELSE 1 END,p.expires DESC LIMIT 1",(u,int(time.time()))).fetchone()
        return {'name':r[0],'expires':r[1]} if r else {'name':'Standard','expires':None}
    def gift(self,u,target,n):
        if u==target or not 1<=n<=1000: raise ValueError('Gift 1–1000 permanent credits to a different registered user.')
        with self.tx() as c:
            if not c.execute('SELECT 1 FROM wallets WHERE uid=? AND banned=0',(target,)).fetchone() or not c.execute('SELECT 1 FROM wallets WHERE uid=? AND banned=0',(u,)).fetchone(): raise ValueError('Both accounts must be active.')
            paid=c.execute("SELECT COALESCE(SUM(credits),0) FROM invoices WHERE uid=? AND state='paid'",(u,)).fetchone()[0]
            sent=c.execute('SELECT COALESCE(SUM(amount),0) FROM nexus_gifts WHERE sender=?',(u,)).fetchone()[0]
            today=c.execute('SELECT COALESCE(SUM(amount),0) FROM nexus_gifts WHERE sender=? AND day=?',(u,self.local_day())).fetchone()[0]
            if sent+n>paid or today+n>1000: raise ValueError('Gift amount exceeds purchase-backed or daily gift limit. Daily reward credits cannot be gifted.')
            self.change(c,u,-n,'gift sent'); self.change(c,target,n,'gift received')
            c.execute('INSERT INTO nexus_gifts(sender,recipient,amount,day) VALUES(?,?,?,?)',(u,target,n,self.local_day()))
    def streak(self,u):
        with self.tx() as c: dates={r[0] for r in c.execute('SELECT day FROM checkins WHERE uid=?',(u,))}
        today=dt.datetime.now(IST).date()
        cursor=today if today.isoformat() in dates else today-dt.timedelta(days=1)
        n=0
        while cursor.isoformat() in dates: n+=1; cursor-=dt.timedelta(days=1)
        return n
    def referral_rank(self,u):
        with self.tx() as c:
            data=c.execute('SELECT referrer,COUNT(*) n FROM referrals WHERE credited>0 GROUP BY referrer ORDER BY n DESC,referrer').fetchall()
        return {'mine':next((n for i,n in data if i==u),0),'leaders':[n for _,n in data[:10]]}
