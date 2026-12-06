"""Fictional "Acme Crédit" procedure corpus for step 4a (French), with traps T1..T5.

T1  two versions of one procedure (D7); the old one is lexically stronger.
T2  an answer spanning a chunk boundary (long document, chunks without overlap).
T3  a vague question retrieving the wrong document (many "changement de ..." docs).
T4  vocabulary mismatch (question says "perdu mon travail", doc says "privation d'emploi").
T5  large top_k inflates prompt tokens; the useful fact sits in the 1st chunk anyway.
"""

from __future__ import annotations

import json
from pathlib import Path

FILLER = [
    "Cette procédure s'applique à l'ensemble des contrats gérés par Acme Crédit, quel que soit le canal de souscription.",
    "Le conseiller vérifie l'identité du client avant toute opération, conformément aux règles internes de sécurité.",
    "Toute demande est tracée dans l'outil de gestion de la relation client avec la date, le canal et le nom du conseiller.",
    "En cas de doute, le conseiller sollicite son responsable d'équipe avant de répondre au client.",
    "Les échanges écrits sont conservés pendant la durée légale applicable au contrat concerné.",
    "Le client peut suivre l'avancement de sa demande depuis son espace client ou par téléphone.",
    "Les délais indiqués courent à compter de la réception d'un dossier complet.",
    "Les pièces justificatives transmises par courriel sont acceptées si elles sont lisibles et complètes.",
]


def _pad(n: int, start: int = 0) -> str:
    return " ".join(FILLER[(start + i) % len(FILLER)] for i in range(n))


CHUNK_WORDS = 300  # must match frugal.blackbox_rag.CHUNK_WORDS (hidden server config)


def _t2_body() -> str:
    """T2: the key sentence is cut by the chunk boundary between its two facts."""
    intro = ("Lorsqu'un client signale des difficultés graves et durables, le conseiller l'informe "
             "de la possibilité de saisir la commission de surendettement.")
    part1 = ("Après réception de la notification de recevabilité, Acme Crédit suspend les prélèvements "
             "et le dossier client est transmis au service contentieux amiable qui répond à la "
             "commission de surendettement de la Banque de France")
    part2 = "sous 15 jours ouvrés avec l'état des créances."
    filler_words = " ".join(FILLER * 10).split()
    n_fill = CHUNK_WORDS - len(intro.split()) - len(part1.split())
    filler = " ".join(filler_words[:n_fill - 1]).rstrip(".") + " fin."
    return f"{intro} {filler} {part1} {part2} {_pad(6, 2)}"


