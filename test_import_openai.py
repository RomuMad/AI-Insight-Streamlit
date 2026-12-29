import io, json, zipfile
from streamlit.testing.v1 import AppTest
from unittest.mock import patch
from pathlib import Path

def data(i):
    return json.dumps([dict(id=i, title=i, mapping={"a":dict(message=dict(id=i, author={"role":"user"}, create_time=1700000000, content={"parts":["bonjour"]}))})])

buf=io.BytesIO()
with zipfile.ZipFile(buf,"w") as z:
    z.writestr("a/conversations.json", data("alpha"))
    z.writestr("conversations-000.json", data("beta"))
    z.writestr("a/conversations-001.json", data("beta"))
    z.writestr("other.json","invalid")
with patch.object(Path,"rglob",return_value=[]):
    at=AppTest.from_file("app.py",default_timeout=30).run()
    at.file_uploader[0].upload("export.zip",buf.getvalue()).run()
    at.button(key="importer_export").click().run()
    print([x.value for x in at.error], [x.value for x in at.exception])
    assert len(at.session_state["import_actif"][0])==2
    at.multiselect(key="choix_conversations").set_value(["alpha"]).run()
    print([x.value for x in at.exception],at.session_state["choix_conversations"])
    assert not at.exception
