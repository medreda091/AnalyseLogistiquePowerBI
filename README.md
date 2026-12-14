# AnalyseLogistiquePowerBI

Projet d'analyse logistique en Power BI pour **Valoria**, un
distributeur e-commerce fictif d'articles pour la maison et le
jardin. Le modèle suit deux années complètes, de janvier 2024 à
décembre 2025 : **16 783 livraisons** (23 598 colis) assurées par
6 transporteurs vers 7 zones, pour un coût de transport total de
**170 150 €**, soit **10,14 € par livraison**. Le taux de livraison
à temps est de **91,8 %** et le taux OTIF (à temps et sans
incident) de **90,6 %**. Le constat principal : le taux de service
recule en 2025 (92,5 % à 91,3 % à temps) alors que le volume
progresse de 12 %, et ce recul vient presque entièrement d'un seul
transporteur, **ExpressRoute**, dont le taux à temps passe de
94,7 % en 2024 à 87,4 % en 2025 — pendant que ses tarifs montent.

L'objectif est de pratiquer la chaîne BI complète sur le sujet
logistique : modélisation en étoile, préparation des données dans
Power Query, mesures DAX, et une version PostgreSQL du même modèle.
Deux choix de modélisation structurent le projet. D'abord, **le
grain des faits est la livraison** (une ligne par livraison, avec
ses trois dates : expédition, livraison promise, livraison réelle) :
tous les taux de service se calculent par division de sommes au
niveau de détail voulu, et la médiane des retards reste calculable.
Ensuite, **les indicateurs à temps, incident et conforme sont des
0/1 portés par chaque livraison**, contrôlés par le script de
validation et par des contraintes SQL : leur somme donne un nombre
de livraisons, leur moyenne un taux.

Les données sont fictives et générées de façon déterministe, avec une
saisonnalité marquée (creux d'août, rentrée de septembre, pic de
novembre-décembre) et des écarts volontaires à interpréter :
dégradation d'ExpressRoute tout au long de 2025, transporteur
économique moins cher mais moins fiable, zones éloignées plus chères
et moins bien servies, point relais étonnamment performant, et
congestion de fin d'année qui dégrade le service de tout le monde.

![Aperçu des indicateurs](apercu/apercu_indicateurs.png)