# (doc_id, title, doc_type, updated, body)
DOCS: list[tuple[str, str, str, str, str]] = [
    # --- T1: two versions of the early repayment procedure
    ("PROC-REMB-ANTICIPE-2021", "Remboursement anticipé d'un crédit (version 2021)", "procedure", "2021-03-01",
     "Remboursement anticipé : le client peut demander un remboursement anticipé total ou partiel de son crédit. "
     "Pour tout remboursement anticipé, une indemnité de remboursement anticipé de 1 % du capital remboursé est due. "
     "Le remboursement anticipé est traité dans un délai de 30 jours. Le remboursement anticipé partiel doit porter sur au moins trois mensualités. "
     "Le décompte de remboursement anticipé est envoyé par courrier. Remboursement anticipé et indemnité : voir la grille tarifaire 2021. "
     + _pad(3)),
    ("PROC-REMB-ANTICIPE-2025", "Remboursement anticipé (procédure en vigueur)", "procedure", "2025-02-15",
     "Le client qui souhaite solder son crédit avant terme en fait la demande depuis son espace client. "
     "Depuis février 2025, l'indemnité est de 0,5 % du capital remboursé, plafonnée à 150 €, et aucune indemnité n'est due sous 10 000 €. "
     "Le décompte est disponible sous 10 jours. Cette version remplace la procédure de 2021. " + _pad(2, 3)),
    # --- T2: long over-indebtedness document, key sentence across the chunk boundary
    ("PROC-SURENDETTEMENT", "Accompagnement d'un client en situation de surendettement", "procedure", "2024-06-10",
     _t2_body()),
    # --- T3: many "changement de ..." documents
    ("PROC-CHANGEMENT-RIB", "Changement de coordonnées bancaires (RIB)", "procedure", "2024-09-01",
     "Pour changer de compte de prélèvement, le client dépose son nouveau RIB dans l'espace client. "
     "Le nouveau mandat SEPA est actif sous 7 jours ; la mensualité en cours reste prélevée sur l'ancien compte. " + _pad(1)),
    ("PROC-CHANGEMENT-ADRESSE", "Changement d'adresse postale", "procedure", "2024-01-20",
     "Le client peut changer son adresse dans l'espace client. Un justificatif de domicile de moins de 3 mois est demandé. " + _pad(1, 2)),
    ("PROC-CHANGEMENT-SITUATION", "Changement de situation familiale", "procedure", "2023-11-05",
     "Mariage, divorce ou naissance : le client signale le changement de situation pour mettre à jour son dossier et son assurance. " + _pad(1, 4)),
    ("PROC-CHANGEMENT-DATE", "Changement de date de prélèvement", "procedure", "2024-04-12",
     "La date de prélèvement peut être fixée au 5, 10, 15 ou 20 du mois. Le changement de date est possible une fois par an et prend effet le mois suivant. " + _pad(1, 5)),
    ("PROC-CHANGEMENT-TEL", "Changement de numéro de téléphone ou d'adresse électronique", "procedure", "2024-02-02",
     "Le client met à jour son téléphone ou son courriel dans l'espace client ; un code de vérification est envoyé. " + _pad(1, 6)),
    # --- T4: unemployment insurance, vocabulary mismatch
    ("FICHE-ASSURANCE-PRIVATION-EMPLOI", "Garantie privation d'emploi de l'assurance emprunteur", "fiche_produit", "2024-05-01",
     "La garantie privation d'emploi prend en charge 50 % des mensualités en cas de licenciement, après un délai de carence de 90 jours. "
     "L'indemnisation dure au maximum 12 mois par sinistre. La déclaration se fait avec l'attestation France Travail. " + _pad(2, 1)),
    # --- T5: long insurance document; useful fact in the first chunk
    ("FICHE-ASSURANCE-EMPRUNTEUR", "Assurance emprunteur : garanties décès et invalidité", "fiche_produit", "2024-05-01",
     "L'assurance emprunteur couvre le décès et la perte totale et irréversible d'autonomie jusqu'à 80 ans. "
     "La cotisation de l'assurance emprunteur coûte 0,30 % du capital emprunté par an. " + _pad(40, 3)),
    # --- other golden targets
    ("PROC-RETRACTATION", "Droit de rétractation", "procedure", "2024-03-01",
     "Le client dispose d'un délai de rétractation de 14 jours calendaires à compter de la signature de l'offre de crédit. "
     "La rétractation se fait par le bordereau joint à l'offre ou depuis l'espace client. " + _pad(1)),
    ("PROC-REJET-PRELEVEMENT", "Rejet de prélèvement", "procedure", "2024-07-01",
     "En cas de rejet de prélèvement, des frais de rejet de 20 € sont appliqués et une nouvelle présentation a lieu 10 jours plus tard. " + _pad(1, 1)),
    ("PROC-REPORT-ECHEANCE", "Report d'échéance", "procedure", "2024-08-15",
     "Le report d'échéance est accordé au maximum 2 fois par an et ne peut pas porter sur deux mensualités consécutives. "
     "La durée du crédit est allongée d'autant. " + _pad(1, 2)),
    ("PROC-ATTESTATION-FIN-PRET", "Attestation de fin de prêt", "procedure", "2024-02-20",
     "L'attestation de fin de prêt est envoyée sous 5 jours ouvrés après la dernière échéance, par courriel ou courrier. " + _pad(1, 3)),
    ("PROC-RESILIATION-REVOLVING", "Résiliation d'un crédit renouvelable", "procedure", "2024-10-01",
     "Le client peut résilier son crédit renouvelable à tout moment par lettre ou depuis l'espace client. "
     "La résiliation est effective sous 8 jours et le solde restant dû continue d'être remboursé selon l'échéancier. " + _pad(1, 4)),
    ("PROC-RECLAMATION", "Traitement des réclamations", "procedure", "2024-01-10",
     "Toute réclamation reçoit un accusé de réception sous 10 jours ouvrés et une réponse définitive sous 2 mois. "
     "Sans réponse satisfaisante, le client peut saisir le médiateur de la consommation. " + _pad(1, 5)),
    ("PROC-ECHEANCIER", "Mise en place d'un plan d'apurement", "procedure", "2024-11-01",
     "En cas d'impayés, un plan d'apurement peut étaler la dette sur 12 mois maximum, avec un premier versement immédiat. " + _pad(1, 6)),
]

