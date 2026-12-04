import logging
from pathlib import Path
from celery import Celery
from sqlalchemy import select, delete
from app.config import settings
from app.db import SyncSession
from app.models import Document, Chunk
from app.rag import chunks, embeddings
celery=Celery('rag',broker=settings.broker_url)
celery.conf.update(task_acks_late=True,task_reject_on_worker_lost=True,worker_prefetch_multiplier=1,task_ignore_result=True)
@celery.task(bind=True,max_retries=3)
def ingest(self, doc_id):
    try:
        with SyncSession.begin() as s:
            doc=s.scalar(select(Document).where(Document.id==doc_id).with_for_update())
            if not doc or doc.status=='completed': return
            doc.status='processing'; doc.error_message=None
            items=chunks(Path(settings.storage_dir)/doc.storage_key)
            if not items: raise ValueError('No extractable text')
            model=embeddings(); vectors=[]
            for start in range(0,len(items),32):
                vectors.extend(model.embed_documents([x[0] for x in items[start:start+32]]))
            if len(vectors)!=len(items) or any(len(v)!=3072 for v in vectors): raise ValueError('Embedding dimension mismatch')
            s.execute(delete(Chunk).where(Chunk.document_id==doc_id))
            s.add_all([Chunk(document_id=doc_id,chunk_index=i,chunk_text=t,meta_data=m,embed_data=v) for i,((t,m),v) in enumerate(zip(items,vectors))])
            doc.status='completed'
    except Exception as exc:
        logging.exception('Ingestion failed for document %s',doc_id)
        with SyncSession.begin() as s:
            doc=s.get(Document,doc_id)
            if doc and doc.status!='completed':
                doc.status='failed' if self.request.retries>=self.max_retries else 'pending'; doc.error_message='Ingestion failed; inspect worker logs.'
        if self.request.retries<self.max_retries: raise self.retry(exc=exc,countdown=30*2**self.request.retries)
        raise
