"""Telegram Stars commerce integration. No payment is credited from user text."""
import os, datetime
from telebot import types

class Commerce:
    def __init__(self,w,owner,send): self.w=w; self.owner=owner; self.send=send
    def action(self,b,u,a):
        w=self.w; send=self.send
        if a=='wallet':
            send(u,'🪙 Wallet\nBalance: '+('Unlimited internal credits' if u==self.owner else str(w.balance(u)))+'\nClaim 67 daily credits with /daily; unused daily rewards expire at 00:00 IST. Purchased credits never expire. AI chat 2 credits; coding 5; project 40. File output +10. Model token estimated surcharge: 1 credit per $0.001, rounded up. Research 12 credits + reserved search/model costs. Compare multiplies base by model count. Failed generation returns reserved credits.',[[('⭐ Buy credits','buy'),('📜 Transactions','transactions')],[('🎁 Daily reward','daily'),('👥 Referrals','referral')],[('🏠 Home','home')]]); return True
        if a=='referral':
            w.balance(u); name=b.get_me().username; send(u,f'Invite link: https://t.me/{name}?start=ref_{u}\nNew users and their inviter receive 20 credits each once, on first registration.'); return True
        if a=='buy':
            send(u,'⭐ Credit store\nOne-time purchases. No automatic renewal. /plans shows membership passes. Credits are for this bot only; not cash; optional in-bot gifts have limits.',[[(f'{n:,} credits · ⭐ {s}', 'buy:'+k)] for k,(s,n) in w.packs().items()]); return True
        if a.startswith('buy:'):
            p,s,n=w.invoice(u,a[4:]); b.send_invoice(chat_id=u,title='VENOM AI credits',description=f'{n:,} AI usage credits. See /terms and /paysupport.',invoice_payload=p,provider_token='',currency='XTR',prices=[types.LabeledPrice('AI credits',s)],start_parameter='venomcredits'); return True
        if a=='transactions':
            send(u,'📜 Latest transactions\n'+'\n'.join(f'{n:+} · {why} · {datetime.datetime.fromtimestamp(t,datetime.timezone.utc):%d %b %H:%M} UTC' for n,why,t in w.history(u)) or 'No transactions'); return True
        if a=='daily': send(u,f'🎁 Received {w.daily(u,67)} daily credits. Unused daily credits expire at 00:00 IST. Purchased credits remain.'); return True
        if a=='revenue' and u==self.owner:
            users,balances,stars,count,cost,pending=w.summary(); send(u,f'📊 Revenue ledger\nWallets: {users}\nOutstanding permanent credits: {balances}\nRecorded paid Stars: {stars}\nPaid purchases: {count}\nToday reserved/estimated API cost: ${cost/1e6:.6f}\nRefunds awaiting reconciliation: {pending}\nNot a Telegram payout or net-profit statement.'); return True
        return False
    def command(self,b,u,cmd,arg):
        w=self.w; send=self.send
        if cmd in ('wallet','buy','transactions','daily','revenue','referral'): return self.action(b,u,cmd)
        if cmd=='prices': send(u,'Chat: 2 credits · Code: 5 · Project: 40 · File output: +10. Compare multiplies base by models. Model routing adds 1 credit per estimated $0.001 (rounded up), including possible fallback. /buy shows Stars prices.'); return True
        if cmd=='terms': send(u,'Credits purchase access to AI features; no cash value or earnings guarantee. Model outputs can be inaccurate and availability varies. Uploaded content may be sent to AI providers. Failed AI jobs return reserved credits; use /paysupport for disputes, refunds or privacy requests. Operator must publish any applicable local terms before public sales.'); return True
        if cmd in ('support','paysupport'):
            if not arg: send(u,'Use /paysupport your issue. Include receipt charge ID if relevant; never send passwords or API keys.'); return True
            i=w.ticket(u,arg); send(u,f'Support ticket #{i} created.'); send(self.owner,f'Ticket #{i} from {u}:\n{arg[:2000]}'); return True
        if cmd=='redeem': send(u,f'Redeemed {w.redeem(u,arg)} credits.'); return True
        if u!=self.owner: return False
        if cmd=='referrals': send(u,'Pending paid referrals (buyer → referrer):\n'+'\n'.join(f'{x} → {y}' for x,y in w.pending_refs())); return True
        if cmd=='rewardref':
            buyer,n=map(int,arg.split()); ref=w.reward_ref(buyer,n); send(u,f'Referrer {ref} received {n} credits.'); return True
        if cmd=='credits':
            uid,n=map(int,arg.split()); w.adjust(uid,n); send(u,f'Balance for {uid}: {w.balance(uid)}'); return True
        if cmd=='pack':
            k,s,n=arg.split(); w.setpack(k,int(s),int(n)); send(u,'Package updated for future invoices.'); return True
        if cmd=='promo':
            k,n,count=arg.split(); w.promo(k,int(n),int(count)); send(u,'Promo created.'); return True
        if cmd in ('ban','unban'): w.ban(int(arg),cmd=='ban'); send(u,'Account status updated.'); return True
        if cmd=='replyticket':
            uid,_,text=arg.partition(' '); send(int(uid),'Support reply:\n'+text); send(u,'Reply sent.'); return True
        if cmd=='refund':
            uid=w.begin_refund(arg)
            try:
                if not b.refund_star_payment(uid,arg): raise RuntimeError('Refund not confirmed')
            except Exception:
                send(u,'Refund not confirmed. Credits remain on hold. Reconcile charge in Telegram before taking further action.'); return True
            w.finish_refund(arg); send(u,'Refund confirmed.'); return True
        if cmd=='confirmrefund':
            # Only after manually verifying Telegram refund receipt.
            w.finish_refund(arg); send(u,'Refund marked reconciled.'); return True
        return False
    def register(self,b,allowed):
        @b.pre_checkout_query_handler(func=lambda q:True)
        def checkout(q):
            try: ok=allowed(q.from_user.id) and self.w.checkout(q.from_user.id,q.invoice_payload,q.total_amount,q.currency)
            except Exception: ok=False
            b.answer_pre_checkout_query(q.id,ok,error_message=None if ok else 'Invoice invalid or expired. Open /buy for a new invoice.')
        @b.message_handler(content_types=['successful_payment'])
        def paid(m):
            p=m.successful_payment; u=m.from_user.id
            try:
                n=self.w.paid(u,p.invoice_payload,p.total_amount,p.currency,p.telegram_payment_charge_id)
                self.send(u,f'⭐ Payment received. {n} new credits delivered. Balance: {self.w.balance(u)}\nReceipt: {p.telegram_payment_charge_id}')
            except Exception:
                self.send(u,'Payment needs manual reconciliation. Contact /paysupport.'); self.send(self.owner,f'Payment reconciliation needed for {u}: {p.telegram_payment_charge_id}')
        @b.message_handler(content_types=['refunded_payment'])
        def refunded(m):
            try: self.w.finish_refund(m.refunded_payment.telegram_payment_charge_id)
            except Exception: self.send(self.owner,'Refund event requires manual reconciliation.')