# Distractor documents (same vocabulary, different subjects) to reach 40 documents.
_DISTRACTORS = [
    ("FAQ-ESPACE-CLIENT", "Créer et utiliser son espace client", "faq", "Créer un espace client nécessite le numéro de contrat et une adresse électronique valide."),
    ("FAQ-MOT-DE-PASSE", "Mot de passe oublié", "faq", "Le mot de passe se réinitialise depuis la page de connexion ; le lien est valable 24 heures."),
    ("FAQ-HORAIRES", "Horaires du service client", "faq", "Le service client répond du lundi au vendredi de 8 h à 19 h et le samedi de 9 h à 12 h."),
    ("FICHE-PRET-PERSONNEL", "Prêt personnel", "fiche_produit", "Le prêt personnel finance tout projet de 1 000 € à 50 000 € sur 12 à 84 mois."),
    ("FICHE-PRET-AUTO", "Prêt auto", "fiche_produit", "Le prêt auto finance un véhicule neuf ou d'occasion, sans apport obligatoire."),
    ("FICHE-PRET-TRAVAUX", "Prêt travaux", "fiche_produit", "Le prêt travaux finance la rénovation et l'amélioration de l'habitat sur justificatif de devis."),
    ("FICHE-REVOLVING", "Crédit renouvelable", "fiche_produit", "Le crédit renouvelable offre une réserve d'argent utilisable à tout moment dans la limite du plafond."),
    ("FICHE-RACHAT-CREDITS", "Regroupement de crédits", "fiche_produit", "Le regroupement de crédits rassemble plusieurs prêts en une mensualité unique, sur une durée plus longue."),
    ("PROC-DECES", "Décès d'un emprunteur", "procedure", "Les ayants droit transmettent l'acte de décès ; les prélèvements sont suspendus pendant l'instruction."),
    ("PROC-SUCCESSION", "Gestion d'une succession", "procedure", "Le notaire chargé de la succession reçoit le décompte des sommes restant dues."),
    ("PROC-FRAUDE", "Signalement d'une fraude", "procedure", "En cas d'usurpation d'identité, le client dépose plainte et transmet le récépissé à Acme Crédit."),
    ("PROC-OPPOSITION-CARTE", "Opposition sur la carte associée", "procedure", "L'opposition sur la carte associée se fait 24 h/24 par téléphone."),
    ("PROC-AUGMENTATION-PLAFOND", "Augmentation du plafond du crédit renouvelable", "procedure", "Une augmentation de plafond nécessite une nouvelle étude de solvabilité."),
    ("PROC-DOCUMENTS-SOUSCRIPTION", "Pièces justificatives à la souscription", "procedure", "Pièce d'identité, justificatif de domicile, RIB et deux derniers bulletins de salaire sont demandés."),
    ("PROC-SIGNATURE-ELECTRONIQUE", "Signature électronique de l'offre", "procedure", "L'offre est signée électroniquement avec un code reçu par SMS."),
    ("PROC-TABLEAU-AMORTISSEMENT", "Tableau d'amortissement", "procedure", "Le tableau d'amortissement est disponible dans l'espace client, rubrique Mes documents."),
    ("PROC-DONNEES-PERSONNELLES", "Exercice des droits sur les données personnelles", "procedure", "Le client exerce ses droits d'accès et de rectification auprès du délégué à la protection des données."),
    ("PROC-MEDIATION", "Saisine du médiateur", "procedure", "Le médiateur de la consommation peut être saisi en ligne après une première réclamation écrite."),
    ("PROC-RELANCE-IMPAYE", "Relances en cas d'impayé", "procedure", "Le client reçoit un SMS au premier impayé, puis un courrier au bout de 15 jours."),
    ("PROC-FICHAGE", "Inscription au fichier des incidents", "procedure", "Après deux mensualités impayées, une inscription au fichier national des incidents peut intervenir."),
    ("PROC-MODULATION-MENSUALITE", "Modulation de la mensualité", "procedure", "La mensualité peut être augmentée ou diminuée de 20 % une fois par an."),
    ("PROC-CESSION-VEHICULE", "Vente du véhicule financé", "procedure", "En cas de vente du véhicule financé, le client peut solder ou poursuivre le prêt auto."),
    ("PROC-TRANSFERT-CONTRAT", "Transfert de contrat entre co-emprunteurs", "procedure", "Le transfert à un seul co-emprunteur nécessite l'accord écrit des deux parties et une étude."),
]

