
from pathlib import Path
import csv

fichier = (
    Path(__file__).resolve().parent.parent
    / "catalogue_sources"
    / "catalogue_T02.csv"
)

with open(fichier, "r", encoding="utf-8-sig", newline="") as f:
    lecteur = csv.reader(f, delimiter=";")
    lignes = [ligne for ligne in lecteur if ligne]

entete = lignes[0]
documents = lignes[1:]

print("Nombre de colonnes :", len(entete))
print("Nombre de documents :", len(documents))

for numero, ligne in enumerate(documents, start=1):
    print(f"Document {numero} : {len(ligne)} champs")

if len(entete) == 11 and len(documents) == 5:
    if all(len(ligne) == 11 for ligne in documents):
        print("\nRESULTAT : CATALOGUE VALIDE")
    else:
        print("\nERREUR : certaines lignes ont un nombre incorrect de champs")
else:
    print("\nERREUR : vérifier les colonnes ou le nombre de documents")
