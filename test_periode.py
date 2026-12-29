import json
from datetime import date, datetime
from streamlit.testing.v1 import AppTest
def conv(i,t):
    return dict(id=i,title=i,mapping={"a":dict(message=dict(id=i,author={"role":"user"},create_time=datetime.fromisoformat(t).timestamp(),content={"parts":["bonjour"]}))})
data=[conv("avant","2026-03-27T23:59:00+01:00"),conv("debut","2026-03-28T00:00:00+01:00"),conv("fin","2026-03-29T23:59:59+02:00"),conv("apres","2026-03-30T00:00:00+02:00")]
at=AppTest.from_file(str(__import__("pathlib").Path.cwd() / "app.py"),default_timeout=30).run()
at.file_uploader[0].upload("conversations.json",json.dumps(data).encode()).run()
assert not at.exception
at.date_input[0].set_value(date(2026,3,29)).run()
assert len(at.multiselect[0].options)==2
next(b for b in at.button if b.label=="Mes conversations").click().run()
def count(n):
    assert not at.exception
    opts=next(b for b in at.selectbox if b.key.startswith("fil_")).options
    assert len(opts)==n,opts
count(4)
at.date_input[0].set_value(date(2026,3,28)).run()
count(3)
at.date_input[1].set_value(date(2026,3,29)).run()
count(2)
at.date_input[0].set_value(date(2026,3,29)).run()
count(1)
at.date_input[0].set_value(date(2026,3,30)).run()
assert at.warning
next(b for b in at.button if b.label.startswith("Effacer la recherche")).click().run()
count(4)
at.date_input[1].set_value(date(2026,3,28)).run()
count(2)
print("OK")