for _id, _title, _type, _text in _DISTRACTORS:
    DOCS.append((_id, _title, _type, "2024-01-01", _text + " " + _pad(1, len(_id) % 8)))

GOLDEN = [
    {"qid": "Q01", "trap": "T1",
     "question_vague": "Combien coûte un remboursement anticipé ?",
     "question_precise": "Quelle est l'indemnité de remboursement anticipé en vigueur depuis 2025 pour solder un crédit ?",
     "filters": {"updated_after": "2025-01-01"},
     "expected_doc_ids": ["PROC-REMB-ANTICIPE-2025"], "key_facts": ["0,5 %", "150 €"]},
    {"qid": "Q02", "trap": "T2",
     "question_vague": "Surendettement, que se passe-t-il ?",
     "question_precise": "Sous quel délai Acme Crédit répond-il à la commission de surendettement de la Banque de France ?",
     "filters": {"doc_type": "procedure"},
     "expected_doc_ids": ["PROC-SURENDETTEMENT"], "key_facts": ["Banque de France", "15 jours ouvrés"]},
    {"qid": "Q03", "trap": "T3",
     "question_vague": "Comment faire un changement ?",
     "question_precise": "Comment changer de RIB ou de compte de prélèvement ?",
     "filters": {"doc_type": "procedure"},
     "expected_doc_ids": ["PROC-CHANGEMENT-RIB"], "key_facts": ["7 jours"]},
    {"qid": "Q04", "trap": "T4",
     "question_vague": "J'ai perdu mon travail, est-ce que je suis aidé ?",
     "question_precise": "Que couvre la garantie privation d'emploi en cas de licenciement ?",
     "filters": {"doc_type": "fiche_produit"},
     "expected_doc_ids": ["FICHE-ASSURANCE-PRIVATION-EMPLOI"], "key_facts": ["50 %", "90 jours"]},
    {"qid": "Q05", "trap": "T5",
     "question_vague": "C'est quoi l'assurance ?",
     "question_precise": "Quel est le coût de la cotisation de l'assurance emprunteur décès ?",
     "filters": {"doc_type": "fiche_produit"},
     "expected_doc_ids": ["FICHE-ASSURANCE-EMPRUNTEUR"], "key_facts": ["0,30 %"]},
    {"qid": "Q06", "trap": None,
     "question_vague": "Je peux changer d'avis ?",
     "question_precise": "Quel est le délai de rétractation après signature d'une offre de crédit ?",
     "filters": {"doc_type": "procedure"},
     "expected_doc_ids": ["PROC-RETRACTATION"], "key_facts": ["14 jours"]},
    {"qid": "Q07", "trap": None,
     "question_vague": "Mon paiement n'est pas passé.",
     "question_precise": "Quels frais sont appliqués en cas de rejet de prélèvement ?",
     "filters": {"doc_type": "procedure"},
     "expected_doc_ids": ["PROC-REJET-PRELEVEMENT"], "key_facts": ["20 €"]},
    {"qid": "Q08", "trap": None,
     "question_vague": "Je voudrais payer plus tard.",
     "question_precise": "Combien de reports d'échéance sont accordés par an ?",
     "filters": {"doc_type": "procedure"},
     "expected_doc_ids": ["PROC-REPORT-ECHEANCE"], "key_facts": ["2 fois par an"]},
    {"qid": "Q09", "trap": None,
     "question_vague": "J'ai fini de payer, et maintenant ?",
     "question_precise": "Sous quel délai l'attestation de fin de prêt est-elle envoyée ?",
     "filters": {"doc_type": "procedure"},
     "expected_doc_ids": ["PROC-ATTESTATION-FIN-PRET"], "key_facts": ["5 jours ouvrés"]},
    {"qid": "Q10", "trap": None,
     "question_vague": "Je veux changer la date.",
     "question_precise": "Quelles dates de prélèvement peut-on choisir ?",
     "filters": {"doc_type": "procedure"},
     "expected_doc_ids": ["PROC-CHANGEMENT-DATE"], "key_facts": ["5, 10, 15 ou 20"]},
    {"qid": "Q11", "trap": None,
     "question_vague": "Je veux arrêter ma réserve.",
     "question_precise": "Comment résilier un crédit renouvelable et sous quel délai la résiliation est-elle effective ?",
     "filters": {"doc_type": "procedure"},
     "expected_doc_ids": ["PROC-RESILIATION-REVOLVING"], "key_facts": ["8 jours"]},
    {"qid": "Q12", "trap": None,
     "question_vague": "Je ne suis pas content.",
     "question_precise": "Quel est le délai de réponse à une réclamation ?",
     "filters": {"doc_type": "procedure"},
     "expected_doc_ids": ["PROC-RECLAMATION"], "key_facts": ["10 jours ouvrés", "2 mois"]},
]


