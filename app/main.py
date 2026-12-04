import logging, uuid, asyncio
from pathlib import Path
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, Form
from fastapi.security import HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from app.db import db
from app.models import *
from app.security import passwords, token, decode
from app.config import settings
from app.rag import embeddings, llm, prompt, FALLBACK, extract_response_text
from app.worker import ingest
logging.basicConfig(level=logging.INFO)
app=FastAPI(title='RAG Application V2',version='2.1.0')
bearer=HTTPBearer()
async def actor(auth=Depends(bearer),s=Depends(db)):
    try: uid=decode(auth.credentials)
    except Exception: raise HTTPException(401,'Invalid or expired token')
    row=(await s.execute(select(User,Role.role_name).join(Role,User.role_id==Role.id).where(User.id==uid))).first()
    if not row: raise HTTPException(401,'Unknown user')
    return row
async def allowed(s,a,dept):
    if not await s.get(Department,dept): raise HTTPException(404,'Department not found')
    if a[1]!='admin' and not await s.get(Membership,(a[0].id,dept)): raise HTTPException(403,'Department access denied')
def privileged(a):
    if a[1] not in ('admin','manager'): raise HTTPException(403,'Upload or management not permitted')
async def commit(s):
    try: await s.commit()
    except IntegrityError: await s.rollback(); raise HTTPException(409,'Duplicate or invalid record')
class Signup(BaseModel):
    username:str=Field(min_length=3,max_length=80)
    email:str=Field(min_length=3,max_length=254)
    password:str=Field(min_length=10,max_length=128)
class Login(BaseModel):
    username:str
    password:str
class DeptIn(BaseModel):
    name:str=Field(min_length=1,max_length=100)
    description:str=''
class MemberIn(BaseModel):
    user_id:int
    dept_id:int
class RoleIn(BaseModel):
    role:str
class PageIn(BaseModel):
    title:str=Field(min_length=1,max_length=150)
    mode:str='rag'
    dept_id:int|None=None
class Question(BaseModel):
    question:str=Field(min_length=1,max_length=8000)
@app.get('/health')
async def health(s=Depends(db)):
    await s.execute(text('SELECT 1')); return {'status':'ok'}
@app.post('/auth/signup',status_code=201)
async def signup(p:Signup,s=Depends(db)):
    role=await s.scalar(select(Role).where(Role.role_name=='employee'))
    if not role: raise HTTPException(503,'Run migrations first')
    u=User(username=p.username,email=p.email.lower(),password_hash=await asyncio.to_thread(passwords.hash,p.password),role_id=role.id)
    s.add(u); await commit(s); return {'id':u.id}
@app.post('/auth/login')
async def login(p:Login,s=Depends(db)):
    u=await s.scalar(select(User).where(User.username==p.username))
    if not u or not await asyncio.to_thread(passwords.verify,p.password,u.password_hash): raise HTTPException(401,'Invalid credentials')
    return {'access_token':token(u.id),'token_type':'bearer'}
@app.get('/auth/me')
async def me(a=Depends(actor)):
    return {'id':a[0].id,'username':a[0].username,'role':a[1]}
@app.get('/users')
async def users(a=Depends(actor),s=Depends(db)):
    if a[1]!='admin': raise HTTPException(403,'Admin only')
    return [dict(id=u.id,username=u.username,email=u.email,role=r) for u,r in (await s.execute(select(User,Role.role_name).join(Role,User.role_id==Role.id))).all()]
@app.put('/users/{uid}/role')
async def role(uid:int,p:RoleIn,a=Depends(actor),s=Depends(db)):
    if a[1]!='admin': raise HTTPException(403,'Admin only')
    u=await s.get(User,uid); r=await s.scalar(select(Role).where(Role.role_name==p.role))
    if not u or not r: raise HTTPException(404,'User or role not found')
    if uid==a[0].id: raise HTTPException(400,'Cannot change own role')
    u.role_id=r.id; await commit(s); return {'ok':True}