*Aperçu généré en Python (matplotlib) à partir des mêmes données,
pour illustrer les résultats ci-dessous. Ce n'est pas une capture
Power BI : le rapport se construit dans Power BI Desktop avec les
assets du dossier `powerbi/` (voir le mode d'emploi plus bas).*

## Questions métier

Le rapport doit permettre de répondre à :

1. Le taux de service (à temps, OTIF) est-il tenu, et comment
   évolue-t-il d'une année et d'un mois à l'autre ?
2. Quels transporteurs tiennent leurs promesses, à quel prix, et
   lequel se dégrade ?
3. Où les retards se concentrent-ils : quelles zones, quels types
   d'envoi, quelle ampleur ?
4. Combien coûte le transport (par livraison, par colis, par kg,
   en part de la valeur livrée), et où peut-on économiser sans
   dégrader le service ?
5. Comment le pic de novembre-décembre pèse-t-il sur les volumes
   et sur la qualité de service ?

## Modèle de données

Modèle en étoile : une table de faits et quatre dimensions. Le mois
de rattachement d'une livraison est celui de son expédition. Un
« incident » regroupe avarie, perte et colis endommagé. Le taux
OTIF est ici simplifié : à temps et sans incident (la complétude de
la commande n'est pas modélisée séparément).

```mermaid
flowchart LR
    DimMois["DimMois<br/>24 mois"] --> FaitsLivraisons
    DimTransporteur["DimTransporteur<br/>6 transporteurs"] --> FaitsLivraisons
    DimZone["DimZone<br/>7 zones"] --> FaitsLivraisons
    DimTypeEnvoi["DimTypeEnvoi<br/>4 types d'envoi"] --> FaitsLivraisons
    FaitsLivraisons["FaitsLivraisons<br/>16 783 lignes<br/>1 ligne = 1 livraison<br/>dates, délais, retard,<br/>colis, poids, coût, valeur"]
```

| Table | Grain | Contenu |
|---|---|---|
| `FaitsLivraisons` | 1 livraison | dates d'expédition, promise et réelle ; délais promis et réel ; retard ; à temps, incident, conforme (0/1) ; colis, poids, coût de transport, valeur de la marchandise |
| `DimMois` | 1 mois | date de début, année, trimestre, nom du mois |
| `DimTransporteur` | 1 transporteur | express, standard, point relais ou économique |
| `DimZone` | 1 zone | Île-de-France, Nord, Centre, Ouest, Est, Sud-Est, Sud-Ouest, avec leur éloignement |
| `DimTypeEnvoi` | 1 type d'envoi | standard domicile, express 24 h, point relais, livraison programmée, avec le délai promis de base |

Le délai promis dépend du type d'envoi (1 jour en express, 3 en
standard, 4 en point relais, 5 en programmée) plus un jour pour les
zones intermédiaires et éloignées. Comparer les taux à temps entre
types d'envoi suppose donc de garder en tête que les promesses ne
sont pas les mêmes : l'express promet beaucoup plus, et le point
relais laisse plus de marge.

## Définitions des KPI

Tous les ratios sont des divisions de sommes sur la période filtrée,
jamais des moyennes de ratios mensuels.

| KPI | Définition | Lecture |
|---|---|---|
| Taux de livraison à temps | livraisons avec retard ≤ 0 / livraisons | la promesse client est-elle tenue ? |
| Taux OTIF | livraisons à temps et sans incident / livraisons | service complet, version simplifiée (pas de complétude séparée) |
| Taux d'incident | livraisons avec incident / livraisons | avaries et pertes, en part des livraisons |
| Retard moyen | moyenne des retards, avances incluses | proche de 0 si avances et retards se compensent : à lire avec les deux suivants |
| Retard médian | médiane des retards | la livraison « typique » ; ici 0 jour |
| Retard moyen des retards | moyenne sur les seules livraisons en retard | l'ampleur quand ça dérape |
| Coût par livraison | coût de transport / livraisons | prix moyen d'une livraison |
| Coût par colis / par kg | coût / colis, coût / poids | neutralise les envois multi-colis et les gros colis |
| Part du transport dans la valeur | coût de transport / valeur marchandise | poids logistique dans ce qui est livré |

## Résultats

Chiffres calculés par `scripts/valider_et_calculer.py` sur les CSV
du dossier `donnees/`.

### Vue d'ensemble

Sur 2024-2025 : 16 783 livraisons, 23 598 colis, délai promis moyen
de 3,54 jours pour un délai réel moyen de 3,55 jours. 1 369
livraisons sont en retard (8,2 %), avec un retard moyen de 2,74
jours quand il y a retard ; 228 livraisons ont un incident
(1,36 %). Le coût moyen est de 10,14 € par livraison, 7,21 € par
colis et 2,06 € par kg, pour une valeur moyenne livrée de 140,61 €
(le transport représente 7,2 % de la valeur).

| Année | Livraisons | À temps | OTIF | Incident | Coût total | Coût / livraison |
|---|---|---|---|---|---|---|
| 2024 | 7 917 | 92,5 % | 91,3 % | 1,31 % | 79 110 € | 9,99 € |
| 2025 | 8 866 | 91,3 % | 90,0 % | 1,40 % | 91 040 € | 10,27 € |

En 2025, le volume progresse de 12,0 % et le coût de transport de
15,1 % : le coût par livraison monte de 9,99 € à 10,27 € pendant
que le taux à temps recule de 1,2 point.

### Par transporteur (2024-2025)

| Transporteur | Livraisons | À temps | OTIF | Incident | Retard moy. | Coût / livraison |
|---|---|---|---|---|---|---|
| TransRapide | 3 773 | 94,9 % | 94,1 % | 0,87 % | -0,08 j | 11,45 € |
| ColisNord | 3 363 | 93,0 % | 91,7 % | 1,40 % | -0,02 j | 9,92 € |
| LivraisonPlus | 2 351 | 91,3 % | 90,4 % | 0,94 % | 0,01 j | 8,82 € |
| ExpressRoute | 2 951 | 90,8 % | 89,5 % | 1,39 % | 0,05 j | 11,11 € |
| FretSud | 2 478 | 90,7 % | 89,1 % | 1,86 % | 0,04 j | 9,52 € |
| HexaColis | 1 867 | 87,4 % | 85,7 % | 2,09 % | 0,16 j | 8,83 € |

### Par transporteur et par année : le décrochage ExpressRoute

| Transporteur | À temps 2024 | À temps 2025 | Incident 2024 | Incident 2025 | Coût / livr. 2024 | Coût / livr. 2025 |
|---|---|---|---|---|---|---|
| TransRapide | 95,0 % | 94,8 % | 0,94 % | 0,81 % | 11,30 € | 11,58 € |
| ColisNord | 92,5 % | 93,6 % | 1,05 % | 1,72 % | 9,81 € | 10,02 € |
| ExpressRoute | 94,7 % | 87,4 % | 1,02 % | 1,71 % | 10,59 € | 11,55 € |
| FretSud | 91,1 % | 90,3 % | 2,05 % | 1,69 % | 9,29 € | 9,74 € |
| LivraisonPlus | 91,6 % | 91,0 % | 1,23 % | 0,70 % | 9,13 € | 8,57 € |
| HexaColis | 86,7 % | 88,0 % | 2,13 % | 2,05 % | 8,71 € | 8,94 € |

Hors ExpressRoute, le taux à temps est stable : 92,0 % en 2024,
92,1 % en 2025. Le recul global vient donc de lui seul. Sa
dégradation est progressive : au second semestre 2025, il n'est
plus qu'à 84,1 % à temps (83,9 % au quatrième trimestre), avec
2,04 % d'incidents.

### Par zone et par type d'envoi (2024-2025)

| Zone | Livraisons | À temps | OTIF | Coût / livraison |
|---|---|---|---|---|
| Île-de-France | 4 087 | 93,5 % | 92,5 % | 9,32 € |
| Nord | 2 155 | 93,4 % | 91,9 % | 9,86 € |
| Est | 2 179 | 92,1 % | 90,9 % | 10,29 € |
| Centre | 1 844 | 91,8 % | 90,6 % | 9,76 € |
| Ouest | 2 344 | 91,7 % | 90,4 % | 10,24 € |
| Sud-Est | 2 209 | 89,5 % | 88,3 % | 10,76 € |
| Sud-Ouest | 1 965 | 89,4 % | 87,9 % | 11,51 € |

| Type d'envoi | Livraisons | Délai promis moy. | À temps | Incident | Coût / livraison |
|---|---|---|---|---|---|
| Standard domicile | 8 687 | 3,52 j | 91,7 % | 1,22 % | 7,82 € |
| Express 24 h | 3 032 | 1,53 j | 89,6 % | 1,32 % | 11,78 € |
| Point relais | 3 703 | 4,51 j | 94,1 % | 1,19 % | 5,39 € |
| Livraison programmée | 1 361 | 5,54 j | 91,3 % | 2,79 % | 34,22 € |

### Saisonnalité

Décembre 2025 est le plus gros mois (1 076 livraisons, 88,8 % à
temps), août 2024 le plus petit (508 livraisons, 92,5 % à temps).
Sur les deux années, novembre-décembre cumulent 3 877 livraisons
(23 % du volume) avec 89,3 % à temps, contre 92,6 % le reste de
l'année : le pic de fin d'année coûte environ 3 points de taux de
service.

## Interprétation

- **ExpressRoute est le problème de 2025.** Deuxième meilleur
  transporteur en 2024 (94,7 % à temps), il tombe à 87,4 % en 2025
  et 83,9 % au quatrième trimestre, ses incidents passent de
  1,02 % à 1,71 %, et son coût par livraison monte quand même de
  10,59 € à 11,55 € — presque le prix de TransRapide (11,58 €),
  qui tient 94,8 %. À ce niveau, la discussion n'est plus
  « optimiser » mais renégocier (pénalités, plan de redressement)
  ou basculer une partie des volumes, en commençant par les zones
  où il est le plus faible. Sans lui, le service global est stable,
  ce qui exclut une cause générale (volume, météo, entrepôt).
- **Le moins cher n'est pas le plus rentable.** HexaColis coûte
  8,83 € par livraison contre 11,45 € pour TransRapide, mais avec
  87,4 % à temps et 2,09 % d'incidents, le plus mauvais OTIF du
  panel (85,7 %). Chaque incident et chaque retard a un coût caché
  (support, renvoi, remboursement, avis client) que ce modèle ne
  chiffre pas : le comparer au seul tarif serait une erreur.
- **Le point relais est le bon plan du modèle.** 94,1 % à temps
  pour 5,39 € par livraison, le meilleur taux et le plus bas coût.
  Nuance importante : sa promesse est plus longue (4,51 jours en
  moyenne contre 1,53 en express), donc une partie de l'écart vient
  de la marge, pas de l'exécution. Pousser le point relais là où le
  client l'accepte reste le levier coût/service le plus évident.
- **L'express promet beaucoup et tient moins.** 89,6 % à temps pour
  11,78 € : la promesse à 1-2 jours est la plus tendue, et c'est
  celle que le client paie le plus cher. Soit la promesse est trop
  optimiste sur certaines zones, soit les volumes express devraient
  aller en priorité aux transporteurs qui tiennent (TransRapide).
- **Les zones éloignées cumulent tout.** Sud-Ouest et Sud-Est :
  délais promis plus longs, taux à temps sous 90 %, coûts par
  livraison les plus élevés (11,51 € et 10,76 € contre 9,32 € en
  Île-de-France). C'est là qu'un transporteur régional ou un stock
  déporté changerait le plus la donne — ou, à défaut, une promesse
  client différenciée par zone plutôt qu'une promesse unique.
- **La livraison programmée pèse lourd dans le budget.** 8,1 % des
  livraisons mais 27,4 % du coût de transport (34,22 € par
  livraison, pour une valeur moyenne de 502,72 €) et le taux
  d'incident le plus élevé (2,79 %, gros colis obligent). Le ratio
  transport/valeur reste correct (6,8 %), mais chaque point
  d'incident y coûte plus cher qu'ailleurs : emballage et
  manutention sont les premiers suspects.
- **Le pic de fin d'année se prépare.** Novembre-décembre font
  23 % du volume annuel avec un taux à temps de 89,3 % contre
  92,6 % le reste de l'année. Capacité réservée à l'avance,
  promesses allongées d'un jour en décembre et bascule d'une partie
  des volumes vers le point relais sont les leviers classiques —
  et c'est aussi le moment où un transporteur fragile comme
  ExpressRoute décroche le plus (79,0 % à temps en novembre 2025).

## Mode d'emploi Power BI Desktop

1. **Paramètre** : dans Power BI Desktop, créer le paramètre texte
   `DossierDonnees` (Accueil > Gérer les paramètres) avec le chemin
   du dossier `donnees/` du projet sur votre poste. Le fichier
   `powerbi/powerquery/DossierDonnees.m` explique le paramétrage.
2. **Requêtes** : créer cinq requêtes vides nommées `DimMois`,
   `DimTransporteur`, `DimZone`, `DimTypeEnvoi` et
   `FaitsLivraisons`, et coller dans chacune le contenu du fichier
   `.m` correspondant de `powerbi/powerquery/`. Les types sont
   forcés dans Power Query et la requête des faits écarte toute
   ligne incohérente (retard, indicateur à temps, montants ;
   aucune sur ces données). Charger les cinq tables.
3. **Relations** (vue Modèle) : `FaitsLivraisons[MoisId]` →
   `DimMois[MoisId]`, `FaitsLivraisons[TransporteurId]` →
   `DimTransporteur[TransporteurId]`, `FaitsLivraisons[ZoneId]` →
   `DimZone[ZoneId]`, `FaitsLivraisons[TypeEnvoiId]` →
   `DimTypeEnvoi[TypeEnvoiId]`, toutes en plusieurs-à-un, sens de
   filtrage simple (de la dimension vers les faits).
4. **Table de dates** : marquer `DimMois` comme table de dates
   (Modélisation > Marquer comme table de dates, colonne
   `DateDebut`) pour les mesures N-1 et cumul annuel. Trier
   `NomMois` par `Mois` et `AnneeMois` par `MoisId` pour un ordre
   chronologique dans les visuels.
5. **Mesures** : créer une table vide `_Mesures`, puis les 20
   mesures de `powerbi/mesures.dax` une par une, avec les formats
   indiqués en commentaire. Masquer les colonnes de clés et les
   colonnes numériques brutes des faits pour ne laisser que les
   mesures dans le volet de champs.
6. **Pages de rapport suggérées** :
   - *Vue d'ensemble* : cartes (livraisons, taux à temps, OTIF,
     coût par livraison), courbe mensuelle volume et taux à temps,
     segments année et segment de transporteur.
   - *Transporteurs* : matrice transporteur × KPI (part des
     livraisons, à temps, OTIF, incident, retard moyen des retards,
     coût par livraison, écart taux à temps N-1), mise en forme
     conditionnelle sur l'écart N-1 — c'est là que le décrochage
     d'ExpressRoute saute aux yeux.
   - *Zones et types d'envoi* : taux à temps et coût par livraison
     par zone et par type d'envoi, avec le délai promis moyen en
     regard pour ne pas comparer des promesses différentes.
   - *Suivi et alertes* : taux à temps mensuel par transporteur en
     courbes, livraisons cumulées annuelles et évolution N-1.