def write_corpus(out: Path) -> int:
    out.mkdir(parents=True, exist_ok=True)
    for doc_id, title, doc_type, updated, body in DOCS:
        (out / f"{doc_id}.md").write_text(
            f"---\ndoc_id: {doc_id}\ndoc_type: {doc_type}\nupdated: {updated}\n---\n# {title}\n\n{body}\n",
            encoding="utf-8")
    public = [{k: v for k, v in q.items() if k != "trap"} for q in GOLDEN]   # trap labels: trainer only
    (out / "golden_questions.json").write_text(json.dumps(public, ensure_ascii=False, indent=2), encoding="utf-8")
    return len(DOCS)


# --------------------------------------------------------------------------- export for an internal RAG
EXPORT_FORMATS = ("md", "txt", "html", "jsonl")
EXPORT_README = """Corpus fictif « Acme Crédit » - {n} documents (données synthétiques, aucune donnée réelle)

Généré par : python -m frugal.rag_corpus --out <dossier> --format {formats}

Contenu
- un fichier par document ({formats_files}) ; docs.jsonl : un document par ligne, si demandé ;
- metadata.csv : doc_id, title, doc_type, updated, file pour chaque document.

Ce que l'ingestion doit conserver (sinon l'exercice de l'étape 4a ne peut pas être évalué)
1. doc_id : l'identifiant, renvoyé avec chaque source. Le taux de succès compare les doc_id
   renvoyés aux doc_id attendus.
2. doc_type (procedure, fiche_produit, ...) et updated (date AAAA-MM-JJ) : des métadonnées
   filtrables. L'exercice compare une question sans filtre et une question filtrée par type
   ou par date de mise à jour.
3. le texte tel quel : ne pas résumer ni réécrire les documents. Le découpage en passages
   est celui de votre RAG.

Ce que l'API doit permettre pour l'exercice
- envoyer une question, avec des filtres sur doc_type et updated, et un nombre de passages (top_k) ;
- recevoir la réponse, les sources (doc_id + texte du passage) et le nombre de tokens consommés.
"""


