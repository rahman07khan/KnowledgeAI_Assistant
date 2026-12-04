from app.rag import chunks,prompt,FALLBACK
def test_chunks(tmp_path):
    p=tmp_path/'test.txt'; p.write_text('Example document.'); assert chunks(p)==[('Example document.',{'page':1})]
def test_grounding(): assert FALLBACK in prompt('q',[],[],'rag')[0][1]
def test_general(): assert FALLBACK not in prompt('q',[],[],'general')[0][1]