## Version SQL

Le dossier `sql/` contient la même modélisation pour PostgreSQL :
`schema.sql` crée les cinq tables avec clés, contraintes de
cohérence (dates et délais, retard, indicateurs à temps et
conforme, montants positifs) et index sur les clés étrangères ;
`vues.sql` définit six vues KPI (`vue_kpi_transporteur`,
`vue_kpi_transporteur_annee`, `vue_kpi_zone`, `vue_kpi_type_envoi`,
`vue_kpi_annee`, `vue_suivi_transporteur_mois`) avec les mêmes
définitions que les mesures DAX. Les commandes `\copy` de chargement
des CSV sont en commentaire à la fin de `schema.sql`.

## Structure du projet

```
AnalyseLogistiquePowerBI/
├── donnees/                  CSV du modèle en étoile (versionnés)
│   ├── DimMois.csv
│   ├── DimTransporteur.csv
│   ├── DimZone.csv
│   ├── DimTypeEnvoi.csv
│   └── FaitsLivraisons.csv
├── scripts/
│   ├── generer_donnees.py    génération déterministe des CSV (stdlib)
│   ├── valider_et_calculer.py  contrôles d'intégrité + KPI (stdlib)
│   └── generer_apercu.py     aperçu PNG (matplotlib)
├── powerbi/
│   ├── mesures.dax           20 mesures DAX
│   └── powerquery/           une requête .m par table + paramètre
├── sql/
│   ├── schema.sql            tables et contraintes PostgreSQL
│   └── vues.sql              vues KPI PostgreSQL
├── apercu/
│   └── apercu_indicateurs.png
├── tests/                    20 tests unittest (compatibles pytest)
└── .github/workflows/ci.yml  validation + tests à chaque push
```

