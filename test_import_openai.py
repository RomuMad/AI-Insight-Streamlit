"""Test ZIP fictif et vérification des quatre vues statistiques."""
import io
import json
import zipfile
from pathlib import Path
from streamlit.testing.v1 import AppTest


def exemple(titre):
    mapping = {}
    for role in ["user", "assistant"]:
        mapping[role] = {"message": {
            "author": {"role": role},
            "create_time": 1700000000,
            "content": {"parts": ["Exemple de test"]},
        }}
    return json.dumps([{"id": titre, "title": titre, "mapping": mapping}])


archive = io.BytesIO()
with zipfile.ZipFile(archive, "w") as fichier:
    fichier.writestr("a/conversations.json", exemple("Python"))
    fichier.writestr("conversations-000.json", exemple("Cuisine"))
    fichier.writestr("conversations-001.json", exemple("Cuisine"))
    fichier.writestr("other.json", "ignoré")

app = AppTest.from_file(str(Path(__file__).with_name("app.py")), default_timeout=30).run()
app.file_uploader[0].upload("export.zip", archive.getvalue()).run()
assert not app.exception and not app.error
assert len(app.multiselect[0].options) == 2
for i in range(4):
    app.button(key=f"nav_{i}").click().run()
    assert not app.exception
    assert len(app.get("plotly_chart")) >= 2
app.button(key="effacer").click().run()
assert not app.exception and not app.get("plotly_chart")
