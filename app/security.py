from datetime import datetime, timedelta, timezone
import jwt
from pwdlib import PasswordHash
from app.config import settings
passwords=PasswordHash.recommended()
def token(uid):
    return jwt.encode({'sub':str(uid),'exp':datetime.now(timezone.utc)+timedelta(minutes=60),'iat':datetime.now(timezone.utc)},settings.jwt_secret,algorithm='HS256')
def decode(value):
    return int(jwt.decode(value,settings.jwt_secret,algorithms=['HS256'],options={'require':['exp','sub']})['sub'])