## Lancer le projet

```bash
pip install -r requirements.txt

# Régénérer les données (déterministe : les CSV ne changent pas)
python scripts/generer_donnees.py

# Valider le modèle et afficher les KPI
python scripts/valider_et_calculer.py

# Régénérer l'aperçu PNG
python scripts/generer_apercu.py

# Lancer les tests
python -m unittest discover -s tests
# ou
python -m pytest tests -q
```

Les scripts de génération et de validation n'utilisent que la
bibliothèque standard ; matplotlib ne sert qu'à l'aperçu et pytest
qu'aux tests.

## Tests

20 tests, lançables par `python -m unittest discover -s tests` comme
par `python -m pytest tests -q`, et exécutés en CI à chaque push :

- `tests/test_donnees.py` : grain et volume (16 783 livraisons),
  intégrité référentielle, cohérence dates/délais/retard et des
  indicateurs 0/1 sur chaque ligne, bornes et montants positifs, et
  régénération déterministe identique aux CSV versionnés.
- `tests/test_kpis.py` : KPI globaux recalculés indépendamment
  depuis les CSV (91,8 % à temps, OTIF 90,6 %, 10,14 € par
  livraison...), cohérence des sommes par transporteur, et
  vérification chiffrée des écarts volontaires (dégradation
  d'ExpressRoute, stabilité hors ExpressRoute, zones éloignées,
  point relais, livraison programmée, pic de fin d'année...).

## Limites

- **Données fictives** : l'entreprise, les transporteurs et tous les
  chiffres sont inventés et générés par script ; les ordres de
  grandeur sont réalistes, pas les valeurs.
- **OTIF simplifié** : à temps et sans incident. La complétude de
  la commande, la conformité documentaire et la qualité de la
  preuve de livraison ne sont pas modélisées.
- **Pas de coût des échecs** : retards et incidents n'ont pas de
  coût chiffré (support, renvoi, remboursement, churn). Les
  comparaisons de transporteurs au seul tarif sont donc
  incomplètes, en particulier pour le moins cher.
- **Pas de détail d'incident** : avarie, perte et refus sont
  regroupés en un seul indicateur ; pas d'analyse par cause.
- **Promesses non homogènes** : le délai promis varie selon le type
  d'envoi et la zone ; comparer les taux à temps sans le délai
  promis moyen en regard peut tromper.
- **Pas de PBIX/PBIP versionné** : le rapport se construit dans
  Power BI Desktop à partir des requêtes Power Query et des mesures
  DAX fournis ; l'aperçu du README est généré en Python, ce n'est
  pas une capture Power BI.