@app.get('/departments')
async def departments(a=Depends(actor),s=Depends(db)):
    q=select(Department)
    if a[1]!='admin': q=q.join(Membership,Membership.dept_id==Department.id).where(Membership.user_id==a[0].id)
    return [dict(id=d.id,name=d.name,description=d.description) for d in (await s.scalars(q)).all()]
@app.post('/departments',status_code=201)
async def create_dept(p:DeptIn,a=Depends(actor),s=Depends(db)):
    privileged(a); d=Department(name=p.name,description=p.description,created_by=a[0].id); s.add(d)
    try: await s.flush()
    except IntegrityError: await s.rollback(); raise HTTPException(409,'Department exists')
    s.add(Membership(user_id=a[0].id,dept_id=d.id)); await commit(s); return {'id':d.id}
@app.post('/memberships')
async def member(p:MemberIn,a=Depends(actor),s=Depends(db)):
    if a[1]!='admin': raise HTTPException(403,'Admin only')
    await allowed(s,a,p.dept_id)
    if not await s.get(User,p.user_id): raise HTTPException(404,'User not found')
    if not await s.get(Membership,(p.user_id,p.dept_id)): s.add(Membership(user_id=p.user_id,dept_id=p.dept_id)); await commit(s)
    return {'ok':True}
@app.delete('/memberships/{uid}/{dept}')
async def revoke(uid:int,dept:int,a=Depends(actor),s=Depends(db)):
    if a[1]!='admin': raise HTTPException(403,'Admin only')
    m=await s.get(Membership,(uid,dept))
    if m: await s.delete(m); await commit(s)
    return {'ok':True}
@app.post('/documents/upload',status_code=202)
async def upload(dept_id:int=Form(...),file:UploadFile=File(...),a=Depends(actor),s=Depends(db)):
    privileged(a); await allowed(s,a,dept_id)
    name=Path(file.filename or '').name; ext=Path(name).suffix.lower()
    if ext not in ('.pdf','.txt'): raise HTTPException(400,'PDF or TXT only')
    data=await file.read(settings.max_upload_bytes+1)
    if not data or len(data)>settings.max_upload_bytes: raise HTTPException(413,'Empty or oversized file')
    if ext=='.pdf' and not data.startswith(b'%PDF-'): raise HTTPException(400,'Invalid PDF')
    if ext=='.txt':
        try: data.decode('utf-8')
        except UnicodeError: raise HTTPException(400,'UTF-8 text required')
    key=uuid.uuid4().hex+ext; path=Path(settings.storage_dir)/key
    await asyncio.to_thread(path.parent.mkdir,parents=True,exist_ok=True); await asyncio.to_thread(path.write_bytes,data)
    d=Document(file_name=name,file_format=ext,storage_key=key,uploaded_by=a[0].id,dept_id=dept_id); s.add(d)
    try: await commit(s)
    except Exception: path.unlink(missing_ok=True); raise
    try: await asyncio.to_thread(ingest.delay,d.id)
    except Exception: d.status='failed'; d.error_message='Queue unavailable; retry upload processing.'; await commit(s)
    return {'id':d.id,'status':d.status}
@app.get('/documents')
async def documents(dept_id:int,a=Depends(actor),s=Depends(db)):
    await allowed(s,a,dept_id)
    return [dict(id=d.id,file_name=d.file_name,status=d.status,error_message=d.error_message,created_at=d.created_at,file_format=d.file_format) for d in (await s.scalars(select(Document).where(Document.dept_id==dept_id))).all()]
@app.post('/documents/{doc_id}/retry',status_code=202)
async def retry(doc_id:int,a=Depends(actor),s=Depends(db)):
    privileged(a); d=await s.get(Document,doc_id)
    if not d: raise HTTPException(404,'Document not found')
    await allowed(s,a,d.dept_id)
    if d.status not in ('failed','pending'): raise HTTPException(409,'Not retryable')
    try: await asyncio.to_thread(ingest.delay,d.id)
    except Exception: raise HTTPException(503,'Queue unavailable')
    return {'ok':True}
