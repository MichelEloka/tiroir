"""Prépare le petit modèle qui permet de chercher par le sens (dossier « vecteurs »).

Modèle : bekko-embedding-v1-a8m, licence MIT, https://huggingface.co/hotchpotch/bekko-embedding-v1-a8m
Son dictionnaire couvre plus de 100 langues. On n'en garde que l'alphabet latin : le fichier est bien plus léger,
et les vecteurs d'un texte en français restent exactement les mêmes. Seule cette étape demande Internet.

Usage : python scripts/preparer_vecteurs.py [dossier contenant déjà model.onnx et tokenizer.json]
"""

import hashlib
import json
import sqlite3
import sys
import tempfile
import urllib.request
from pathlib import Path

import numpy as np
import onnx
from onnx import TensorProto, helper, numpy_helper

ADRESSE = "https://huggingface.co/hotchpotch/bekko-embedding-v1-a8m/resolve/c721113d59a1d91b447450324f51c4b3332c924a/"
FICHIERS = {
    "model.onnx": ("onnx/model.onnx", "96d8cc6199e96357b21b2fb12f6d7ffd2d4abc7b182fe94b5468fbd6dc819af7"),
    "tokenizer.json": ("tokenizer.json", "8bd47075711f75a143d1b78e01a41cc65c1c591b00d3cfeffc23db07adce1392"),
}
LICENCE = f"""bekko-embedding-v1-a8m, par hotchpotch
{ADRESSE.split('/resolve')[0]}
Dictionnaire réduit à l'alphabet latin par Tiroir. La page du modèle le déclare sous licence MIT, dont voici le texte :

Copyright (c) hotchpotch

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
THE SOFTWARE.
"""
TABLE, ECHELLES = "embeddings.tok_embeddings.weight", "static_small_embeddings.rowwise_scale"
ENTREE = "/embeddings/tok_embeddings/Gather_output_0"
SORTIE = Path(__file__).resolve().parent.parent / "vecteurs"
# latin, ponctuation, monnaies, symboles courants et « ▁ », qui marque les espaces
PLAGES = ((0x20, 0x17F), (0x2010, 0x2060), (0x2070, 0x209F), (0x20A0, 0x20BF), (0x2100, 0x214F), (0x2150, 0x21FF), (0x2200, 0x22FF), (0x2500, 0x25FF))
GARDES = {chr(c) for a, b in PLAGES for c in range(a, b + 1)} | {"\n", "\t", "▁", "œ", "Œ", "ﬁ", "ﬂ"}


def obtenir(dossier: Path) -> None:
    for nom, (chemin, empreinte) in FICHIERS.items():
        f = dossier / nom
        if not f.exists():
            urllib.request.urlretrieve(ADRESSE + chemin, f)
        if hashlib.sha256(f.read_bytes()).hexdigest() != empreinte:
            raise SystemExit(f"{nom} : fichier altéré, préparation annulée.")


def alleger(source: Path, sortie: Path) -> None:
    t = json.loads((source / "tokenizer.json").read_text("utf-8"))["model"]
    speciaux = {"<pad>", "<eos>", "<bos>", "<unk>", *(f"<0x{i:02X}>" for i in range(256))}
    gardes = sorted((i, m) for m, i in t["vocab"].items() if m in speciaux or all(c in GARDES for c in m))
    nouveau = {m: n for n, (_, m) in enumerate(gardes)}
    fusions = [(f"{a} {b}", rang) for rang, (a, b) in enumerate(t["merges"]) if a in nouveau and b in nouveau and a + b in nouveau]
    sortie.mkdir(exist_ok=True)

    # dictionnaire : consulté sur le disque, mot par mot
    base = sortie / "dictionnaire.db"
    base.unlink(missing_ok=True)
    c = sqlite3.connect(base)
    c.executescript("CREATE TABLE mots(m TEXT PRIMARY KEY, i INTEGER) WITHOUT ROWID; CREATE TABLE fusions(p TEXT PRIMARY KEY, r INTEGER) WITHOUT ROWID;")
    c.executemany("INSERT INTO mots VALUES(?,?)", sorted(nouveau.items()))
    c.executemany("INSERT INTO fusions VALUES(?,?)", sorted(fusions))
    c.commit()
    c.execute("VACUUM")
    c.close()

    # table des mots : sortie du réseau pour rester elle aussi sur le disque
    m = onnx.load(str(source / "model.onnx"))
    init = {i.name: i for i in m.graph.initializer}
    lignes = np.array([i for i, _ in gardes])
    np.save(sortie / "mots.npy", numpy_helper.to_array(init[TABLE])[lignes])
    np.save(sortie / "echelles.npy", numpy_helper.to_array(init[ECHELLES])[lignes])
    retires = {TABLE, ECHELLES}
    noeuds = []
    for n in m.graph.node:
        if n.output[0] == ENTREE or set(n.input) & {TABLE, ECHELLES, f"{ENTREE}_fp32_unscaled", f"{ENTREE}_quantized"}:
            continue
        n.input[:] = ["mots" if x == ENTREE else "attention_mask" if x == "input_ids" else x for x in n.input]
        noeuds.append(n)
    masque = next(i for i in m.graph.input if i.name == "attention_mask")
    mots = helper.make_tensor_value_info("mots", TensorProto.FLOAT, ["batch_size", "sequence_length", 384])
    reste = [i for i in m.graph.initializer if i.name not in retires]
    for champ, valeurs in ((m.graph.node, noeuds), (m.graph.input, [mots, masque]), (m.graph.initializer, reste)):
        copies = [type(v).FromString(v.SerializeToString()) for v in valeurs]
        del champ[:]
        champ.extend(copies)
    onnx.checker.check_model(m)
    onnx.save(m, str(sortie / "reseau.onnx"))
    (sortie / "LICENCE.txt").write_text(LICENCE, "utf-8")
    print(f"{len(t['vocab'])} mots -> {len(gardes)} ; " + ", ".join(f"{f.name} {f.stat().st_size / 1e6:.0f} Mo" for f in sorted(sortie.iterdir())))


if __name__ == "__main__":
    dossier = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp())
    obtenir(dossier)
    alleger(dossier, SORTIE)
