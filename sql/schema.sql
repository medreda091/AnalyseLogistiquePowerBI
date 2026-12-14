-- Schéma PostgreSQL du modèle logistique de Valoria.
-- Même modèle en étoile que la version Power BI : une table de faits
-- au grain « une livraison » et quatre dimensions (mois,
-- transporteur, zone, type d'envoi).
-- Les contraintes reprennent les contrôles du script de validation :
-- retard égal au délai réel moins le délai promis, dates cohérentes
-- avec les délais, indicateurs à temps et conforme (OTIF simplifié)
-- cohérents, montants strictement positifs.

CREATE TABLE dim_mois (
    mois_id     INTEGER PRIMARY KEY,
    date_debut  DATE NOT NULL UNIQUE,
    annee       INTEGER NOT NULL CHECK (annee BETWEEN 2000 AND 2100),
    trimestre   INTEGER NOT NULL CHECK (trimestre BETWEEN 1 AND 4),
    mois        INTEGER NOT NULL CHECK (mois BETWEEN 1 AND 12),
    nom_mois    TEXT NOT NULL,
    annee_mois  TEXT NOT NULL UNIQUE,
    CHECK (date_debut = make_date(annee, mois, 1)),
    CHECK (trimestre = (mois - 1) / 3 + 1)
);

CREATE TABLE dim_transporteur (
    transporteur_id INTEGER PRIMARY KEY,
    transporteur    TEXT NOT NULL UNIQUE,
    segment         TEXT NOT NULL
);

CREATE TABLE dim_zone (
    zone_id     INTEGER PRIMARY KEY,
    zone        TEXT NOT NULL UNIQUE,
    eloignement TEXT NOT NULL
);

CREATE TABLE dim_type_envoi (
    type_envoi_id          INTEGER PRIMARY KEY,
    type_envoi             TEXT NOT NULL UNIQUE,
    delai_promis_base_jours INTEGER NOT NULL
        CHECK (delai_promis_base_jours BETWEEN 1 AND 10)
);

CREATE TABLE faits_livraisons (
    livraison_id           BIGINT PRIMARY KEY,
    mois_id                INTEGER NOT NULL REFERENCES dim_mois (mois_id),
    date_expedition        DATE NOT NULL,
    date_livraison_promise DATE NOT NULL,
    date_livraison_reelle  DATE NOT NULL,
    transporteur_id        INTEGER NOT NULL
        REFERENCES dim_transporteur (transporteur_id),
    zone_id                INTEGER NOT NULL REFERENCES dim_zone (zone_id),
    type_envoi_id          INTEGER NOT NULL
        REFERENCES dim_type_envoi (type_envoi_id),
    delai_promis_jours     INTEGER NOT NULL
        CHECK (delai_promis_jours BETWEEN 1 AND 7),
    delai_reel_jours       INTEGER NOT NULL
        CHECK (delai_reel_jours BETWEEN 1 AND 15),
    retard_jours           INTEGER NOT NULL
        CHECK (retard_jours BETWEEN -2 AND 10),
    a_temps                SMALLINT NOT NULL CHECK (a_temps IN (0, 1)),
    incident               SMALLINT NOT NULL CHECK (incident IN (0, 1)),
    conforme               SMALLINT NOT NULL CHECK (conforme IN (0, 1)),
    nb_colis               INTEGER NOT NULL CHECK (nb_colis >= 1),
    poids_kg               NUMERIC(8, 2) NOT NULL CHECK (poids_kg > 0),
    cout_transport         NUMERIC(10, 2) NOT NULL
        CHECK (cout_transport > 0),
    valeur_marchandise     NUMERIC(10, 2) NOT NULL
        CHECK (valeur_marchandise > 0),
    -- Les dates et les délais racontent la même histoire.
    CHECK (date_livraison_promise - date_expedition
           = delai_promis_jours),
    CHECK (date_livraison_reelle - date_expedition = delai_reel_jours),
    CHECK (retard_jours = delai_reel_jours - delai_promis_jours),
    -- À temps exactement quand le retard est nul ou négatif.
    CHECK ((retard_jours <= 0 AND a_temps = 1)
           OR (retard_jours > 0 AND a_temps = 0)),
    -- Conforme (OTIF simplifié) : à temps et sans incident.
    CHECK (conforme = CASE WHEN a_temps = 1 AND incident = 0
                           THEN 1 ELSE 0 END)
);

CREATE INDEX idx_faits_livraisons_mois
    ON faits_livraisons (mois_id);
CREATE INDEX idx_faits_livraisons_transporteur
    ON faits_livraisons (transporteur_id);
CREATE INDEX idx_faits_livraisons_zone
    ON faits_livraisons (zone_id);
CREATE INDEX idx_faits_livraisons_type_envoi
    ON faits_livraisons (type_envoi_id);

-- Chargement des CSV (depuis la racine du projet, avec psql) :
-- \copy dim_mois FROM 'donnees/DimMois.csv' WITH (FORMAT csv, HEADER true)
-- \copy dim_transporteur FROM 'donnees/DimTransporteur.csv' WITH (FORMAT csv, HEADER true)
-- \copy dim_zone FROM 'donnees/DimZone.csv' WITH (FORMAT csv, HEADER true)
-- \copy dim_type_envoi FROM 'donnees/DimTypeEnvoi.csv' WITH (FORMAT csv, HEADER true)
-- \copy faits_livraisons FROM 'donnees/FaitsLivraisons.csv' WITH (FORMAT csv, HEADER true)
