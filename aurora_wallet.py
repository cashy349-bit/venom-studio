"""Additive V7 migration: daily credits expire at midnight IST, paid credits never expire."""
import datetime as dt, time, secrets
from wallet import Wallet
IST=dt.timezone(dt.timedelta(hours=5,minutes=30))
class AuroraWallet(Wallet):
    def __init__(self,path,welcome=10):
        super().__init__(path,welcome)
        with self.tx() as c:
            c.execute('CREATE TABLE IF NOT EXISTS daily_pool(uid INTEGER PRIMARY KEY, day TEXT, remaining INTEGER)')
            c.execute('CREATE TABLE IF NOT EXISTS daily_hold(id TEXT PRIMARY KEY,day TEXT,amount INTEGER)')
    @staticmethod
    def local_day(): return dt.datetime.now(IST).date().isoformat()
    def pool(self,c,u):
        r=c.execute('SELECT day,remaining FROM daily_pool WHERE uid=?',(u,)).fetchone()
        if r and r[0]!=self.local_day():
            if r[1]: c.execute('INSERT INTO ledger(uid,delta,reason,ts) VALUES(?,?,?,?)',(u,-r[1],'daily credits expired',int(time.time())))
            c.execute('DELETE FROM daily_pool WHERE uid=?',(u,)); return 0
        return r[1] if r else 0
    def breakdown(self,u):
        with self.tx() as c:
            self.ensure(c,u); bonus=self.pool(c,u); permanent=c.execute('SELECT balance FROM wallets WHERE uid=?',(u,)).fetchone()[0]
            return {'permanent':permanent,'daily':bonus,'claimed':bool(c.execute('SELECT 1 FROM checkins WHERE uid=? AND day=?',(u,self.local_day())).fetchone()),'day':self.local_day()}
    def balance(self,u):
        r=self.breakdown(u); return r['permanent']+r['daily']
    def daily(self,u,n=67):
        with self.tx() as c:
            self.ensure(c,u); self.pool(c,u); day=self.local_day()
            if c.execute('SELECT banned FROM wallets WHERE uid=?',(u,)).fetchone()[0]: raise ValueError('Account blocked.')
            if not c.execute('INSERT OR IGNORE INTO checkins VALUES(?,?)',(u,day)).rowcount: raise ValueError('Already checked in. Next reward at 00:00 IST.')
            c.execute('INSERT OR REPLACE INTO daily_pool VALUES(?,?,?)',(u,day,n)); c.execute('INSERT INTO ledger(uid,delta,reason,ts) VALUES(?,?,?,?)',(u,n,'daily reward (expires midnight IST)',int(time.time())))
            return n
    def reserve(self,u,credits,micro,cap):
        key=secrets.token_hex(16); day=self.day()
        with self.tx() as c:
            spent=c.execute("SELECT COALESCE(SUM(micro),0) FROM holds WHERE day=? AND state!='released'",(day,)).fetchone()[0]
            if spent+micro>cap: raise ValueError('Daily API spending limit reached.')
            self.ensure(c,u)
            if c.execute('SELECT banned FROM wallets WHERE uid=?',(u,)).fetchone()[0]: raise ValueError('Account blocked.')
            daily=min(credits,self.pool(c,u)); regular=credits-daily
            self.change(c,u,-regular,'AI reservation')
            if daily:
                c.execute('UPDATE daily_pool SET remaining=remaining-? WHERE uid=?',(daily,u)); c.execute('INSERT INTO ledger(uid,delta,reason,ts) VALUES(?,?,?,?)',(u,-daily,'daily AI reservation',int(time.time())))
                c.execute('INSERT INTO daily_hold VALUES(?,?,?)',(key,self.local_day(),daily))
            c.execute('INSERT INTO holds VALUES(?,?,?,?,?,?)',(key,u,regular,micro,day,'held'))
        return key
    def _refund(self,c,key,u,n,reason):
        self.change(c,u,n,reason); r=c.execute('SELECT day,amount FROM daily_hold WHERE id=?',(key,)).fetchone()
        if r and r[0]==self.local_day():
            self.pool(c,u); c.execute('INSERT INTO daily_pool VALUES(?,?,?) ON CONFLICT(uid) DO UPDATE SET remaining=remaining+excluded.remaining',(u,r[0],r[1])); c.execute('INSERT INTO ledger(uid,delta,reason,ts) VALUES(?,?,?,?)',(u,r[1],reason+' daily',int(time.time())))
    def settle(self,key,success,keep_cost=True):
        with self.tx() as c:
            r=c.execute('SELECT uid,credits,state FROM holds WHERE id=?',(key,)).fetchone()
            if not r or r[2]!='held': return
            if not success: self._refund(c,key,r[0],r[1],'failed request refund')
            c.execute('UPDATE holds SET state=?,micro=CASE WHEN ? THEN micro ELSE 0 END WHERE id=?',('done' if success else 'failed',int(keep_cost),key)); c.execute('DELETE FROM daily_hold WHERE id=?',(key,))
    def recover(self):
        with self.tx() as c:
            for key,u,n in c.execute("SELECT id,uid,credits FROM holds WHERE state='held'").fetchall():
                self._refund(c,key,u,n,'interrupted request refund'); c.execute("UPDATE holds SET state='failed' WHERE id=?",(key,)); c.execute('DELETE FROM daily_hold WHERE id=?',(key,))
    def join_referral(self,u,ref):
        if u==ref or ref<=0: raise ValueError('Invalid referral.')
        with self.tx() as c:
            if not c.execute('SELECT 1 FROM wallets WHERE uid=? AND banned=0',(ref,)).fetchone(): raise ValueError('Unknown referrer.')
            if c.execute('SELECT 1 FROM wallets WHERE uid=?',(u,)).fetchone() or c.execute('SELECT 1 FROM referrals WHERE uid=?',(u,)).fetchone(): raise ValueError('Referral applies only on first registration.')
            self.ensure(c,u); c.execute('INSERT INTO referrals(uid,referrer,credited) VALUES(?,?,1)',(u,ref)); self.change(c,u,20,'referral welcome'); self.change(c,ref,20,'referral reward')
        return 20
