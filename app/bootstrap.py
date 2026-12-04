import argparse,getpass
from sqlalchemy import select
from app.db import SyncSession
from app.models import User,Role
from app.security import passwords
if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('username'); p.add_argument('email'); a=p.parse_args(); pw=getpass.getpass('Admin password: ')
    if len(pw)<10: raise SystemExit('Minimum 10 characters')
    with SyncSession.begin() as s:
        role=s.scalar(select(Role).where(Role.role_name=='admin'))
        if not role: raise SystemExit('Run migrations first')
        s.add(User(username=a.username,email=a.email,password_hash=passwords.hash(pw),role_id=role.id))