@app.post('/chats',status_code=201)
async def create_chat(p:PageIn,a=Depends(actor),s=Depends(db)):
    if p.mode not in ('rag','general'): raise HTTPException(400,'Invalid mode')
    if p.mode=='rag':
        if p.dept_id is None: raise HTTPException(400,'Department required')
        await allowed(s,a,p.dept_id)
    page=ChatPage(user_id=a[0].id,title=p.title,mode=p.mode,dept_id=p.dept_id if p.mode=='rag' else None); s.add(page); await commit(s); return {'id':page.id}
@app.get('/chats')
async def chats(a=Depends(actor),s=Depends(db)):
    return [dict(id=p.id,title=p.title,mode=p.mode,dept_id=p.dept_id,created_at=p.created_at) for p in (await s.scalars(select(ChatPage).where(ChatPage.user_id==a[0].id).order_by(ChatPage.id.desc()))).all()]
async def own_page(s,a,pid):
    p=await s.get(ChatPage,pid)
    if not p or p.user_id!=a[0].id: raise HTTPException(404,'Chat not found')
    if p.mode=='rag': await allowed(s,a,p.dept_id)
    return p
@app.get('/chats/{pid}/messages')
async def messages(pid:int,a=Depends(actor),s=Depends(db)):
    await own_page(s,a,pid)
    return [dict(question=m.user_question,response=m.response,sources=m.sources,created_at=m.created_at) for m in (await s.scalars(select(ChatDetail).where(ChatDetail.page_id==pid).order_by(ChatDetail.id))).all()]
@app.post('/chats/{pid}/messages')
async def ask(pid:int,q:Question,a=Depends(actor),s=Depends(db)):
    p=await own_page(s,a,pid)
    recent=(await s.scalars(select(ChatDetail).where(ChatDetail.page_id==pid).order_by(ChatDetail.id.desc()).limit(6))).all()
    history=[(m.user_question,m.response) for m in reversed(recent)]; sources=[]; evidence=[]
    try:
        if p.mode=='rag':
            search=q.question
            if history:
                rewrite=await llm().ainvoke([('system','Rewrite the latest question as a standalone search query. Return only the query.'),('human',str(history)+'\n'+q.question)])
                search=extract_response_text(rewrite)
            vector=await embeddings().aembed_query(search)
            distance=Chunk.embed_data.cosine_distance(vector)
            rows=(await s.execute(select(Chunk,Document.file_name,distance.label('distance')).join(Document,Chunk.document_id==Document.id).where(Document.dept_id==p.dept_id,Document.status=='completed',distance<=1-settings.similarity_threshold).order_by(distance).limit(3))).all()
            for i,(c,name,d) in enumerate(rows,1):
                sources.append({'id':i,'file':name,'page':c.meta_data.get('page'),'score':round(1-float(d),3)}); evidence.append(f'[{i}] {c.chunk_text}')
        if p.mode=='rag' and not evidence: answer=FALLBACK
        else:
            result=await llm().ainvoke(prompt(q.question,history,evidence,p.mode)); answer=extract_response_text(result)
    except Exception:
        logging.exception('Generation failed'); raise HTTPException(503,'AI service unavailable; check model, key and quota')
    s.add(ChatDetail(page_id=pid,user_question=q.question,response=answer,sources=sources)); await commit(s)
    return {'response':answer,'sources':sources}

@app.get('/users/{uid}/memberships')
async def user_memberships(uid:int,a=Depends(actor),s=Depends(db)):
    if a[1]!='admin': raise HTTPException(403,'Admin only')
    if not await s.get(User,uid): raise HTTPException(404,'User not found')
    return list((await s.scalars(select(Membership.dept_id).where(Membership.user_id==uid))).all())