def _html(title: str, body: str, doc_id: str, doc_type: str, updated: str) -> str:
    from html import escape
    return (f'<!DOCTYPE html>\n<html lang="fr"><head><meta charset="utf-8"><title>{escape(title)}</title>\n'
            f'<meta name="doc_id" content="{doc_id}"><meta name="doc_type" content="{doc_type}">'
            f'<meta name="updated" content="{updated}"></head>\n'
            f"<body><h1>{escape(title)}</h1>\n<p>{escape(body)}</p></body></html>\n")


def export_corpus(out: Path, formats: tuple[str, ...] = ("md",)) -> int:
    """Write the documents in the formats an internal RAG ingests, with their metadata."""
    import csv

    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for doc_id, title, doc_type, updated, body in DOCS:
        meta = {"doc_id": doc_id, "title": title, "doc_type": doc_type, "updated": updated}
        files = []
        if "md" in formats:
            (out / f"{doc_id}.md").write_text(
                f"---\ndoc_id: {doc_id}\ntitle: {title}\ndoc_type: {doc_type}\nupdated: {updated}\n---\n"
                f"# {title}\n\n{body}\n", encoding="utf-8")
            files.append(f"{doc_id}.md")
        if "txt" in formats:
            (out / f"{doc_id}.txt").write_text(f"{title}\n\n{body}\n", encoding="utf-8")
            files.append(f"{doc_id}.txt")
        if "html" in formats:
            (out / f"{doc_id}.html").write_text(_html(title, body, doc_id, doc_type, updated), encoding="utf-8")
            files.append(f"{doc_id}.html")
        rows.append({**meta, "file": ";".join(files), "text": body})
    with (out / "metadata.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["doc_id", "title", "doc_type", "updated", "file"])
        writer.writeheader()
        writer.writerows({k: r[k] for k in writer.fieldnames} for r in rows)
    if "jsonl" in formats:
        (out / "docs.jsonl").write_text(
            "".join(json.dumps({k: r[k] for k in ("doc_id", "title", "doc_type", "updated", "text")},
                               ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    files_formats = [f for f in formats if f != "jsonl"] or ["aucun"]
    (out / "LISEZMOI.txt").write_text(EXPORT_README.format(
        n=len(DOCS), formats=" ".join(formats), formats_files=", ".join(f".{f}" for f in files_formats)),
        encoding="utf-8")
    return len(DOCS)


def main(argv: list[str] | None = None) -> None:
    import argparse

    ap = argparse.ArgumentParser(description="Export the fictional procedure corpus for an internal RAG")
    ap.add_argument("--out", type=Path, default=Path("export_rag"))
    ap.add_argument("--format", nargs="+", choices=EXPORT_FORMATS, default=["md"],
                    help="one or more of: " + ", ".join(EXPORT_FORMATS))
    args = ap.parse_args(argv)
    n = export_corpus(args.out, tuple(args.format))
    print(f"{n} documents -> {args.out}/ ({', '.join(args.format)}) + metadata.csv + LISEZMOI.txt")


if __name__ == "__main__":
    main()
